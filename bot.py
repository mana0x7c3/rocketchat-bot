import datetime as dt
import logging
import os
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("rocketchat-llm-bot")


def _requests_module():
    import requests

    return requests


@dataclass
class SummaryRequest:
    channel_name: str
    date: dt.date


class RocketChatClient:
    def __init__(self, base_url: str, username: str, password: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.auth_token: Optional[str] = None
        self.user_id: Optional[str] = None

    def login(self) -> None:
        response = _requests_module().post(
            f"{self.base_url}/api/v1/login",
            json={"user": self.username, "password": self.password},
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") != "success":
            raise RuntimeError(f"Login fallido en Rocket.Chat: {payload}")

        data = payload["data"]
        self.auth_token = data["authToken"]
        self.user_id = data["userId"]
        logger.info("Autenticado en Rocket.Chat como %s", self.username)

    @property
    def headers(self) -> Dict[str, str]:
        if not self.auth_token or not self.user_id:
            raise RuntimeError("No autenticado en Rocket.Chat")
        return {"X-Auth-Token": self.auth_token, "X-User-Id": self.user_id}

    def _get(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        response = _requests_module().get(
            f"{self.base_url}/api/v1/{endpoint}",
            headers=self.headers,
            params=params,
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("success") is False:
            raise RuntimeError(f"Error Rocket.Chat en {endpoint}: {payload}")
        return payload

    def _post(self, endpoint: str, body: Dict[str, Any]) -> Dict[str, Any]:
        response = _requests_module().post(
            f"{self.base_url}/api/v1/{endpoint}",
            headers=self.headers,
            json=body,
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("success") is False:
            raise RuntimeError(f"Error Rocket.Chat en {endpoint}: {payload}")
        return payload

    def list_im_rooms(self) -> List[Dict[str, Any]]:
        payload = self._get("im.list")
        return payload.get("ims", [])

    def im_history(self, room_id: str, count: int = 30) -> List[Dict[str, Any]]:
        payload = self._get("im.history", {"roomId": room_id, "count": count})
        return payload.get("messages", [])

    def post_message(self, room_id: str, text: str) -> None:
        self._post("chat.postMessage", {"roomId": room_id, "text": text})

    def channel_id_from_name(self, channel_name: str) -> str:
        payload = self._get("channels.info", {"roomName": channel_name})
        channel = payload.get("channel")
        if not channel:
            raise RuntimeError(f"No se encontró el canal #{channel_name}")
        return channel["_id"]

    def channel_messages_for_date(self, channel_id: str, date: dt.date) -> List[Dict[str, Any]]:
        oldest = dt.datetime.combine(date, dt.time.min, tzinfo=dt.timezone.utc)
        latest = dt.datetime.combine(date, dt.time.max, tzinfo=dt.timezone.utc)
        params = {
            "roomId": channel_id,
            "oldest": oldest.isoformat().replace("+00:00", "Z"),
            "latest": latest.isoformat().replace("+00:00", "Z"),
            "count": 200,
        }
        payload = self._get("channels.history", params)
        return payload.get("messages", [])

    def list_joined_channels(self) -> List[Dict[str, Any]]:
        payload = self._get("channels.list.joined")
        return payload.get("channels", [])

    def channel_history(self, room_id: str, count: int = 30) -> List[Dict[str, Any]]:
        payload = self._get("channels.history", {"roomId": room_id, "count": count})
        return payload.get("messages", [])


class OpenAIClient:
    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        self.api_key = api_key
        self.model = model
        self.max_retries = int(os.getenv("OPENAI_MAX_RETRIES", "3"))
        self.base_retry_seconds = float(os.getenv("OPENAI_RETRY_BASE_SECONDS", "1.5"))

    def _chat(self, system_prompt: str, user_prompt: str) -> str:
        requests = _requests_module()

        for attempt in range(self.max_retries + 1):
            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.2,
                },
                timeout=60,
            )

            if response.status_code == 429 or 500 <= response.status_code < 600:
                if attempt < self.max_retries:
                    retry_after = response.headers.get("Retry-After")
                    if retry_after is not None:
                        sleep_seconds = float(retry_after)
                    else:
                        sleep_seconds = self.base_retry_seconds * (2**attempt)

                    logger.warning(
                        "OpenAI devolvió %s. Reintentando en %.1fs (intento %s/%s).",
                        response.status_code,
                        sleep_seconds,
                        attempt + 1,
                        self.max_retries,
                    )
                    time.sleep(sleep_seconds)
                    continue

            response.raise_for_status()
            payload = response.json()
            return payload["choices"][0]["message"]["content"].strip()

        raise RuntimeError("No se pudo obtener respuesta del LLM luego de varios reintentos")

    def answer_question(self, question: str) -> str:
        return self._chat(
            "Eres un asistente útil que responde en español de forma clara y breve.",
            question,
        )

    def summarize_messages(self, channel_name: str, date: dt.date, messages: List[Dict[str, Any]]) -> str:
        if not messages:
            return f"No encontré mensajes en #{channel_name} para {date.isoformat()}."

        transcript = []
        for msg in sorted(messages, key=lambda m: m.get("ts", "")):
            user = msg.get("u", {}).get("username", "desconocido")
            text = msg.get("msg", "").strip()
            if text:
                transcript.append(f"- {user}: {text}")

        joined = "\n".join(transcript)
        prompt = (
            f"Resume lo conversado en el canal #{channel_name} durante el día {date.isoformat()}. "
            "Incluye: temas principales, decisiones, pendientes y riesgos en viñetas.\n\n"
            f"Mensajes:\n{joined}"
        )
        return self._chat(
            "Eres un asistente que crea resúmenes accionables de conversaciones de equipo.",
            prompt,
        )


def parse_summary_command(text: str) -> Optional[SummaryRequest]:
    parts = text.strip().split()
    if len(parts) != 3 or parts[0].lower() != "resumen":
        return None

    channel_name = parts[1].lstrip("#").strip()
    try:
        date = dt.date.fromisoformat(parts[2])
    except ValueError:
        return None

    if not channel_name:
        return None

    return SummaryRequest(channel_name=channel_name, date=date)


def should_respond_in_channel(message_text: str, bot_username: str) -> bool:
    normalized_text = message_text.lower()
    mention = f"@{bot_username.lower()}"
    return mention in normalized_text


def message_is_new_enough(message: Dict[str, Any], startup_time: dt.datetime) -> bool:
    ts = message.get("ts", "")
    if not isinstance(ts, str) or not ts:
        return False

    try:
        message_dt = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return False

    if message_dt.tzinfo is None:
        message_dt = message_dt.replace(tzinfo=dt.timezone.utc)

    return message_dt >= startup_time


def handle_user_message(
    text: str,
    rocket: RocketChatClient,
    llm: OpenAIClient,
) -> str:
    summary_request = parse_summary_command(text)
    if summary_request:
        channel_id = rocket.channel_id_from_name(summary_request.channel_name)
        messages = rocket.channel_messages_for_date(channel_id, summary_request.date)
        return llm.summarize_messages(summary_request.channel_name, summary_request.date, messages)

    return llm.answer_question(text)


def main() -> None:
    rocket = RocketChatClient(
        base_url=os.environ["ROCKETCHAT_URL"],
        username=os.environ["ROCKETCHAT_USER"],
        password=os.environ["ROCKETCHAT_PASSWORD"],
    )
    llm = OpenAIClient(
        api_key=os.environ["OPENAI_API_KEY"],
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
    )

    poll_interval = int(os.getenv("BOT_POLL_INTERVAL", "8"))

    rocket.login()
    seen_message_ids = set()
    startup_time = dt.datetime.now(dt.timezone.utc)

    logger.info("Bot iniciado. Escuchando DMs y menciones en canales...")
    while True:
        try:
            for room in rocket.list_im_rooms():
                room_id = room.get("_id")
                if not room_id:
                    continue

                for message in reversed(rocket.im_history(room_id, count=20)):
                    message_id = message.get("_id")
                    if not message_id or message_id in seen_message_ids:
                        continue

                    if not message_is_new_enough(message, startup_time):
                        seen_message_ids.add(message_id)
                        continue

                    sender_id = message.get("u", {}).get("_id")
                    if sender_id == rocket.user_id:
                        seen_message_ids.add(message_id)
                        continue

                    text = message.get("msg", "").strip()
                    if not text:
                        seen_message_ids.add(message_id)
                        continue

                    logger.info("Mensaje recibido en room %s: %s", room_id, text)

                    try:
                        response = handle_user_message(text, rocket, llm)
                    except Exception as exc:
                        logger.exception("Error respondiendo mensaje %s: %s", message_id, exc)
                        response = (
                            "Perdón, tuve un problema temporal al consultar el modelo. "
                            "Intenta nuevamente en unos segundos."
                        )

                    try:
                        rocket.post_message(room_id, response)
                    except Exception as exc:
                        logger.exception("No se pudo publicar respuesta en room %s: %s", room_id, exc)

                    seen_message_ids.add(message_id)

            for channel in rocket.list_joined_channels():
                room_id = channel.get("_id")
                if not room_id:
                    continue

                for message in reversed(rocket.channel_history(room_id, count=20)):
                    message_id = message.get("_id")
                    if not message_id or message_id in seen_message_ids:
                        continue

                    if not message_is_new_enough(message, startup_time):
                        seen_message_ids.add(message_id)
                        continue

                    sender_id = message.get("u", {}).get("_id")
                    if sender_id == rocket.user_id:
                        seen_message_ids.add(message_id)
                        continue

                    text = message.get("msg", "").strip()
                    if not text:
                        seen_message_ids.add(message_id)
                        continue

                    if not should_respond_in_channel(text, rocket.username):
                        seen_message_ids.add(message_id)
                        continue

                    logger.info("Mención recibida en canal %s: %s", room_id, text)

                    try:
                        response = handle_user_message(text, rocket, llm)
                    except Exception as exc:
                        logger.exception("Error respondiendo mención %s: %s", message_id, exc)
                        response = (
                            "Perdón, tuve un problema temporal al consultar el modelo. "
                            "Intenta nuevamente en unos segundos."
                        )

                    try:
                        rocket.post_message(room_id, response)
                    except Exception as exc:
                        logger.exception("No se pudo publicar respuesta en canal %s: %s", room_id, exc)

                    seen_message_ids.add(message_id)

        except Exception as exc:
            logger.exception("Error procesando mensajes: %s", exc)

        time.sleep(poll_interval)


if __name__ == "__main__":
    main()
