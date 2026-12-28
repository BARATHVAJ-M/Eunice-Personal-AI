"""OAuth 2.0 Authorization Code + PKCE (S256) Manager for Canva MCP."""
import asyncio
import base64
import hashlib
import json
import os
import secrets
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlparse

import httpx

from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger

DEFAULT_CANVA_MCP_URL = "https://api.canva.com/connect/v1/mcp"
DEFAULT_AUTHORIZE_URL = "https://www.canva.com/api/oauth/authorize"
DEFAULT_TOKEN_URL = "https://api.canva.com/auth/v1/oauth/token"
DEFAULT_CANVA_SCOPES: Tuple[str, ...] = (
    "profile:read",
    "design:meta:read",
    "design:content:read",
    "design:content:write",
    "folder:read",
    "asset:read",
    "asset:write",
    "brandtemplate:meta:read",
    "brandtemplate:content:read",
)
_STATE_TTL_SECONDS = 600.0


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def generate_pkce_pair() -> Tuple[str, str]:
    """Generates a cryptographic PKCE (verifier, S256 challenge) pair."""
    verifier = _b64url(secrets.token_bytes(32))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


class CanvaOAuthManager:
    """Handles Canva OAuth2 PKCE login, token storage, and refresh cleanly."""

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        redirect_uri: Optional[str] = None,
        token_path: Optional[str] = None,
        mcp_url: Optional[str] = None,
        scopes: Optional[List[str]] = None,
    ):
        self.client_id = (client_id if client_id is not None else settings.secrets.canva_client_id) or ""
        self.client_secret = (
            client_secret if client_secret is not None else settings.secrets.canva_client_secret
        ) or ""
        self.redirect_uri = (
            redirect_uri
            if redirect_uri is not None
            else settings.secrets.canva_redirect_uri
        ) or "http://127.0.0.1:8000/api/mcp/canva/callback"
        raw_token = token_path or settings.secrets.canva_token_path or "storage/secrets/canva_token.json"
        self.token_path = os.path.abspath(raw_token)
        self.state_path = os.path.join(os.path.dirname(self.token_path), "canva_oauth_state.json")
        self.mcp_url = (mcp_url or settings.secrets.canva_mcp_url or DEFAULT_CANVA_MCP_URL).rstrip("/")
        self.scopes = list(scopes) if scopes else list(DEFAULT_CANVA_SCOPES)
        self._lock = asyncio.Lock()
        self._endpoints_cache: Optional[Tuple[str, str]] = None

    def is_configured(self) -> bool:
        return bool(self.client_id.strip() and self.client_secret.strip())

    def has_token(self) -> bool:
        data = self._read_json(self.token_path)
        return bool(data and (data.get("access_token") or data.get("refresh_token")))

    @staticmethod
    def _read_json(path: str) -> Optional[Dict[str, Any]]:
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                parsed = json.load(f)
            return parsed if isinstance(parsed, dict) else None
        except Exception as exc:
            logger.warning(f"Failed reading JSON from '{path}': {exc}")
            return None

    @staticmethod
    def _write_json(path: str, payload: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    async def discover_endpoints(self) -> Tuple[str, str]:
        """Resolves official OAuth authorization & token URLs via RFC 9728/8414 with fallbacks."""
        if self._endpoints_cache is not None:
            return self._endpoints_cache

        parsed = urlparse(self.mcp_url)
        origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else "https://api.canva.com"
        prm_url = f"{origin}/.well-known/oauth-protected-resource{parsed.path}"

        auth_url = DEFAULT_AUTHORIZE_URL
        token_url = DEFAULT_TOKEN_URL
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                prm = await client.get(prm_url)
                auth_origin = "https://www.canva.com"
                if prm.status_code == 200:
                    servers = prm.json().get("authorization_servers") or []
                    if servers and isinstance(servers[0], str):
                        auth_origin = servers[0].rstrip("/")
                meta = await client.get(f"{auth_origin}/.well-known/oauth-authorization-server")
                if meta.status_code == 200:
                    data = meta.json()
                    auth_url = str(data.get("authorization_endpoint") or auth_url)
                    token_url = str(data.get("token_endpoint") or token_url)
        except Exception as exc:
            logger.debug(f"Canva OAuth metadata discovery fallback used: {exc}")

        self._endpoints_cache = (auth_url, token_url)
        return self._endpoints_cache

    def _load_pending_states(self) -> Dict[str, Dict[str, Any]]:
        raw = self._read_json(self.state_path) or {}
        now = time.time()
        return {
            k: v
            for k, v in raw.items()
            if isinstance(v, dict) and float(v.get("created_at", 0.0)) + _STATE_TTL_SECONDS > now
        }

    async def build_authorize_url(self) -> str:
        """Creates a PKCE-protected Canva OAuth authorization URL and persists CSRF state."""
        if not self.is_configured():
            raise RuntimeError(
                "Canva MCP is not configured. Set CANVA_CLIENT_ID and CANVA_CLIENT_SECRET in .env."
            )

        auth_endpoint, _ = await self.discover_endpoints()
        verifier, challenge = generate_pkce_pair()
        state = _b64url(secrets.token_bytes(24))

        pending = self._load_pending_states()
        pending[state] = {
            "code_verifier": verifier,
            "redirect_uri": self.redirect_uri,
            "created_at": time.time(),
        }
        self._write_json(self.state_path, pending)

        params = {
            "response_type": "code",
            "client_id": self.client_id.strip(),
            "redirect_uri": self.redirect_uri,
            "scope": " ".join(self.scopes),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        return f"{auth_endpoint}?{urlencode(params)}"

    async def _post_token_form(self, token_url: str, form_data: Dict[str, str]) -> Dict[str, Any]:
        basic_raw = f"{self.client_id.strip()}:{self.client_secret.strip()}".encode("utf-8")
        basic_b64 = base64.b64encode(basic_raw).decode("ascii")
        headers = {
            "Authorization": f"Basic {basic_b64}",
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(token_url, data=form_data, headers=headers)
        if res.status_code != 200:
            safe_detail = settings.mask_secret(res.text[:300])
            raise RuntimeError(f"Canva token exchange failed (HTTP {res.status_code}): {safe_detail}")
        data = res.json()
        if not isinstance(data, dict) or not data.get("access_token"):
            raise RuntimeError("Canva token response did not include access_token.")
        return data

    def _save_token_payload(self, token_data: Dict[str, Any], previous: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        expires_in = float(token_data.get("expires_in") or 3600)
        saved = {
            "access_token": token_data["access_token"],
            "refresh_token": token_data.get("refresh_token") or (previous or {}).get("refresh_token"),
            "token_type": token_data.get("token_type", "Bearer"),
            "scope": token_data.get("scope") or (previous or {}).get("scope") or " ".join(self.scopes),
            "expires_at": time.time() + max(60.0, expires_in - 60.0),
            "updated_at": time.time(),
        }
        self._write_json(self.token_path, saved)
        return saved

    async def exchange_code(self, code: str, state: str) -> Dict[str, Any]:
        """Validates CSRF state and exchanges OAuth authorization code + PKCE verifier for tokens."""
        if not code or not state:
            raise ValueError("Missing 'code' or 'state' in Canva OAuth callback.")

        pending = self._load_pending_states()
        entry = pending.pop(state, None)
        self._write_json(self.state_path, pending)
        if not entry:
            raise PermissionError("Invalid or expired OAuth state. Restart login from /api/mcp/canva/login.")

        _, token_url = await self.discover_endpoints()
        token_data = await self._post_token_form(
            token_url,
            {
                "grant_type": "authorization_code",
                "code": code.strip(),
                "code_verifier": str(entry["code_verifier"]),
                "redirect_uri": str(entry.get("redirect_uri") or self.redirect_uri),
            },
        )
        return self._save_token_payload(token_data)

    async def refresh_access_token(self) -> Dict[str, Any]:
        """Refreshes the Canva access token using the stored refresh_token."""
        existing = self._read_json(self.token_path) or {}
        refresh_token = existing.get("refresh_token")
        if not refresh_token:
            raise PermissionError(
                "Canva token expired and no refresh_token is stored. Re-authorize at /api/mcp/canva/login."
            )
        _, token_url = await self.discover_endpoints()
        token_data = await self._post_token_form(
            token_url,
            {
                "grant_type": "refresh_token",
                "refresh_token": str(refresh_token),
            },
        )
        return self._save_token_payload(token_data, previous=existing)

    async def get_valid_access_token(self, force_refresh: bool = False) -> str:
        """Returns a valid Bearer access token, refreshing automatically when needed."""
        if not self.is_configured():
            raise RuntimeError(
                "Canva MCP is not configured. Set CANVA_CLIENT_ID and CANVA_CLIENT_SECRET in .env."
            )
        async with self._lock:
            token_data = self._read_json(self.token_path)
            if not token_data:
                raise PermissionError(
                    "Canva account is not connected yet. Open http://127.0.0.1:8000/api/mcp/canva/login in your browser to authorize."
                )
            expires_at = float(token_data.get("expires_at") or 0.0)
            access_token = str(token_data.get("access_token") or "")
            if force_refresh or not access_token or time.time() >= expires_at:
                refreshed = await self.refresh_access_token()
                return str(refreshed["access_token"])
            return access_token

    def disconnect(self) -> bool:
        removed = False
        for target in (self.token_path, self.state_path):
            if os.path.exists(target):
                os.remove(target)
                removed = True
        return removed

    def status(self) -> Dict[str, Any]:
        token_data = self._read_json(self.token_path) or {}
        expires_at = float(token_data.get("expires_at") or 0.0)
        has_access = bool(token_data.get("access_token"))
        return {
            "configured": self.is_configured(),
            "connected": bool(has_access or token_data.get("refresh_token")),
            "token_valid": bool(has_access and time.time() < expires_at),
            "redirect_uri": self.redirect_uri,
            "mcp_url": self.mcp_url,
            "login_path": "/api/mcp/canva/login",
            "scopes": str(token_data.get("scope") or "").split() if token_data.get("scope") else self.scopes,
        }
