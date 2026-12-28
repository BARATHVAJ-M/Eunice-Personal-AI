"""SSRF & URL scheme validation helpers for EUNICE web capabilities."""
import ipaddress
import socket
from typing import Union
from urllib.parse import urlparse

_ALLOWED_SCHEMES = frozenset({"http", "https"})
_BLOCKED_HOSTNAMES = frozenset({
    "localhost",
    "localhost.localdomain",
    "0.0.0.0",
    "::",
    "::1",
})

IPAddress = Union[ipaddress.IPv4Address, ipaddress.IPv6Address]


def _is_blocked_ip(ip_obj: IPAddress) -> bool:
    """Returns True if the IP (or its unwrapped IPv4-mapped address) is non-public."""
    candidates: list[IPAddress] = [ip_obj]
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        candidates.append(ip_obj.ipv4_mapped)

    for candidate in candidates:
        if (
            candidate.is_private
            or candidate.is_loopback
            or candidate.is_link_local
            or candidate.is_reserved
            or candidate.is_multicast
            or candidate.is_unspecified
        ):
            return True
    return False


def validate_public_http_url(raw_url: str) -> str:
    """
    Validates that raw_url is a public HTTP/HTTPS URL and blocks SSRF targets:
    - Non-HTTP(S) schemes and empty hostnames
    - Trailing-dot or local hostnames (localhost, localhost.localdomain, *.localhost, *.local, 0.0.0.0, ::, ::1)
    - Private, loopback, link-local, reserved, multicast, unspecified IP literals (including IPv4-mapped IPv6)
    - DNS-resolved private/loopback/reserved IPs (allowing offline socket.gaierror cleanly)
    """
    if not isinstance(raw_url, str):
        raise ValueError("URL must be a string.")
    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("URL must not be empty.")

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise ValueError(f"Unsupported URL scheme '{parsed.scheme}': only http:// and https:// are allowed.")

    if not parsed.hostname:
        raise ValueError("URL must contain a valid hostname.")

    host = parsed.hostname.rstrip(".").lower()
    if not host:
        raise ValueError("URL must contain a valid non-empty hostname.")

    # Strip IPv6 zone identifier if present (e.g., fe80::1%eth0)
    host_no_zone = host.split("%", 1)[0]

    if (
        host_no_zone in _BLOCKED_HOSTNAMES
        or host_no_zone.endswith(".localhost")
        or host_no_zone.endswith(".local")
    ):
        raise ValueError(f"Access to local or restricted hostname '{parsed.hostname}' is blocked.")

    # Check IP literal directly first
    try:
        ip_obj = ipaddress.ip_address(host_no_zone)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if _is_blocked_ip(ip_obj):
            raise ValueError(f"Access to non-public IP address '{parsed.hostname}' is blocked.")
        return cleaned

    # Resolve hostname via DNS when available; allow offline socket.gaierror cleanly
    try:
        addr_infos = socket.getaddrinfo(host_no_zone, None)
    except socket.gaierror:
        return cleaned

    for info in addr_infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        resolved_raw = str(sockaddr[0]).split("%", 1)[0]
        try:
            resolved_ip = ipaddress.ip_address(resolved_raw)
        except ValueError:
            continue
        if _is_blocked_ip(resolved_ip):
            raise ValueError(
                f"Hostname '{parsed.hostname}' resolves to blocked non-public IP '{resolved_raw}'."
            )

    return cleaned
