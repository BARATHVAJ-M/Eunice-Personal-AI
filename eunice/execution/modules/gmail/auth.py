"""OAuth 2.0 Authentication and Token Management for Gmail (config/.env driven)."""
import json
import os
from typing import Optional
from eunice.foundation.config import settings

# Standard scopes required for reading, drafting, and sending
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify"
]


class GmailAuthenticator:
    """Manages Google OAuth2 credentials and token refresh using .env/settings paths."""

    def __init__(self, credentials_path: Optional[str] = None, token_path: Optional[str] = None):
        self.credentials_path = os.path.abspath(
            credentials_path or settings.secrets.gmail_credentials_path
        )
        self.token_path = os.path.abspath(
            token_path or settings.secrets.gmail_token_path
        )

    def is_configured(self) -> bool:
        """Checks if credentials JSON or cached token JSON is present."""
        return os.path.exists(self.credentials_path) or os.path.exists(self.token_path)

    @staticmethod
    def _validate_json_file(path: str) -> None:
        """Verifies a credential/token file is readable, non-empty valid JSON."""
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not data:
            raise ValueError(f"Gmail JSON file at '{path}' is empty or invalid.")

    def get_credentials(self):
        """Loads existing token or runs user OAuth flow if expired/missing."""
        try:
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from google.auth.transport.requests import Request
        except ImportError:
            raise ImportError(
                "Google auth libraries missing. Run: pip install google-api-python-client google-auth-oauthlib"
            )

        creds = None
        if os.path.exists(self.token_path):
            self._validate_json_file(self.token_path)
            creds = Credentials.from_authorized_user_file(self.token_path, GMAIL_SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(self.credentials_path):
                    raise FileNotFoundError(
                        f"Missing Gmail credentials file at '{self.credentials_path}'. "
                        "Set GMAIL_CREDENTIALS_PATH in .env or place gmail_credentials.json in storage/secrets/."
                    )
                self._validate_json_file(self.credentials_path)
                flow = InstalledAppFlow.from_client_secrets_file(self.credentials_path, GMAIL_SCOPES)
                creds = flow.run_local_server(port=0)

            os.makedirs(os.path.dirname(self.token_path), exist_ok=True)
            with open(self.token_path, "w", encoding="utf-8") as token:
                token.write(creds.to_json())

        return creds
