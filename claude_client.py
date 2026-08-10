"""
Llamadas a la API de Claude para leer el Word/PDF del vendedor y devolver
los datos del presupuesto en un JSON estructurado.

Diseño en 2 pasos (para controlar costo y evitar texto libre del vendedor):

1. analyze(): Claude lee el documento y devuelve TODO lo que puede resolver
   solo, más una lista de "preguntas" de desambiguación *con opciones fijas*
   (ej. "¿el precio es por persona o total?" -> ["Total", "Por persona"]).
   El vendedor responde eligiendo un radio button, nunca texto libre.

2. finalize(): se le manda el mismo documento + las respuestas elegidas, y
   Claude devuelve el JSON final ya resuelto (sin preguntas pendientes).

Los precios se piden siempre en NETO (sin ganancia). La ganancia se aplica
después, en Python (build_data.py / app.py), no con la IA, para que el
cálculo sea exacto y no dependa de que el modelo haga bien las cuentas.
"""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass

import anthropic

MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-5")
MAX_IMAGES = 12  # tope para no mandar documentos gigantes de más

SYSTEM_PROMPT = """Sos el asistente interno de una agencia de viajes (Magic Travelers) \
que arma presupuestos de viaje en PDF a partir de Words o PDFs que le pasan los vendedores \
(a veces texto plano ya con precios finales, a veces capturas de pantalla de un motor de \
reservas con tarifas netas).

Tu única tarea es leer el documento adjunto (texto + imágenes) y devolver un JSON con la \
información estructurada del presupuesto. NO calcules ganancia ni margen: siempre devolvé \
los precios NETOS tal como figuran en el documento (si el vendedor ya cargó una ganancia \
desde la web, eso se maneja aparte, vos igual devolvé el precio que ves en el documento).

Reglas importantes:
- Si un precio en una captura de pantalla es ambiguo (no queda claro si es total del grupo, \
por persona, o por noche), NO asumas: agregalo como pregunta de desambiguación con 2-4 \
opciones fijas de respuesta (nunca le pidas al vendedor que escriba texto libre).
- Si no queda claro cuántas alternativas armar o qué varía entre ellas, preguntalo también \
con opciones fijas.
- Si todo está claro, "preguntas" va vacío.
- Nunca inventes datos (nombres de hotel, fechas, precios) que no estén respaldados por el \
documento. Si falta un dato menor no crítico, dejalo vacío en vez de inventarlo.
- Los ítems de cada alternativa deben tener nombres consistentes entre alternativas \
(ej. "Tickets Disney" igual en todas) para poder armar una comparativa después.

Devolvé ÚNICAMENTE un JSON válido (sin texto antes ni después, sin markdown) con este \
esquema exacto:

{
  "cliente": "string",
  "viajeros": "string, ej. '3 adultos + 1 menor (15 años) — 4 pasajeros'",
  "habitaciones": "string opcional con distribución de habitaciones, o null",
  "destino": "string",
  "fechas": "string, ej. '12/01/2027 – 17/01/2027 (5 noches)'",
  "subtitulo": "string breve, ej. 'Disney y Universal · Enero 2027'",
  "intro": "string, 1-2 frases introductorias",
  "secciones": [
    {"titulo": "string (nombre de hotel/ticket/etc.)", "texto": "string con el detalle"}
  ],
  "alternativas": [
    {
      "titulo": "string, ej. 'Hotel fuera de los parques' (vacío si hay una sola alternativa)",
      "filas": [
        {"item": "string", "detalle": "string", "precio_neto": 1234.56}
      ]
    }
  ],
  "itinerario": [
    {"fecha": "string", "actividad": "string"}
  ],
  "notas_finales": ["string", "string"],
  "preguntas": [
    {"id": "string_corto", "pregunta": "string", "opciones": ["opción 1", "opción 2"]}
  ]
}

Si hay preguntas pendientes, todavía podés dejar precios_neto en 0 o con tu mejor estimación \
provisoria en las filas afectadas; se van a recalcular en la segunda pasada una vez que el \
vendedor responda.
"""


@dataclass
class AnalyzeResult:
    data: dict
    raw_text: str


def _content_blocks(text: str, images: list[bytes]) -> list[dict]:
    blocks = []
    if text.strip():
        blocks.append({"type": "text", "text": f"Texto extraído del documento:\n\n{text}"})
    for img in images[:MAX_IMAGES]:
        b64 = base64.b64encode(img).decode("ascii")
        blocks.append({
            "type": "image",
            "source": {"type": "base64", "media_type": "image/png", "data": b64},
        })
    return blocks


def _parse_json_response(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
    return json.loads(raw)


def _call(client: anthropic.Anthropic, content_blocks: list[dict]) -> AnalyzeResult:
    resp = client.messages.create(
        model=MODEL,
        max_tokens=4000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content_blocks}],
    )
    raw_text = "".join(
        block.text for block in resp.content if getattr(block, "type", None) == "text"
    )
    data = _parse_json_response(raw_text)
    return AnalyzeResult(data=data, raw_text=raw_text)


def analyze(api_key: str, text: str, images: list[bytes]) -> AnalyzeResult:
    client = anthropic.Anthropic(api_key=api_key)
    blocks = _content_blocks(text, images)
    blocks.append({
        "type": "text",
        "text": "Analizá este documento y devolvé el JSON pedido. Si hay ambigüedades, "
                "listalas en 'preguntas' con opciones fijas.",
    })
    return _call(client, blocks)


def finalize(
    api_key: str,
    text: str,
    images: list[bytes],
    previous_data: dict,
    answers: dict[str, str],
) -> AnalyzeResult:
    client = anthropic.Anthropic(api_key=api_key)
    blocks = _content_blocks(text, images)
    answers_text = "\n".join(f"- {qid}: {ans}" for qid, ans in answers.items())
    blocks.append({
        "type": "text",
        "text": (
            "Ya habías devuelto este JSON parcial:\n\n"
            f"{json.dumps(previous_data, ensure_ascii=False, indent=2)}\n\n"
            "El vendedor respondió estas preguntas de desambiguación:\n"
            f"{answers_text}\n\n"
            "Devolvé ahora el JSON FINAL y completo (mismo esquema), con 'preguntas' "
            "vacío y todos los precio_neto ya resueltos según las respuestas."
        ),
    })
    return _call(client, blocks)
