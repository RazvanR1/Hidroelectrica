# Hidroelectrica România (iHidro) pentru Home Assistant

Integrare open-source (MIT) pentru contul tău Hidroelectrica: sold, facturi, plăți, consum, index și **autocitire** direct din Home Assistant.

## Ce primești

| Entitate | Tip | Ce arată |
|---|---|---|
| Sold de plată | `sensor` (RON) | Suma de plată acum; atribute: scadență, zile rămase |
| Sumă restantă | `sensor` (RON) | Cât e după scadență (0 dacă nimic) |
| Scadență | `sensor` (dată) | Data scadenței soldului |
| Ultima factură | `sensor` (RON) | Valoarea ultimei facturi + lista ultimelor 24 |
| Index contor | `sensor` (kWh, total_increasing) | Ultimul index validat + istoric |
| Data ultimei citiri | `sensor` (dată) | |
| Consum ultima lună / anul curent | `sensor` (kWh) | Din graficul de consum iHidro |
| Plăți anul curent | `sensor` (RON) | Total + lista plăților |
| Început / Sfârșit autocitire | `sensor` (dată) | Fereastra de transmitere index |
| Autocitire deschisă | `binary_sensor` | `on` cât timp poți trimite indexul; atribute `zile_ramase`, `ultima_zi` |
| Factură restantă | `binary_sensor` (problem) | `on` dacă ai restanțe |
| Index de trimis | `number` | Scrii aici indexul citit de pe contor |
| Trimite index | `button` | Trimite valoarea din „Index de trimis” |
| Index producție | `sensor` | Doar pentru prosumatori |

Toate sumele sunt **numere**, deci merg direct în grafice, condiții și șabloane.

### Statistici / dashboard Energy
Consumul lunar (și costul, când iHidro îl dă) se importă ca statistici externe:
`hidroelectrica_ro:consum_<cod>` și `hidroelectrica_ro:cost_<cod>`. Le poți alege în **Setări → Panouri → Energie → Consum din rețea**.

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

## Instalare
1. HACS → ⋮ → *Custom repositories* → adaugă acest repo, categoria *Integration*.
2. Instalează „Hidroelectrica România (iHidro)” și repornește HA.
3. Setări → Dispozitive și servicii → Adaugă integrare → *Hidroelectrica România (iHidro)* și intră cu contul din aplicația iHidro.

Opțiuni: interval de actualizare (implicit 60 min), import statistici, alegerea codurilor de încasare.

## Exemplu automatizare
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

## Mulțumiri
Detaliile protocolului iHidro au fost învățate din proiectele MIT
[emanuelbesliu/homeassistant-ihidro](https://github.com/emanuelbesliu/homeassistant-ihidro) și
[sarbuandreidaniel/hidroelectrica](https://github.com/sarbuandreidaniel/hidroelectrica). Codul de aici e scris de la zero.

Proiect neoficial, fără legătură cu Hidroelectrica S.A.
