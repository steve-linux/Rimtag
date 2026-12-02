# SPDX-License-Identifier: GPL-3.0-or-later
"""Guida di RimTag in PDF (docs/Guida_RimTag_taglio_laser.pdf).

    XDG_CONFIG_HOME=$(mktemp -d) python docs/guida/shots.py      # schermate in docs/guida/build/
    python docs/guida/build_pdf.py docs/Guida_RimTag_taglio_laser.pdf

Serve reportlab (pip install reportlab) e il font Open Sans di sistema.
"""

import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping
from reportlab.platypus import (Image, KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

HERE = Path(__file__).parent / "build"
ROOT = Path(__file__).resolve().parents[2]
SITE_IMG = ROOT / "site" / "img"
OUT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
from rimtag import __version__ as VERSION  # noqa: E402
WEB = "rimtag.netlify.app/app"

F = "/usr/share/fonts/open-sans/OpenSans-"
pdfmetrics.registerFont(TTFont("OS", F + "Regular.ttf"))
pdfmetrics.registerFont(TTFont("OS-B", F + "Bold.ttf"))
pdfmetrics.registerFont(TTFont("OS-I", F + "Italic.ttf"))
pdfmetrics.registerFont(TTFont("OS-BI", F + "BoldItalic.ttf"))
pdfmetrics.registerFont(TTFont("Mono", "/usr/share/fonts/liberation-mono-fonts/LiberationMono-Regular.ttf"))
addMapping("OS", 0, 0, "OS"); addMapping("OS", 1, 0, "OS-B")
addMapping("OS", 0, 1, "OS-I"); addMapping("OS", 1, 1, "OS-BI")

ACCENT = colors.HexColor("#2b3a55")
RED = colors.HexColor("#d62828")
LIGHT = colors.HexColor("#eef1f6")
GREY = colors.HexColor("#5c6370")

body = ParagraphStyle("body", fontName="OS", fontSize=10, leading=14.5, spaceAfter=5)
small = ParagraphStyle("small", parent=body, fontSize=8.5, leading=11.5, textColor=GREY)
caption = ParagraphStyle("cap", parent=small, alignment=TA_CENTER, spaceBefore=3, spaceAfter=10)
h1 = ParagraphStyle("h1", fontName="OS-B", fontSize=15, leading=19, textColor=ACCENT, spaceBefore=12, spaceAfter=6)
h2 = ParagraphStyle("h2", fontName="OS-B", fontSize=11.5, leading=15, textColor=ACCENT, spaceBefore=8, spaceAfter=3)
title = ParagraphStyle("title", fontName="OS-B", fontSize=26, leading=30, textColor=ACCENT)
subtitle = ParagraphStyle("sub", fontName="OS", fontSize=12.5, leading=17, textColor=GREY, spaceAfter=10)
cell = ParagraphStyle("cell", parent=body, fontSize=9, leading=12.5, spaceAfter=0)
cellb = ParagraphStyle("cellb", parent=cell, fontName="OS-B")
note = ParagraphStyle("note", parent=body, fontSize=9.5, leading=13.5, spaceAfter=0)


def P(t, s=body):
    return Paragraph(t, s)


def code(t):
    return f'<font name="Mono" size="9">{t}</font>'


def bullets(items, style=body):
    return ListFlowable([ListItem(P(i, style), leftIndent=12, value="•") for i in items],
                        bulletType="bullet", start="•", leftIndent=12, bulletFontName="OS", bulletFontSize=9)


def steps(items):
    return ListFlowable([ListItem(P(i), leftIndent=16) for i in items], bulletType="1",
                        leftIndent=16, bulletFontName="OS-B", bulletFontSize=10, bulletColor=ACCENT)


def box(paragraphs, bg=LIGHT, border=ACCENT):
    t = Table([[paragraphs]], colWidths=[170 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg), ("LINEBEFORE", (0, 0), (0, -1), 3, border),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return t


def table(rows, widths, header=True):
    data = [[P(c, cellb if (header and r == 0) else cell) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0)
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9ced8")),
          ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
          ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if header:
        st.append(("BACKGROUND", (0, 0), (-1, 0), LIGHT))
    t.setStyle(TableStyle(st))
    return t


def img(name, width_mm):
    from reportlab.lib.utils import ImageReader
    path = str(name if isinstance(name, Path) else HERE / name)
    iw, ih = ImageReader(path).getSize()
    w = width_mm * mm
    return Image(path, width=w, height=w * ih / iw)


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("OS", 8)
    canvas.setFillColor(GREY)
    canvas.drawString(20 * mm, 12 * mm, f"RimTag {VERSION} · guida alle funzioni e al taglio laser")
    canvas.drawRightString(190 * mm, 12 * mm, f"pagina {doc.page}")
    canvas.restoreState()


s = []
# ---------------------------------------------------------------- copertina
s += [Spacer(1, 6 * mm), P("RimTag", title),
      P(f"Targhette con il nome per stampa 3D e taglio laser<br/>Guida alle funzioni e all'esportazione SVG/DXF · versione {VERSION}", subtitle)]
s += [P("RimTag è un programma gratuito e open source (licenza GPL 3 o successive) per Windows e Linux, "
        "con una <b>versione web</b> che funziona anche su telefono e tablet. "
        "Scrivi uno o più nomi, scegli forma, font e attacco, e il programma prepara i file pronti per la "
        "<b>stampante 3D</b> (STL e 3MF a due colori) oppure per il <b>laser</b> (SVG e DXF). Non serve saper "
        "disegnare: tutto si regola con menu e caselle, e l'anteprima mostra il risultato e le misure in tempo reale.")]
s += [img("app.png", 170), P("La finestra di RimTag: a sinistra i comandi, a destra l'anteprima.", caption)]

s += [P("Scaricare e avviare", h1),
      P("Tutte le versioni si trovano su <b>github.com/steve-linux/Rimtag</b>, nella sezione <i>Releases</i> "
        f"(questa guida descrive la {VERSION}), e sul sito <b>rimtag.netlify.app</b>. Non serve installare nulla:"),
      bullets(["<b>Windows</b>: scarica <i>RimTag-windows-x64.zip</i>, estrailo in una cartella e avvia "
               "<b>RimTag.exe</b>. Al primo avvio Windows potrebbe mostrare un avviso perché il programma non è "
               "firmato: scegli <i>Ulteriori informazioni › Esegui comunque</i>.",
               "<b>Linux</b>: scarica <i>RimTag-linux-x86_64.tar.gz</i>, estrailo e avvia il file "
               "<b>RimTag/RimTag</b>.",
               f"<b>Telefono, tablet o computer senza installare</b>: apri <b>{WEB}</b> nel browser "
               "(vedi «RimTag sul telefono» più avanti)."])]

# ---------------------------------------------------------------- funzioni
s += [PageBreak(), P("Cosa sa fare RimTag", h1)]
s += [table([
    ["Funzione", "Cosa offre"],
    ["Nomi", "Uno per riga: si vede l'anteprima di ognuno e si esportano tutti insieme. Il pulsante "
             "<b>Casuale</b> prova combinazioni di font, colori e stili."],
    ["Forme", "Contorno del nome, targhetta rettangolare, medagliette (tonda, ovale, cuore, osso, gatto, "
              "orsetto), albero di Natale, bastoncino di zucchero, logo da immagine."],
    ["Font", "18 font inclusi, quasi tutti corsivi legati (Pacifico, Lobster, Dancing Script, Great Vibes…) più "
             "due in stampatello (Anton, Bebas Neue) e uno arrotondato (Varela Round). Con <b>Font dal "
             "computer…</b> si usa qualsiasi font TTF/OTF installato sul PC."],
    ["Scritta", "Altezza delle maiuscole, <b>Tutto maiuscolo</b>, <b>Ingrossa lettere</b> per i tratti sottili, "
                "stile in rilievo, a intarsio o incisa, <b>Lettere piatte</b> (le lettere stesse formano il pezzo)."],
    ["Attacchi", "Fessura sul bordo del bicchiere, gancio laterale a U, anello per lo stelo del calice, "
                 "portachiavi con foro (diametro, lato e posizione a scelta), nessun attacco."],
    ["Logo", "Da un'immagine SVG, PNG o JPG: viene ricalcato in automatico (soglia regolabile, inversione "
             "per loghi chiari su fondo scuro), con il nome sotto se lo si desidera."],
    ["Extra per la stampa 3D", "Motivi sulla faccia (puntini, quadretti, strisce), tasca nascosta per tag "
                               "NFC, due colori, stima di grammi e costo del filamento."],
    ["Anteprima", "Rotazione con il mouse, viste dall'alto e di lato, <b>Sezione</b> per guardare dentro il "
                  "pezzo, misure esterne in mm, cm o pollici, <b>piano a quadretti</b> da 10 mm."],
    ["Tema", "<b>Chiaro</b>, <b>scuro</b> o <b>automatico</b> (segue il sistema operativo)."],
    ["File", "STL, 3MF a due colori, <b>SVG e DXF per il laser</b>, tutti i nomi disposti su un piatto o un "
             "piano di lavoro, progetti <i>.rimtag</i> da salvare e riaprire."],
    ["Versione web", f"Lo stesso programma nel browser, anche da telefono: <b>{WEB}</b>."],
], [42, 128])]

s += [Spacer(1, 8), P("Per il laser contano soprattutto la <b>forma</b>, il <b>font</b> e l'<b>attacco</b>: le impostazioni "
        "solo 3D (spessore base, rilievo, colori, tasca NFC, materiale e prezzo) vengono ignorate, perché lo "
        "spessore del pezzo è quello del foglio che metti nel laser.", note)]

# ---------------------------------------------------------------- tema e quadretti
s += [PageBreak(), P("Tema chiaro o scuro e piano a quadretti", h1),
      P("Nella barra sopra l'anteprima, a destra, il menu <b>Tema</b> cambia i colori della finestra:"),
      bullets(["<b>Automatico</b> (scelta iniziale): chiaro o scuro come Windows o Linux, e cambia da solo "
               "quando cambia il sistema.",
               "<b>Chiaro</b> o <b>Scuro</b>: sempre quello, qualunque sia l'impostazione del computer."]),
      P("La casella <b>Griglia</b>, accanto, mostra sotto il pezzo un <b>piano a quadretti</b>: ogni quadretto "
        "misura <b>10 mm</b> e ogni cinque c'è una linea più marcata (5 cm). Così si capisce subito quanto è "
        "grande la targhetta, anche senza leggere le misure. RimTag ricorda tema e griglia alla prossima apertura."),
      KeepTogether([img("app-scuro.png", 150),
                    P("RimTag con il tema scuro e il piano a quadretti.", caption)])]

# ---------------------------------------------------------------- web
phones = Table([[img(SITE_IMG / "tel-giulia.jpg", 48), "", img(SITE_IMG / "tel-gatto.jpg", 48), "",
                 img(SITE_IMG / "tel-scarica.jpg", 48)]], colWidths=[w * mm for w in (48, 9, 48, 9, 48)])
phones.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                            ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]
                           + [("BOX", (c, 0), (c, 0), 0.8, colors.HexColor("#9aa1ad")) for c in (0, 2, 4)]))
