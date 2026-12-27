import ipaddress
from urllib.parse import urlparse, urlunparse

ALLOWED_LINKEDIN_HOSTS = {"linkedin.com", "www.linkedin.com"}


class UnsafeURLError(ValueError):
    """Raised when a URL fails scheme, host-allowlist, or SSRF safety checks."""


def validate_and_canonicalize_linkedin_url(raw_url: str, *, expected_kind: str = "any") -> str:
    """Validate an untrusted LinkedIn URL without performing any network request.

    Enforces HTTPS, strict host allowlist, rejects IP literals and private/loopback
    hosts, strips query/fragment tracking parameters, and normalizes the path.
    """
    if not raw_url or not isinstance(raw_url, str):
        raise UnsafeURLError("URL must be a non-empty string")

    candidate = raw_url.strip()
    if any(ch.isspace() for ch in candidate):
        raise UnsafeURLError("URL must not contain whitespace")

    parsed = urlparse(candidate)
    if parsed.scheme.lower() != "https":
        raise UnsafeURLError("Only https:// URLs are permitted")

    if parsed.username or parsed.password:
        raise UnsafeURLError("URLs with embedded credentials are rejected")

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise UnsafeURLError("URL must contain a valid hostname")

    try:
        ipaddress.ip_address(hostname)
        raise UnsafeURLError("IP literal hostnames are not permitted")
    except ValueError:
        pass

    if hostname not in ALLOWED_LINKEDIN_HOSTS:
        raise UnsafeURLError(f"Host '{hostname}' is not in the LinkedIn allowlist")

    if parsed.port not in (None, 443):
        raise UnsafeURLError("Non-standard ports are not permitted")

    path = parsed.path.rstrip("/") or "/"
    if expected_kind == "profile" and not (path.startswith("/in/") or path.startswith("/pub/")):
        raise UnsafeURLError("Profile URL must use a /in/ or /pub/ LinkedIn path")
    if expected_kind == "post" and not (
        "/posts/" in path or "/feed/update/" in path or "/pulse/" in path
    ):
        raise UnsafeURLError("Post URL must use a /posts/, /feed/update/, or /pulse/ LinkedIn path")

    canonical_host = "www.linkedin.com"
    return urlunparse(("https", canonical_host, path, "", "", ""))
