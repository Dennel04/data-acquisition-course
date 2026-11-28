# Labor 3 analüüsiplaan

Märkmikud luuakse pärast pärisandmete kogumist ja on korratavad algsetest CSV-dest ning fotodest. Need ei asenda füüsilisi mõõtmisi. [Ametlik järjestus](../assignment-EST.md) ja [andmeskeem](../data/README.md) on alus.

## Tilgad ja paigutus

- Seansi mõõtkava mm/pixel, stabiilse töökõrguse, fookuse ja valguse kontroll; väikseima tilga läbimõõt pikslites.
- Segmenteerimine, kontuuri tagasijoonistus ja visuaalne kontroll, pindala px → mm².
- Ruumala µL = pindala mm² × tegelikult mõõdetud vahetüki kõrgus mm; ühe piiripiksli ning skaala mõju mõõtemääramatusele protsentides.
- Vähemalt viis impulsi pikkust × kümme kordust, kaks 5 × 5 plaati põhisarjaks; sama drop_id foto ja rõhukõvera kontroll.
- Suuruse/ruumala ja impulsi kestuse lineaarsus, kõrvalekalde algus ning põhjus tegelike andmete põhjal; graafik hajuvuse/veapiiridega.
- CV = standardhälve / keskmine, protsentides 100 × CV, eraldi lineaarsuse hinnangust.
- Esimese impulsi mõju pärast pausi; teine otsik või rõhk kolme impulsi pikkusega.
- Rõhuplatoo / kõvera pindala seos tilga suuruse ja ruumalaga.
- placement.csv: laigu pindala klaasi all, keskme x/y nihe ekraani keskpunktist, servani jõudmine ja tõendipildid.

## Filter, tuletis ja otsus

1. Päris rõhu-CSV ning kalibratsiooni ja tegeliku ajatemplite vahe kontroll; toores dP/dt ühikus kPa/s.
2. Rõhu ja tuletise spektrid ning sagedusvõimenduse 2πf selgitus.
3. Libisev keskmine ja mediaan enne tuletist; numbriline müra/viivituse tabel ja põhjendatud valik.
4. Valitud meetod kontrollitud Lab 2 pooliku haarde logile pärast pumba väljalülitumist; eristamise lävi ja aeg otsuseni. Logi puudumisel TODO.
5. normal / clogged / empty rõhuplatoo, tõusu ja languse võrdlus; tunnus ning tühja süstla lubatud platooni jõudmise aeg ainult pärisandmetest.
6. IRQ ja polling'u viivitus: kümme mõõtmist kummagi meetodiga, lisaks põhitsükli koormus. Mõõte lõpp on klapi mähise vabastus, mitte ainult GPIO muutus.
7. Keskmine, halvim, arendusajad ja valiku põhjus; relee sisse-/väljalülitus, kontaktipõrge, eluiga andmelehe ning päevase tilgaarvu järgi.
8. clogged ×10, empty ×10 tabamised ja normal ×30 valehäired.

Kõik lõplikud Lab 3 graafikud, filtrid, läved ja järeldused: **TODO: päris tilgaandmed**.

## Lab 3 salvestatud rõhukõver

