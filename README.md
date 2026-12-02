# RimTag

App desktop per Windows e Linux che crea targhette 3D stampabili con un nome,
da agganciare al bordo di bicchieri, calici e tazze.

## Cosa farà

- Nome (o lista di nomi) in 14 font corsivi e 2 in stampatello (Anton, Bebas Neue)
  a licenza libera, opzioni «Lettere piatte» (pezzo unico senza rilievo né bordo),
  «Tutto maiuscolo» e «Ingrossa lettere», e avviso
  per i font troppo sottili da stampare
- Gancio laterale: le lettere che scendono sotto la riga (f, g, j, p, q, y)
  vengono gestite da sole accorciando il ritorno o tagliandone la coda
- Logo da immagine (SVG, PNG, JPG…): diventa la sagoma, con o senza il nome sotto;
  PNG trasparenti letti dalla trasparenza, gli altri con una soglia automatica
- Forme: contorno del nome, targhetta rettangolare, medagliette (tonda, ovale, cuore,
  osso, gatto, orsetto), albero di Natale, bastoncino di zucchero a strisce
- Scritta in rilievo, a filo nel secondo colore o incisa; motivi sulla faccia
  (puntini, quadretti, strisce); tasca nascosta per un tag NFC
  (nelle ultime due il nome è in verticale e la fessura è già nel disegno)
- Attacchi: fessura sul bordo, gancio laterale a U, anello per lo stelo, portachiavi
  (foro per l'anello con diametro, lato e posizione a scelta), nessuno
- Spessore del bicchiere regolabile
- Anteprima 3D ruotabile con le misure esterne in tempo reale (mm, cm o pollici)
  e viste rapide (iniziale, dall'alto, di lato)
- Tema chiaro, scuro o automatico (come il sistema) e piano a quadretti da 10 mm sotto il pezzo
- Sezione verticale dinamica: un cursore taglia il pezzo per vedere l'interno
  (per esempio la tasca NFC)
- Progetti salvabili (.rimtag) e pulsante «Casuale» per provare stili diversi
- «Sistema sul piatto»: tutti i nomi in un solo 3MF/STL, su uno o più piatti
- Taglio laser: SVG e DXF in mm con i livelli TAGLIO (contorno, rosso) e
  INCISIONE (scritta), compensazione del kerf, anche con tutti i nomi sul piano;
  guida passo passo in PDF (funzioni, laser, tema e versione web): [docs/Guida_RimTag_taglio_laser.pdf](docs/Guida_RimTag_taglio_laser.pdf),
  rigenerabile con `docs/guida/`
- Esportazione in **STL** e **3MF** a più colori (nome e base su filamenti diversi)
- Stima del filamento e del costo (PLA, PLA opaco, PLA seta, PETG, ABS)

## Scaricare l'app

Sito: **https://rimtag.netlify.app** (esempi, funzioni e download).

**Versione web**: https://rimtag.netlify.app/app/ – funziona nel browser, anche su
telefono e tablet (Android e iPhone), senza installare niente. Usa lo stesso
codice dell'app (Python nel browser con Pyodide, Manifold e HarfBuzz in
WebAssembly) e scarica STL, 3MF, SVG e DXF. Non ha i font del computer né il
salvataggio dei progetti. Per prepararla: `python web/build.py` (crea `site/app/`).

Gli eseguibili per Windows e Linux si trovano nelle
[release](https://github.com/steve-linux/Rimtag/releases): si scompatta
l'archivio e si avvia `RimTag` (Linux) o `RimTag.exe` (Windows).
Non serve installare Python.

## Provarlo dal codice

Serve Python 3.10–3.13.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m rimtag          # finestra con anteprima 3D
```

Da terminale, senza finestra:

```bash
.venv/bin/python -m rimtag.cli Stefano "Anna Maria" --font Pacifico --mount fessura -o uscita
```

Su Windows al posto di `.venv/bin/python` si usa `.venv\Scripts\python`.

## Come funziona

- Il nome viene composto con HarfBuzz (legature e lettere legate dei font corsivi)
  e trasformato in contorno 2D con fontTools e shapely.
- La base è il contorno della scritta allargato di qualche millimetro; i pezzi
  staccati (es. «Anna Maria») vengono uniti da ponticelli.
- L'attacco (fessura o anello) si disegna nello stesso piano: la targhetta si
  stampa piatta, senza supporti.
- L'anteprima usa direttamente OpenGL tramite Qt (niente VTK: l'eseguibile
  pesa circa 265 MB invece di 840).
- manifold3d estrude base e scritta; il 3MF contiene le due parti separate col
  loro colore, da assegnare a due filamenti nello slicer.

## Stato

Versione 0.9.0: versione web per browser e telefono; 18 font più quelli del computer; logo da immagine; sezione; attacchi
fessura, gancio laterale, anello e portachiavi; forme albero e bastoncino; export STL, 3MF
e per taglio laser (SVG/DXF); tema chiaro e scuro; gancio laterale provato in stampa, taglio laser non ancora provato.

## Creare gli eseguibili

```bash
.venv/bin/pip install pyinstaller
.venv/bin/pyinstaller packaging/rimtag.spec --noconfirm
dist/RimTag/RimTag --selftest prova   # controllo senza finestra
```

Su GitHub lo fa da solo il workflow `Build` per Windows e Linux; con un tag
`vX.Y.Z` crea anche la release con gli archivi da scaricare.

## Font

![I 14 font](docs/font.png)

Corsivi: Pacifico, Allura, Cookie, Damion, Dancing Script, Grand Hotel, Great Vibes,
Leckerli One, Lobster, Mr Dafoe, Norican, Parisienne, Satisfy, Yellowtail.
Stampatello: Anton e Bebas Neue, senza lettere che scendono sotto la riga.
Arrotondati: Chewy e Varela Round (simile ad Arial Rounded, che è un font
commerciale e non si può includere). Con «Font dal computer…» si può usare
qualsiasi font TTF/OTF installato, Arial Rounded compreso: il file non viene
copiato e il progetto ricorda dov'è.
Quelli segnati «sottile» hanno tratti sotto 0,8 mm a 12 mm di altezza: conviene
ingrossarli di 0,5–0,6 mm o fare le lettere più grandi.

I font in `rimtag/fonts` vengono da Google Fonts: quasi tutti sotto SIL Open
Font License (testi `OFL-*.txt`), Satisfy e Yellowtail sotto Apache 2.0
(testi `APACHE-*.txt`), come Chewy.

## Licenza

Copyright (C) 2026 Stefano Spagnolo

RimTag è software libero: puoi ridistribuirlo e/o modificarlo secondo i termini
della GNU General Public License pubblicata dalla Free Software Foundation,
versione 3 oppure (a tua scelta) qualsiasi versione successiva
(`SPDX-License-Identifier: GPL-3.0-or-later`). Il testo completo è nel file [LICENSE](LICENSE).
