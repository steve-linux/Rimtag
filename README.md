# RimTag

App desktop per Windows e Linux che crea targhette 3D stampabili con un nome,
da agganciare al bordo di bicchieri, calici e tazze.

## Cosa farà

- Nome (o lista di nomi) in font corsivi a licenza libera (OFL)
- Forme: contorno del nome, albero di Natale, bastoncino di zucchero a strisce
  (nelle ultime due il nome è in verticale e la fessura è già nel disegno)
- Attacchi: fessura sul bordo, gancio laterale a U, anello per lo stelo, nessuno
- Spessore del bicchiere regolabile
- Anteprima 3D ruotabile con le misure esterne (larghezza e altezza) in tempo reale
- Esportazione in **STL** e **3MF** a più colori (nome e base su filamenti diversi)
- Stima del filamento usato

## Scaricare l'app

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

Prototipo 0.1: font Pacifico, Dancing Script, Great Vibes, Lobster; attacchi
fessura, gancio laterale e anello; forme albero e bastoncino; export STL e 3MF; mai stampato davvero.

## Creare gli eseguibili

```bash
.venv/bin/pip install pyinstaller
.venv/bin/pyinstaller packaging/rimtag.spec --noconfirm
dist/RimTag/RimTag --selftest prova   # controllo senza finestra
```

Su GitHub lo fa da solo il workflow `Build` per Windows e Linux; con un tag
`vX.Y.Z` crea anche la release con gli archivi da scaricare.

## Font

I font in `rimtag/fonts` sono sotto SIL Open Font License (testi `OFL-*.txt`).

## Licenza

Copyright (C) 2026 Stefano Spagnolo

RimTag è software libero: puoi ridistribuirlo e/o modificarlo secondo i termini
della GNU General Public License pubblicata dalla Free Software Foundation,
versione 3 oppure (a tua scelta) qualsiasi versione successiva
(`SPDX-License-Identifier: GPL-3.0-or-later`). Il testo completo è nel file [LICENSE](LICENSE).
