"""Turn raw iHidro responses into typed values. Pure functions, no HA imports."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import re
from typing import Any

from .const import REGISTER_CONSUMPTION, REGISTER_PRODUCTION

_DATE_FORMATS = (
    "%m/%d/%Y %I:%M:%S %p",
    "%m/%d/%Y %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%d",
    "%d.%m.%Y",
    "%Y%m%d",
)


def get(row: dict[str, Any] | None, *names: str) -> Any:
    """First non-empty value among `names`, matched case-insensitively."""
    if not isinstance(row, dict):
        return None
    lower = {k.lower(): v for k, v in row.items()}
    for name in names:
        val = lower.get(name.lower())
        if val not in (None, "", "null"):
            return val
    return None


def to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"[^0-9,.\-]", "", str(value))
    if not text or text in "-.,":
        return None
    if "," in text and "." in text:
        # whichever separator comes last is the decimal one
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def to_date(value: Any, *, day_first: bool = False) -> date | None:
    """Parse the many date shapes the backend uses."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    m = re.fullmatch(r"/Date\((\d+)[^)]*\)/", text)
    if m:
        return datetime.fromtimestamp(int(m.group(1)) / 1000).date()
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}( .*)?", text):
        first, second, year = text.split(" ")[0].split("/")
        a, b = int(first), int(second)
        # Prefer MM/DD (the API default) unless impossible or asked otherwise.
        if day_first or a > 12:
            a, b = b, a
        try:
            return date(int(year), a, b)
        except ValueError:
            try:
                return date(int(year), b, a)
            except ValueError:
                return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def result(resp: dict[str, Any] | None) -> Any:
    return resp.get("result") if isinstance(resp, dict) else None


def data(resp: dict[str, Any] | None) -> Any:
    res = result(resp)
    return res.get("Data") if isinstance(res, dict) else None


def data_list(resp: dict[str, Any] | None) -> list[dict[str, Any]]:
    val = data(resp)
    if isinstance(val, dict):
        val = val.get("Table") or val.get("Table1")
    return [r for r in val if isinstance(r, dict)] if isinstance(val, list) else []


# --------------------------------------------------------------------- models
@dataclass(slots=True)
class Invoice:
    number: str | None
    issued: date | None
    due: date | None
    amount: float | None
    kind: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "numar": self.number,
            "data": self.issued.isoformat() if self.issued else None,
            "scadenta": self.due.isoformat() if self.due else None,
            "suma": self.amount,
            "tip": self.kind,
        }


@dataclass(slots=True)
class Payment:
    paid: date | None
    amount: float | None
    channel: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "data": self.paid.isoformat() if self.paid else None,
            "suma": self.amount,
            "canal": self.channel,
        }


@dataclass(slots=True)
class Reading:
    when: date | None
    value: float
    register: str
    meter: str | None
    kind: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "data": self.when.isoformat() if self.when else None,
            "index": self.value,
            "registru": self.register,
            "tip": self.kind,
        }


@dataclass(slots=True)
class MonthUsage:
    month: date  # first day of the month
    kwh: float
    cost: float | None
    days: int | None = None
    period: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "luna": self.month.strftime("%Y-%m"),
            "kwh": self.kwh,
            "lei": self.cost,
            "perioada": self.period,
            "zile": self.days,
        }


@dataclass(slots=True)
class Window:
    is_open: bool
    start: date | None
    end: date | None


