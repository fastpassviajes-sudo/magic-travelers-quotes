"""
Extrae texto e imágenes de los Word (.docx) o PDF que suben los vendedores.

- .docx: se lee como zip, se saca el texto plano (via python-docx) y las
  imágenes embebidas en word/media/ (capturas de motores de reservas).
- .pdf: se extrae el texto embebido (si lo tiene) y además se renderiza
  cada página como imagen (para el caso de PDFs que son puro screenshot,
  como los que arma Google Docs a partir de capturas pegadas).

Todas las imágenes se devuelven como bytes PNG, listas para mandarle a la
API de Claude como bloques de imagen (Claude lee texto en las capturas
directamente, no hace falta OCR aparte).
"""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field

from PIL import Image

try:
    import pymupdf as fitz  # PyMuPDF (nombre nuevo del paquete)
except ImportError:  # pragma: no cover
    try:
        import fitz  # nombre viejo, por compatibilidad
    except ImportError:
        fitz = None

try:
    import docx  # python-docx
except ImportError:  # pragma: no cover
    docx = None


@dataclass
class ExtractedDoc:
    filename: str
    text: str = ""
    images: list[bytes] = field(default_factory=list)  # PNG bytes


def _image_bytes_to_png(raw: bytes) -> bytes | None:
    """Normaliza cualquier imagen embebida a PNG (Claude acepta png/jpeg,
    pero normalizamos para simplificar el resto del pipeline)."""
    try:
        im = Image.open(io.BytesIO(raw))
        im = im.convert("RGB") if im.mode not in ("RGB", "RGBA") else im
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def extract_from_docx(file_bytes: bytes, filename: str) -> ExtractedDoc:
    doc = ExtractedDoc(filename=filename)

    # Texto plano
    if docx is not None:
        try:
            d = docx.Document(io.BytesIO(file_bytes))
            paragraphs = [p.text for p in d.paragraphs]
            # también recorrer tablas si las hubiera
            for tbl in d.tables:
                for row in tbl.rows:
                    for cell in row.cells:
                        paragraphs.append(cell.text)
            doc.text = "\n".join(p for p in paragraphs if p.strip())
        except Exception:
            doc.text = ""

    # Imágenes embebidas (capturas de motores de reservas, plantillas, etc.)
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
            media_files = sorted(
                n for n in z.namelist() if n.startswith("word/media/")
            )
            for name in media_files:
                raw = z.read(name)
                png = _image_bytes_to_png(raw)
                if png:
                    doc.images.append(png)
    except Exception:
        pass

    return doc


def extract_from_pdf(file_bytes: bytes, filename: str, max_pages: int = 15) -> ExtractedDoc:
    doc = ExtractedDoc(filename=filename)

    if fitz is None:
        return doc

    pdf = fitz.open(stream=file_bytes, filetype="pdf")
    text_parts = []
    for i, page in enumerate(pdf):
        if i >= max_pages:
            break
        text_parts.append(page.get_text("text"))
        # Renderizamos la página como imagen a buena resolución (~200dpi)
        # por si el PDF es en realidad un conjunto de capturas pegadas
        # (como los que exporta Google Docs) y no texto real.
        zoom = 200 / 72
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat)
        doc.images.append(pix.tobytes("png"))
    pdf.close()
    doc.text = "\n".join(t for t in text_parts if t.strip())
    return doc


def extract(file_bytes: bytes, filename: str) -> ExtractedDoc:
    lower = filename.lower()
    if lower.endswith(".docx"):
        return extract_from_docx(file_bytes, filename)
    if lower.endswith(".pdf"):
        return extract_from_pdf(file_bytes, filename)
    raise ValueError(f"Formato no soportado: {filename}")
