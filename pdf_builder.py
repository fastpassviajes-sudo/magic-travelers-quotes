"""
Arma el PDF final con la estética de Magic Travelers, usando la plantilla
real (assets/plantilla.png) como fondo de cada página vía reportlab.

Mismas reglas que veníamos aplicando a mano:
- La plantilla es la página completa, no se recrea.
- Tamaño de página idéntico al original (A4: 595.5 x 842.25 pt).
- Ningún bloque ni tabla se corta entre páginas (KeepTogether).
- Paleta: violeta #58157B, dorado #E7B600, naranja #E8A33D, lavanda #EAE1EE,
  texto gris oscuro #3A3A3A.

Recibe los datos ya "finalizados" (sin preguntas pendientes) devueltos por
claude_client, y el % de ganancia a aplicar (0 si el documento ya lo trae).
El cálculo de precios con margen se hace acá, en Python, no con la IA.
"""
from __future__ import annotations

import io
import os

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    BaseDocTemplate, Frame, Image, KeepTogether, PageTemplate, Paragraph,
    Spacer, Table, TableStyle,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
TPL_IMG = os.path.join(ASSETS_DIR, "plantilla.png")
LOGOS = [
    os.path.join(ASSETS_DIR, "logos", "ticketland.png"),
    os.path.join(ASSETS_DIR, "logos", "tkt_travel.png"),
    os.path.join(ASSETS_DIR, "logos", "personal_tours.png"),
    os.path.join(ASSETS_DIR, "logos", "interlude.png"),
]

PAGE_W, PAGE_H = 595.5, 842.25
LEFT_MARGIN = 58
RIGHT_MARGIN = 58
TOP_MARGIN = 218
BOTTOM_MARGIN = 72
FRAME_W = PAGE_W - LEFT_MARGIN - RIGHT_MARGIN

VIOLETA = colors.HexColor("#58157B")
NARANJA = colors.HexColor("#E8A33D")
LAVANDA = colors.HexColor("#EAE1EE")
GRIS = colors.HexColor("#3A3A3A")

STYLES = {
    "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=19,
                             leading=23, textColor=VIOLETA, spaceAfter=4),
    "subtitle": ParagraphStyle("subtitle", fontName="Helvetica-Oblique", fontSize=11,
                                leading=14, textColor=GRIS, spaceAfter=12),
    "label": ParagraphStyle("label", fontName="Helvetica-Bold", fontSize=9.5,
                             leading=13, textColor=VIOLETA),
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9.5,
                            leading=13.5, textColor=GRIS),
    "intro": ParagraphStyle("intro", fontName="Helvetica", fontSize=10,
                             leading=14, textColor=GRIS, spaceAfter=10, alignment=TA_LEFT),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=13,
                          leading=16, textColor=VIOLETA, spaceBefore=4, spaceAfter=4),
    "h3": ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=10.5,
                          leading=14, textColor=VIOLETA, spaceBefore=6, spaceAfter=3),
    "altbody": ParagraphStyle("altbody", fontName="Helvetica", fontSize=9.5,
                               leading=13.5, textColor=GRIS, spaceAfter=6),
    "orangeh": ParagraphStyle("orangeh", fontName="Helvetica-Bold", fontSize=10.5,
                               leading=13, textColor=NARANJA, spaceBefore=4, spaceAfter=4),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=8, leading=11,
                             textColor=GRIS),
    "closeh": ParagraphStyle("closeh", fontName="Helvetica-Bold", fontSize=11,
                              leading=14, textColor=VIOLETA, alignment=TA_CENTER,
                              spaceBefore=6, spaceAfter=8),
    "note": ParagraphStyle("note", fontName="Helvetica-Oblique", fontSize=8,
                            leading=11, textColor=GRIS, alignment=TA_LEFT, spaceBefore=8),
}


def _money(v: float) -> str:
    return f"${v:,.2f} USD"


def apply_margin(data: dict, margin_pct: float) -> dict:
    """Devuelve una copia de `data` con precio_final calculado por fila y
    total por alternativa. No muta el original."""
    out = dict(data)
    factor = 1 + (margin_pct / 100.0)
    alternativas = []
    for alt in data.get("alternativas", []):
        filas = []
        total = 0.0
        for fila in alt.get("filas", []):
            neto = float(fila.get("precio_neto", 0) or 0)
            final = round(neto * factor, 2)
            total += final
            filas.append({**fila, "precio_final": final})
        alternativas.append({**alt, "filas": filas, "total": round(total, 2)})
    out["alternativas"] = alternativas
    return out


