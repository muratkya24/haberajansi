"""Sahte Bot API sunucusu: PTB'nin gerçekten doğru çağrıları yaptığını anahtarsız görmek için.

Standart kütüphaneyle yazılmış küçük bir HTTP sunucusu. Test sıraya güncelleme koyar,
sunucunun aldığı çağrıları denetler. Adres biçimi gerçeğiyle aynı: /bot<belirteç>/<yöntem>.
"""
from __future__ import annotations

import json
import threading
import time
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs

TOKEN = "123456:SAHTE-belirtec"
BOT = {"id": 4242, "is_bot": True, "first_name": "Sahte", "username": "sahte_haber_bot",
       "can_join_groups": False, "can_read_all_group_messages": False, "supports_inline_queries": False}
EMPTY_POLL_WAIT_S = 0.2


def _decode(value: str) -> Any:
    """PTB karmaşık değerleri (klavye, komut listesi) JSON metni olarak gönderir."""
    try:
        return json.loads(value)
    except ValueError:
        return value


def parse_body(content_type: str, body: bytes) -> dict[str, Any]:
    if not body:
        return {}
    if "application/json" in content_type:
        return json.loads(body)
    if "multipart/form-data" in content_type:
        message = message_from_bytes(b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body)
        return {part.get_param("name", header="content-disposition"): _decode(part.get_payload(decode=True).decode())
                for part in message.get_payload()}
    return {key: _decode(values[0]) for key, values in parse_qs(body.decode(), keep_blank_values=True).items()}


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self) -> None:
        # HTTPServer burada makine adını DNS'ten çözer; macOS'te bu onlarca saniye sürebilir.
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


class FakeBotAPI:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.tokens: set[str] = set()
        self._updates: list[dict[str, Any]] = []
        self._update_id = 1000
        self._message_id = 500
        self._lock = threading.Condition()
        self._server = _Server(("127.0.0.1", 0), self._handler())
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    # --- yaşam döngüsü ---

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}/bot"

    def start(self) -> FakeBotAPI:
        self._thread.start()
        return self

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)

    # --- test tarafı ---

    def _push(self, update: dict[str, Any]) -> None:
        with self._lock:
            self._update_id += 1
            self._updates.append({"update_id": self._update_id, **update})
            self._lock.notify_all()

    def _next_message_id(self) -> int:
        self._message_id += 1
        return self._message_id

    def push_message(self, chat_id: int, text: str | None, *, name: str = "Deneme Kullanıcı",
                     reply_to: int | None = None, photo: bool = False) -> int:
        """Kullanıcı mesajı ekler, mesaj kimliğini döndürür. reply_to: botun yanıtlanan mesajı; photo: metinsiz fotoğraf."""
        user = {"id": chat_id, "is_bot": False, "first_name": name}
        message: dict[str, Any] = {"message_id": self._next_message_id(), "date": int(time.time()),
                                   "chat": {"id": chat_id, "type": "private", "first_name": name}, "from": user}
        if photo:
            message["photo"] = [{"file_id": "f1", "file_unique_id": "u1", "width": 90, "height": 90}]
        else:
            message["text"] = text
            if text and text.startswith("/"):
                message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
        if reply_to is not None:
            message["reply_to_message"] = {"message_id": reply_to, "date": int(time.time()), "from": BOT,
                                           "chat": {"id": chat_id, "type": "private"}, "text": "bülten mesajı"}
        self._push({"message": message})
        return int(message["message_id"])

    def push_callback(self, chat_id: int, data: str, *, message_id: int, keyboard: list[list[dict[str, str]]]) -> None:
        user = {"id": chat_id, "is_bot": False, "first_name": "Deneme"}
        message = {"message_id": message_id, "date": int(time.time()), "chat": {"id": chat_id, "type": "private"},
                   "from": BOT, "text": "bülten mesajı", "reply_markup": {"inline_keyboard": keyboard}}
        self._push({"callback_query": {"id": f"cb-{self._update_id + 1}", "from": user, "chat_instance": "1",
                                       "data": data, "message": message}})

    def methods(self) -> list[str]:
        return [name for name, _ in self.calls]

    def calls_of(self, method: str) -> list[dict[str, Any]]:
        return [params for name, params in self.calls if name == method]

    # --- sunucu tarafı ---

    def _result(self, method: str, params: dict[str, Any]) -> Any:
        if method == "getMe":
            return BOT
        if method == "getUpdates":
            offset = int(params.get("offset") or 0)
            with self._lock:
                self._updates = [u for u in self._updates if u["update_id"] >= offset]
                if not self._updates:
                    self._lock.wait(EMPTY_POLL_WAIT_S)       # boş yoklamada kısa bekleme, sıkı döngü olmasın
                return list(self._updates)
        if method in ("sendMessage", "editMessageText", "editMessageReplyMarkup"):
            chat = {"id": int(params.get("chat_id", 0)), "type": "private"}
            message_id = int(params["message_id"]) if "message_id" in params else self._next_message_id()
            message = {"message_id": message_id, "date": int(time.time()), "chat": chat, "from": BOT,
                       "text": params.get("text", "düzenlendi")}
            if isinstance(params.get("reply_markup"), dict):
                message["reply_markup"] = params["reply_markup"]
            return message
        if method in ("answerCallbackQuery", "setMyCommands", "deleteWebhook"):
            return True
        return None

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        api = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802 (http.server arayüzü)
                token, _, method = self.path.removeprefix("/bot").partition("/")
                length = int(self.headers.get("Content-Length") or 0)
                params = parse_body(self.headers.get("Content-Type", ""), self.rfile.read(length))
                api.tokens.add(token)
                if method != "getUpdates":
                    api.calls.append((method, params))
                result = api._result(method, params)
                if result is None:
                    payload, status = {"ok": False, "error_code": 404, "description": "Not Found: method not found"}, 404
                else:
                    payload, status = {"ok": True, "result": result}, 200
                body = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST  # noqa: N815

            def log_message(self, *args: Any) -> None:
                return None

        return Handler
