# Labor 4 võrguühenduseta tarkvara

[Pildimõõtja](vision.py) kasutab Lab 3 `image_measure()` funktsiooni. Seansi seadistus määrab mõõteala, fookuse võrdlusala, skaalafoto, läve ning kvaliteedipiirid. Väljund sisaldab pindala, kontuuri, mõõtemääramatust, seadistust ning skaalafoto ja algpildi räsi. Pindala jääb ebasobiva kaadri puhul tühjaks. Kasutuskõlbliku laiguta kaadri korral vajab nullpind lisakontrolli viidet. [Valideerimine](../docs/measurement_validation.md)

[Tsükliadapter](cycle.py) seob varem reserveeritud võtme, algse JPEG-i, rõhuproovid, Atomi lõpusündmuse ja sõltumatu märgendi. `finish_cycle()` saab `SmartContract` ja `Vision` instantsid, `context` sõnastiku seadistuste ja võtmega, `image` JPEG-baidid, `samples` (`t_ms`, `adc`, `p_kpa`), `pressure_window_ms`, `atom_event` ja vajadusel `label_evidence` (`label`, `source`, `ref`), `absence_ref`, `alarm` ning `controller`. Rõhuaken on mõlemast otsast suletud ning kasutab juba kalibreeritud proove. Mõõdetud rõhk ja seaderõhk jäävad eri väljadele.

Adapter tagastab mõõtmise, valideeritud kirje, kanoonilised JSON-baidid, failid, räsimanifesti, lõpusündmuse ning järgmise impulsi või peatumise otsuse. Smart Solutions jääb võtme reserveerimise, sündmuse vastuvõtu, puhverdamise ja salvestuse omanikuks. Taasedastus kasutab samu baite ega käivita töövoogu uuesti. [Integratsioon ja praeguse profiili piirid](../docs/integration.md)

`syringe_g` täidetakse ainult siis, kui `syringe_weighing` sisaldab sama tsükli võtit, `after_run_cycle`, `mass_g` ja tõenditunnust `ref`.

[Regulaator](controller.py) ümardab piiratud impulsi lähima täisarvuni, täpselt poole millisekundi korral ülespoole. Vigane või puuduv pindala, kalibreeritud rõhuta tavatsükkel, kinnitatud ummistus, tühi süstal, alarm või ebaselge täitmine peatavad regulaatori. Uus käivitus vajab kohalikku kontrolli ja kinnitusega taastamist. Sama töödeldud võtme kordus annab põhjuse `cycle_already_processed` ja tühja impulsiotsuse. Piirid ja k tuleb anda katse seisundi järgi. [Mudel ja tagasiside](../docs/model_and_feedback.md)

## Käivita failidelt

Käsud algavad Lab 4 kaustast. Kasuta Python 3.12 keskkonda koos olemasolevate [Lab 3 analüüsi sõltuvustega](../../lab3/src/requirements.txt). Smart Solutionsi vahetuks integratsioonitestiks paigalda samasse keskkonda ka selle Lab 4 serveri sõltuvused. Muuda välise koopia teed vastavalt oma kaustadele. `-B` hoiab impordil välise koopia kirjutamata.

```sh
python -m pip install -r ../lab3/src/requirements.txt
python -B -m unittest discover -s tests -v
python -m pip install -r ../../../Nutilahendused/smart-solutions/lab4/server/requirements.txt
DA4_SMART_CHECKOUT=../../../Nutilahendused python -B -m unittest discover -s tests -v
python -B -m src.cli --help
```

Iseseisev testijooks märgib välise hoidla katsed vahele jäetuks. Selgesõnaliselt antud vigane tee põhjustab testivea. Tutvu [analüüsi sisendite ja käskudega](../notebooks/README.md). Jaama ja elektroonika üleandmisel kinnita [ohutu katkestus](../docs/pump_control.md#katkestus-ja-ohutu-seis) ning [ühise püsivara ülesanded](../docs/integration.md#ühine-püsivara).
