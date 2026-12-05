# AGENTS.md — Data Acquisition course repo

This repo belongs to a 3-student team working through the "Data
Acquisition" (Andmehõive, SVNC.00.325) labs. One repo covers the whole
course; each lab gets its own folder under `data-acquisition/labN/`.

## Основной принцип работы

Делаем минимум насколько возможно и максимум насколько надо по заданию.
Цель — подтвердить все обязательные требования преподавателя с минимумом
времени, токенов, ресурсов и ручных действий. Экономия не снижает безопасность.

- **Перед началом.** При каждом новом запросе учти `AGENTS.md` и правила
  текущей лабораторной. Начни с её `README.md` (цели, критерии, Arenduspäevik)
  и изучи применимое официальное задание. Определи, что требуется, что уже
  сделано и подтверждено, что осталось и как закрыть это минимальным способом.
- **Объём.** Отделяй обязательные требования от рекомендаций и необязательных
  улучшений. Выбирай самое простое достаточное решение. Избегай функций вне
  задания, необязательного рефакторинга, оптимизации, перепроектирования,
  доработок интерфейсов, лишних файлов, планов, отчётов и промежуточных
  прошивок. Сохраняй масштаб учебного прототипа. Остановись, выполнив
  согласованный объём работы.
- **Готовая работа.** Переиспользуй код, модели, документацию, измерения и
  подтверждённые результаты команды, включая предыдущие лабораторные.
  Ссылайся на первичные доказательства. Создавай замену работающему
  компоненту только при необходимости.
- **Проверки.** Проверяй изменённый код, затронутые интерфейсы и безопасность.
  Полный аудит, новые среды и тесты требуют конкретной причины. Повторяй
  успешные тесты только если изменения затронули проверяемое поведение. Повторяй
  физические измерения при изменении условий или по требованию преподавателя.
  Устраняй причину проблемы минимальным корректным изменением.
- **Самостоятельность.** Выполняй доступную безопасную работу в рамках
  согласованной задачи без промежуточных подтверждений. Объединяй связанные
  действия. При нехватке оборудования, данных или согласования продолжай
  независимую часть. Получай необходимые разрешения на физические действия.
  Согласовывай изменение общих интерфейсов. Не ослабляй защиту самостоятельно.
- **Достоверность.** Различай физическое испытание, программную проверку,
  симуляцию, теоретический расчёт и план. Используй подлинные измерения,
  фотографии, результаты, решения участников и подтверждения оборудования.
  Закрывай критерии по достаточным доказательствам, лабораторную — после
  подтверждения всех обязательных критериев.
- **Общий стенд.** Smart Solutions, 3D Printing и Data Acquisition работают
  с общим оборудованием. GitHub отражает опубликованное состояние. Учитывай
  последние относящиеся к задаче коммиты и параллельную работу участников.
  Согласовывай интерфейсы, размеры, координаты и версии. Переиспользуй общую
  работу и меняй соседний репозиторий только при необходимости.
- **Git.** Сохраняй локальные и чужие изменения. Добавляй в коммит только
  согласованные файлы. При посторонних изменениях не используй `git commit -a`.
  Commit, push, merge и теги требуют разрешения пользователя. Используй
  обычный fast-forward push. Для force push нужно отдельное разрешение.
  Финальный тег ставь после подтверждения обязательных критериев и
  согласования сдачи.
- **Безопасность.** Сохраняй ограничения стенда. Автоматический запуск
  реального движения MG400, насоса, клапана и UV запрещён. Прошивка устройств
  и изменения production требуют разрешения. Соблюдай OwnershipModel,
  ограничения движения и безопасную остановку. После потери связи запрещено
  автоматически возобновлять движение. Соблюдай требования преподавателя
  к физическому аварийному выключателю, камерам, локальному разрешению и
  UV-защите. Храни секреты, пароли, сертификаты с приватными ключами и ключи
  WireGuard вне публикаций.
- **Документация и отчёт.** Общайся преимущественно по-русски, официальную
  документацию лабораторных веди на эстонском. Сохраняй исторические
  результаты и Arenduspäevik, обновляй только необходимые или затронутые
  материалы. Кратко укажи сделанное, подтверждённое, оставшееся или
  заблокированное, а также изменённые и опубликованные файлы.

## What this course is building toward

Five MG400 robots in the lab, five vacuum-pump boxes. One factory box is
"smart" (measures pressure, stops the pump when reached); the other four
just run while the DO line is up. The course's job: make all five behave
like the smart one. Each output tube gets its own pressure sensor, an
AtomS3 (ESP32) shows pressure + decision on its screen, and a Python
script on the computer reads the Atom over UART-USB and drives the pump
via the MG400's DO line. By year end this logic moves onto a custom PCB;
right now it's breadboarded, where a mistake costs one wire.

Same team, same MG400, same AtomS3 as the other two courses running in
parallel (3D Printing & CAD, "Smart Solutions"/programming) — one shared
demo across all three: **press a key on the AtomS3, the robot draws that
letter.** This course's contribution is the pressure-sensing/pump-control
logic; the letter-select/robot-draw logic is the other courses' repos. See
the user's other course repo: `3d-printing-course`.

## Repo layout

```
data-acquisition/
  lab1/
    README.md    <- official Estonian assignment, copied verbatim, filled in as work happens (KAARDISTA ISE sections)
    src/         <- AtomS3 firmware + Python logger/pump-control code
    data/        <- CSV logs
    notebooks/   <- Jupyter notebooks: spectra, statistics
    docs/        <- sensor_choice.md, bom.md, pump_control.md, schematic photos, oscilloscope shots, Falstad exports
  lab2/
    README.md    <- concise Estonian working document, checklist, decisions, and devlog
    src/         <- future raw/opamp firmware and logger changes
    data/        <- future raw/opamp CSV logs
    notebooks/   <- future comparison, spectra, resolution, and SNR analysis
    docs/        <- op-amp worksheet, BOM, pump-control comparison, circuit and oscilloscope evidence
  lab3/
    assignment-EST.md <- ametliku ülesande täpne muutmata etalon
    README.md    <- concise Estonian working document, checklist, decisions, and devlog
    src/         <- valve/UV timer, comparator-interrupt, alarm, and logger work
    data/        <- drop table and pressure curves
    notebooks/   <- drop, derivative, spectrum, filter, and latency analysis
    docs/        <- recipe, BOM, pump-control update, Falstad, bench, and oscilloscope evidence
  lab4/
    README.md    <- Estonian checklist, status, evidence links, and devlog
    src/         <- võrguühenduseta tsükliadapter, pildimõõtmine, mudel ja tagasiside
    data/        <- cycles.csv, curves/, images/
    notebooks/   <- failipõhine valideerimine ja andmeanalüüs
    tests/       <- sünteetilised katsed ja ühise kirje ühilduvus
    docs/        <- record.md, circuit and scope evidence, pump_control.md, integration, tests, and bom.md
study-ru/
  lab1-translation.md   <- personal Russian translation, NOT part of the graded submission
```

Each lab under `data-acquisition/labN/` normally follows the same internal
pattern where practical: `README.md`, `src/`, `data/`, `notebooks/`, and
`docs/`. Task-specific files may differ between labs.

## Lab 2 purpose

Lab 2 plans, builds, measures, and corrects an op-amp signal-conditioning
stage, then compares raw and conditioned pressure signals and pump control.
Code or a successful simulation is not evidence that hardware is complete.
Measurements must come from real hardware. Never invent or infer Lab 1
carry-over values; mark them as requiring Lab 1 data until verified.

## Lab 3 purpose

Lab 3 covers valve-controlled resin dispensing, pulse timing, filtering and
pressure derivatives, a comparator, and interrupt-driven fault handling.
Code or a successful simulation is not evidence that hardware works. Never
fabricate drop measurements, latency, alarm-detection rates, or hardware
availability; keep them as TODO until verified from real hardware.

Labori 3 kehtivate nõuete muutmata etalon on
`data-acquisition/lab3/assignment-EST.md`, ametliku ülesande täpne koopia.
Meeskonna mõõtmised, otsused ja päevik jäävad README-sse ning docs-kausta.

Pneumaatika: pump → Y → iminapp / 3/2 klapp → süstal. Iminapp on otse
pumba Y-harus; klapp juhib ainult süstalt. Voolu all ühendab klapp pumba
süstlaga, vooluta lahutab pumba ja ühendab süstla atmosfääriga.
Laboris 3 lülitab klappi M5Stack Mini 3A Relay Unit; MOSFET on ainult
hilisema labori võrdlusobjekt.

Tilku mõõdetakse tööriista kaamera piltidelt: `data/drops.csv` seob tilga,
foto ja rõhukõvera; `data/placement.csv` salvestab laigu pindala ja nihke
ekraani keskpunktist. Hele prinditud PLA-tilgaplaat, mõõdetud kõrgusega
vahetükid ja päris AtomS3 mõõtudest kavandatav ekraanipoole mudel vajavad
CAD-lähtefaile, STL-e ning füüsilist kontrolli. Vaiku katsetatakse prinditud
mudelil, mitte päris AtomS3-l.

Labori 2 dokumenteeritud katseskeemis kasutati LM358N teist poolt
viitepinge puhvrina. Selle kasutamine Labori 3 komparaatorina nõuab eraldi
otsust viitepuhvri ülesande ja lõpliku skeemi kohta; kanalit ei eeldata vabaks.

## Lab 4 eesmärk ja tõendid

Lab 4 asendab süstlaharu relee MOSFET-iga ning seob automaatse
tilgamõõtmise, mudeli ja tagasiside üheks salvestatavaks tsükliks.
Kehtivad ülesandeallikad, kontrollnimekiri ja lahtised tööd on
[Lab 4 README-s](data-acquisition/lab4/README.md).

- Märgi füüsilise katse juurde kuupäev, seadistus, mõõtarvud ja ühikud ning
  algfaili viide. Tähista eraldi simulatsioon, tarkvaratest, CAD, slaiss,
  füüsilise detaili mõõt ja ootel katse. Tühi CSV jääb päisereaga malliks.
- Säilita algsed logid ja kaadrid ning kalibratsiooni, töövoo ja detaili
  versioonid. Puuduv mõõt jääb tühjaks koos põhjusega. Märgendid
  `normal`, `blocked` ja `empty` vajavad päritolu ja tõendit.
- Andmehõive vastutab rõhukõvera, kaameramõõdu, märgendi ja tõendi eest.
  Nutikad Lahendused vastutavad töövoo, luku, MQTT, puhvri ja ühise
  andmebaasi eest. Kinnitage koos [kirje kuju](data-acquisition/lab4/docs/record.md)
  enne esimest päristsüklit ja lukustage see pärast kaitsmist.
- CAD annab detaili versiooni, vahetusaja, seeriate piiri ning paigutuse
  ja tööriista kontrolltõendid. Andmehõive kontrollib kaamera kalibratsiooni
  ja hoiab enne ning pärast vahetust kogutud seeriad eristatavana.
  [Üleandmine](data-acquisition/lab4/docs/integration.md)
- Tähista dokumentatsiooni kavandid README-s ja arenduspäevikus
  dokumentatsioonitööna. Tulemuse märkimiseks on vaja päris tõendit.
  Esitamise tag on `data-acquisition-lab4`.

## Conventions

- **Language:** assignments are issued in Estonian. `README.md` in each lab
  folder stays in Estonian (official template, `KAARDISTA ISE` = "map it
  yourself" fill-in-the-blank sections) — filled in as the student
  measures things. Personal Russian translations and notes live only under
  `study-ru/`; they are not graded output and never replace or modify graded
  files.
- **Nothing gets deleted.** A wrong measurement stays in the doc with its
  date; the correction goes underneath it, not over it.
- **Devlog entries** live inside each lab's `README.md` under
  "Arenduspäevik" — one entry per work session, appended (not edited
  later).
- Diagrams/simulations go into the doc as an image + a link to the live,
  editable file (Falstad circuit link, draw.io link).
- Git tag per lab on submission, e.g. `data-acquisition-lab1`.

## Tools in play

- AtomS3 (ESP32) — Arduino IDE or PlatformIO firmware.
- Python 3 + pyserial for the logger/pump-control script; Jupyter Lab +
  numpy/pandas/scipy/matplotlib for analysis (spectra via `scipy.signal`,
  FFT).
- Falstad (circuit simulation), draw.io (system diagrams).
- MG400 base Python package: https://github.com/KKallas/mg400-base
- Oscilloscope with FFT, multimeter, breadboard.

## Safety notes (for anyone, human or agent, drafting instructions)

- ADC pin doesn't tolerate 5V — check sensor output range against pin
  datasheet limits before wiring.
- Pump box is 24V; DO lines get connected only with the robot disabled
  and the box unpowered.
- Pump motor isn't built for once-a-second cycling — respect the
  minimum off-time before narrowing the control band.
- Open tubing at +110 kPa can fling loose — never point it at anyone.
- Hands off the table while the MG400 is powered; first run of anything
  new goes slow with e-stop in reach.
- No soldering in this lab.
- Lab 4 klapp vajab toimivat kaitsedioodi ja vooluta kontrollitud õhutust
  atmosfääri. Klapi toide ei tohi jõuda Atomi viigule. MOSFET-i temperatuuri
  mõõda kontaktita. Ummistuskatse süstal peab olema tööriistas.
- Lab 4 uut jada proovitakse 20 % kiirusel. Ruumis on kogu jooksu ajal
  hädastopini ulatuv inimene ja robotit juhib üks kohalikult kinnitatud
  operaator. UV töötab katte all, kohalikul juhtimisel ja 405 nm
  kaitseprillidega. Lahtise süstlaga kasutatakse nitriilkindaid ning
  vaiguga plaadid kõvendatakse enne äraviskamist.
- Dokumentatsioonitöö ja failipõhised tarkvarakontrollid toimuvad ilma
  riistvarata. Püsivara laadimine, riistvarakäsud ja füüsilised katsed
  kuuluvad meeskonna kohalikku laborisessiooni.

## For an AI agent picking up work here

- This is coursework: the student does the actual measurements/design
  work themselves. Help with translation, explaining concepts, repo/tool
  setup — don't produce the graded numbers, sensor choice, or devlog
  entries for them.
- If asked to translate assignment text, translate faithfully; don't
  editorialize instructor requirements.