def _draw_background_factory():
    def _draw(c, doc):
        c.drawImage(TPL_IMG, 0, 0, width=PAGE_W, height=PAGE_H,
                    preserveAspectRatio=False, mask=None)
    return _draw


def _client_info_table(data: dict) -> Table:
    rows = [
        ("Cliente", data.get("cliente", "")),
        ("Viajeros", data.get("viajeros", "")),
    ]
    if data.get("habitaciones"):
        rows.append(("Habitaciones", data["habitaciones"]))
    rows.append(("Destino", data.get("destino", "")))
    rows.append(("Fechas", data.get("fechas", "")))

    t_data = [[Paragraph(k, STYLES["label"]), Paragraph(v, STYLES["body"])] for k, v in rows]
    t = Table(t_data, colWidths=[80, FRAME_W - 80])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]))
    return t


def _price_table(filas: list[dict], total_label: str, total_value: float) -> Table:
    header = [Paragraph("Ítem", STYLES["label"]), Paragraph("Detalle", STYLES["label"]),
              Paragraph("Precio", STYLES["label"])]
    t_data = [header]
    for f in filas:
        t_data.append([
            Paragraph(f.get("item", ""), STYLES["body"]),
            Paragraph(f.get("detalle", ""), STYLES["body"]),
            Paragraph(_money(f.get("precio_final", 0)), STYLES["body"]),
        ])
    t_data.append([Paragraph(f"<b>{total_label}</b>", STYLES["body"]), "",
                    Paragraph(f"<b>{_money(total_value)}</b>", STYLES["body"])])
    col_w = [FRAME_W * 0.30, FRAME_W * 0.46, FRAME_W * 0.24]
    t = Table(t_data, colWidths=col_w)
    n = len(t_data)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, VIOLETA),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("SPAN", (0, n - 1), (1, n - 1)),
        ("BACKGROUND", (0, n - 1), (-1, n - 1), LAVANDA),
        ("LINEABOVE", (0, n - 1), (-1, n - 1), 0.75, VIOLETA),
    ]))
    return t


def _comparativa_table(alternativas: list[dict]) -> Table:
    # Alinea filas por texto de "item" (heurística simple: mismo texto = misma fila)
    orden_items: list[str] = []
    for alt in alternativas:
        for f in alt.get("filas", []):
            if f["item"] not in orden_items:
                orden_items.append(f["item"])

    header = [Paragraph("Concepto", STYLES["label"])]
    for i, alt in enumerate(alternativas, start=1):
        header.append(Paragraph(alt.get("titulo") or f"Alt. {i}", STYLES["label"]))
    t_data = [header]

    for item in orden_items:
        row = [Paragraph(item, STYLES["small"])]
        for alt in alternativas:
            match = next((f for f in alt["filas"] if f["item"] == item), None)
            row.append(Paragraph(_money(match["precio_final"]) if match else "—", STYLES["small"]))
        t_data.append(row)

    total_row = [Paragraph("<b>TOTAL</b>", STYLES["small"])]
    for alt in alternativas:
        total_row.append(Paragraph(f"<b>{_money(alt['total'])}</b>", STYLES["small"]))
    t_data.append(total_row)

    n_cols = len(alternativas) + 1
    first_w = FRAME_W * 0.30
    other_w = (FRAME_W - first_w) / len(alternativas)
    col_w = [first_w] + [other_w] * len(alternativas)
    t = Table(t_data, colWidths=col_w)
    n = len(t_data)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, VIOLETA),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BACKGROUND", (0, n - 1), (-1, n - 1), LAVANDA),
        ("LINEABOVE", (0, n - 1), (-1, n - 1), 0.75, VIOLETA),
        ("ALIGN", (1, 0), (n_cols - 1, -1), "CENTER"),
    ]))
    return t


