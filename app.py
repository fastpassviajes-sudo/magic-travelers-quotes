"""
Generador de presupuestos Magic Travelers — app interna para vendedores.

Flujo:
1) Subís el Word/PDF de la cotización (capturas del motor de reservas o
   texto ya armado).
2) Marcás si hay que sumarle ganancia y, si corresponde, el %.
3) Si el documento tiene algo ambiguo, la app te pregunta con opciones fijas
   (nunca texto libre, para no gastar de más en la API).
4) Revisás/editás el resumen antes de generar.
5) Generás y descargás el PDF con la estética de siempre.
"""
import streamlit as st

import claude_client
import extractor
import pdf_builder

st.set_page_config(page_title="Presupuestos Magic Travelers", page_icon="🧳", layout="centered")

DEFAULTS = {
    "stage": "upload",       # upload -> questions -> review -> done
    "extracted_text": "",
    "extracted_images": [],
    "data": None,            # último JSON devuelto por Claude
    "answers": {},
    "margin_enabled": False,
    "margin_pct": 10.0,
    "pdf_bytes": None,
}
for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v


def get_api_key() -> str | None:
    try:
        if "ANTHROPIC_API_KEY" in st.secrets:
            return st.secrets["ANTHROPIC_API_KEY"]
    except Exception:
        pass  # no hay secrets.toml (normal en desarrollo local)
    return st.session_state.get("manual_api_key") or None


def reset_all():
    for k, v in DEFAULTS.items():
        st.session_state[k] = v


st.title("🧳 Presupuestos Magic Travelers")
st.caption("Subí la cotización del proveedor y generá el PDF con el formato de siempre.")

def _has_secret_api_key() -> bool:
    try:
        return "ANTHROPIC_API_KEY" in st.secrets
    except Exception:
        return False


with st.sidebar:
    st.subheader("Configuración")
    if not _has_secret_api_key():
        st.text_input(
            "API key de Anthropic", type="password", key="manual_api_key",
            help="Para producción, cargala como secret ANTHROPIC_API_KEY en "
                 "Streamlit Cloud en vez de pegarla acá.",
        )
    if st.button("↺ Empezar de nuevo"):
        reset_all()
        st.rerun()

api_key = get_api_key()
if not api_key:
    st.warning("Falta la API key de Anthropic. Cargala en la barra lateral.")
    st.stop()

# ---------------------------------------------------------------- Paso 1/2
if st.session_state.stage == "upload":
    uploaded = st.file_uploader("Word o PDF de la cotización", type=["docx", "pdf"])

    col1, col2 = st.columns([1, 1])
    with col1:
        st.session_state.margin_enabled = st.checkbox(
            "¿Hay que agregarle ganancia?",
            value=st.session_state.margin_enabled,
            help="Si el documento ya viene con la ganancia incluida, dejalo sin marcar.",
        )
    with col2:
        if st.session_state.margin_enabled:
            st.session_state.margin_pct = st.number_input(
                "Porcentaje de ganancia", min_value=0.0, max_value=200.0,
                value=st.session_state.margin_pct, step=1.0,
            )

    if uploaded is not None and st.button("Analizar documento", type="primary"):
        with st.spinner("Leyendo el documento…"):
            doc = extractor.extract(uploaded.getvalue(), uploaded.name)
            st.session_state.extracted_text = doc.text
            st.session_state.extracted_images = doc.images
            result = claude_client.analyze(api_key, doc.text, doc.images)
            st.session_state.data = result.data
        if st.session_state.data.get("preguntas"):
            st.session_state.stage = "questions"
        else:
            st.session_state.stage = "review"
        st.rerun()

# ---------------------------------------------------------------- Preguntas
elif st.session_state.stage == "questions":
    st.subheader("Antes de seguir, necesito confirmar unos puntos")
    preguntas = st.session_state.data.get("preguntas", [])
    respuestas = {}
    for p in preguntas:
        respuestas[p["id"]] = st.radio(p["pregunta"], p["opciones"], key=f"q_{p['id']}")

    if st.button("Continuar", type="primary"):
        with st.spinner("Terminando de armar el presupuesto…"):
            result = claude_client.finalize(
                api_key,
                st.session_state.extracted_text,
                st.session_state.extracted_images,
                st.session_state.data,
                respuestas,
            )
            st.session_state.data = result.data
            st.session_state.answers = respuestas
        st.session_state.stage = "review"
        st.rerun()

# ---------------------------------------------------------------- Revisión
elif st.session_state.stage == "review":
    st.subheader("Revisá antes de generar el PDF")
    data = st.session_state.data

    data["cliente"] = st.text_input("Cliente", data.get("cliente", ""))
    data["viajeros"] = st.text_input("Viajeros", data.get("viajeros", ""))
    data["habitaciones"] = st.text_input("Habitaciones (opcional)", data.get("habitaciones") or "")
    data["destino"] = st.text_input("Destino", data.get("destino", ""))
    data["fechas"] = st.text_input("Fechas", data.get("fechas", ""))
    data["subtitulo"] = st.text_input("Subtítulo", data.get("subtitulo", ""))
    data["intro"] = st.text_area("Intro", data.get("intro", ""), height=80)

    st.markdown("**Alternativas y precios (netos, sin ganancia)**")
    for i, alt in enumerate(data.get("alternativas", [])):
        with st.expander(f"Alternativa {i + 1} — {alt.get('titulo') or '(única)'}", expanded=True):
            alt["titulo"] = st.text_input("Título de la alternativa", alt.get("titulo", ""),
                                           key=f"alt_titulo_{i}")
            for j, fila in enumerate(alt.get("filas", [])):
                c1, c2, c3 = st.columns([2, 3, 2])
                fila["item"] = c1.text_input("Ítem", fila.get("item", ""), key=f"item_{i}_{j}")
                fila["detalle"] = c2.text_input("Detalle", fila.get("detalle", ""), key=f"det_{i}_{j}")
                fila["precio_neto"] = c3.number_input(
                    "Precio neto (USD)", value=float(fila.get("precio_neto", 0) or 0),
                    key=f"precio_{i}_{j}", step=1.0,
                )

    notas = "\n".join(data.get("notas_finales", []))
    notas = st.text_area("Notas finales (una por línea)", notas, height=100)
    data["notas_finales"] = [n.strip() for n in notas.split("\n") if n.strip()]

    st.session_state.data = data

    margin_pct = st.session_state.margin_pct if st.session_state.margin_enabled else 0.0
    st.caption(f"Ganancia a aplicar: {margin_pct:.0f}%" if margin_pct else
               "Este presupuesto se genera con los precios tal cual (sin agregar ganancia).")

    if st.button("Generar PDF", type="primary"):
        with st.spinner("Armando el PDF…"):
            pdf_bytes = pdf_builder.build_pdf(data, margin_pct)
            st.session_state.pdf_bytes = pdf_bytes
        st.session_state.stage = "done"
        st.rerun()

# ---------------------------------------------------------------- Listo
elif st.session_state.stage == "done":
    st.success("¡Presupuesto generado!")
    cliente = st.session_state.data.get("cliente", "presupuesto")
    st.download_button(
        "⬇️ Descargar PDF",
        data=st.session_state.pdf_bytes,
        file_name=f"Presupuesto_{cliente}_Magic_Travelers.pdf",
        mime="application/pdf",
        type="primary",
    )
    if st.button("Volver a revisar"):
        st.session_state.stage = "review"
        st.rerun()
    if st.button("Armar otro presupuesto"):
        reset_all()
        st.rerun()