@dataclass(slots=True)
class AccountData:
    """Everything the entities need for one cod încasare."""

    balance: float | None = None
    balance_due: date | None = None
    current_invoice_ref: str | None = None
    invoices: list[Invoice] = field(default_factory=list)
    payments: list[Payment] = field(default_factory=list)
    readings: list[Reading] = field(default_factory=list)
    usage: list[MonthUsage] = field(default_factory=list)
    window: Window | None = None
    pod: str | None = None
    installation: str | None = None
    partner: str | None = None
    meter: str | None = None
    previous_read: list[dict[str, Any]] = field(default_factory=list)
    meter_info: dict[str, Any] = field(default_factory=dict)
    prosumer: bool = False

    # ---- derived values
    @property
    def last_invoice(self) -> Invoice | None:
        dated = [i for i in self.invoices if i.issued]
        return max(dated, key=lambda i: i.issued) if dated else (
            self.invoices[0] if self.invoices else None
        )

    @property
    def overdue_amount(self) -> float:
        today = date.today()
        if self.balance and self.balance > 0 and self.balance_due and self.balance_due < today:
            return round(self.balance, 2)
        return 0.0

    def last_reading(self, register: str = REGISTER_CONSUMPTION) -> Reading | None:
        rows = [r for r in self.readings if r.register == register]
        if not rows:
            return None
        return max(rows, key=lambda r: (r.when or date.min, r.value))

    def previous_reading(self, register: str = REGISTER_CONSUMPTION) -> Reading | None:
        rows = sorted(
            (r for r in self.readings if r.register == register),
            key=lambda r: (r.when or date.min, r.value),
        )
        return rows[-2] if len(rows) > 1 else None

    @property
    def last_month_usage(self) -> MonthUsage | None:
        return self.usage[-1] if self.usage else None

    def usage_for_year(self, year: int) -> float | None:
        vals = [u.kwh for u in self.usage if u.month.year == year]
        return round(sum(vals), 2) if vals else None

    def payments_for_year(self, year: int) -> float | None:
        vals = [p.amount or 0 for p in self.payments if p.paid and p.paid.year == year]
        return round(sum(vals), 2) if vals else None


# -------------------------------------------------------------------- parsers
def parse_bill(resp: dict[str, Any] | None, out: AccountData) -> None:
    res = result(resp)
    if isinstance(res, dict) and isinstance(res.get("Data"), dict):
        res = {**res, **res["Data"]}
    if not isinstance(res, dict):
        return
    balance = to_float(get(res, "rembalance", "RemainingBalance", "TotalBalance"))
    if balance is None:
        balance = to_float(get(res, "billamount"))
    out.balance = balance
    out.balance_due = to_date(get(res, "duedate", "DueDate"), day_first=True)
    out.current_invoice_ref = get(res, "invoicenumber", "InvoiceNumber")


def parse_history(resp: dict[str, Any] | None, out: AccountData) -> None:
    res = result(resp)
    if not isinstance(res, dict):
        return
    if isinstance(res.get("Data"), dict):
        res = {**res, **res["Data"]}
    invoices = []
    for row in res.get("objBillingHistoryEntity") or []:
        invoices.append(
            Invoice(
                number=str(get(row, "invoiceId", "InvoiceNumber", "exbel", "invoiceNo") or "") or None,
                issued=to_date(get(row, "invoiceDate", "BillDate", "date"), day_first=True),
                due=to_date(get(row, "dueDate", "DueDate"), day_first=True),
                amount=to_float(get(row, "amount", "Amount", "billamount")),
                kind=get(row, "invoiceType", "type", "Type"),
            )
        )
    invoices.sort(key=lambda i: i.issued or date.min)
    payments = []
    for row in res.get("objBillingPaymentHistoryEntity") or []:
        payments.append(
            Payment(
                paid=to_date(get(row, "paymentDate", "PaymentDate", "date"), day_first=True),
                amount=to_float(get(row, "amount", "Amount")),
                channel=get(row, "channel", "PaymentChannel", "PaymentMethod"),
            )
        )
    payments.sort(key=lambda p: p.paid or date.min)
    if invoices:
        out.invoices = invoices
    if payments:
        out.payments = payments


def parse_window(resp: dict[str, Any] | None, out: AccountData) -> None:
    d = data(resp)
    if isinstance(d, list) and d:
        d = d[0]
    if not isinstance(d, dict):
        return
    today = date.today()

    def day_of(name: str, base: date) -> date | None:
        raw = get(d, name)
        if raw is None or not re.fullmatch(r"\d{1,2}", str(raw).strip()):
            return None
        try:
            return base.replace(day=int(raw))
        except ValueError:
            return None

    flag = get(d, "Is_Window_Open", "IsWindowOpen")
    is_open = None if flag is None else str(flag).strip().lower() in ("1", "true", "yes")

    if is_open:
        # Open now: OpeningDate/ClosingDate are day numbers of the current month;
        # NextMonth* already point to the following window.
        start = day_of("OpeningDate", today)
        end = day_of("ClosingDate", today)
    else:
        start = to_date(get(d, "NextMonthOpeningDate"), day_first=True)
        if start is None or start < today:
            start = day_of("OpeningDate", today)
            if start and start < today:
                nxt = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
                start = day_of("OpeningDate", nxt)
        end = day_of("ClosingDate", start) if start else None
    if start and end and end < start:
        end = None
    if is_open is None:
        is_open = bool(start and end and start <= today <= end)
    out.window = Window(is_open=is_open, start=start, end=end)


