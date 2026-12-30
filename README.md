# Hidroelectrica România (iHidro) — Home Assistant

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/razvanr1)
[![Revolut](https://img.shields.io/badge/Revolut-support-191C1F?logo=revolut&logoColor=white)](https://revolut.me/mirceah6ec)

<p align="center"><img src="custom_components/hidroelectrica_ro/brand/logo.png" alt="Hidroelectrica" height="60"></p>

**🇷🇴 [Română](#-română) · 🇬🇧 [English](#-english)**

---

## 🇷🇴 Română

Integrare open-source (MIT) pentru contul tău Hidroelectrica: sold, facturi, plăți, consum, index și **autocitire** direct din Home Assistant.

### Ce primești

| Entitate | Tip | Ce arată |
|---|---|---|
| Sold de plată | `sensor` (RON) | Suma de plată acum; atribute: scadență, zile rămase |
| Sumă restantă | `sensor` (RON) | Cât e după scadență (0 dacă nimic) |
| Scadență | `sensor` (dată) | Data scadenței soldului |
| Ultima factură | `sensor` (RON) | Valoarea ultimei facturi + lista ultimelor 24 |
| Index contor | `sensor` (kWh, total_increasing) | Ultimul index validat + istoric |
| Data ultimei citiri | `sensor` (dată) | |
| Consum ultima lună / anul curent | `sensor` (kWh) | Cu cost, perioada de facturare și media zilnică |
| Plăți anul curent | `sensor` (RON) | Total + lista plăților |
| Început / Sfârșit autocitire | `sensor` (dată) | Fereastra de transmitere index |
| Autocitire deschisă | `binary_sensor` | `on` cât timp poți trimite indexul; atribute `zile_ramase`, `ultima_zi` |
| Factură restantă | `binary_sensor` (problem) | `on` dacă ai restanțe |
| Index de trimis | `number` | Scrii aici indexul citit de pe contor |
| Trimite index | `button` | Trimite valoarea din „Index de trimis” |
| Index producție | `sensor` | Doar pentru prosumatori |

Toate sumele sunt **numere**, deci merg direct în grafice, condiții și șabloane.

### Statistici / dashboard Energy
Consumul lunar și costul se importă ca statistici externe:
`hidroelectrica_ro:consum_<cod>` și `hidroelectrica_ro:cost_<cod>`. Le alegi în **Setări → Panouri → Energie → Consum din rețea**.

### Servicii
```yaml
action: hidroelectrica_ro.trimite_index
data:
  index: 14350
  doar_validare: false   # true = doar verifică, nu trimite
```
Serviciul refuză un index mai mic decât ultimul, un salt nerealist și trimiterea în afara ferestrei. Întoarce un răspuns (poți folosi `response_variable`).

`hidroelectrica_ro.actualizeaza` reîncarcă imediat toate datele.

### Evenimente
`hidroelectrica_ro_fereastra_deschisa`, `hidroelectrica_ro_fereastra_inchisa`, `hidroelectrica_ro_factura_noua`, `hidroelectrica_ro_index_trimis`.

### Instalare
1. HACS → ⋮ → *Custom repositories* → adaugă acest repo, categoria *Integration*.
2. Instalează „Hidroelectrica România (iHidro)” și repornește HA.
3. Setări → Dispozitive și servicii → Adaugă integrare → *Hidroelectrica România (iHidro)* și intră cu contul din aplicația iHidro.

Opțiuni: interval de actualizare (implicit 60 min), import statistici, alegerea codurilor de încasare.

### Exemplu automatizare
```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.hidroelectrica_XXXXXXXXXX_autocitire_deschisa
    to: "on"
actions:
  - action: notify.mobile_app_telefon
    data:
      title: "⚡ Index Hidroelectrica"
      message: >
        A început autocitirea, până pe
        {{ state_attr('binary_sensor.hidroelectrica_XXXXXXXXXX_autocitire_deschisa','sfarsit') }}.
```

---

## 🇬🇧 English

Open-source (MIT) integration for your Hidroelectrica (Romania) account: balance, invoices, payments, usage, meter index and **self-reading submission**, right inside Home Assistant.

### What you get

| Entity | Type | What it shows |
|---|---|---|
| Balance due (Sold de plată) | `sensor` (RON) | Amount to pay now; attributes: due date, days left |
| Overdue amount (Sumă restantă) | `sensor` (RON) | Amount past the due date (0 if none) |
| Due date (Scadență) | `sensor` (date) | Due date of the balance |
| Last invoice (Ultima factură) | `sensor` (RON) | Last invoice amount + the last 24 invoices |
| Meter index (Index contor) | `sensor` (kWh, total_increasing) | Last validated reading + history |
| Last reading date | `sensor` (date) | |
| Last month / this year usage | `sensor` (kWh) | With cost, billing period and daily average |
| Payments this year | `sensor` (RON) | Total + list of payments |
| Reading window start / end | `sensor` (date) | When you can submit the index |
| Reading window open (Autocitire deschisă) | `binary_sensor` | `on` while submission is allowed; attributes `zile_ramase` (days left), `ultima_zi` (last day) |
| Overdue invoice | `binary_sensor` (problem) | `on` if anything is overdue |
| Index to send (Index de trimis) | `number` | Type the value read from your meter |
| Send index (Trimite index) | `button` | Submits the value from "Index to send" |
| Production index | `sensor` | Prosumers only |

All amounts are **numbers**, so they work directly in graphs, conditions and templates.

### Statistics / Energy dashboard
Monthly usage and cost are imported as external statistics:
`hidroelectrica_ro:consum_<account>` and `hidroelectrica_ro:cost_<account>`. Pick them in **Settings → Dashboards → Energy → Grid consumption**.

### Services
```yaml
action: hidroelectrica_ro.trimite_index   # send meter index
data:
  index: 14350
  doar_validare: false   # true = validate only, do not submit
```
The service rejects an index lower than the last one, an unrealistic jump, and submissions outside the reading window. It returns a response (usable with `response_variable`).

`hidroelectrica_ro.actualizeaza` (refresh) reloads all data immediately.

### Events
`hidroelectrica_ro_fereastra_deschisa` (window opened), `hidroelectrica_ro_fereastra_inchisa` (window closed), `hidroelectrica_ro_factura_noua` (new invoice), `hidroelectrica_ro_index_trimis` (index submitted).

### Installation
1. HACS → ⋮ → *Custom repositories* → add this repository, category *Integration*.
2. Install "Hidroelectrica România (iHidro)" and restart Home Assistant.
3. Settings → Devices & services → Add integration → *Hidroelectrica România (iHidro)* and sign in with your iHidro app account.

Options: update interval (default 60 min), statistics import, which accounts to track.

### Example automation
```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.hidroelectrica_XXXXXXXXXX_autocitire_deschisa
    to: "on"
actions:
  - action: notify.mobile_app_phone
    data:
      title: "⚡ Hidroelectrica index"
      message: >
        The self-reading window is open until
        {{ state_attr('binary_sensor.hidroelectrica_XXXXXXXXXX_autocitire_deschisa','sfarsit') }}.
```

---

## Mulțumiri / Credits
RO: Detaliile protocolului iHidro au fost învățate din proiectele MIT de mai jos. Codul de aici e scris de la zero.
EN: The iHidro protocol details were learned from the MIT projects below. The code here is written from scratch.

- [emanuelbesliu/homeassistant-ihidro](https://github.com/emanuelbesliu/homeassistant-ihidro)
- [sarbuandreidaniel/hidroelectrica](https://github.com/sarbuandreidaniel/hidroelectrica)

Proiect neoficial, fără legătură cu Hidroelectrica S.A. / Unofficial project, not affiliated with Hidroelectrica S.A.
