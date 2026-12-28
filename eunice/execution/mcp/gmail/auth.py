"""OAuth 2.0 Manager for External Gmail MCP (@gongrzhe/server-gmail-autoauth-mcp)."""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import time
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlencode

import httpx

from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger

_STATE_TTL_SECONDS = 600.0
GMAIL_MCP_SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.settings.basic",
]


class GmailMCPOAuthManager:
    """Manages Google OAuth2 Desktop/Web client credentials and MCP token storage cleanly."""

    def __init__(
        self,
        credentials_path: Optional[str] = None,
        token_path: Optional[str] = None,
        redirect_uri: Optional[str] = None,
    ):
        self.credentials_path = os.path.abspath(
            credentials_path
            or settings.secrets.gmail_credentials_path
            or os.path.join("storage", "secrets", "gmail_credentials.json")
        )
        self.token_path = os.path.abspath(
            token_path
            or settings.secrets.gmail_mcp_token_path
            or os.path.join("storage", "secrets", "gmail_mcp_credentials.json")
        )
        self.state_path = os.path.join(os.path.dirname(self.token_path), "gmail_oauth_state.json")
        self.redirect_uri = str(
            redirect_uri
            or settings.secrets.gmail_redirect_uri
            or "http://127.0.0.1:8000/api/mcp/gmail/callback"
        ).strip()
        self._lock = asyncio.Lock()

    @staticmethod
    def _read_json(path: str) -> Optional[Dict[str, Any]]:
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    @staticmethod
    def _write_json(path: str, payload: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    def _load_client_keys(self) -> Tuple[str, str, str, str]:
        raw = self._read_json(self.credentials_path)
        if not raw:
            raise RuntimeError(
                f"Missing Gmail OAuth credentials file at '{self.credentials_path}'. "
                "Place your Google Cloud Desktop OAuth JSON as storage/secrets/gmail_credentials.json."
            )
        keys = raw.get("installed") or raw.get("web")
        if not isinstance(keys, dict) or not keys.get("client_id") or not keys.get("client_secret"):
            raise RuntimeError(
                f"Invalid Gmail credentials format in '{self.credentials_path}'. "
                "Expected Google Cloud 'installed' or 'web' client keys."
            )
        client_id = str(keys["client_id"])
        client_secret = str(keys["client_secret"])
        auth_uri = str(keys.get("auth_uri") or "https://accounts.google.com/o/oauth2/auth")
        token_uri = str(keys.get("token_uri") or "https://oauth2.googleapis.com/token")
        return client_id, client_secret, auth_uri, token_uri

    def is_configured(self) -> bool:
        try:
            self._load_client_keys()
            return True
        except RuntimeError:
            return False

    def load_token(self) -> Optional[Dict[str, Any]]:
        return self._read_json(self.token_path)

    def has_token(self) -> bool:
        tok = self.load_token()
        return bool(tok and (tok.get("access_token") or tok.get("refresh_token")))

    def is_token_expired(self, leeway_seconds: float = 60.0) -> bool:
        tok = self.load_token()
        if not tok or not tok.get("access_token"):
            return True
        expiry_ms = tok.get("expiry_date")
        if expiry_ms is None:
            return False
        try:
            return float(expiry_ms) <= (time.time() + leeway_seconds) * 1000.0
        except (TypeError, ValueError):
            return False

    def status(self) -> Dict[str, Any]:
        tok = self.load_token() or {}
        scope_val = tok.get("scope") or ""
        scopes = [s for s in str(scope_val).split() if s] if scope_val else list(GMAIL_MCP_SCOPES)
        return {
            "configured": self.is_configured(),
            "connected": self.has_token(),
            "token_valid": self.has_token() and not self.is_token_expired(),
            "redirect_uri": self.redirect_uri,
            "command": "npx -y @gongrzhe/server-gmail-autoauth-mcp",
            "scopes": scopes,
        }

    def _load_pending_states(self) -> Dict[str, Dict[str, Any]]:
        raw = self._read_json(self.state_path) or {}
        now = time.time()
        return {
            k: v
            for k, v in raw.items()
            if isinstance(v, dict) and float(v.get("created_at") or 0.0) + _STATE_TTL_SECONDS > now
        }

    async def build_authorize_url(self) -> str:
        client_id, _secret, auth_uri, _token_uri = self._load_client_keys()
        state = secrets.token_urlsafe(24)
        pending = self._load_pending_states()
        pending[state] = {
            "redirect_uri": self.redirect_uri,
            "created_at": time.time(),
        }
        self._write_json(self.state_path, pending)
        params = {
            "client_id": client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": " ".join(GMAIL_MCP_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        return f"{auth_uri}?{urlencode(params)}"

    async def exchange_code(self, code: str, state: str) -> Dict[str, Any]:
        pending = self._load_pending_states()
        entry = pending.pop(state, None)
        self._write_json(self.state_path, pending)
        if not entry:
            raise RuntimeError("Invalid or expired Gmail OAuth state parameter. Restart login from EUNICE.")

        client_id, client_secret, _auth_uri, token_uri = self._load_client_keys()
        redirect_uri = str(entry.get("redirect_uri") or self.redirect_uri)

        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(
                token_uri,
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

        if res.status_code >= 400:
            detail = settings.mask_secret(res.text[:300])
            raise RuntimeError(f"Google token exchange failed (HTTP {res.status_code}): {detail}")

        data = res.json()
        now_ms = time.time() * 1000.0
        expires_in = float(data.get("expires_in") or 3600)
        token_payload = {
            "access_token": data["access_token"],
            "refresh_token": data.get("refresh_token") or (self.load_token() or {}).get("refresh_token"),
            "token_type": data.get("token_type", "Bearer"),
            "scope": data.get("scope") or " ".join(GMAIL_MCP_SCOPES),
            "expiry_date": int(now_ms + (expires_in * 1000.0)),
        }
        self._write_json(self.token_path, token_payload)
        self._write_json(self.state_path, {})
        logger.info("External Gmail MCP OAuth connected cleanly.")
        return token_payload

    async def refresh_if_needed(self, force: bool = False) -> str:
        async with self._lock:
            tok = self.load_token()
            if not tok:
                raise RuntimeError(
                    "Gmail MCP is not authorized yet. Connect Gmail in EUNICE's sidebar or visit /api/mcp/gmail/login."
                )
            if not force and tok.get("access_token") and not self.is_token_expired():
                return str(tok["access_token"])

            refresh_token = tok.get("refresh_token")
            if not refresh_token:
                raise RuntimeError("Gmail MCP token expired and no refresh_token is stored. Reconnect Gmail in EUNICE.")

            client_id, client_secret, _auth_uri, token_uri = self._load_client_keys()
            async with httpx.AsyncClient(timeout=20.0) as client:
                res = await client.post(
                    token_uri,
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token",
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )

            if res.status_code >= 400:
                raw_text = res.text[:300]
                if "invalid_grant" in raw_text.lower() and os.path.exists(self.token_path):
                    try:
                        os.remove(self.token_path)
                    except OSError:
                        pass
                detail = settings.mask_secret(raw_text)
                raise RuntimeError(
                    f"Gmail OAuth token refresh failed (HTTP {res.status_code}): {detail}. "
                    "Please click 'Connect Gmail MCP' in EUNICE to re-authorize."
                )

            data = res.json()
            now_ms = time.time() * 1000.0
            expires_in = float(data.get("expires_in") or 3600)
            updated = {
                "access_token": data["access_token"],
                "refresh_token": data.get("refresh_token") or refresh_token,
                "token_type": data.get("token_type", "Bearer"),
                "scope": data.get("scope") or tok.get("scope") or " ".join(GMAIL_MCP_SCOPES),
                "expiry_date": int(now_ms + (expires_in * 1000.0)),
            }
            self._write_json(self.token_path, updated)
            return str(updated["access_token"])

    def disconnect(self) -> bool:
        removed = False
        for p in (self.token_path, self.state_path):
            if os.path.exists(p):
                try:
                    os.remove(p)
                    removed = True
                except OSError:
                    pass
        return removed
