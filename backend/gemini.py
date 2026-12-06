import json
import logging
import os
import re
import time
from typing import Any

from dotenv import load_dotenv
from google.api_core import exceptions as api_exceptions
from google.api_core import retry as api_retry
import google.generativeai as genai

load_dotenv()

logger = logging.getLogger("linkedin_post_writer.gemini")

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
DEFAULT_TIMEOUT_SECONDS = 30.0
MAX_RETRIES = 2
BASE_BACKOFF_SECONDS = 0.5

_API_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{10,}")
_BLOCKED_FINISH_REASONS = {
    "SAFETY",
    "RECITATION",
    "BLOCKLIST",
    "PROHIBITED_CONTENT",
    "SPII",
}
_TRANSIENT_EXCEPTIONS = (
    api_exceptions.ResourceExhausted,
    api_exceptions.ServiceUnavailable,
    api_exceptions.DeadlineExceeded,
    api_exceptions.InternalServerError,
    api_exceptions.Aborted,
)
_NO_INNER_RETRY = api_retry.Retry(predicate=lambda _exc: False)


class GeminiError(Exception):
    """Base exception for Gemini integration failures."""

    def __init__(self, user_message: str, status_code: int = 502):
        super().__init__(user_message)
        self.user_message = user_message
        self.status_code = status_code


class GeminiConfigError(GeminiError):
    """Raised when Gemini API configuration or credentials are invalid."""

    def __init__(self, user_message: str = "AI service configuration is invalid."):
        super().__init__(user_message, status_code=500)


class GeminiRateLimitError(GeminiError):
    """Raised when Gemini API quota or rate limit is exceeded."""

    def __init__(
        self,
        user_message: str = "AI service rate limit reached. Please wait and try again.",
    ):
        super().__init__(user_message, status_code=429)


class GeminiTimeoutError(GeminiError):
    """Raised when a Gemini API request times out."""

    def __init__(
        self,
        user_message: str = "AI service timed out. Please try again.",
    ):
        super().__init__(user_message, status_code=504)


class GeminiBlockedError(GeminiError):
    """Raised when Gemini blocks the prompt or response due to safety filters."""

    def __init__(
        self,
        user_message: str = "Unable to generate a post for this input due to safety policies.",
    ):
        super().__init__(user_message, status_code=422)


class GeminiUpstreamError(GeminiError):
    """Raised when Gemini fails or returns an empty/malformed response."""

    def __init__(
        self,
        user_message: str = "AI service failed to generate a valid response. Please try again.",
        status_code: int = 502,
    ):
        super().__init__(user_message, status_code=status_code)


def _redact_sensitive(text: str) -> str:
    return _API_KEY_PATTERN.sub("[REDACTED_API_KEY]", text)


def _log_gemini_event(
    level: int,
    event: str,
    *,
    error_type: str,
    status_code: int,
    attempt: int,
    retryable: bool,
    prompt_length: int,
    detail: str = "",
) -> None:
    payload = {
        "event": event,
        "model": MODEL_NAME,
        "error_type": error_type,
        "status_code": status_code,
        "attempt": attempt,
        "retryable": retryable,
        "prompt_length": prompt_length,
    }
    if detail:
        payload["detail"] = _redact_sensitive(detail)[:200]
    logger.log(level, json.dumps(payload, sort_keys=True))


