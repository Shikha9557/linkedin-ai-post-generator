import asyncio
import json
import logging
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

from google.api_core import exceptions as api_exceptions

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import gemini  # noqa: E402
import main  # noqa: E402


async def _call_asgi(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    raw = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [(b"content-type", b"application/json")] if body is not None else []
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8000),
        "scheme": "http",
    }
    request_sent = False

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": raw, "more_body": False}
        return {"type": "http.disconnect"}

    messages = []

    async def send(message):
        messages.append(message)

    await main.app(scope, receive, send)
    status = next(m["status"] for m in messages if m["type"] == "http.response.start")
    payload = b"".join(
        m.get("body", b"") for m in messages if m["type"] == "http.response.body"
    ).decode("utf-8")
    return status, json.loads(payload)


def call_api(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    return asyncio.run(_call_asgi(method, path, body))


def _make_response(
    *,
    parts_text: list[str] | None = None,
    block_reason=None,
    finish_reason="STOP",
    empty_candidates: bool = False,
):
    prompt_feedback = types.SimpleNamespace(block_reason=block_reason)
    if empty_candidates:
        return types.SimpleNamespace(prompt_feedback=prompt_feedback, candidates=[])
    parts = [types.SimpleNamespace(text=text) for text in (parts_text or [])]
    candidate = types.SimpleNamespace(
        finish_reason=finish_reason,
        content=types.SimpleNamespace(parts=parts),
    )
    return types.SimpleNamespace(prompt_feedback=prompt_feedback, candidates=[candidate])


class BackendApiAndGeminiTests(unittest.TestCase):
    def test_health_endpoint(self):
        status, data = call_api("GET", "/")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"message": "Backend is running!"})

    def test_generate_success_and_token_limit_mapping(self):
        captured = {}

        def fake_generate(prompt, *, system_instruction=None, max_output_tokens=None):
            captured["prompt"] = prompt
            captured["system_instruction"] = system_instruction
            captured["max_output_tokens"] = max_output_tokens
            return "Strong hook!\n\nHere is your post.\n\nWhat do you think?"

        with mock.patch.object(main, "generate_linkedin_post", side_effect=fake_generate):
            status, data = call_api(
                "POST",
                "/generate",
                {
                    "bullets": "  Shipped FastAPI validation  ",
                    "tone": "Technical",
                    "length": "Short",
                    "emojiLevel": "Low",
                },
            )

        self.assertEqual(status, 200)
        self.assertEqual(
            data,
            {"post": "Strong hook!\n\nHere is your post.\n\nWhat do you think?"},
        )
        self.assertEqual(captured["max_output_tokens"], 400)
        self.assertIn("<bullet_points>\nShipped FastAPI validation\n</bullet_points>", captured["prompt"])
        self.assertIn("expert LinkedIn content writer", captured["system_instruction"])

    def test_rejects_empty_whitespace_oversized_and_invalid_options(self):
        invalid_payloads = [
            {"bullets": "", "tone": "Professional", "length": "Medium", "emojiLevel": "Medium"},
            {"bullets": "   \n\t ", "tone": "Professional", "length": "Medium", "emojiLevel": "Medium"},
            {"bullets": "x" * 4001, "tone": "Professional", "length": "Medium", "emojiLevel": "Medium"},
            {"bullets": "Valid point", "tone": "Angry", "length": "Medium", "emojiLevel": "Medium"},
            {"bullets": "Valid point", "tone": "Professional", "length": "Huge", "emojiLevel": "Medium"},
            {"bullets": "Valid point", "tone": "Professional", "length": "Medium", "emojiLevel": "Extreme"},
        ]
        with mock.patch.object(main, "generate_linkedin_post") as gen_mock:
            for payload in invalid_payloads:
                status, _ = call_api("POST", "/generate", payload)
                self.assertEqual(status, 422, f"Expected 422 for payload: {payload}")
            gen_mock.assert_not_called()

    def test_missing_api_key_returns_500_without_leaking_env(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            status, data = call_api(
                "POST",
                "/generate",
                {
                    "bullets": "Launched v2",
                    "tone": "Founder",
                    "length": "Medium",
                    "emojiLevel": "Low",
                },
            )
        self.assertEqual(status, 500)
        self.assertEqual(data["detail"], "GEMINI_API_KEY is not configured.")

    def test_gemini_multipart_response_extraction(self):
        fake_model = mock.Mock()
        fake_model.generate_content.return_value = _make_response(
            parts_text=["First paragraph.", "Second paragraph."]
        )
        result = gemini.generate_linkedin_post("Write a post", model=fake_model)
        self.assertEqual(result, "First paragraph.\nSecond paragraph.")
        _, kwargs = fake_model.generate_content.call_args
        self.assertEqual(kwargs["request_options"]["timeout"], gemini.DEFAULT_TIMEOUT_SECONDS)

    def test_gemini_retries_transient_error_then_succeeds(self):
        fake_model = mock.Mock()
        fake_model.generate_content.side_effect = [
            api_exceptions.ServiceUnavailable("temporary glitch"),
            _make_response(parts_text=["Recovered post"]),
        ]
        with mock.patch.object(gemini.time, "sleep") as sleep_mock:
            result = gemini.generate_linkedin_post("Write a post", model=fake_model)

        self.assertEqual(result, "Recovered post")
        self.assertEqual(fake_model.generate_content.call_count, 2)
        sleep_mock.assert_called_once_with(0.5)

    def test_gemini_bounded_retries_for_rate_limit_and_timeout(self):
        for exc_cls, expected_status in [
            (api_exceptions.ResourceExhausted, 429),
            (api_exceptions.DeadlineExceeded, 504),
            (api_exceptions.ServiceUnavailable, 503),
        ]:
            fake_model = mock.Mock()
            fake_model.generate_content.side_effect = exc_cls("upstream error")
            with (
                mock.patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaFakeSecretKey123456"}, clear=False),
                mock.patch.object(gemini, "_build_model", return_value=fake_model),
                mock.patch.object(gemini.time, "sleep") as sleep_mock,
            ):
                status, data = call_api(
                    "POST",
                    "/generate",
                    {
                        "bullets": "Launch milestone",
                        "tone": "Professional",
                        "length": "Medium",
                        "emojiLevel": "None",
                    },
                )
            self.assertEqual(status, expected_status)
            self.assertEqual(fake_model.generate_content.call_count, 3)
            self.assertEqual(sleep_mock.call_count, 2)
            self.assertNotIn("AIza", data["detail"])

    def test_gemini_does_not_retry_non_transient_errors(self):
        for exc_cls, expected_status in [
            (api_exceptions.InvalidArgument, 400),
            (api_exceptions.Unauthenticated, 500),
        ]:
            fake_model = mock.Mock()
            fake_model.generate_content.side_effect = exc_cls("non-retryable")
            with (
                mock.patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaFakeSecretKey123456"}, clear=False),
                mock.patch.object(gemini, "_build_model", return_value=fake_model),
                mock.patch.object(gemini.time, "sleep") as sleep_mock,
            ):
                status, _ = call_api(
                    "POST",
                    "/generate",
                    {
                        "bullets": "Launch milestone",
                        "tone": "Professional",
                        "length": "Medium",
                        "emojiLevel": "None",
                    },
                )
            self.assertEqual(status, expected_status)
            self.assertEqual(fake_model.generate_content.call_count, 1)
            sleep_mock.assert_not_called()

    def test_blocked_prompt_safety_finish_empty_candidates_and_empty_text(self):
        cases = [
            (_make_response(block_reason="SAFETY", empty_candidates=True), 422),
            (_make_response(parts_text=[], finish_reason="SAFETY"), 422),
            (_make_response(empty_candidates=True), 502),
            (_make_response(parts_text=["   "]), 502),
        ]
        for response_obj, expected_status in cases:
            fake_model = mock.Mock()
            fake_model.generate_content.return_value = response_obj
            with (
                mock.patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaFakeSecretKey123456"}, clear=False),
                mock.patch.object(gemini, "_build_model", return_value=fake_model),
            ):
                status, _ = call_api(
                    "POST",
                    "/generate",
                    {
                        "bullets": "Sensitive test input",
                        "tone": "Professional",
                        "length": "Medium",
                        "emojiLevel": "None",
                    },
                )
            self.assertEqual(status, expected_status)

    def test_structured_logging_excludes_api_key_and_user_bullets(self):
        secret_key = "AIzaVerySecretKeyValue987654"
        sensitive_bullets = "CONFIDENTIAL_PROJECT_ALPHA_REVENUE_10M"
        fake_model = mock.Mock()
        fake_model.generate_content.side_effect = api_exceptions.Unauthenticated(
            f"bad key {secret_key}"
        )

        with (
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": secret_key}, clear=False),
            mock.patch.object(gemini, "_build_model", return_value=fake_model),
            self.assertLogs("linkedin_post_writer.gemini", level=logging.ERROR) as logs,
        ):
            status, _ = call_api(
                "POST",
                "/generate",
                {
                    "bullets": sensitive_bullets,
                    "tone": "Professional",
                    "length": "Medium",
                    "emojiLevel": "None",
                },
            )

        self.assertEqual(status, 500)
        joined = "\n".join(logs.output)
        self.assertNotIn(secret_key, joined)
        self.assertNotIn(sensitive_bullets, joined)
        json_part = logs.records[0].getMessage()
        parsed = json.loads(json_part)
        self.assertEqual(parsed["event"], "gemini_api_failure")
        self.assertEqual(parsed["error_type"], "Unauthenticated")
        self.assertEqual(parsed["status_code"], 500)
        self.assertFalse(parsed["retryable"])
        self.assertGreater(parsed["prompt_length"], 0)

    def test_empty_prompt_and_sdk_value_error_handling(self):
        with self.assertRaises(ValueError):
            gemini.generate_linkedin_post("   ")

        fake_model = mock.Mock()
        fake_model.generate_content.side_effect = ValueError("response.text invalid")
        with (
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaFakeSecretKey123456"}, clear=False),
            mock.patch.object(gemini, "_build_model", return_value=fake_model),
        ):
            status, _ = call_api(
                "POST",
                "/generate",
                {
                    "bullets": "Valid bullet",
                    "tone": "Professional",
                    "length": "Medium",
                    "emojiLevel": "None",
                },
            )
        self.assertEqual(status, 502)


if __name__ == "__main__":
    unittest.main(verbosity=2)