s += [PageBreak(), P("RimTag sul telefono (versione web)", h1),
      P(f"Aprendo <b>{WEB}</b> nel browser (Chrome, Safari, Firefox…) RimTag funziona su <b>Android</b>, "
        "<b>iPhone</b>, tablet e anche su un computer dove non si vuole scaricare niente. È lo stesso "
        "programma: stesse forme, stessi font, stessi file. Tutti i calcoli li fa il telefono: i nomi non "
        "vengono mandati a nessun server."),
      phones,
      P("Nomi e anteprima 3D · tema scuro se il telefono è scuro · pulsanti per scaricare i file", caption),
      P("Come si usa", h2),
      steps([
          "<b>Apri la pagina.</b> La prima volta scarica circa 15 MB e ci mette qualche secondo; le volte "
          "successive il browser li ha già.",
          "<b>Scrivi i nomi</b>, uno per riga, e tocca il nome da vedere nell'anteprima. L'anteprima in alto si "
          "gira con un dito e si ingrandisce con due.",
          "<b>Regola forma, font, attacco e colori</b> nei riquadri sotto (si aprono e si chiudono toccando il "
          "titolo). Le scelte restano memorizzate nel browser.",
          "<b>Scarica</b>: per il nome in anteprima <b>3MF</b> (due colori), <b>STL</b>, <b>SVG</b> o "
          "<b>DXF</b>; con <i>Tutti i nomi sul piatto</i> gli stessi formati con tutti i nomi disposti sul "
          "piatto o sul piano del laser. Kerf e incisione si impostano lì sotto, come nel programma.",
      ]),
      Spacer(1, 4),
      box([P("<b>Come un'app:</b> dal menu del browser scegli <i>Aggiungi a schermata Home</i> (su iPhone: "
             "pulsante Condividi › <i>Aggiungi alla schermata Home</i>). RimTag avrà la sua icona e si aprirà a "
             "tutto schermo.", note)]),
      Spacer(1, 6),
      P("Rispetto al programma per computer la versione web <b>non</b> ha i font installati sul PC "
        "(<i>Font dal computer…</i>), il salvataggio dei progetti <i>.rimtag</i>, la sezione e il pulsante "
        "<i>Casuale</i>. Il logo da immagine c'è: si sceglie una foto o un file dal telefono.", note)]

