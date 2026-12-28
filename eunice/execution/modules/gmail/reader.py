"""Email searching, reading, and body cleaning for local LLM consumption."""
from typing import List, Dict, Any
import base64
import re
from .client import GmailClientBuilder


class GmailReader:
    """Handles searching and parsing emails into clean text."""

    def __init__(self, client_builder: GmailClientBuilder = None):
        self.builder = client_builder or GmailClientBuilder()

    @staticmethod
    def _clean_body_text(raw_text: str) -> str:
        """Strips HTML tags, multiple newlines, and excessive whitespace."""
        clean = re.sub(r"<[^>]+>", " ", raw_text)
        clean = re.sub(r"\s+", " ", clean).strip()
        return clean[:1200]  # Limit to 1200 characters to fit small model context

    def list_unread(self, limit: int = 5) -> List[Dict[str, Any]]:
        """Fetches recent unread emails."""
        return self.search_emails("is:unread", limit=limit)

    def search_emails(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Searches emails matching a Gmail query (e.g., 'from:amazon' or 'subject:invoice')."""
        service = self.builder.get_service()
        results = service.users().messages().list(userId="me", q=query, maxResults=limit).execute()
        messages = results.get("messages", [])

        email_list = []
        for msg_meta in messages:
            details = self.get_email_details(msg_meta["id"])
            if details:
                email_list.append(details)

        return email_list

    def get_email_details(self, message_id: str) -> Dict[str, Any]:
        """Retrieves subject, sender, date, and clean body text of a message."""
        service = self.builder.get_service()
        msg = service.users().messages().get(userId="me", id=message_id, format="full").execute()

        payload = msg.get("payload", {})
        headers = payload.get("headers", [])

        subject = "No Subject"
        sender = "Unknown"
        date_str = ""

        for h in headers:
            name = h.get("name", "").lower()
            if name == "subject":
                subject = h.get("value", "")
            elif name == "from":
                sender = h.get("value", "")
            elif name == "date":
                date_str = h.get("value", "")

        # Extract body text
        body = ""
        parts = payload.get("parts", [])
        if parts:
            for p in parts:
                if p.get("mimeType") == "text/plain" and "data" in p.get("body", {}):
                    raw_data = p["body"]["data"]
                    body = base64.urlsafe_b64decode(raw_data).decode("utf-8", errors="ignore")
                    break
        elif "body" in payload and "data" in payload["body"]:
            raw_data = payload["body"]["data"]
            body = base64.urlsafe_b64decode(raw_data).decode("utf-8", errors="ignore")

        return {
            "id": message_id,
            "thread_id": msg.get("threadId"),
            "subject": subject,
            "sender": sender,
            "date": date_str,
            "snippet": msg.get("snippet", ""),
            "body": self._clean_body_text(body or msg.get("snippet", ""))
        }
