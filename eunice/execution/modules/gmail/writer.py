"""Email draft creation and sending via Gmail API."""
from typing import Dict, Any
import base64
from email.mime.text import MIMEText
from .client import GmailClientBuilder


class GmailWriter:
    """Handles drafting and sending emails."""

    def __init__(self, client_builder: GmailClientBuilder = None):
        self.builder = client_builder or GmailClientBuilder()

    @staticmethod
    def _create_raw_message(to: str, subject: str, body: str) -> Dict[str, str]:
        message = MIMEText(body)
        message["to"] = to
        message["subject"] = subject
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        return {"raw": raw}

    def create_draft(self, to: str, subject: str, body: str) -> Dict[str, Any]:
        """Creates a native Gmail draft so user can review it in Gmail."""
        service = self.builder.get_service()
        raw_msg = self._create_raw_message(to, subject, body)
        draft = service.users().drafts().create(
            userId="me",
            body={"message": raw_msg}
        ).execute()

        return {
            "draft_id": draft["id"],
            "to": to,
            "subject": subject,
            "message": "Draft created successfully in your Gmail inbox."
        }

    def send_email(self, to: str, subject: str, body: str) -> Dict[str, Any]:
        """Sends an email directly through the Gmail API."""
        service = self.builder.get_service()
        raw_msg = self._create_raw_message(to, subject, body)
        sent = service.users().messages().send(
            userId="me",
            body=raw_msg
        ).execute()

        return {
            "sent_id": sent["id"],
            "to": to,
            "subject": subject,
            "message": "Email sent successfully."
        }