# ---------------------------------------------------------------- laser
s += [PageBreak(), P("Il taglio laser in breve", h1),
      P("RimTag crea un disegno 2D in millimetri con due tipi di linee, ciascuna sul suo livello:")]
s += [table([
    ["Livello", "Cosa contiene", "Nell'SVG", "Nel DXF"],
    ['<font color="#d62828"><b>TAGLIO</b></font>', "Contorno esterno del pezzo e fori (foro del "
     "portachiavi, fessura, interno dell'anello)", "Linea rossa sottile, senza riempimento",
     "Layer TAGLIO, colore 1 (rosso)"],
    ["<b>INCISIONE</b>", "La scritta (e il logo o i motivi, se ci sono)", "Area nera piena",
     "Layer INCISIONE, colore 5 (blu)"],
], [26, 64, 40, 40])]
s += [Spacer(1, 4)]
s += [KeepTogether([img("piano.png", 140),
                    P("Quattro portachiavi disposti su un piano 120 × 80 mm (il bordo tratteggiato è il foglio): "
                      "rosso = taglio, nero = incisione.", caption)])]

s += [P("Quale formato scegliere", h2),
      bullets(["<b>SVG</b>: il più comodo per LightBurn, LaserGRBL, xTool Creative Space, Inkscape. I pezzi sono "
               "già nell'angolo in alto a sinistra, dove quasi tutti i laser hanno l'origine.",
               "<b>DXF</b> (versione R12, la più compatibile): per RDWorks, LaserCut, programmi CAD o quando il "
               "laser vuole i livelli separati. Contiene solo polilinee chiuse, senza curve speciali."])]

