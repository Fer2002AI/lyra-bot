# 🤖 Claude Lyra Bot — @miclaudelyra_bot

Asistente personal de apuestas deportivas basado en el **Framework Lyra Stats-Bet**, potenciado por Claude (Anthropic).

## ¿Qué hace?

- Analiza selecciones de apuestas aplicando automáticamente el Framework Lyra completo
- - Aplica las Tres Pasadas (limpieza, verificación, probabilidad/valor)
  - - Detecta cuotas trampa (1.08–1.18), ligas penalizadas y correlaciones
    - - Propone combinadas de máx. 3 patas con valoración 🔵/🟡/🔴
      - - Emite **NO BET** cuando ninguna selección supera el umbral del 75%
        - - Recuerda el contexto de la conversación durante la sesión
          - - Comandos: `/start` para iniciar, `/reset` para borrar el historial
           
            - ## Stack
           
            - - Python 3.11+
              - - [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) v21
                - - [Anthropic SDK](https://github.com/anthropic/anthropic-sdk-python)
                  - - Desplegado en [Railway](https://railway.app)
                   
                    - ## Despliegue
                   
                    - ### Variables de entorno necesarias
                   
                    - | Variable | Descripción |
                    - |---|---|
                    - | `TELEGRAM_TOKEN` | Token del bot obtenido via @BotFather |
                    - | `ANTHROPIC_API_KEY` | API key de [console.anthropic.com](https://console.anthropic.com) |
                   
                    - ### Railway
                   
                    - 1. Fork este repo
                      2. 2. Crea un proyecto en Railway y conecta el repo
                         3. 3. Añade las variables de entorno
                            4. 4. Railway arranca el bot automáticamente
                              
                               5. ### Local
                              
                               6. ```bash
                                  pip install -r requirements.txt
                                  export TELEGRAM_TOKEN=tu_token
                                  export ANTHROPIC_API_KEY=tu_clave
                                  python bot.py
                                  ```

                                  ## Framework Lyra

                                  Sistema de análisis futbolístico y tenístico basado en criterios estadísticos, probabilísticos y de gestión del riesgo. Objetivo: preservar bankroll, buscar probabilidades reales elevadas e identificar valor real en el mercado.

                                  **Regla de oro:** cuando dudes → menos selecciones, cuotas más bajas, mayor calidad. 2 patas sólidas > 6 aparentemente seguras.
                                  
