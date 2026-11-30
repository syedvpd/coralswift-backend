import logging
from collections.abc import Sequence
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from app.core.config import Settings

logger = logging.getLogger("app.botcheck")

TURNSTILE_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
DEFAULT_TIMEOUT_SECONDS = 5.0
MAX_TOKEN_LENGTH = 2048


class BotVerifier(Protocol):
    def verify(
        self,
        token: str | None,
        client_ip: str,
        *,
        expected_action: str | None = None,
    ) -> bool: ...


class NoopBotVerifier:
    """Used only when CAPTCHA_ENABLED=false (local/dev; production config forbids it)."""

    def verify(
        self,
        token: str | None,
        client_ip: str,
        *,
        expected_action: str | None = None,
    ) -> bool:
        return True


def _normalize_hostname(entry: str) -> str:
    cleaned = entry.strip().lower()
    if "://" in cleaned:
        cleaned = urlsplit(cleaned).hostname or cleaned
    return cleaned.rstrip("/")


class TurnstileVerifier:
    """Cloudflare Turnstile server-side check. Fails closed: no token or provider error = reject."""

    def __init__(
        self,
        secret: str,
        client: httpx.Client | None = None,
        *,
        allowed_hostnames: Sequence[str] | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._secret = secret
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._allowed_hostnames = frozenset(
            _normalize_hostname(h) for h in (allowed_hostnames or ()) if h.strip()
        )

    def verify(
        self,
        token: str | None,
        client_ip: str,
        *,
        expected_action: str | None = None,
    ) -> bool:
        cleaned = token.strip() if token else ""
        if not cleaned or len(cleaned) > MAX_TOKEN_LENGTH:
            logger.warning("turnstile_rejected reason=missing_or_oversized_token")
            return False
        try:
            data: dict[str, str] = {"secret": self._secret, "response": cleaned}
            if client_ip and client_ip.strip():
                data["remoteip"] = client_ip.strip()

            response = self._client.post(TURNSTILE_URL, data=data)
            if response.status_code != 200:
                logger.warning(
                    "turnstile_rejected reason=http_status status=%s", response.status_code
                )
                return False
            body = response.json()
            if not isinstance(body, dict):
                logger.warning("turnstile_rejected reason=malformed_json_body")
                return False
            if body.get("success") is not True:
                logger.warning(
                    "turnstile_rejected reason=siteverify_failed error_codes=%s hostname=%s",
                    body.get("error-codes"),
                    body.get("hostname"),
                )
                return False
            if self._allowed_hostnames:
                hostname = str(body.get("hostname") or "").strip().lower()
                if hostname not in self._allowed_hostnames:
                    logger.warning(
                        "turnstile_rejected reason=hostname_mismatch hostname=%s",
                        hostname,
                    )
                    return False
            if expected_action:
                action = str(body.get("action") or "").strip()
                if action != expected_action:
                    logger.warning(
                        "turnstile_rejected reason=action_mismatch action=%s expected=%s",
                        action,
                        expected_action,
                    )
                    return False
            return True
        except Exception as exc:
            logger.warning("turnstile_rejected reason=exception type=%s", type(exc).__name__)
            return False


def build_bot_verifier(settings: Settings) -> BotVerifier:
    if settings.captcha_enabled and settings.turnstile_secret_key:
        return TurnstileVerifier(
            settings.turnstile_secret_key.get_secret_value(),
            allowed_hostnames=settings.turnstile_allowed_hostnames,
        )
    return NoopBotVerifier()
