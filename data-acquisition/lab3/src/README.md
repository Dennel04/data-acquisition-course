# Labor 3 püsivara ja logija plaan

Püsivara asub ühises Atomi projektis. Siin on [salvestiste offline-import](#28112026--offline-import-ja-liidesekavand). Reaalaja tilgalogija ja Lab 3 päris mõõteandmed on **TODO**.

## Olemasolev tarkvaramudel

Nutikate Lahenduste ühises Atomi PlatformIO projektis on [C++ klapi ja UV olekumudel ning sündmuste simulatsioon](https://github.com/Dennel04/smart-solutions-course/commit/5fc4fbf76653ef1a0e92037cb38ebd10012faf00), koos mudeli ja sündmuste native-testidega. Mudel kontrollib ühekordset taimerit, alarmilukku ning UV käivitamise ja alarmi vabastamise kohalikku kinnitust. Sündmuste puhver säilitab lühikese komparaatorihäire; see ei ole ISR-ohutu riistvaraliides.

See tarkvaramudel ei ole Andmehõive Lab 3 valmis püsivara. Füüsiline ühendus, GPIO, ISR, relee, UV-draiver ja ohutu väljalülitumine vajavad veel riistvaral kontrolli. Allpool toodud käsud on liidese plaan, mitte kinnitatud kaugkäsk UV käivitamiseks või alarmi vabastamiseks.

## Tulevane Atomi püsivara

- vastu võtta `dispense` käsk;
- käivitada UV ainult kohaliku loa ja uue kohaliku nupuvajutusega;
- vabastada alarm kohaliku nupuvajutusega, kui komparaatori värske sisend on ohutu;
- ajastada klapi impulss riistvarataimeriga;
- tagada UV LED-i riistvarataimeri või muu sõltumatu mehhanismiga automaatne väljalülitus;
- teenindada komparaatori katkestust;
- lukustada alarm kuni kohaliku vabastuseni;
- teha ISR-is ainult klapi ohutusse olekusse viimine ja lipu seadmine;
- väljastada sündmus ning uuendada ekraani väljaspool ISR-i;
- käivituda ohutus vaikeolekus: klapp vooluta, süstal atmosfääri ja pumbast lahutatud, UV väljas, doseerimine keelatud alarmi ajal;
- logida rõhukõverad koos üheselt seotud `drop_id` väärtusega.

## Tulevane arvuti logija

- saata Atomi käsud;
- püüda ja säilitada sündmused;
- logida lähte- ja vastuvõtuajatemplid;
- siduda `drop_id` õige rõhukõveraga;
- säilitada toorproovid muutmata;
- eksportida selge skeemiga analüüsisõbralik CSV;
- kontrollida tegelikku diskreetimissagedust ajatemplite põhjal.

## Enne rakendamist

- [Lab 2 mõõtepüsivara](../../lab2/src/firmware/src/main.cpp) saadab `t`, `run`, `adc`, `seq`, `missed`, `config` ning `p: null`. DA3 proovikaadri vorming ja selle adapter vajavad kooskõlastamist.
- Klapi, M5Stack Mini 3A Relay Unit mooduli, LED-draiveri ja LM358N komparaatori ühendused: **TODO: päris riistvara**.
- Atomi viigud ja nende pingepiirid: **TODO: kinnitada andmelehtedest ja stendilt**.
- Tuvastustunnus, filter ja läved: **TODO: valida ainult pärisandmetest**.

## Ajakohase ülesande piirid

See on [ametliku ülesande](../assignment-EST.md) teostusplaan. Klapp juhib ainult süstlaharu; iminapp on Y kaudu otse pumbaga ühendatud. GPIO, aktiivne signaalitase, releekontakt, mähise toide ja taimeri parameetrid jäävad TODO kuni riistvara ja kasutatava lähtekoodi kontrollini.

IRQ peab kohe andma releele käsu klapp vooluta viia ja seadma lipu; ülejäänud alarmi lukustus, ekraan ning USB-sündmus tehakse põhitsüklis, enne uut doseerimist. Oodatud platoo ja tühja süstla ajapiir määratakse pärisandmetest. Relee mehaaniline viivitus ei kao GPIO kiire lülitamisega.

Logija peab siduma drop_id ka foto ja [drops.csv](../data/drops.csv) rõhukõveraga; [placement.csv](../data/placement.csv) seob mudeli ja foto. Algproovid, ajatemplid ja algpildid säilitatakse.

## 28.11.2026 — offline-import ja liidesekavand

[drop_logger.py](drop_logger.py) on salvestatud JSONL-i import, mitte reaalaja UART-juhtimine. Kasutab Lab 2 mõisteid `t_ms`, `adc`, `seq`, `missed`, `config`; lõplik DA3 protokoll on kooskõlastamata. Paigalda Python 3.12 virtuaalkeskkonda [fikseeritud sõltuvused](requirements.txt): `python -m pip install -r data-acquisition/lab3/src/requirements.txt`. Käivita `python data-acquisition/lab3/src/drop_logger.py manifest.json --out /tmp/da3-drop-review`. Testid: `python -m unittest discover -s data-acquisition/lab3/tests -v`.

Manifesti näide (sünteetiline, arvud pole seadme piirid ega mõõtmised):

```json
{"source_kind":"synthetic","boot_id":"boot01","operation_id":1,"pulse_ms":20,"plate_id":"p1","grid":[1,1],"nozzle":"n1","stream_file":"stream.jsonl","image_file":"image.png","scale_image_file":"scale.png","scale_session_confirmed":true,"calibration":{"points_px":[[0,0],[50,0]],"distance_mm":10,"distance_uncertainty_mm":0.1},"roi":[20,20,80,80],"threshold":100,"layer_height_mm":0.6}
```

`drop_id` on valikuline (luuakse UUID). Import on mõeldud ühele kasutajale. `recorded` vajab päritolu märkust `source_note`. Suhteline rõhk kPa on valikuline ning vajab `pressure_source` välja. Kui lisad `placement`, anna `model_id` ja `screen_center_px`. `reached_edge` täida pärast pildi vaatlust. Algfailid ja SHA-256 säilivad. Paketti saab uuesti importida failiga `replay_manifest.json` ja uue väljundkaustaga.

Ainult rõhukõvera jaoks lisa `--curve-only`. Piisab väljadest `source_kind`, `boot_id`, `operation_id`, `pulse_ms`, `stream_file` ning päris salvestise puhul `source_note`. Manifesti märkuses kirjelda katseseadistust ja füüsilist juhtumit; seadme `alarm.why` salvestatakse eraldi. Salvesta proove enne algust ja jätka pärast lõppu või alarmi. Alarmiga kõver võib lõppeda ilma `dispense_end` teateta. Väljundiks on algne JSONL, ADC CSV ja metaandmed. Kasuta sama võtit ka uuel impordil. Säilita vigane või poolik algsalvestis eraldi. [Kõvera analüüs](../notebooks/README.md#lab-3-salvestatud-rõhukõver).

`drops_candidate.csv` ja `placement_candidate.csv` vajavad visuaalset kontrolli. Nende teed on paketi suhtes. Ametlikku `data/` tabelisse kandmisel kohanda failiteed ning kasuta ainult päris katseid. ROI ja lävi valitakse käsitsi ning punane kontrollkontuur ümbritseb üht seotud tumedat laiku. Koordinaadid käivad EXIF-i järgi pööratud pildi kohta. Skaala mm/pixel tuleb kahest punktist. Pindala = pikslid × skaala², ruumala = pindala × mõõdetud kihi kõrgus. Määramatus on pikslipiiri ja skaala hinnang.

### DA3 liides Smart Solutionsiga (ettepanek, mitte kehtiv protokoll)

- [Smart Solutionsi Atomi lehe plaan](https://github.com/Dennel04/smart-solutions-course/blob/48bbf69f15c3a0e0a1159ac6b5972665f9e28af8/smart-solutions/lab3/docs/atom_page.md) ja [C++ mudel](https://github.com/Dennel04/smart-solutions-course/blob/48bbf69f15c3a0e0a1159ac6b5972665f9e28af8/smart-solutions/lab2/firmware/include/actuator_model.h) on alus. Mudelis kasvab positiivne uint64 `OperationId` vastu võetud klapi- ja UV-operatsioonide ühises jadas. Transpordi `boot_id` eristab päris käivitusi; sama mudeli ohutusreset säilitab ID järje. `drop_id` jääb arvutis foto ja kõvera võtmeks.
- Arvuti → Atom, kavand: `{"cmd":"dispense","boot_id":"boot01","operation_id":"1","ms":20}`. Kümnendstring säilitab uint64 täpsuse brauseris; offline-import loeb ka täpse JSON-täisarvu. Adapter peab enne mudelile edastamist tõrjuma vana seansi. Korduv ID, alarm, hõivatus ja taimeri tõrge blokeerivad käivituse. Kestuse piirid, GPIO ja polaarsus on lahtised.
- Atom → arvuti, kavand: operatsiooni JSONL-kaadris on `boot_id`, `operation_id`, `t_ms` (uint32) ja `event`. `dispense_start` sisaldab `pulse_ms`; `dispense_end` märgib väljundi loogilist lõppu. `sample` sisaldab nullist algavat `seq`, `adc`, `missed` ja `config`. Rõhk arvutatakse eraldi seansipõhise kalibratsiooniga. `alarm.why` tähistab raporteeritud põhjust. Ootel on sündmuste täpne vorm, proovivõtuaken, vastuvõtuajatempel ja transpordi kinnitused.
- Mudel lubab väljundi pärast ühe lasuga taimeri edukat seadmist. Taimeri sündmus peab kuuluma õigele seansile ja operatsioonile. IRQ adapter viib klapi kohe ohutusse olekusse; põhitsükkel töötleb sündmused järjest, alarm enne ootel taimerit ja enne uut käsku. C++ mudel ja sündmuste puhver vajavad eraldi ISR-ohutut adapterit. Mudelis on olemas komparaatorialarm. Tühja süstla ajapiir ja `empty` põhjus jäävad liidese tööks pärast mõõtmisi.
- Käivitusel on mudel blokeeritud kuni värske ohutu komparaatorinäidu ja kohaliku vabastamiseni. UV nõuab kohalikku luba ning uut vabastuse ja vajutuse tsüklit. Loa kadumisel eemaldab mudel UV väljundi. Alarm vabastatakse värske kohaliku vajutusega pärast ohutut sisendinäitu. USB või toite kadumise tegelik käitumine, sõltumatu UV väljalülitus ja vooluta klapi olek tuleb adapteril ja stendis kontrollida.
