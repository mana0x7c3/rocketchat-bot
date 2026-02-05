# Rocket.Chat LLM Bot

Bot en Python para Rocket.Chat con dos capacidades:

1. **Responder preguntas usando un LLM (OpenAI)** cuando el usuario le escribe por mensaje directo.
2. **Responder en canales** cuando mencionan al bot (por ejemplo, `@bot.user`).
3. **Leer y resumir un canal por fecha** con el comando `resumen`.

## Requisitos

- Python 3.10+
- Un usuario bot en Rocket.Chat
- API Key de OpenAI

## Configuración

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Variables de entorno:

```bash
export ROCKETCHAT_URL="https://tu-servidor-rocketchat"
export ROCKETCHAT_USER="bot.user"
export ROCKETCHAT_PASSWORD="tu_password"
export OPENAI_API_KEY="sk-..."
export OPENAI_MODEL="gpt-4o-mini"   # opcional
export BOT_POLL_INTERVAL="8"         # opcional, segundos
export OPENAI_MAX_RETRIES="3"        # opcional
export OPENAI_RETRY_BASE_SECONDS="1.5"  # opcional
```

## Uso

Ejecuta el bot:

```bash
python bot.py
```

### Modo preguntas (DM y menciones en canales)

- **DM**: envía un mensaje directo al bot.
- **Canales**: menciona al bot (`@<usuario_del_bot>`) en un canal donde esté agregado.

Cualquier texto que no sea comando `resumen` será tratado como una pregunta y respondido por el LLM.

### Modo resumen de canal

Envíale por DM este comando:

```text
resumen #general 2026-02-05
```

Formato: `resumen #<canal> <YYYY-MM-DD>`

El bot buscará mensajes de ese canal para ese día (UTC) y devolverá un resumen con:

- temas principales,
- decisiones,
- pendientes,
- riesgos.

## Notas

- El bot procesa DMs y canales con polling (`im.list`/`im.history` y `channels.list.joined`/`channels.history`).
- Al iniciar, solo responde mensajes nuevos desde el momento de conexión (no recorre histórico completo).
- Si OpenAI responde 429/5xx, el bot hace reintentos con backoff exponencial y responde un mensaje de fallback si se agotan los intentos.
- Si quieres leer canales privados, habría que ampliar el cliente para usar `groups.info`/`groups.history`.
