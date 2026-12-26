from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit
import hashlib
import ipaddress
import socket


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme.lower() != "https" or not parts.hostname:
        raise ValueError("Only HTTPS source URLs are accepted")
    host = parts.hostname.lower()
    if parts.username or parts.password:
        raise ValueError("Credentials in source URLs are not allowed")
    try:
        ip = ipaddress.ip_address(host)
        if not ip.is_global:
            raise ValueError("Private or non-public IP addresses are not allowed")
    except ValueError as exc:
        if "not allowed" in str(exc):
            raise
        # Domain names are resolved at fetch time by the HTTP client.
    path = parts.path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, parts.query, ""))


def get_domain(url: str) -> str:
    host = urlsplit(url).hostname or ""
    return host.removeprefix("www.").lower()


def text_hash(title: str, summary: str) -> str:
    normalized = " ".join(title.lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def assess_verification(published_at: datetime, source_weight: float, corroborating_domains: list[str], min_sources: int = 2) -> tuple[str, float]:
    now = datetime.now(timezone.utc)
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    age_hours = max(0.0, (now - published_at).total_seconds() / 3600)
    independent_count = len(set(corroborating_domains)) + 1
    if age_hours > 72:
        return "stale", 0.0
    if independent_count >= min_sources and source_weight >= 0.5:
        return "corroborated", min(1.0, 0.55 + 0.1 * min(independent_count - 1, 3) + 0.2 * source_weight)
    return "unverified", min(0.49, 0.2 + 0.3 * source_weight)


def safe_feed_url(url: str) -> str:
    canonical = canonicalize_url(url)
    host = urlsplit(canonical).hostname
    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"Cannot resolve source host: {host}") from exc
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global:
            raise ValueError("Source resolves to a private or non-public address")
    return canonical
