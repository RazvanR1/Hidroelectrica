"""End-to-end tests against mocked iHidro responses."""

import json
from datetime import date, timedelta

import pytest

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hidroelectrica_ro.const import DOMAIN
from custom_components.hidroelectrica_ro.diagnostics import async_get_config_entry_diagnostics

H = "https://hidroelectrica-svc.smartcmobile.com"
TODAY = date.today()
DUE_PAST = (TODAY - timedelta(days=20)).strftime("%d/%m/%Y")
OPEN_START_D = TODAY - timedelta(days=1) if TODAY.day > 1 else TODAY
OPEN_START = OPEN_START_D.strftime("%m/%d/%Y")
OPEN_END_D = TODAY + timedelta(days=2) if TODAY.day < 26 else TODAY
OPEN_END = OPEN_END_D.strftime("%m/%d/%Y")


def mock_api(aioclient_mock, *, bad_password=False, window_open=True):
    aioclient_mock.post(f"{H}/API/UserLogin/GetId", json={"result": {"Data": {"key": "k", "tokenId": "t"}}})
    aioclient_mock.post(
        f"{H}/API/UserLogin/ValidateUserLogin",
        json={"result": {"Status": "Error", "Message": "bad", "Data": {"Table": []}}}
        if bad_password
        else {"result": {"Data": {"Table": [{"UserID": "42", "SessionToken": "s"}]}}},
    )
    aioclient_mock.post(
        f"{H}/API/UserLogin/GetUserSetting",
        json={"result": {"Data": {"Table1": [{"UtilityAccountNumber": "8000111222", "AccountNumber": "375", "Address": "Str X"}]}}},
    )
    aioclient_mock.post(
        f"{H}/Service/Billing/GetBill",
        json={"result": {"billamount": "523.97", "rembalance": "1398.54", "duedate": DUE_PAST, "invoicenumber": "ENC"}},
    )
    aioclient_mock.post(
        f"{H}/Service/SelfMeterReading/GetWindowDates",
        json={"result": {"Data": {"Is_Window_Open": "1" if window_open else "0", "OpeningDate": str(OPEN_START_D.day), "ClosingDate": str(OPEN_END_D.day), "NextMonthOpeningDate": "22/01/2027", "NextMonthClosingDate": "26/12/2026"}}},
    )
    aioclient_mock.post(
        f"{H}/Service/SelfMeterReading/GetPods",
        json={"result": {"Data": [{"installation": "4000", "pod": "5940", "accountID": "9900"}]}},
    )
    aioclient_mock.post(f"{H}/Service/Usage/GetMultiMeter", json={"result": {"Data": []}})
    aioclient_mock.post(
        f"{H}/Service/Billing/GetBillingHistoryList",
        json={"result": {
            "objBillingHistoryEntity": [
                {"invoiceId": "1", "invoiceDate": "10/13/2026", "dueDate": "11/12/2026", "amount": "284.43", "invoiceType": "Estimare"},
                {"invoiceId": "2", "invoiceDate": "11/12/2026", "dueDate": "12/14/2026", "amount": "523.97", "invoiceType": "Regularizare"},
            ],
            "objBillingPaymentHistoryEntity": [
                {"paymentDate": f"01/10/{TODAY.year}", "amount": "204.48", "channel": "Incasari-Online"},
                {"paymentDate": f"02/10/{TODAY.year}", "amount": "275.40", "channel": "Incasari-Online"},
            ],
        }},
    )
    aioclient_mock.post(
        f"{H}/Service/Usage/GetUsageGeneration",
        json={"result": {"Data": {"objUsageGenerationResultSetTwo": [
            {"Month": 1, "Year": TODAY.year, "UsageDate": "28/01/2026", "UsageValue": 352.14, "value": 305, "BillingDays": "31"},
            {"Month": 2, "Year": TODAY.year, "UsageDate": "28/02/2026", "UsageValue": 295.98, "value": 256, "BillingDays": "31"},
        ]}}},
    )
    aioclient_mock.post(
        f"{H}/Service/IndexHistory/GetMeterReadHistory",
        json={"result": {"Data": [
            {"Index": "14058", "Registers": "1.8.0", "CounterSeries": "2010", "Date": "16.10.2026"},
            {"Index": "14128", "Registers": "1.8.0", "CounterSeries": "2010", "Date": "23.10.2026"},
        ]}},
    )
    aioclient_mock.post(
        f"{H}/Service/SelfMeterReading/GetPreviousMeterRead",
        json={"result": {"Data": [{"prevMRResult": "14128", "serialNumber": "2010", "registerCat": "1.8.0", "distributor": "DEER"}]}},
    )
    aioclient_mock.post(f"{H}/Service/SelfMeterReading/GetMeterValue", json={"result": {"Status": "Success"}})
    aioclient_mock.post(f"{H}/Service/SelfMeterReading/SubmitSelfMeterRead", json={"result": {"Status": "Success", "Message": "OK"}})


