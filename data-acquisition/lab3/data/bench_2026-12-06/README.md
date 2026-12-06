# Stendi märkmed 06.12.2026 (Denys, Claude abiga)

Klapp ja UV-LED MG400 tööriista I/O-st (Tool I/O, WEIPU 6-pin), pump MG400 baasi DO-dest. Robot 192.168.1.6,
käsud dashboard-pordile 29999 (`ToolDOExecute`, `DOExecute`), mootorid välja lülitatud (RobotMode 4), käsi ei liikunud.
Skriptid: [`study-ru/lab3-valve-robot/scripts/`](../../../../study-ru/lab3-valve-robot/scripts/).

## Ühendused

- Tool I/O: pin 2 = GND, pin 3 = DO_2 → UV-LED (takistite ahel → LED +, LED − → pin 2), pin 4 = DO_1 → klapp.
- Pump: DO1 = puhumine, DO2 = imemine (Lab 1 mg400-base seadistus). Pumbakarp režiimil „auto“.
- Rõhuandur: Atom B4:3A:45:BC:B1:34 (COM9), püsivara `DA3_VALVE_V1` (juba peal, uuesti ei laaditud), ADC G5, 100 Hz.

## Tulemused

1. UV-LED: `ToolDOExecute(2,1)` → põleb (katte all), `(2,0)` → kustub. Kaks korda (3 s ja 5 s). Voolu ei mõõdetud.
2. Klapp: `ToolDOExecute(1,1/0)` → klõps (kasutaja kuulis).
3. Pump DO1/DO2: töötab (pärast pumbakarbi lülitamist režiimile „auto“).
4. **Vale skeem (Raimo 05.12, v9: pump → A, süstal → P, napp → R):** voolu all liigub süstla kolb (A ↔ P), aga
   napp ei hoia klaasi. Andur R-harus (T-liitmik R → napp + andur, klaas napil):
   kõik faasid ±2 ADC mürast (`r_path_R_162931.json`) → vooluta **A ja R ei ole ühendatud**.
5. **Põhjus — klapi pordid.** Klapp vastab Amisco 15 mm pilootklapile (15 mm, 24 V DC 1 W, 3 ava reas 3,8 mm
   sammuga, messingist käsilüliti), [andmeleht](https://svww.b-cdn.net/assets/uploads/15mm-pneumatic-valve.pdf),
   3/2 NC lõige lk 3:
   - mähisepoolne ava (hoidikul **R**) = port **3**, väljalase;
   - keskmine (hoidikul **P**) = port **2**, väljund;
   - kaugem (hoidikul **A**) = port **1**, toide.
   - Vooluta 2 ↔ 3, port 1 suletud; voolu all 1 ↔ 2.
   Mudel on andmelehe ja mõõtmiste põhjal tõenäoline, klapil tootja silti ei ole leitud.
6. **Õige skeem (ülesande järgi), kokku pandud ja kontrollitud:**
   pump → Y → napp + **A**; **P** → Y → süstal + andur; **R** lahti (õhku).
   `final_test.py` kaks korda (`final_test_171137.json`, `final_test_171223.json`), andur süstla harus:

   | Faas | Klapp | Pump | ΔADC 1. / 2. kord |
   |---|---|---|---|
   | klaas, imemine 5 s | vooluta | imeb | −4 / −4 |
   | vabastus 0,5 s | vooluta | puhub | +6 / +4 |
   | süstal, puhumine 1,5 s | voolu all | puhub | **+36 / +32** (tipp 1046) |
   | õhutus 3 s | vooluta | väljas | +1 / 0 (tagasi baasjoonele) |

   Vooluta läheb süstla rõhk ise R kaudu õhku (ohutu olek). Kasutaja: klaas hoidis 10 s imemisel ja vabanes
   puhumisel (17:12:42–53), test õnnestus.

## Lahtine

- Klapi klõpsu ilma pumbata (3 × 1 s, 17:12:31) — kasutaja vastus puudub.
- Raimo v9/v10/v11 README pneumaatikaosa (A pump, P süstal, R napp) tuleb parandada — kokku leppida Raimoga.
- UV-LED-i taimer: robotiväljund ise ei kustu (küsida õpetajalt).
- ADC → kPa kalibratsioon puudub; ΔADC on ainult suhteline.
