"""Data coordinator: one per login, holds every selected cod încasare."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import logging
from typing import Any

from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter

from . import parser
from .api import HidroAccount, HidroApi, HidroAuthError, HidroError
from .const import (
    CONF_IMPORT_STATISTICS,
    CONF_SCAN_INTERVAL,
    CONF_SESSION_TOKEN,
    CONF_SESSION_USER_ID,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EVENT_NEW_BILL,
    EVENT_WINDOW_CLOSED,
    EVENT_WINDOW_OPENED,
    HEAVY_EVERY,
)

_LOGGER = logging.getLogger(__name__)

type HidroConfigEntry = ConfigEntry[HidroCoordinator]


@dataclass(slots=True)
class AccountState:
    account: HidroAccount
    data: parser.AccountData = field(default_factory=parser.AccountData)
    raw: dict[str, Any] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


class HidroCoordinator(DataUpdateCoordinator[dict[str, AccountState]]):
    """Polls iHidro; light refresh every cycle, heavy every HEAVY_EVERY cycles."""

    config_entry: HidroConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: HidroConfigEntry,
        api: HidroApi,
        accounts: list[HidroAccount],
    ) -> None:
        minutes = entry.options.get(CONF_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=minutes) if minutes else DEFAULT_SCAN_INTERVAL,
        )
        self.api = api
        self.accounts = accounts
        self._cycle = 0
        self._force_heavy = True

    def request_heavy(self) -> None:
        self._force_heavy = True

    # ----------------------------------------------------------------- update
    async def _async_update_data(self) -> dict[str, AccountState]:
        heavy = self._force_heavy or self._cycle % HEAVY_EVERY == 0
        self._cycle += 1
        self._force_heavy = False
        old = self.data or {}
        try:
            states = await asyncio.gather(
                *(self._refresh(acc, old.get(acc.uan), heavy) for acc in self.accounts)
            )
        except HidroAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except HidroError as err:
            raise UpdateFailed(str(err)) from err

        if all(s.errors and not s.raw for s in states):
            raise UpdateFailed("; ".join(e for s in states for e in s.errors.values()))

        new = {s.account.uan: s for s in states}
        self._fire_events(old, new)
        self._save_session()
        if heavy and self.config_entry.options.get(CONF_IMPORT_STATISTICS, True):
            for state in states:
                self._import_statistics(state)
        return new

    async def _refresh(
        self, acc: HidroAccount, prev: AccountState | None, heavy: bool
    ) -> AccountState:
        state = AccountState(account=acc)
        if prev:
            state.raw = dict(prev.raw)

        async def fetch(key: str, coro) -> None:
            try:
                state.raw[key] = await coro
            except HidroAuthError:
                raise
            except HidroError as err:
                _LOGGER.debug("%s/%s a eșuat: %s", acc.uan, key, err)
                state.errors[key] = str(err)

        light = [
            fetch("bill", self.api.async_get_bill(acc)),
            fetch("window", self.api.async_get_window(acc)),
        ]
        if heavy or "pods" not in state.raw:
            light.append(fetch("pods", self.api.async_get_pods(acc)))
            light.append(fetch("meter", self.api.async_get_meter(acc)))
        await asyncio.gather(*light)

        tmp = parser.AccountData()
        parser.parse_pods(state.raw.get("pods"), tmp)

        if heavy:
            today = date.today()
            jobs = [
                fetch(
                    "history",
                    self.api.async_get_billing_history(
                        acc, today.replace(year=today.year - 2, day=1), today
                    ),
                ),
                fetch("usage", self.api.async_get_usage(acc)),
            ]
            if tmp.installation and tmp.pod:
                jobs.append(
                    fetch(
                        "readings",
                        self.api.async_get_read_history(acc, tmp.installation, tmp.pod),
                    )
                )
            await asyncio.gather(*jobs)

        # GetPreviousMeterRead answers only inside the window; keep the last good one.
        if tmp.installation and tmp.pod and (heavy or self._window_open(state)):
            try:
                prev_read = await self.api.async_get_previous_read(
                    acc, tmp.installation, tmp.pod, tmp.partner or ""
                )
                if prev_read:
                    state.raw["previous"] = prev_read
            except HidroAuthError:
                raise
            except HidroError as err:
                state.errors["previous"] = str(err)

        data = parser.AccountData()
        for key, fn in (
            ("bill", parser.parse_bill),
            ("history", parser.parse_history),
            ("window", parser.parse_window),
            ("pods", parser.parse_pods),
            ("meter", parser.parse_meter),
            ("readings", parser.parse_readings),
            ("previous", parser.parse_previous),
            ("usage", parser.parse_usage),
        ):
            try:
                fn(state.raw.get(key), data)
            except Exception:  # noqa: BLE001 - one bad block must not kill the rest
                _LOGGER.exception("Nu am putut interpreta %s pentru %s", key, acc.uan)
        state.data = data
        if heavy and not getattr(self, "_usage_logged", False):
            rows = (parser.data(state.raw.get("usage")) or {}).get("objUsageGenerationResultSetTwo") or []
            if rows:
                self._usage_logged = True
                _LOGGER.info("iHidro usage sample (pentru depanare): %s", rows[-1])
        return state

    @staticmethod
    def _window_open(state: AccountState) -> bool:
        tmp = parser.AccountData()
        parser.parse_window(state.raw.get("window"), tmp)
        return bool(tmp.window and tmp.window.is_open)

    # ---------------------------------------------------------------- helpers
    def _save_session(self) -> None:
        entry = self.config_entry
        if (
            self.api.session_token
            and entry.data.get(CONF_SESSION_TOKEN) != self.api.session_token
        ):
            self.hass.config_entries.async_update_entry(
                entry,
                data={
                    **entry.data,
                    CONF_SESSION_USER_ID: self.api.user_id,
                    CONF_SESSION_TOKEN: self.api.session_token,
                },
            )

    def _fire_events(
        self, old: dict[str, AccountState], new: dict[str, AccountState]
    ) -> None:
        for uan, state in new.items():
            before = old.get(uan)
            if before is None:
                continue
            was = before.data.window.is_open if before.data.window else False
            now = state.data.window.is_open if state.data.window else False
            base = {"cont": uan}
            if now and not was:
                w = state.data.window
                self.hass.bus.async_fire(
                    EVENT_WINDOW_OPENED,
                    {
                        **base,
                        "inceput": w.start.isoformat() if w and w.start else None,
                        "sfarsit": w.end.isoformat() if w and w.end else None,
                    },
                )
            elif was and not now:
                self.hass.bus.async_fire(EVENT_WINDOW_CLOSED, base)
            old_inv, new_inv = before.data.last_invoice, state.data.last_invoice
            if new_inv and old_inv and new_inv.number != old_inv.number:
                self.hass.bus.async_fire(EVENT_NEW_BILL, {**base, **new_inv.as_dict()})

    def _import_statistics(self, state: AccountState) -> None:
        """Push monthly consumption (and cost) into long-term statistics."""
        usage = state.data.usage
        if not usage:
            return
        uan = state.account.uan
        tz = dt_util.get_default_time_zone()

        def start_of(month: date) -> datetime:
            return datetime(month.year, month.month, 1, tzinfo=tz)

        kwh_sum = 0.0
        kwh_rows: list[StatisticData] = []
        cost_sum = 0.0
        cost_rows: list[StatisticData] = []
        for m in usage:
            kwh_sum += m.kwh
            kwh_rows.append(StatisticData(start=start_of(m.month), state=m.kwh, sum=kwh_sum))
            if m.cost is not None:
                cost_sum += m.cost
                cost_rows.append(
                    StatisticData(start=start_of(m.month), state=m.cost, sum=cost_sum)
                )
        async_add_external_statistics(
            self.hass,
            StatisticMetaData(
                mean_type=StatisticMeanType.NONE,
                has_sum=True,
                name=f"Hidroelectrica {uan} consum",
                source=DOMAIN,
                statistic_id=f"{DOMAIN}:consum_{uan}",
                unit_class=EnergyConverter.UNIT_CLASS,
                unit_of_measurement="kWh",
            ),
            kwh_rows,
        )
        if cost_rows:
            async_add_external_statistics(
                self.hass,
                StatisticMetaData(
                    mean_type=StatisticMeanType.NONE,
                    has_sum=True,
                    name=f"Hidroelectrica {uan} cost",
                    source=DOMAIN,
                    statistic_id=f"{DOMAIN}:cost_{uan}",
                    unit_class=None,
                    unit_of_measurement="RON",
                ),
                cost_rows,
            )