def get_api_key() -> str:
    """Return the configured Gemini API key or raise GeminiConfigError."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise GeminiConfigError("GEMINI_API_KEY is not configured.")
    return api_key


def _build_model(
    *,
    api_key: str,
    system_instruction: str | None = None,
    max_output_tokens: int | None = None,
    temperature: float = 0.7,
) -> genai.GenerativeModel:
    genai.configure(api_key=api_key)
    generation_config: dict[str, Any] = {"temperature": temperature}
    if max_output_tokens is not None:
        generation_config["max_output_tokens"] = max_output_tokens
    return genai.GenerativeModel(
        MODEL_NAME,
        system_instruction=system_instruction,
        generation_config=generation_config,
    )


def _enum_name(value: Any) -> str:
    if value is None:
        return ""
    return getattr(value, "name", str(value)).upper()


def _extract_response_text(response: Any, *, prompt_length: int, attempt: int) -> str:
    """Safely extract generated text from a Gemini response."""
    if response is None:
        _log_gemini_event(
            logging.ERROR,
            "gemini_empty_response_object",
            error_type="NoneResponse",
            status_code=502,
            attempt=attempt,
            retryable=False,
            prompt_length=prompt_length,
        )
        raise GeminiUpstreamError()

    prompt_feedback = getattr(response, "prompt_feedback", None)
    block_reason = getattr(prompt_feedback, "block_reason", None)
    if block_reason:
        reason_name = _enum_name(block_reason)
        _log_gemini_event(
            logging.WARNING,
            "gemini_prompt_blocked",
            error_type="BlockedPrompt",
            status_code=422,
            attempt=attempt,
            retryable=False,
            prompt_length=prompt_length,
            detail=reason_name,
        )
        raise GeminiBlockedError()

    candidates = getattr(response, "candidates", None)
    if not candidates:
        _log_gemini_event(
            logging.ERROR,
            "gemini_no_candidates",
            error_type="EmptyCandidates",
            status_code=502,
            attempt=attempt,
            retryable=False,
            prompt_length=prompt_length,
        )
        raise GeminiUpstreamError()

    candidate = candidates[0]
    finish_reason = _enum_name(getattr(candidate, "finish_reason", None))
    if finish_reason in _BLOCKED_FINISH_REASONS:
        _log_gemini_event(
            logging.WARNING,
            "gemini_candidate_blocked",
            error_type="BlockedCandidate",
            status_code=422,
            attempt=attempt,
            retryable=False,
            prompt_length=prompt_length,
            detail=finish_reason,
        )
        raise GeminiBlockedError()

    content = getattr(candidate, "content", None)
    parts = getattr(content, "parts", None) or []
    text_parts = [
        part.text for part in parts if isinstance(getattr(part, "text", None), str)
    ]
    extracted = "\n".join(text_parts).strip()

    if not extracted:
        _log_gemini_event(
            logging.ERROR,
            "gemini_empty_output",
            error_type="EmptyText",
            status_code=502,
            attempt=attempt,
            retryable=False,
            prompt_length=prompt_length,
            detail=finish_reason,
        )
        raise GeminiUpstreamError()

    return extracted


def _map_api_exception(exc: Exception) -> GeminiError:
    if isinstance(exc, api_exceptions.ResourceExhausted):
        return GeminiRateLimitError()
    if isinstance(exc, api_exceptions.DeadlineExceeded):
        return GeminiTimeoutError()
    if isinstance(exc, api_exceptions.ServiceUnavailable):
        return GeminiUpstreamError(
            "AI service is temporarily unavailable. Please try again.",
            status_code=503,
        )
    if isinstance(exc, (api_exceptions.Unauthenticated, api_exceptions.PermissionDenied)):
        return GeminiConfigError("AI service authentication failed.")
    if isinstance(exc, api_exceptions.InvalidArgument):
        return GeminiUpstreamError(
            "The request could not be processed by the AI service.",
            status_code=400,
        )
    return GeminiUpstreamError()


def generate_linkedin_post(
    prompt: str,
    *,
    system_instruction: str | None = None,
    max_output_tokens: int | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_retries: int = MAX_RETRIES,
    model: Any = None,
) -> str:
    """Generate a LinkedIn post via Gemini with bounded retries and safe extraction."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt must be a non-empty string.")

    prompt_length = len(prompt)

    if model is None:
        api_key = get_api_key()
        active_model = _build_model(
            api_key=api_key,
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
        )
    else:
        active_model = model

    total_attempts = max(1, max_retries + 1)
    request_options = {"timeout": timeout_seconds, "retry": _NO_INNER_RETRY}

    for attempt in range(1, total_attempts + 1):
        try:
            response = active_model.generate_content(
                prompt,
                request_options=request_options,
            )
            return _extract_response_text(
                response,
                prompt_length=prompt_length,
                attempt=attempt,
            )
        except GeminiError:
            raise
        except _TRANSIENT_EXCEPTIONS as exc:
            mapped = _map_api_exception(exc)
            has_more_attempts = attempt < total_attempts
            _log_gemini_event(
                logging.WARNING if has_more_attempts else logging.ERROR,
                "gemini_transient_failure",
                error_type=type(exc).__name__,
                status_code=mapped.status_code,
                attempt=attempt,
                retryable=has_more_attempts,
                prompt_length=prompt_length,
            )
            if not has_more_attempts:
                raise mapped from exc
            time.sleep(BASE_BACKOFF_SECONDS * (2 ** (attempt - 1)))
        except api_exceptions.GoogleAPIError as exc:
            mapped = _map_api_exception(exc)
            _log_gemini_event(
                logging.ERROR,
                "gemini_api_failure",
                error_type=type(exc).__name__,
                status_code=mapped.status_code,
                attempt=attempt,
                retryable=False,
                prompt_length=prompt_length,
            )
            raise mapped from exc
        except ValueError as exc:
            _log_gemini_event(
                logging.ERROR,
                "gemini_response_value_error",
                error_type=type(exc).__name__,
                status_code=502,
                attempt=attempt,
                retryable=False,
                prompt_length=prompt_length,
            )
            raise GeminiUpstreamError() from exc
        except Exception as exc:
            _log_gemini_event(
                logging.ERROR,
                "gemini_unexpected_failure",
                error_type=type(exc).__name__,
                status_code=502,
                attempt=attempt,
                retryable=False,
                prompt_length=prompt_length,
            )
            raise GeminiUpstreamError() from exc

    raise GeminiUpstreamError()
