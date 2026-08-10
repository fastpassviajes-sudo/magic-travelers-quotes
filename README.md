# Presupuestos Magic Travelers — app web

App interna (Streamlit) para que cualquier vendedor suba el Word/PDF de una
cotización y genere el PDF final con la estética de Magic Travelers, sin
necesitar a Claude en el chat.

## Qué hace

1. El vendedor sube el Word o PDF de la cotización (capturas del motor de
   reservas, o texto ya armado).
2. Marca si hay que sumarle ganancia y, si corresponde, carga el porcentaje.
3. Si algo es ambiguo (ej. "¿el precio es total o por persona?"), la app
   pregunta con **opciones fijas** (radio buttons) — nunca texto libre, para
   controlar el costo de la API.
4. Muestra un resumen editable (nombre, fechas, ítems, precios netos) para
   corregir cualquier cosa antes de generar.
5. Genera el PDF con la plantilla real de fondo y lo descarga.

## Estructura del proyecto

```
magic-travelers-quotes/
├── app.py              # UI de Streamlit (todo el flujo)
├── extractor.py        # Lee texto e imágenes del Word/PDF subido
├── claude_client.py     # Llamadas a la API de Claude (2 pasos: analizar + finalizar)
├── pdf_builder.py       # Arma el PDF final con reportlab sobre la plantilla
├── requirements.txt
└── assets/
    ├── plantilla.png    # Fondo de página (blobs violeta/dorado + logo)
    └── logos/            # Logos de los proveedores (Ticketland, TKT, Personal Tours, Interlude)
```

## Cómo publicarlo (gratis, con Streamlit Community Cloud)

1. **Creá un repositorio en GitHub** (puede ser privado) y subí esta carpeta
   completa (`magic-travelers-quotes/`) tal cual está.
   - Si no usás git desde la terminal, en github.com podés crear el repo
     vacío y arrastrar todos los archivos/carpetas desde "Add file → Upload
     files" (mantené la carpeta `assets/` con su estructura).

2. **Conseguí una API key de Anthropic** (si no tenés):
   - Entrá a console.anthropic.com → creá una cuenta/organización →
     "API Keys" → "Create Key".
   - Cargá algo de crédito (Billing). El costo por presupuesto generado es
     bajo (cada análisis manda el documento + eventualmente una segunda
     llamada si hubo preguntas de desambiguación).

3. **Publicá en Streamlit Community Cloud**:
   - Entrá a share.streamlit.io con tu cuenta de GitHub.
   - "New app" → elegí el repositorio y la rama.
   - "Main file path": `app.py`.
   - Antes de darle a Deploy (o después, desde Settings → Secrets), agregá
     el secret:
     ```
     ANTHROPIC_API_KEY = "sk-ant-..."
     ```
   - Deploy. En un par de minutos te da un link público del tipo
     `https://tu-app.streamlit.app` — ese es el que le compartís al equipo.

4. **Actualizaciones futuras**: cualquier cambio que subas al repo de
   GitHub se redeploya solo en Streamlit Cloud.

## Notas

- El modelo de Claude usado se puede ajustar con la variable de entorno
  `CLAUDE_MODEL` (por defecto `claude-sonnet-4-5`). Se configura como otro
  secret en Streamlit Cloud si querés cambiarlo.
- La plantilla (`assets/plantilla.png`) y los logos son fijos: si algún día
  cambian de diseño, alcanza con reemplazar esos archivos en `assets/` y
  redeployar.
- Los precios que devuelve la IA son siempre **netos**; el cálculo de la
  ganancia (según lo que tilde el vendedor en la web) lo hace el código en
  `pdf_builder.py`, no la IA — así el número final siempre es matemáticamente
  exacto.
- Si un documento es muy raro y el resumen editable no alcanza para
  corregirlo bien, siempre queda la opción de seguir pidiéndolo acá, en el
  chat, como veníamos haciendo.
