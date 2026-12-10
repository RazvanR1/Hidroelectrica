"""Async client for the iHidro (Hidroelectrica România) mobile backend.

Written from scratch for this integration. Protocol notes (endpoints, the
two-step GetId / ValidateUserLogin login and Basic auth built from the session
token) come from public, MIT-licensed community clients.
"""

from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass
from datetime import date, datetime
import logging
from typing import Any

import aiohttp

from .const import API_HOSTS

_LOGGER = logging.getLogger(__name__)

_TIMEOUT = aiohttp.ClientTimeout(total=30)
_BASE_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "User-Agent": "okhttp/4.9.1",
}


class HidroError(Exception):
    """Generic API failure."""


class HidroAuthError(HidroError):
    """Credentials rejected."""


class HidroConnectionError(HidroError):
    """Backend unreachable."""


@dataclass(slots=True, frozen=True)
class HidroAccount:
    """One contract account (cod încasare) of the login."""

    uan: str  # UtilityAccountNumber, shown to customers as "cod încasare"
    account_number: str
    address: str | None
    customer_name: str | None
    is_default: bool


def _basic(user: str, secret: str) -> str:
    return "Basic " + base64.b64encode(f"{user}:{secret}".encode()).decode()


class HidroApi:
    """Thin async wrapper over the iHidro JSON endpoints."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        username: str,
        password: str,
        user_id: str | None = None,
        session_token: str | None = None,
    ) -> None:
        self._session = session
        self._username = username
        self._password = password
        self.user_id = user_id
        self.session_token = session_token
        self._host = API_HOSTS[0]
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ auth
    @property
    def authenticated(self) -> bool:
        return bool(self.user_id and self.session_token)

    async def async_login(self) -> None:
        """Run the two-step login and keep the session token."""
        async with self._lock:
            await self._login_locked()

    async def _login_locked(self) -> None:
        self.user_id = self.session_token = None
        first = await self._raw("/API/UserLogin/GetId", {}, {"SourceType": "0"})
        data = _dig(first, "result", "Data") or {}
        key, token_id = data.get("key"), data.get("tokenId")
        if not key or not token_id:
            raise HidroError("GetId nu a întors cheia de autentificare")

        now = datetime.now().strftime("%m/%d/%Y %H:%M:%S")
        resp = await self._raw(
            "/API/UserLogin/ValidateUserLogin",
            {
                "UserId": self._username,
                "password": self._password,
                "deviceType": "HomeAssistant",
                "OperatingSystem": "Linux",
                "OSVersion": 14,
                "Browser": "HomeAssistant",
                "Deviceid": "",
                "TFADeviceid": "",
                "SessionCode": "",
                "LanguageCode": "RO",
                "TimeOffSet": "120",
                "UpdatedDate": now,
                "LUpdHideShow": now,
            },
            {"SourceType": "0", "Authorization": _basic(key, token_id)},
            auth_step=True,
        )
        table = _dig(resp, "result", "Data", "Table") or []
        if not table or not table[0].get("SessionToken"):
            msg = _dig(resp, "result", "Message") or "utilizator sau parolă greșită"
            raise HidroAuthError(str(msg))
        self.user_id = str(table[0]["UserID"])
        self.session_token = str(table[0]["SessionToken"])
        _LOGGER.debug("Autentificat în iHidro (UserID %s)", self.user_id)

    # -------------------------------------------------------------- transport
    async def _raw(
        self,
        path: str,
        payload: dict[str, Any],
        extra_headers: dict[str, str],
        *,
        auth_step: bool = False,
    ) -> dict[str, Any]:
        headers = {**_BASE_HEADERS, **extra_headers}
        last_err: Exception | None = None
        hosts = [self._host] + [h for h in API_HOSTS if h != self._host]
        for host in hosts:
            try:
                async with self._session.post(
                    host + path, json=payload, headers=headers, timeout=_TIMEOUT
                ) as resp:
                    if resp.status == 401:
                        if auth_step:
                            raise HidroAuthError("Autentificare respinsă (401)")
                        raise _Unauthorized
                    if resp.status >= 500 or resp.status == 404:
                        last_err = HidroError(f"{path}: HTTP {resp.status}")
                        continue
                    if resp.status != 200:
                        text = (await resp.text())[:300]
                        raise HidroError(f"{path}: HTTP {resp.status} {text}")
                    body = await resp.json(content_type=None)
                    self._host = host
                    if not isinstance(body, dict):
                        raise HidroError(f"{path}: răspuns neașteptat")
                    return body
            except (aiohttp.ClientError, TimeoutError) as err:
                last_err = err
                continue
        raise HidroConnectionError(f"{path}: {last_err}") from last_err

    async def _call(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Authenticated call; logs in again once if the session expired."""
        for attempt in (1, 2):
            if not self.authenticated:
                async with self._lock:
                    if not self.authenticated:
                        await self._login_locked()
            headers = {
                "SourceType": "1",
                "Authorization": _basic(str(self.user_id), str(self.session_token)),
            }
            try:
                return await self._raw(path, payload, headers)
            except _Unauthorized:
                if attempt == 2:
                    raise HidroAuthError("Sesiunea a fost respinsă după relogare")
                _LOGGER.debug("Sesiune expirată la %s, mă reloghez", path)
                self.session_token = None
        raise HidroError("unreachable")

    # -------------------------------------------------------------- endpoints
    async def async_get_accounts(self) -> list[HidroAccount]:
        resp = await self._call(
            "/API/UserLogin/GetUserSetting", {"UserID": self.user_id}
        )
        data = _dig(resp, "result", "Data") or {}
        seen: dict[str, HidroAccount] = {}
        for table in ("Table1", "Table2"):
            for row in data.get(table) or []:
                uan = row.get("UtilityAccountNumber")
                if not uan or str(uan) in seen:
                    continue
                seen[str(uan)] = HidroAccount(
                    uan=str(uan),
                    account_number=str(row.get("AccountNumber") or ""),
                    address=row.get("Address"),
                    customer_name=row.get("CustomerName"),
                    is_default=str(row.get("IsDefaultAccount")).lower()
                    in ("1", "true"),
                )
        return list(seen.values())

    def _acc(self, acc: HidroAccount) -> dict[str, Any]:
        return {
            "UserID": self.user_id,
            "UtilityAccountNumber": acc.uan,
            "AccountNumber": acc.account_number,
        }

    async def async_get_bill(self, acc: HidroAccount) -> dict[str, Any]:
        return await self._call(
            "/Service/Billing/GetBill",
            {**self._acc(acc), "LanguageCode": "RO", "IsBillPDF": "0"},
        )

    async def async_get_billing_history(
        self, acc: HidroAccount, start: date, end: date
    ) -> dict[str, Any]:
        return await self._call(
            "/Service/Billing/GetBillingHistoryList",
            {
                **self._acc(acc),
                "LanguageCode": "RO",
                "FromDate": start.strftime("%m/%d/%Y"),
                "ToDate": end.strftime("%m/%d/%Y"),
            },
        )

    async def async_get_usage(
        self, acc: HidroAccount, *, mode: str = "M", generation: bool = False
    ) -> dict[str, Any]:
        return await self._call(
            "/Service/Usage/GetUsageGeneration",
            {
                **self._acc(acc),
                "LanguageCode": "RO",
                "Mode": mode,
                "Type": "D",
                "UsageType": "e",
                "UsageOrGeneration": generation,
                "HourlyType": "H",
                "IsNetUsage": False,
                "IsCSR": False,
                "IsUSD": False,
                "IsEnterpriseUser": False,
                "IsLastTendays": False,
                "GroupId": 0,
                "SeasonType": 0,
                "UtilityId": 0,
                "MeterNumber": "",
                "UserType": "Residential",
                "TimeOffset": "120",
                "date": "",
                "DateFromDaily": "",
                "DateToDaily": "",
            },
        )

    async def async_get_window(self, acc: HidroAccount) -> dict[str, Any]:
        return await self._call(
            "/Service/SelfMeterReading/GetWindowDates",
            {**self._acc(acc), "MeterType": "E"},
        )

    async def async_get_meter(self, acc: HidroAccount) -> dict[str, Any]:
        return await self._call(
            "/Service/Usage/GetMultiMeter", {**self._acc(acc), "MeterType": "E"}
        )

    async def async_get_pods(self, acc: HidroAccount) -> dict[str, Any]:
        return await self._call(
            "/Service/SelfMeterReading/GetPods", {**self._acc(acc), "MeterType": "E"}
        )

    async def async_get_previous_read(
        self, acc: HidroAccount, installation: str, pod: str, customer: str
    ) -> dict[str, Any] | None:
        """Distributor/meter metadata. HTTP 400 outside the reading window."""
        try:
            return await self._call(
                "/Service/SelfMeterReading/GetPreviousMeterRead",
                {
                    "UserID": self.user_id,
                    "UtilityAccountNumber": acc.uan,
                    "InstallationNumber": installation,
                    "podValue": pod,
                    "CustomerNumber": customer,
                    "LanguageCode": "RO",
                    "BasicValue": "",
                    "Distributor": "",
                },
            )
        except HidroError as err:
            if "HTTP 400" in str(err):
                return None
            raise

    async def async_get_read_history(
        self, acc: HidroAccount, installation: str, pod: str
    ) -> dict[str, Any]:
        return await self._call(
            "/Service/IndexHistory/GetMeterReadHistory",
            {
                "utilityAccountNumber": acc.uan,
                "InstallationNumber": installation,
                "podValue": pod,
                "LanguageCode": "RO",
                "SerialNumber": [],
            },
        )

    async def async_validate_reading(
        self, acc: HidroAccount, meter: str, value: int, register: str
    ) -> dict[str, Any]:
        return await self._call(
            "/Service/SelfMeterReading/GetMeterValue",
            {
                **self._acc(acc),
                "MeterType": "E",
                "MeterNumber": meter,
                "MeterReading": str(value),
                "Register": register,
                "LanguageCode": "RO",
            },
        )

    async def async_submit_reading(
        self,
        acc: HidroAccount,
        meter: str,
        value: int,
        register: str,
        previous: dict[str, Any] | None,
        pod: str,
    ) -> dict[str, Any]:
        """Send a self-reading. `previous` is the matching GetPreviousMeterRead row."""
        today = date.today()
        entity: dict[str, Any] = dict(previous or {})
        entity.update(
            {
                "MeterNumber": meter,
                "SerialNumber": entity.get("serialNumber") or meter,
                "MeterReading": str(value),
                "newmeterread": str(value),
                "Register": register,
                "registerCat": entity.get("registerCat") or register,
                "ReadingDate": today.strftime("%m/%d/%Y"),
                "NewMeterReadDate": today.strftime("%d/%m/%Y"),
                "MeterType": "E",
                "POD": pod,
                "UtilityAccountNumber": acc.uan,
            }
        )
        return await self._call(
            "/Service/SelfMeterReading/SubmitSelfMeterRead",
            {**self._acc(acc), "LanguageCode": "RO", "UsageSelfMeterReadEntity": [entity]},
        )


class _Unauthorized(Exception):
    """Internal marker for an expired session."""


def _dig(obj: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj
