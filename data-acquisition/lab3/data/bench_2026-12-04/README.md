# Stendi märkmed 04.12.2026 (Denys, Claude abiga)

- Atom B4:3A:45:BC:A0:18 (COM4), püsivara DA2_MEASURE_V1 (Lab 2). Rõhuanduri plaat Lab 2-st.
- Baasjoon atmosfääril, 30 s, 120 AUTO-näitu: mediaan 1004 ADC, SD 2,21, min 996, max 1009
  (`atom_A018_baseline_2026-12-04.txt`). 15.11 opamp-baasjoon oli 978 ADC.
- Puhumiskatse suuga: tõus kuni 1077 ADC ja tagasi ~1003 (`atom_A018_blow_test2_2026-12-04.txt`).
  Esimene katse (`atom_A018_blow_test_2026-12-04.txt`) selget vastust ei andnud.
- Klapi silt: **DC 24V 1W** (lisaks tekst „24/44/MM”).
- Multimeeter UNI-T UT139C, läbihelistamine (piiks ≤ 10 Ω), relee vooluta, klemmid järjekorras COM, NO, NC:
  - COM–NC: piiksub (ühendatud);
  - COM–NO: vaikib (lahti).
- Püsivara DA3_VALVE_V1 laaditud (lab3/src/firmware), relee Grove-kaabliga Atomi külge (kollane REL = G2, punane 5V, must GND).
  5 × `{"cmd":"dispense","ms":2000}`, ~3 s pausiga: relee klõpsatas igal korral, COM–N.O. piiksus impulsi ajal ja
  vaikis pausil, Atomi ekraan roheline. Atomi taimer: 2000001–2000002 µs. Klapp ja 24 V toide veel ühendamata.
- Laboritoiteplokk TENMA 72-2930: seatud 24,00 V, voolupiir 0,100 A. Väljund sees, koormuseta: C.V, vool 0,000 A;
  multimeeter UT139C (V DC) klemmidel **24,0 V**.
- Klapp otse toiteplokki (24,00 V, piir 0,100 A), punane krokodill vasakule labale, must paremale (vaade nagu
  fotol lehtedega allapoole): vool **0,037 A** (≈ 650 Ω, ≈ 0,9 W; silt 1 W). Voolupiirini ei jõutud, seega diood on
  selles suunas vastupingel: vasak laba = mähise pluss (dioodi katood). Klõpsu kohta vt järgmine rida.
- Väljundi sisselülitamisel klapp klõpsatas (kasutaja kuulis). Klapi õhutee ümberlülitust pole veel õhuga kontrollitud.