def parse_pods(resp: dict[str, Any] | None, out: AccountData) -> None:
    rows = data_list(resp)
    if not rows:
        return
    row = rows[0]
    out.installation = str(get(row, "installation", "InstallationNumber") or "") or None
    out.pod = str(get(row, "pod", "podValue", "POD") or "") or None
    out.partner = str(get(row, "accountID", "BPNumber", "CustomerNumber") or "") or None


def parse_meter(resp: dict[str, Any] | None, out: AccountData) -> None:
    rows = data_list(resp)
    if rows:
        out.meter_info = rows[0]
        meter = get(rows[0], "MeterNumber", "SerialNumber", "MeterNo")
        if meter and not out.meter:
            out.meter = str(meter)


def parse_previous(resp: dict[str, Any] | None, out: AccountData) -> None:
    rows = data_list(resp)
    if rows:
        out.previous_read = rows
        meter = get(rows[0], "serialNumber", "SerialNumber")
        if meter:
            out.meter = str(meter)


_KIND_RO = {"01": "Autocitire", "02": "Distribuitor", "03": "Estimare"}


def parse_readings(resp: dict[str, Any] | None, out: AccountData) -> None:
    readings = []
    for row in data_list(resp):
        value = to_float(get(row, "Index", "MeterReading", "Reading"))
        if value is None:
            continue
        register = str(get(row, "Registers", "Register", "registerCat") or REGISTER_CONSUMPTION)
        if register.upper().endswith("_P"):
            out.prosumer = True
            register = REGISTER_PRODUCTION
        elif register not in (REGISTER_CONSUMPTION,):
            register = register.strip()
        kind = get(row, "ReadingType", "ReadType", "Reason", "MRReason", "Type")
        readings.append(
            Reading(
                when=to_date(get(row, "Date", "ReadingDate", "MrDate"), day_first=True),
                value=value,
                register=register,
                meter=str(get(row, "CounterSeries", "SerialNumber", "MeterNumber") or "") or None,
                kind=_KIND_RO.get(str(kind), kind) if kind else None,
            )
        )
    if readings:
        readings.sort(key=lambda r: (r.when or date.min, r.value))
        out.readings = readings
        latest = readings[-1]
        if latest.meter and not out.meter:
            out.meter = latest.meter


_MONTH_ABBR = {
    m: i + 1
    for i, names in enumerate(
        (
            ("jan", "ian"), ("feb",), ("mar",), ("apr",), ("may", "mai"), ("jun", "iun"),
            ("jul", "iul"), ("aug",), ("sep",), ("oct",), ("nov",), ("dec",),
        )
    )
    for m in names
}


def _usage_month(row: dict[str, Any]) -> date | None:
    year = get(row, "Year", "UsageYear")
    month = get(row, "Month", "MonthNumber", "DisplayMonth", "MonthName")
    if year and month:
        text = str(month).strip().lower()
        num = int(text) if text.isdigit() else _MONTH_ABBR.get(text[:3])
        if num:
            try:
                return date(int(str(year)[:4]), num, 1)
            except ValueError:
                pass
    for key in ("UsageDate", "ToDate", "Date"):
        parsed = to_date(get(row, key), day_first=True)
        if parsed:
            return parsed.replace(day=1)
    return None


def parse_usage(resp: dict[str, Any] | None, out: AccountData) -> None:
    d = data(resp)
    if not isinstance(d, dict):
        return
    rows = d.get("objUsageGenerationResultSetTwo") or []
    months: dict[date, MonthUsage] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        month = _usage_month(row)
        kwh = to_float(get(row, "value", "Usage", "TotalUsage", "Consumption"))
        if month is None or kwh is None:
            continue
        cost = to_float(get(row, "UsageValue", "UsageCost", "Cost", "Amount"))
        days = to_float(get(row, "BillingDays"))
        period = get(row, "BilingDates", "BillingDates")
        prev = months.get(month)
        if prev:
            prev.kwh += kwh
            if cost is not None:
                prev.cost = (prev.cost or 0) + cost
        else:
            months[month] = MonthUsage(
                month=month, kwh=kwh, cost=cost,
                days=int(days) if days else None, period=period,
            )
    if months:
        out.usage = [months[k] for k in sorted(months)]