[Offline-import](../src/README.md#28112026--offline-import-ja-liidesekavand) annab ühe operatsiooni ADC-kõvera. Lisa selle seansi kalibratsiooni JSON, milles on `config`, `source`, `pa_per_code`, `offset_pa` ja `adc_range`. Märgi allikas ja rõhureferents (suhteline või absoluutne). Lab 2 plaani arvud kehtivad selle ajaloolise seadistuse jaoks.

```sh
python data-acquisition/lab3/notebooks/pressure_analysis.py \
  --curve curve_drop.csv --calibration calibration.json --out /tmp/da3-curve-analysis
```

Väljundis on rõhu ja dP/dt graafikud, arvread, PSD ja hajuvus. Valikuline `--window-ms ALGUS LÕPP` määrab müra ja spektri võrreldava ajavahemiku, lõpp jääb aknast välja. Tuletis kasutab tegelikke ajavahesid. Ebaühtlase 9–11 ms proovisammuga kõver interpoleeritakse ainult spektri jaoks 100 Hz võrgule ja see märgitakse kokkuvõttesse. Hajuvus sisaldab ka tegelikku rõhumuutust, vali müra võrdluseks stabiilne lõik. Võrdle päris juhtumeid sündmuste aja ja katseseadistuse järgi; lõplikud läved ja viivituse võrdlus vajavad neid kõveraid.

## 28.11.2026 — Labori 2 ajalooline võrdlus

[pressure_analysis.py](pressure_analysis.py) kasutab Lab 2 andmelugemist, rõhuteisendust ja periodogrammi. Käivita repo juurest (Python, NumPy, Matplotlib). Lähtefailid on [15.11 mõõtelogi](../../lab2/data/pulses_2026-11-15.csv), [jooksude metaandmed](../../lab2/data/pulses_2026-11-15.csv.runs.jsonl) ja [kalibratsiooniplaan](../../lab2/notebooks/plan_2026-11-15.json).

```sh
python data-acquisition/lab3/notebooks/pressure_analysis.py --out /tmp/da3-pressure-20261115
```

Kasuta uut või tühja väljundkausta. Python CLI töötles kõik 60 plaanis olevat jooksu (30 `raw`, 30 `opamp`; igas 1001 proovi ühtlase 10 ms sammuga). Kolm jooksu jäid välja Lab 2 plaani järgi. [Kokkuvõte koos sisendite SHA-256 kontrollsummadega](lab2_baseline_2026-11-15/summary.json) · [Iga jooksu arvud](lab2_baseline_2026-11-15/metrics.csv).

| Jooksude keskmine | raw | opamp |
|---|---:|---:|
| Rõhuteisendus, Pa/ADC kood | 141,9 | 119,8 |
| Baasjoone absoluutrõhk, kPa | 99,09 | 99,08 |
| Platoo absoluutrõhk, kPa | 341,88 | 341,71 |
| Platoo miinus baasjoon, kPa | 242,80 | 242,63 |
| Platoo rõhu standardhälve enne filtrit, kPa | 1,387 | 0,681 |
| SNR, dB | 45,96 | 51,52 |

Absoluutrõhud on andmelehe mudeli hinnangud. Võrdlusrõhku ei mõõdetud ja `opamp` ADC teisendus üle 2690 koodi on ekstrapolatsioon. Vt [Lab 2 mõõteprotokolli](../../lab2/docs/bench_session.md#kalibratsioon-paadc-samm-snr-ja-spektrid-1511-andmelehe-mudel).

Graafikutel lahutatakse 0–3 s baasjoone keskmine. Tuletis on tagasivahe tegeliku ajasammuga. Viie proovi filter kasutab ainult jooksvat ja varasemaid proove ning rakendub enne tuletist. Müra hinnang on dP/dt valimi standardhälve akendes 0,1–3 s ja 4,5–6,5 s, keskmistatud üle 30 jooksu. Platoo hajuvus sisaldab ka tegelikku rõhumuutust. Filtri viivitus on esimese 50% tõusuristumise nihe aknas 3–4,5 s, leitud lineaarse interpolatsiooniga võrreldes filtreerimata kõveraga.

| Seadistus / meetod | Baasjoon (kPa/s) | Platoo (kPa/s) | Viivituse mediaan (ms) |
|---|---:|---:|---:|
| raw, filtrita | 76,15 | 132,44 | 0 |
| raw, keskmine | 15,22 | 23,13 | 20,42 |
| raw, mediaan | 22,46 | 34,75 | 20,00 |
| opamp, filtrita | 24,46 | 53,09 | 0 |
| opamp, keskmine | 4,81 | 9,54 | 20,45 |
| opamp, mediaan | 7,65 | 14,16 | 20,00 |

[Raw rõhk](lab2_baseline_2026-11-15/raw/pressure.png) · [raw tuletis](lab2_baseline_2026-11-15/raw/slope.png) · [opamp rõhk](lab2_baseline_2026-11-15/opamp/pressure.png) · [opamp tuletis](lab2_baseline_2026-11-15/opamp/slope.png). Ajakõverad näitavad kummagi seadistuse esimest katset.

[Rõhu PSD](lab2_baseline_2026-11-15/pressure_psd.png) · [tuletise PSD](lab2_baseline_2026-11-15/slope_psd.png) · [spektritabel](lab2_baseline_2026-11-15/spectra.csv). Spektrid on 30 jooksu keskmised ühekülgse Hann-periodogrammi järgi. Nyquisti sagedus on 50 Hz. Sagedussamm on baasjoonel ligikaudu 0,345 Hz ja platool 0,5 Hz. Pideva tuletise amplituuditegur on 2πf, diskreetsel tagasivahel 2|sin(πfΔt)|/Δt. PSD võimendustegur on amplituuditeguri ruut. Viie proovi libiseva keskmise nullid on 20 ja 40 Hz juures.

Viie proovi libisev keskmine on esialgne kandidaat. Platoo dP/dt hajuvus on mõlemas seadistuses umbes 33% väiksem kui mediaanfiltril. Libiseva keskmise nihked jäid `raw` jooksudel 9,63–31,01 ms ja `opamp` jooksudel 10,10–30,83 ms vahele. Mediaanfiltri viivitus kõikus vähem. Lõplik filter ja lävi vajavad päris doseerimisandmeid. Pooliku haarde logi ei leitud. IRQ ja polling'u reageerimisaeg tuleb mõõta eraldi mähise pingelt.
