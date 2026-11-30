# RimTag

App desktop per Windows e Linux che crea targhette 3D stampabili con un nome,
da agganciare al bordo di bicchieri, calici e tazze.

## Cosa farà

- Nome (o lista di nomi) in font corsivi a licenza libera (OFL)
- Gancio o clip da bordo, con spessore del bicchiere regolabile
- Anteprima 3D ruotabile
- Esportazione in **STL** e **3MF** a più colori (nome e base su filamenti diversi)
- Stima del filamento usato

## Come provarlo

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
- manifold3d estrude base e scritta; il 3MF contiene le due parti separate col
  loro colore, da assegnare a due filamenti nello slicer.

## Stato

Prototipo 0.1: font Pacifico, Dancing Script, Great Vibes, Lobster; attacchi
fessura e anello; export STL e 3MF; mai stampato davvero.

## Font

I font in `rimtag/fonts` sono sotto SIL Open Font License (testi `OFL-*.txt`).

## Licenza

Copyright (C) 2026 Stefano Spagnolo

RimTag è software libero: puoi ridistribuirlo e/o modificarlo secondo i termini
della GNU General Public License pubblicata dalla Free Software Foundation,
versione 3 oppure (a tua scelta) qualsiasi versione successiva
(`SPDX-License-Identifier: GPL-3.0-or-later`). Il testo completo è nel file [LICENSE](LICENSE).
