# AI Newsletter MVP

Newsletter semanal automatizada sobre tendencias en inteligencia artificial, escrita en español (~3 minutos de lectura) con el SDK oficial actual de Gemini (`google-genai`), rigor factual garantizado y costo cercano a **$0** usando capas gratuitas (Google AI Studio + Gmail SMTP + GitHub Actions).

## Cómo funciona

1. **Ingesta (`fetcher.py`)**: lee fuentes RSS/Atom confiables definidas en `config/sources.yaml`, filtra artículos recientes (por defecto los últimos 7 días) y descarta URLs ya enviadas.
2. **Deduplicación (`storage.py`)**: normaliza enlaces (eliminando parámetros `utm_*` y similares) y consulta `data/history.json`.
3. **Curaduría con rigor factual (`curator.py`)**: envía el catálogo numerado (`A1`, `A2`, ...) a Gemini usando *Structured Outputs* (Pydantic). Gemini nunca genera URLs; solo referencia los IDs reales y el código resuelve y valida los enlaces originales.
4. **Renderizado (`renderer.py`)**: genera HTML limpio con CSS inline (`templates/newsletter.html.j2`) legible en Gmail móvil y escritorio, más una versión en texto plano.
5. **Entrega desacoplada (`delivery/`)**: implementa la interfaz `DeliveryChannel` (`preview`, `gmail_smtp` y un punto de extensión listo para `beehiiv`).

---

## 1. Prueba local segura (sin enviar correos ni alterar historial)

### Requisitos
- Python 3.11 o superior.
- Una clave gratuita de Gemini API desde [Google AI Studio](https://aistudio.google.com/apikey).

### Instalación

```powershell
# Crear y activar entorno virtual (Windows PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Instalar dependencias y el paquete en modo editable
pip install -r requirements.txt
pip install --no-deps -e .
```

### Configurar variables locales

Copia `.env.example` a `.env` (`.env` está ignorado por Git para no exponer secretos) y coloca tu `GEMINI_API_KEY`:

```powershell
Copy-Item .env.example .env
```

### Probar sin gastar cuota de Gemini (solo revisar feeds RSS)

```powershell
ai-newsletter --list-articles --days 7
```

### Generar vista previa HTML local (sin enviar correo ni tocar `data/history.json`)

```powershell
ai-newsletter --preview --open
```

Esto genera `output/preview.html` y `output/preview.txt` y abre el resultado en tu navegador. Si quieres probar con una ventana más amplia:

```powershell
ai-newsletter --preview --days 14 --open
```

---

## 2. Credenciales y secretos para automatización semanal (GitHub Actions)

### Qué credenciales necesitas

1. **`GEMINI_API_KEY`**
   - Créala gratis en [Google AI Studio → API Keys](https://aistudio.google.com/apikey).
2. **`GMAIL_USER`**
   - Tu dirección de Gmail (ejemplo: `tu_correo@gmail.com`).
3. **`GMAIL_APP_PASSWORD`** *(Contraseña de aplicación, NO tu contraseña normal de Google)*
   - Activa la **Verificación en dos pasos** en tu cuenta de Google.
   - Ve a [Google Account → Contraseñas de aplicaciones](https://myaccount.google.com/apppasswords).
   - Crea una contraseña nueva (por ejemplo, llamada `AI Newsletter`) y copia los 16 caracteres generados.
4. **`RECIPIENT_EMAIL`**
   - Correo de destino donde recibirás la newsletter (puede ser el mismo que `GMAIL_USER`).

### Configurar en GitHub

1. Sube este proyecto a un repositorio **privado o público** en GitHub (nunca subas el archivo `.env`).
2. En tu repositorio, ve a **Settings → Secrets and variables → Actions → Secrets** y crea estos 4 *Repository secrets*:
   - `GEMINI_API_KEY`
   - `GMAIL_USER`
   - `GMAIL_APP_PASSWORD`
   - `RECIPIENT_EMAIL`
3. *(Opcional)* En la pestaña **Variables**, puedes personalizar sin tocar código:
   - `GEMINI_MODEL` (por defecto `gemini-3.5-flash-lite`)
   - `NEWSLETTER_TITLE` (por defecto `Radar Semanal de IA`)
   - `SENDER_NAME` (por defecto `Radar Semanal IA`)
   - `LOOKBACK_DAYS` (por defecto `7`)
   - `DELIVERY_CHANNEL` (por defecto `gmail_smtp`)
4. Verifica permisos en **Settings → Actions → General → Workflow permissions**: debe estar habilitado **Read and write permissions** para que el workflow pueda actualizar `data/history.json` después de cada envío real.
5. Para hacer tu primera prueba desde GitHub:
   - Ve a la pestaña **Actions → Weekly AI Newsletter → Run workflow**.
   - Elige `mode: preview` (subirá el HTML como *artifact* sin enviar correo) o `mode: send` para probar el envío real a tu Gmail.

### Horario automático

El workflow `.github/workflows/weekly_newsletter.yml` corre por defecto todos los **lunes a las 12:00 UTC (7:00 a. m. hora Colombia / UTC-5)**. Puedes cambiar la expresión `cron` en ese archivo según tu horario preferido.

---

## 3. Editar fuentes de IA

Abre `config/sources.yaml` para:
- Agregar cualquier blog, laboratorio o newsletter con feed RSS/Atom.
- Desactivar temporalmente una fuente cambiando `enabled: false`.
- Ajustar `max_items` para limitar cuántos artículos aporta cada fuente por semana.

---

## 4. Migración futura a Beehiiv (u otra plataforma)

El envío está aislado detrás de `DeliveryChannel` (`src/newsletter/delivery/base.py`). Cuando quieras publicar en **Beehiiv**:

1. Completa la llamada HTTP en `src/newsletter/delivery/beehiiv.py` (endpoint de posts de Beehiiv v2).
2. Agrega `BEEHIIV_API_KEY` y `BEEHIIV_PUBLICATION_ID` en GitHub Secrets.
3. Cambia la variable `DELIVERY_CHANNEL` a `beehiiv`.

No necesitas modificar la ingesta, el historial, el prompt de Gemini ni la plantilla HTML.

---

## Tests

```powershell
pytest
```
