from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qarzhy.telegram_bot import build_reply, run_bot, validate_app_url


class TelegramBotTests(unittest.TestCase):
    def update(self, message: str, language: str = "ru") -> dict:
        return {
            "update_id": 41,
            "message": {
                "chat": {"id": 123},
                "from": {"language_code": language},
                "text": message,
            },
        }

    def test_start_reply_has_only_secure_host_button(self) -> None:
        reply = build_reply(
            self.update("/start", "en"),
            "https://qarzhy.example/app",
        )
        self.assertEqual(reply["chat_id"], 123)
        self.assertEqual(
            reply["reply_markup"]["inline_keyboard"][0][0],
            {"text": "Open Qarzhy KZ", "url": "https://qarzhy.example/app"},
        )
        self.assertNotIn("database", reply["text"].lower())

    def test_start_without_host_and_faq_are_honest_and_localized(self) -> None:
        start = build_reply(self.update("/start"))
        mobile = build_reply(self.update("/mobile", "kk"))
        about = build_reply(self.update("What is the project?", "en"))
        self.assertIn("Ссылка на защищённый хостинг пока не задана", start["text"])
        self.assertIn("127.0.0.1", mobile["text"])
        self.assertIn("APP_URL", mobile["text"])
        self.assertIn("educational", about["text"])

    def test_unknown_message_does_not_echo_user_content(self) -> None:
        reply = build_reply(self.update("my amount is 1234567"))
        self.assertNotIn("1234567", reply["text"])
        self.assertIn("/help", reply["text"])
        self.assertIsNone(build_reply({"update_id": 42}))

    def test_host_url_requires_https_without_embedded_credentials(self) -> None:
        self.assertEqual(
            validate_app_url("https://qarzhy.example/"),
            "https://qarzhy.example",
        )
        for value in (
            "http://qarzhy.example",
            "https://user:password@qarzhy.example",
            "https://qarzhy.example/#section",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_app_url(value)

    def test_polling_uses_injected_api_and_never_sends_user_text(self) -> None:
        calls: list[tuple[str, dict]] = []

        def fake_api(method: str, payload: dict):
            calls.append((method, payload))
            if method == "getUpdates":
                return [self.update("private amount is 999", "en")]
            return None

        run_bot(
            "not-a-real-token",
            "https://qarzhy.example",
            api_call=fake_api,
            stop_after=1,
        )
        self.assertEqual([method for method, _ in calls], ["getUpdates", "sendMessage"])
        self.assertNotIn("999", calls[1][1]["text"])
        self.assertEqual(calls[0][1]["allowed_updates"], ["message"])


if __name__ == "__main__":
    unittest.main()