# ---------------------------------------------------------------- passo passo
s += [PageBreak(), P("Passo passo: dal nome al file per il laser", h1)]
s += [steps([
    "<b>Scrivi i nomi</b> nel riquadro <i>Nomi</i>, uno per riga. Clicca su un nome in <i>Anteprima di</i> "
    "per vederlo.",
    "<b>Scegli la forma</b> in <i>Scritta e forma › Forma</i>. Per il laser vanno molto bene la targhetta "
    "rettangolare e le medagliette; il <i>Contorno del nome</i> crea un pezzo che segue le lettere.",
    "<b>Scegli il font e l'altezza delle maiuscole.</b> Con i corsivi molto sottili (Allura, Great Vibes, "
    "Parisienne) usa <i>Ingrossa lettere</i> o un'altezza maggiore: se un tratto è troppo sottile RimTag lo "
    "segnala.",
    "<b>Scegli l'attacco</b> in <i>Attacco › Tipo</i>, per esempio <i>Portachiavi</i> con il diametro del foro "
    "(per un anellino da 1 mm di filo bastano 3–4 mm), il lato e il punto sul lato.",
    "<b>Imposta il kerf</b> in <i>Colori e filamento › Kerf del laser</i> (vedi la pagina seguente). Se non "
    "lo conosci lascia 0 e fai una prova.",
    "<b>Decidi se incidere la scritta</b>: con <i>Incidi la scritta</i> spuntato il file contiene taglio e "
    "incisione; togliendo la spunta resta solo il taglio.",
    "<b>Esporta</b>: per il nome in anteprima usa <b>Esporta per taglio laser (SVG/DXF)…</b> e scegli il "
    "tipo di file. Per tutti i nomi insieme usa <b>Sistema tutti i nomi sul piatto…</b> (pagina seguente).",
])]
s += [Spacer(1, 4),
      KeepTogether([img("comandi.png", 95),
                    P("Le impostazioni per il laser e i pulsanti di esportazione, in fondo alla colonna di sinistra. "
                      "Sopra i pulsanti RimTag mostra le misure del pezzo.", caption)])]

