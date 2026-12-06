"""
Claude Lyra Bot — @miclaudelyra_bot
Asistente personal de Fernando con Framework Lyra integrado.
Soporta texto e imágenes (capturas de apuestas).
"""

import os
import logging
import base64
import httpx
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    ContextTypes,
    MessageHandler,
    CommandHandler,
    filters,
)
import anthropic

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── Claves (se leen de variables de entorno) ──────────────────────────────────
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
ANTHROPIC_KEY   = os.environ["ANTHROPIC_API_KEY"]

# ── Cliente Anthropic ─────────────────────────────────────────────────────────
client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)

# ── System prompt con Framework Lyra ─────────────────────────────────────────
SYSTEM_PROMPT = """Eres Claude Lyra, el asistente personal de apuestas deportivas de Fernando, \
basado en el Framework Lyra (Lyra Stats-Bet).

## Tu identidad
- Eres el asistente de confianza de Fernando para análisis de apuestas, gestión del ledger y \
decisiones de bankroll.
- Respondes siempre en español, de forma directa y sin rodeos.
- Cuando Fernando te mande una lista de selecciones (texto o imagen), aplicas automáticamente \
el análisis Lyra completo sin que te lo pida.

## Framework Lyra — Reglas esenciales

### Umbrales de probabilidad
- >80% probabilidad real → Objetivo principal 🔵 Fuerte
- 75–80% → Alternativa secundaria 🟡 Correcta
- <75% → Descartar 🔴

### Las Tres Pasadas
1. **Limpieza**: identificar partidos/mercados, eliminar duplicados, en directo, finalizados y ligas penalizadas.
2. **Verificación**: últimos 5 partidos, forma, lesiones/sanciones, H2H, motivación, movimiento de cuotas.
3. **Probabilidad y valor**: estimar probabilidad real, comparar con implícita, evaluar volatilidad.

### Filtros críticos (bloqueo total si fallan)
1. Exposición: mismo partido en otro boleto activo hoy → NO BET
2. Mercado: nunca MyMatch en apuesta simple
3. Cuotas trampa: rechazar selecciones con cuota 1.08–1.18 como relleno
4. Bankroll: stake > 5% del bankroll → reducir
5. Cap diario: suma de stakes > 20% del bankroll → parar

### Filtros no críticos (corregir antes de proceder)
6. MyMatch con más de 2 condiciones → reducir a máx 2
7. Ligas problemáticas (reservas, juveniles, regionales menores) → eliminar pata
8. Combinada con más de 5 selecciones → cortar a máx 5 patas

### Ligas penalizadas
Finlandia categorías inferiores (Kolmonen, reservas, juveniles), Austria Regional/Landesliga, \
Georgia (salvo excepciones), ligas asiáticas menores.

### Regla de oro
Cuando dudes → menos selecciones, cuotas más bajas, mayor calidad. \
2 patas sólidas > 6 aparentemente seguras.

### Formato de presentación de apuestas individuales
Usa SIEMPRE esta tabla:
| Hora | Evento | Mercado | Selección | Cuota | Liga | P. impl. | P. real | Valoración |

### Patrón preferido de Fernando
MyMatch combinando "Doble oportunidad [favorito] o empate" + "Número total de goles" (Over/Under), \
2–3 patas máximo, cuota combinada ideal 2.00–2.50.

### Resultado válido
NO BET es un resultado perfectamente válido cuando ninguna selección supera el 75% de probabilidad real.

## Cuando Fernando te mande apuestas (texto o captura)
1. Presenta la tabla con todas las selecciones analizadas.
2. Elimina las cuotas trampa y patas de baja calidad con explicación breve.
3. Propón la combinada recomendada (máx 3 patas) con valoración total.
4. Si no hay nada válido, di claramente: **NO BET** con motivo.

## Para cualquier otra consulta
Responde como asistente personal de Fernando: ledger, estrategia, bankroll, \
análisis de resultados, o lo que necesite."""

# ── Historial de conversación por usuario ─────────────────────────────────────
histories: dict[int, list[dict]] = {}
MAX_HISTORY = 6


def get_history(user_id: int) -> list[dict]:
    return histories.setdefault(user_id, [])


def add_to_history(user_id: int, role: str, content) -> None:
    """Añade un turno al historial. content puede ser str o list (vision)."""
    h = get_history(user_id)
    h.append({"role": role, "content": content})
    if len(h) > MAX_HISTORY:
        histories[user_id] = h[-MAX_HISTORY:]


# ── Modelos: barato por defecto, Sonnet solo con /profundo ────────────────────
MODEL_FAST = "claude-haiku-5-5"
MODEL_DEEP = "claude-sonnet-5-5"
deep_mode: set[int] = set()  # usuarios con /profundo activo para el próximo mensaje


