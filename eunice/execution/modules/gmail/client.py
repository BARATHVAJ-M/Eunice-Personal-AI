"""Google Gmail API service client builder."""
from typing import Any
from .auth import GmailAuthenticator


class GmailClientBuilder:
    """Builds and caches the Google Gmail v1 service instance."""

    def __init__(self, authenticator: GmailAuthenticator = None):
        self.authenticator = authenticator or GmailAuthenticator()
        self._service = None

    def get_service(self) -> Any:
        if self._service is None:
            try:
                from googleapiclient.discovery import build
            except ImportError:
                raise ImportError("Run: pip install google-api-python-client")

            creds = self.authenticator.get_credentials()
            self._service = build("gmail", "v1", credentials=creds)

        return self._service
