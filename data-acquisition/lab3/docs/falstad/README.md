# Labor 3 Falstadi tõendid

- LM358N teise poole komparaatoriskeem: **TODO: pärast Lab 2 viitepuhvri vajaduse kontrolli**
- Hüstereesiga Schmitti trigeri skeem: **TODO**
- Elav Falstadi URL: **TODO**
- Falstadi ekspordifail: **TODO**
- Skeemi ekraanipilt: **TODO**
- Tavalise tilga katsesisend ja tulemus: **TODO: pärisandmetest**
- Kinnise otsiku katsesisend ja tulemus: **TODO: pärisandmetest**
- Müraga tavalise tilga katsesisend ja tulemus: **TODO: pärisandmetest**
- Lävi, hüstereesi laius ja takistite väärtused: **TODO: valida pärast pärisandmeid**

Simulatsioon ei tõenda, et füüsiline ahel töötab.

Sisend tuleb päris normal / clogged / empty andmetest valitud rõhu- või dP/dt tunnusest. Enne tuletist võrrelda libisevat keskmist ja mediaani. Hüstereesi takistid ning läved jäävad TODO. Füüsilise LM358N väljundi madal/kõrge pinge ja üleminekud mõõdetakse enne Atomi ühendamist; vajadusel sobitus, mitte eeldus 3,3 V ohutusest.

## 28.11.2026 — eraldi komparaatori kavand

Lab 2 [14.–15.11 astme skeem](../../../lab2/docs/falstad_team_stage_2026-11-15.txt) ja [ümberehitus](../../../lab2/docs/opamp_rebuild_2026-11-14.md): Rf=10 kΩ, Rref≈54 kΩ, A≈1,185, arvutatud Vref≈0,686 V, G5 ees 3,3 kΩ / 100 nF. LM358N teine pool on viitepuhver: seda ei vabastata. Eelistatud aruteluvariant on eraldi komparaator või lisakiibi kanal; õppejõu nõusolek ja komponentide sobivus on TODO.

![Ideaalne skeem](comparator_draft.svg)

[Falstadi kavand koos Lab 2 astmega](stage_comparator_draft.txt) · [eraldi mudel](comparator_draft.txt) · [Falstad](https://www.falstad.com/circuit/circuitjs.html) (File → Import From Text). Mõlemad tekstifailid imporditi ja käivitati CircuitJS-is. Ülal on skeemijoonis. [Pythoni ideaalne mudel](../../src/comparator_model.py) · [sünteetilise ühiktesti väljund](comparator_simulation.json).

Inverteeriva mudeli Vref on 1,65 V, viitetakisti 10 kΩ ja tagasiside 100 kΩ. Ideaalne väljund on 0…3,5 V. Arvutuslikud läved on tõusul 1,818 V ja langusel 1,500 V ning hüsterees 0,318 V. Madal väljund tähistab mudelis häiret.

CircuitJS-is alustas eraldi mudel 1,20 V sisendiga. Sünteetilised tavaväärtused 1,20–1,65 V ja kõikumine 1,55–1,73 V jätsid väljundi kõrgeks (≈3,50 V). Sisend 2,20 V viis väljundi madalaks (≈0 V). Väljund jäi madalaks 1,70 ja 1,55 V juures ning läks taas kõrgeks 1,30 V juures. Ühendatud kavandis andsid andurimudeli 0,837 ja 2,43 V komparaatori sisendiks vastavalt 0,864 ja 2,751 V, väljundid olid vastavalt kõrge ja madal. Katsesisendid ja läved on simulatsiooni omad. Hüstereesivahemikus käivitamisel sõltub olek algtingimustest; pärisahela käivitusolek ja IRQ polaarsus tuleb eraldi kinnitada.

Enne ühendamist tuleb kinnitada kiip, toide, ühismoodivahemik, väljunditüüp ja piirid, lülituskiirus, G5 koormus, viite stabiilsus, võimalik sobitus ning ohutu olek. Tõendamiseks vaja päris normaalset, ummistunud ja tühja kõverat. Atomi väljundiga ei ühendata käesolevat mudelit.