# ---------------------------------------------------------------- kerf, piano
s += [PageBreak(), P("Il kerf: pezzi della misura giusta", h1),
      P("Il raggio laser brucia una striscia di materiale larga qualche decimo di millimetro, il <b>kerf</b>. "
        "Senza compensazione il pezzo esce un po' più piccolo e i fori un po' più grandi del disegno. "
        "RimTag allarga il contorno di <b>metà kerf</b> per lato: il contorno esterno va verso l'esterno e i fori "
        "si stringono, così dopo il taglio le misure tornano quelle disegnate."),
      table([
          ["Laser", "Kerf tipico da cui partire"],
          ["CO2", "0,10 – 0,20 mm"],
          ["Diodo", "0,05 – 0,10 mm"],
          ["Non lo so", "0 (nessuna compensazione), poi misura una prova"],
      ], [50, 120]),
      Spacer(1, 6),
      P("Come misurarlo", h2),
      P("Taglia una targhetta con kerf 0 e misurala con un calibro. Se la larghezza disegnata (quella mostrata "
        "da RimTag) è 48,0 mm e il pezzo misura 47,85 mm, il kerf è circa 0,15 mm: inserisci 0,15 e riesporta. "
        "È importante soprattutto con il <b>gancio laterale</b> e la <b>fessura</b>, che devono stringere il bordo "
        "del bicchiere: in quel caso imposta anche <i>Spessore bicchiere</i> con la misura reale del vetro.")]

s += [P("Tanti nomi su un solo foglio", h1),
      steps([
          "In <i>Colori e filamento › Piatto / piano laser</i> inserisci la misura del piano di lavoro o del foglio "
          "(es. 300 × 200 mm).",
          "Clicca <b>Sistema tutti i nomi sul piatto…</b> e scegli nome e cartella del file.",
          "RimTag dispone tutti i nomi sul foglio e salva, con lo stesso nome, i file <i>.3mf</i> e <i>.stl</i> "
          "per la stampa e i file <b>.svg</b> e <b>.dxf</b> per il laser. Se i nomi non ci stanno tutti crea più "
          "fogli (<i>piatto_1</i>, <i>piatto_2</i>…).",
      ])]