def _itinerario_table(itinerario: list[dict]) -> Table:
    data = [[Paragraph("Fecha", STYLES["label"]), Paragraph("Actividad", STYLES["label"])]]
    for row in itinerario:
        data.append([Paragraph(row.get("fecha", ""), STYLES["body"]),
                      Paragraph(row.get("actividad", ""), STYLES["body"])])
    col_w = [FRAME_W * 0.20, FRAME_W * 0.80]
    t = Table(data, colWidths=col_w)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, VIOLETA),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LAVANDA]),
    ]))
    return t


def _logos_row() -> Table:
    imgs = []
    for path in LOGOS:
        if os.path.exists(path):
            from PIL import Image as PILImage
            w, h = PILImage.open(path).size
            imgs.append(Image(path, width=90, height=90 * h / w))
        else:
            imgs.append(Paragraph("", STYLES["body"]))
    t = Table([imgs], colWidths=[FRAME_W / len(imgs)] * len(imgs))
    t.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return t


def build_pdf(data: dict, margin_pct: float = 0.0) -> bytes:
    """data: JSON finalizado por claude_client (sin preguntas pendientes).
    margin_pct: 0 si el documento ya trae la ganancia incluida."""
    data = apply_margin(data, margin_pct)
    alternativas = data.get("alternativas", [])

    buf = io.BytesIO()
    doc = BaseDocTemplate(
        buf, pagesize=(PAGE_W, PAGE_H),
        leftMargin=LEFT_MARGIN, rightMargin=RIGHT_MARGIN,
        topMargin=TOP_MARGIN, bottomMargin=BOTTOM_MARGIN,
        title=f"Cotización {data.get('cliente', '')} - Magic Travelers",
    )
    frame = Frame(LEFT_MARGIN, BOTTOM_MARGIN, FRAME_W,
                   PAGE_H - TOP_MARGIN - BOTTOM_MARGIN, id="main",
                   leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    template = PageTemplate(id="bg", frames=[frame], onPage=_draw_background_factory())
    doc.addPageTemplates([template])

    story = []
    story.append(Paragraph(f"Presupuesto de viaje — {data.get('destino', '')}", STYLES["title"]))
    if data.get("subtitulo"):
        story.append(Paragraph(data["subtitulo"], STYLES["subtitle"]))
    story.append(_client_info_table(data))
    story.append(Spacer(1, 10))
    if data.get("intro"):
        story.append(Paragraph(data["intro"], STYLES["intro"]))

    for sec in data.get("secciones", []):
        block = [Paragraph(sec.get("titulo", ""), STYLES["h3"]),
                 Paragraph(sec.get("texto", ""), STYLES["altbody"])]
        story.append(KeepTogether(block))
    if data.get("secciones"):
        story.append(Spacer(1, 10))

    multi = len(alternativas) > 1
    for i, alt in enumerate(alternativas, start=1):
        block = []
        titulo = alt.get("titulo") or ""
        heading = f"Alternativa {i} — {titulo}" if multi and titulo else (
            f"Alternativa {i}" if multi else "Detalle del paquete")
        block.append(Paragraph(heading, STYLES["h2"]))
        block.append(Paragraph("Lo que le pagan a la agencia", STYLES["orangeh"]))
        total_label = f"TOTAL ALTERNATIVA {i}" if multi else "TOTAL"
        block.append(_price_table(alt["filas"], total_label, alt["total"]))
        story.append(KeepTogether(block))
        story.append(Spacer(1, 14))

    if multi:
        comp_block = [Paragraph("Comparativa final", STYLES["h2"]),
                      _comparativa_table(alternativas)]
        if data.get("comparativa_analisis"):
            comp_block.append(Paragraph(data["comparativa_analisis"], STYLES["altbody"]))
        story.append(KeepTogether(comp_block))
        story.append(Spacer(1, 14))

    if data.get("itinerario"):
        itin_block = [Paragraph("Itinerario aconsejado", STYLES["h2"]),
                      _itinerario_table(data["itinerario"])]
        story.append(KeepTogether(itin_block))
        story.append(Spacer(1, 12))

    close_block = [Paragraph("Trabajamos junto a", STYLES["closeh"]), _logos_row()]
    for nota in data.get("notas_finales", []):
        close_block.append(Paragraph(nota, STYLES["note"]))
    story.append(KeepTogether(close_block))

    doc.build(story)
    return buf.getvalue()
