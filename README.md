# TH CV Assistant

Asistente conversacional que ayuda a consultores de Talent Hackers a normalizar información de candidatos, generar CVs en Markdown, permitir edición humana y exportar versiones en PDF con estilo consistente.

## Características clave
- Ingesta de múltiples fuentes (CV previo, export de LinkedIn, transcripciones Noota y notas libres).
- Normalización hacia un esquema JSON unificado por candidato.
- Extracción híbrida (preprocesado determinista + LLM) con trazabilidad, confianza y provenance por campo.
- Plantillas Markdown (clásica, moderna y concisa) renderizadas con Jinja2.
- Edición manual del Markdown antes de exportar a PDF (WeasyPrint por defecto, Pandoc opcional).
- Versionado automático de cada entrega (Markdown, PDF, metadatos y fuentes originales).
- Métricas de uso y ahorro de tiempo registradas en SQLite con SQLAlchemy.
- Interfaz conversacional en Streamlit con chat contextual y panel de métricas.

## Requisitos
- Python 3.10+
- Dependencias Python listadas en `requirements.txt`.
- Dependencias de sistema para WeasyPrint (GTK, Pango, Cairo) o Pandoc si se usa `PDF_ENGINE=pandoc`.

## Configuración
1. Clona el repositorio y crea un entorno virtual:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. Instala dependencias:
   ```bash
   pip install -r requirements.txt
   ```
3. Copia `.env.example` a `.env` y actualiza los valores:
   ```bash
   cp .env.example .env
   ```

### Variables de entorno
- `OPENAI_API_KEY`: clave para el proveedor LLM compatible con la API de OpenAI.
- `LLM_MODEL`: modelo a utilizar (por defecto `gpt-4o-mini`).
- `STORAGE_BACKEND`: `local` (por defecto) o `s3`.
- `LOCAL_STORAGE_PATH`: carpeta donde versionar CVs generados (`./_repo`).
- `S3_BUCKET_NAME`, `S3_PREFIX`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`: credenciales y rutas para almacenamiento en S3 (opcional).
- `PDF_ENGINE`: `weasyprint` por defecto, `pandoc` si ya tienes pandoc instalado.
- `ORG_NAME`: nombre de la organización mostrado en la UI.
- `BASELINE_MANUAL_MINUTES`: minutos estimados de trabajo manual para calcular ahorro.
- `METRICS_DB_PATH` (opcional): ruta al fichero SQLite de métricas (por defecto `./metrics.db`).

## Ejecución
```bash
streamlit run src/app.py
```

## Flujo de trabajo en la aplicación
1. Inicia sesión con tu email corporativo (placeholder de autenticación).
2. Crea o selecciona un candidato desde la barra lateral.
3. Sube fuentes (CV, export de LinkedIn, notas, transcripciones). Se extrae texto automáticamente.
4. Usa el chat y los botones rápidos para generar el perfil preliminar y refinar summary/logros.
5. Revisa el JSON normalizado y edita el Markdown resultante.
6. Renderiza el PDF; el sistema versiona Markdown, PDF, metadatos y fuentes en el backend configurado.
7. Consulta el panel de métricas para ver CVs generados y tiempo ahorrado.

## Ways of Working
- **Trazabilidad:** cada iteración guarda el JSON del perfil, el Markdown final, el PDF y las fuentes originales junto con metadatos del proceso.
- **Versionado:** los artefactos se almacenan con timestamp en `_repo/AAAA/MM/DD/<consultor>/<slug_candidato>/`.
- **Registro de ahorro:** se calcula automáticamente frente al baseline manual configurable.
- **Buenas prácticas:** no inventar datos (usar `TODO`), revisar y editar el Markdown antes del PDF, subir siempre las fuentes utilizadas y bloquear campos críticos cuando no deban sobreescribirse.
- **Comparativa de fuentes:** la UI muestra diffs por campo y permite entender qué fuente alimentó cada dato junto con su nivel de confianza.
- **Privacidad:** se almacenan hashes en métricas para evitar datos sensibles; no introducir información sin consentimiento explícito del candidato.

## Motor PDF
- Por defecto se usa WeasyPrint. Asegúrate de instalar sus dependencias:
  - **macOS:** `brew install pygobject3 cairo pango gdk-pixbuf libffi`
  - **Debian/Ubuntu:** `sudo apt install libpango-1.0-0 libcairo2 libffi-dev libgdk-pixbuf2.0-0`
- Para utilizar Pandoc, instala `pandoc` en tu sistema y cambia `PDF_ENGINE=pandoc` en `.env`.

## Tests
Ejecuta los tests con:
```bash
pytest
```
La prueba de export a PDF se omite automáticamente si WeasyPrint no está disponible.

## Extensiones futuras
- Integración SSO corporativa y autorización granular.
- Migración de métricas a PostgreSQL.
- Adaptadores de almacenamiento para GCS / Azure Blob.
- Orquestación de trabajos LLM mediante colas asincrónicas.
- Asistentes especializados por vertical o idioma.

## Privacidad y seguridad
- Evita subir datos sensibles a entornos no aprobados.
- Los registros de métricas usan hashes para proteger la identidad de consultores y candidatos.
- Asegúrate de eliminar artefactos locales sensibles cuando se complete el trabajo.
