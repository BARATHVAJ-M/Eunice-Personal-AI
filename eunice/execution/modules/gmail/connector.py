"""Gmail App Connector using shared DeclarativeConnector engine."""
from typing import Optional

from eunice.core.schemas.contracts import RiskLevel
from eunice.execution.core.base import ActionSpec, DeclarativeConnector
from .auth import GmailAuthenticator
from .client import GmailClientBuilder
from .reader import GmailReader
from .schemas import EmailComposeInput, GetEmailInput, ListUnreadInput, SearchEmailsInput
from .writer import GmailWriter


class GmailConnector(DeclarativeConnector):
    """Full-featured Gmail Connector supporting search, read, draft, and send."""

    def __init__(self, auth: Optional[GmailAuthenticator] = None):
        self.auth = auth or GmailAuthenticator()
        self.client_builder = GmailClientBuilder(self.auth)
        self.reader = GmailReader(self.client_builder)
        self.writer = GmailWriter(self.client_builder)

        super().__init__({
            "list_unread": ActionSpec(
                schema=ListUnreadInput,
                handler=lambda p: self.reader.list_unread(limit=p.limit),
                risk_level=RiskLevel.SAFE,
                description="Lists latest unread emails with snippets.",
                is_async=False,
            ),
            "search": ActionSpec(
                schema=SearchEmailsInput,
                handler=lambda p: self.reader.search_emails(query=p.query, limit=p.limit),
                risk_level=RiskLevel.SAFE,
                description="Searches emails using standard Gmail query syntax.",
                is_async=False,
            ),
            "get_email": ActionSpec(
                schema=GetEmailInput,
                handler=lambda p: self.reader.get_email_details(p.message_id),
                risk_level=RiskLevel.SAFE,
                description="Retrieves full text and details of an email by ID.",
                is_async=False,
            ),
            "create_draft": ActionSpec(
                schema=EmailComposeInput,
                handler=lambda p: self.writer.create_draft(to=p.to, subject=p.subject, body=p.body),
                risk_level=RiskLevel.SAFE,
                description="Creates a native draft in Gmail for user review.",
                is_async=False,
            ),
            "send_email": ActionSpec(
                schema=EmailComposeInput,
                handler=lambda p: self.writer.send_email(to=p.to, subject=p.subject, body=p.body),
                risk_level=RiskLevel.CRITICAL,
                description="Directly sends an email (requires human confirmation).",
                is_async=False,
            ),
        })

    @property
    def name(self) -> str:
        return "gmail"

    @property
    def description(self) -> str:
        return "Manages Gmail: search emails, read unread messages, create drafts, and send emails."

    def pre_execute_check(self) -> Optional[str]:
        if not self.auth.is_configured():
            return (
                f"Gmail is not configured yet. Set GMAIL_CREDENTIALS_PATH in .env "
                f"or place credentials JSON at '{self.auth.credentials_path}'."
            )
        return None

    def format_error(self, exc: Exception) -> str:
        return f"Gmail API Error: {exc}"