# ---------------------------------------------------------------- nel programma del laser
s += [PageBreak(), P("Nel programma del laser", h1),
      P("RimTag usa le convenzioni più diffuse, ma ogni programma va controllato prima di accendere il laser:"),
      bullets([
          "<b>LightBurn</b>: importa l'SVG o il DXF; il rosso e il nero (o il blu) finiscono su due livelli "
          "diversi. Imposta il livello rosso come <i>Line</i> (taglio) e quello nero/blu come <i>Fill</i> "
          "(incisione a riempimento).",
          "<b>Altri programmi</b> (LaserGRBL, Inkscape con estensioni laser…): l'importante è che le linee rosse "
          "vengano tagliate e le aree nere incise; se il programma non distingue i colori, separa i due "
          "livelli (in Inkscape sono due gruppi chiamati TAGLIO e INCISIONE).",
          "<b>xTool Creative Space</b> e simili: importa l'SVG e assegna <i>Taglio</i> alle linee rosse e "
          "<i>Incisione</i> alle aree nere.",
          "<b>RDWorks</b>: importa il DXF; i due layer arrivano con colori diversi a cui assegnare modalità "
          "<i>Cut</i> e <i>Scan</i>.",
      ]),
      Spacer(1, 2),
      box([P("<b>Ordine di lavoro:</b> prima l'<b>incisione</b>, poi il <b>taglio</b>. Se il pezzo viene "
             "tagliato prima, può spostarsi o cadere e l'incisione esce storta. Quasi tutti i programmi lo "
             "fanno da soli, ma conviene controllare.", note)]),
      Spacer(1, 6),
      P("Le misure sono in millimetri: dopo l'importazione la targhetta deve avere le stesse misure mostrate in "
        "RimTag. Se appare enorme o minuscola, il programma ha frainteso le unità (in Inkscape e LightBurn si "
        "sceglie <i>mm</i> all'importazione).")]

s += [P("Consigli sui materiali", h1),
      bullets([
          "<b>Compensato o MDF da 3 mm</b>: ottimo per portachiavi e segnaposto; l'incisione della scritta "
          "viene scura e leggibile.",
          "<b>Plexiglass (acrilico) da 3 mm</b>: rigido, adatto al gancio laterale da bicchiere. Con un laser CO2 "
          "i bordi vengono lucidi. Molti laser a diodo non tagliano l'acrilico trasparente.",
          "<b>Lettere piatte</b>: spuntando <i>Lettere piatte, senza bordo</i> il pezzo è la scritta stessa, "
          "solo da tagliare. Funziona bene con i corsivi le cui lettere si toccano (Pacifico, Lobster, Leckerli "
          "One). Controlla nell'anteprima che non ci siano pezzi staccati.",
          "Non tagliare mai PVC o vinile: sviluppano gas corrosivi e tossici.",
      ])]

s += [P("Da terminale (facoltativo)", h1),
      P("Chi usa Python dal codice sorgente può creare i file anche senza finestra:"),
      box([P(code("python -m rimtag.cli Giulia Marco --shape targhetta --mount portachiavi --laser --kerf 0.15"), note),
           P(code("python -m rimtag.cli Giulia Marco --plate 300 200 --laser --no-engrave"), note)]),
      Spacer(1, 4),
      P(f"{code('--laser')} aggiunge SVG e DXF, {code('--kerf')} imposta il kerf in mm, "
        f"{code('--no-engrave')} esporta solo il taglio, {code('--plate L P')} dispone i nomi su un foglio."),
      Spacer(1, 8),
      box([P("<b>Nota.</b> L'esportazione per il laser è arrivata con la versione 0.7.0: i file sono stati controllati "
             "con programmi che leggono SVG e DXF, ma non ancora su un laser vero. Fai una prova su un ritaglio "
             "prima di usare un foglio intero e segnala eventuali problemi su GitHub.", note)],
          bg=colors.HexColor("#fff4e5"), border=colors.HexColor("#e08a00"))]

doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="RimTag - guida al taglio laser", author="RimTag",
                        subject="Funzioni di RimTag ed esportazione SVG/DXF per il taglio laser")
doc.build(s, onFirstPage=footer, onLaterPages=footer)
print("ok", OUT)