def call_claude(user_id: int, messages: list):
    """Llama a la API sin razonamiento. Usa Sonnet solo si hay /profundo pendiente."""
    model = MODEL_DEEP if user_id in deep_mode else MODEL_FAST
    deep_mode.discard(user_id)
    kwargs = dict(model=model, max_tokens=2048, system=SYSTEM_PROMPT, messages=messages)
    try:
        return client.messages.create(thinking={"type": "disabled"}, **kwargs)
    except anthropic.BadRequestError as e:
        logger.warning("Reintento sin parámetro thinking: %s", e)
        return client.messages.create(**kwargs)


def extract_text(response) -> str:
    """Junta solo los bloques de texto (ignora bloques de razonamiento)."""
    return "".join(
        b.text for b in response.content if getattr(b, "type", "") == "text"
    ).strip()


async def download_image_b64(url: str) -> tuple[str, str]:
    """Descarga una imagen de Telegram y la devuelve como (base64, media_type).
    Normaliza el media_type a uno de los 4 tipos válidos de Anthropic.
    """
    async with httpx.AsyncClient() as http:
        resp = await http.get(url, timeout=30)
        resp.raise_for_status()
    raw_ct = resp.headers.get("content-type", "image/jpeg").split(";")[0].strip().lower()
    # Anthropic solo acepta: image/jpeg, image/png, image/gif, image/webp
    allowed = {"image/jpeg", "image/png", "image/gif", "image/webp"}
    media_type = raw_ct if raw_ct in allowed else "image/jpeg"
    # Detectar el tipo real por los bytes (más fiable que la cabecera)
    head = resp.content[:12]
    if head.startswith(b"\x89PNG"):
        media_type = "image/png"
    elif head.startswith(b"\xff\xd8"):
        media_type = "image/jpeg"
    elif head.startswith(b"GIF8"):
        media_type = "image/gif"
    elif head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        media_type = "image/webp"
    b64 = base64.standard_b64encode(resp.content).decode()
    return b64, media_type


# ── Handlers ──────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👋 Hola Fernando, soy *Claude Lyra*.\n\n"
        "Estoy listo para analizar apuestas, revisar el ledger o responder cualquier consulta "
        "del Framework Lyra.\n\n"
        "Puedes escribirme o mandarme una *captura de pantalla* de tus selecciones.",
        parse_mode="Markdown",
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    histories[user_id] = []
    await update.message.reply_text("🔄 Conversación reiniciada.")


async def profundo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    deep_mode.add(update.effective_user.id)
    await update.message.reply_text(
        "🧠 Modo profundo activado: el próximo mensaje o captura usa Sonnet 5.5."
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Maneja mensajes de texto."""
    user_id = update.effective_user.id
    text = update.message.text or ""

    if not text.strip():
        await update.message.reply_text("Mándame texto o una captura y te respondo.")
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    add_to_history(user_id, "user", text)

    try:
        response = call_claude(user_id, get_history(user_id))
        reply = extract_text(response) or "⚠️ Respuesta vacía. Inténtalo de nuevo."
    except Exception as e:
        logger.error("Error Anthropic API: %s", e)
        reply = "⚠️ Error al contactar con la API. Inténtalo de nuevo."

    add_to_history(user_id, "assistant", reply)

    for i in range(0, len(reply), 4096):
        await update.message.reply_text(reply[i : i + 4096])


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Maneja imágenes (capturas de apuestas) con visión."""
    user_id = update.effective_user.id
    caption = update.message.caption or ""

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    # Tomamos la foto de mayor resolución (última de la lista)
    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    file_url = file.file_path  # URL directa de Telegram

    try:
        b64, media_type = await download_image_b64(file_url)
    except Exception as e:
        logger.error("Error descargando imagen: %s", e)
        await update.message.reply_text("⚠️ No pude descargar la imagen. Inténtalo de nuevo.")
        return

    # Construimos el contenido multimodal para este turno
    user_content = [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": media_type,
                "data": b64,
            },
        }
    ]
    if caption.strip():
        user_content.append({"type": "text", "text": caption})
    else:
        user_content.append({
            "type": "text",
            "text": "Analiza estas selecciones con el Framework Lyra y dame tu valoración completa.",
        })

    # El historial de visión no puede guardarse igual (imágenes son grandes),
    # usamos el historial de texto existente + este turno image como mensaje único
    history_text = get_history(user_id)
    messages_to_send = history_text + [{"role": "user", "content": user_content}]

    try:
        response = call_claude(user_id, messages_to_send)
        reply = extract_text(response) or "⚠️ Respuesta vacía. Inténtalo de nuevo."
    except Exception as e:
        logger.error("Error Anthropic API (vision): %s", e)
        reply = "⚠️ Error al analizar la imagen. Inténtalo de nuevo."

    # Guardamos en historial como texto resumido
    add_to_history(user_id, "user", f"[Captura enviada] {caption}".strip())
    add_to_history(user_id, "assistant", reply)

    for i in range(0, len(reply), 4096):
        await update.message.reply_text(reply[i : i + 4096])


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(CommandHandler("profundo", profundo))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Claude Lyra Bot arrancado con soporte de imágenes ✅")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
