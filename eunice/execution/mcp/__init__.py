"""Model Context Protocol (MCP) Client Bridges (Canva, Gmail & Future External Servers)."""
from .canva import CanvaMCPClient, CanvaMCPConnector, CanvaOAuthManager
from .gmail import GmailMCPClient, GmailMCPConnector, GmailMCPOAuthManager

__all__ = [
    "CanvaMCPClient",
    "CanvaMCPConnector",
    "CanvaOAuthManager",
    "GmailMCPClient",
    "GmailMCPConnector",
    "GmailMCPOAuthManager",
]