async def test_config_flow(hass: HomeAssistant, aioclient_mock) -> None:
    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "a@b.ro", "password": "x"}
    )
    assert result["type"] == "create_entry"
    assert result["data"]["accounts"] == ["8000111222"]
    await hass.async_block_till_done()


async def test_bad_password(hass: HomeAssistant, aioclient_mock) -> None:
    mock_api(aioclient_mock, bad_password=True)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "a@b.ro", "password": "x"}
    )
    assert result["errors"] == {"base": "invalid_auth"}


async def _setup(hass, aioclient_mock, **kw):
    mock_api(aioclient_mock, **kw)
    entry = MockConfigEntry(domain=DOMAIN, data={"username": "a@b.ro", "password": "x", "accounts": ["8000111222"]}, unique_id="a@b.ro")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_entities(hass: HomeAssistant, aioclient_mock) -> None:
    await _setup(hass, aioclient_mock)
    p = "hidroelectrica_8000111222_"
    assert hass.states.get(f"sensor.{p}sold_de_plata").state == "1398.54"
    assert hass.states.get(f"sensor.{p}suma_restanta").state == "1398.54"
    assert hass.states.get(f"binary_sensor.{p}factura_restanta").state == "on"
    assert hass.states.get(f"sensor.{p}ultima_factura").state == "523.97"
    assert hass.states.get(f"sensor.{p}index_contor").state == "14128.0"
    assert hass.states.get(f"sensor.{p}data_ultimei_citiri").state == "2026-10-23"
    assert hass.states.get(f"sensor.{p}consum_ultima_luna").state == "256.0"
    assert hass.states.get(f"sensor.{p}consum_anul_curent").state == "561.0"
    assert hass.states.get(f"sensor.{p}plati_anul_curent").state == "479.88"
    assert hass.states.get(f"binary_sensor.{p}autocitire_deschisa").state == "on"
    assert hass.states.get(f"number.{p}index_de_trimis").state == "14128.0"
    w = hass.states.get(f"binary_sensor.{p}autocitire_deschisa").attributes
    assert w["inceput"] == OPEN_START_D.isoformat() and w["sfarsit"] == OPEN_END_D.isoformat()


async def test_submit(hass: HomeAssistant, aioclient_mock) -> None:
    await _setup(hass, aioclient_mock)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "trimite_index", {"index": 100}, blocking=True, return_response=True)
    resp = await hass.services.async_call(DOMAIN, "trimite_index", {"index": 14400}, blocking=True, return_response=True)
    assert resp["trimis"] is True
    sent = [c for c in aioclient_mock.mock_calls if str(c[1]).endswith("SubmitSelfMeterRead")]
    entity = sent[0][2]["UsageSelfMeterReadEntity"][0]
    assert entity["newmeterread"] == "14400" and entity["distributor"] == "DEER" and entity["POD"] == "5940"


async def test_submit_window_closed(hass: HomeAssistant, aioclient_mock) -> None:
    await _setup(hass, aioclient_mock, window_open=False)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "trimite_index", {"index": 14400}, blocking=True, return_response=True)
    dry = await hass.services.async_call(DOMAIN, "trimite_index", {"index": 14400, "doar_validare": True}, blocking=True, return_response=True)
    assert "trimis" not in dry


async def test_diagnostics_have_no_personal_data(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry), default=str)
    for secret in ("a@b.ro", "8000111222", '"375"', "Str X", "5940", "9900", '"4000"', '"2010"', '"ENC"'):
        assert secret not in text
    assert "523.97" in text and "14128" in text
