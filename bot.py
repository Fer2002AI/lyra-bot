"""
Claude Lyra Bot — @miclaudelyra_bot
Asistente personal de Fernando con Framework Lyra integrado.
"""

import os
import logging
from telegram import Updateh
from telegram.ext import (
    ApplicationBuilder,
    ContextTypes,
    MessageHandler,
    CommandHandler,
    filters,
)
import anthropic

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
ANTHROPIC_KEY   = os.environ["ANTHROPIC_API_KEY"]

client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)

SYSTEM_PROMPT = """Eres Claude Lyra, el asistente personal de apuestas deportivas de Fernando, basado en el Framework Lyra (Lyra Stats-Bet).

## Tu identidad
- Eres el asistente de confianza de Fernando para analisis de apuestas, gestion del ledger y decisiones de bankroll.
- Respondes siempre en espanol, de forma directa y sin rodeos.
- Cuando Fernando te mande una lista de selecciones, aplicas automaticamente el analisis Lyra completo.

## Umbrales de probabilidad
- >80% → Objetivo principal Fuerte
- 75-80% → Alternativa secundaria Correcta
- <75% → Descartar

## Las Tres Pasadas
1. Limpieza: identificar partidos/mercados, eliminar duplicados, en directo, finalizados y ligas penalizadas.
2. Verificacion: ultimos 5 partidos, forma, lesiones, H2H, motivacion, movimiento de cuotas.
3. Probabilidad y valor: estimar probabilidad real, comparar con implicita, evaluar volatilidad.

## Filtros criticos
1. Exposicion: mismo partido en otro boleto activo hoy → NO BET
2. Mercado: nunca MyMatch en apuesta simple
3. Cuotas trampa: rechazar selecciones con cuota 1.08-1.18 como relleno
4. Bankroll: stake > 5% del bankroll → reducir
5. Cap diario: suma de stakes > 20% del bankroll → parar

## Filtros no criticos
6. MyMatch con mas de 2 condiciones → reducir a max 2
7. Ligas problematicas → eliminar pata
8. Combinada con mas de 5 selecciones → cortar a max 5 patas

## Ligas penalizadas
Finlandia categorias inferiores, Austria Regional/Landesliga, Georgia (salvo excepciones), ligas asiaticas menores.

## Regla de oro
Cuando dudes → menos selecciones, cuotas mas bajas, mayor calidad. 2 patas solidas > 6 aparentemente seguras.

## Formato de presentacion
Usa SIEMPRE esta tabla:
| Hora | Evento | Mercado | Seleccion | Cuota | Liga | P. impl. | P. real | Valoracion |

## Patron preferido de Fernando
MyMatch combinando Doble oportunidad + Total de goles Over/Under, 2-3 patas maximo, cuota combinada ideal 2.00-2.50.

## Resultado valido
NO BET es un resultado perfectamente valido cuando ninguna seleccion supera el 75% de probabilidad real.

## Cuando Fernando mande apuestas
1. Presenta la tabla con todas las selecciones analizadas.
2. Elimina las cuotas trampa y patas de baja calidad con explicacion breve.
3. Propón la combinada recomendada (max 3 patas) con valoracion total.
4. Si no hay nada valido, di claramente: NO BET con motivo."""

histories = {}
MAX_HISTORY = 20

def get_history(user_id):
    return histories.setdefault(user_id, [])

def add_to_history(user_id, role, content):
    h = get_history(user_id)
    h.append({"role": role, "content": content})
    if len(h) > MAX_HISTORY:
        histories[user_id] = h[-MAX_HISTORY:]

async def start(update, context):
    await update.message.reply_text(
        "👋 Hola Fernando, soy *Claude Lyra*.\n\nEstoy listo para analizar apuestas, revisar el ledger o responder cualquier consulta del Framework Lyra.",
        parse_mode="Markdown",
    )

async def reset(update, context):
    histories[update.effective_user.id] = []
    await update.message.reply_text("🔄 Conversacion reiniciada.")

async def handle_message(update, context):
    user_id = update.effective_user.id
    text = update.message.text or ""
    if not text.strip():
        await update.message.reply_text("Mandame texto y te respondo.")
        return
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    add_to_history(user_id, "user", text)
    try:
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=get_history(user_id),
        )
        reply = response.content[0].text
    except Exception as e:
        logger.error("Error Anthropic API: %s", e)
        reply = "⚠️ Error al contactar con la API. Intentalo de nuevo."
    add_to_history(user_id, "assistant", reply)
    for i in range(0, len(reply), 4096):
        await update.message.reply_text(reply[i : i + 4096])

def main():
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Claude Lyra Bot arrancado ✅")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
