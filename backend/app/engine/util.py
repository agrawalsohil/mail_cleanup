"""Small pure helpers shared by the cleanup engine and the scan aggregation."""

from __future__ import annotations

from email.utils import parseaddr


def sender_address(from_header: str) -> str:
    """Extract the bare email address (lower-cased) from a From header.

    'Acme News <news@acme.com>' -> 'news@acme.com'
    """
    _, addr = parseaddr(from_header or "")
    return addr.strip().lower()


def sender_domain(from_header: str) -> str:
    """Extract the domain part of the sender address, lower-cased.

    'Acme News <news@acme.com>' -> 'acme.com'. Returns '' if unparseable.
    """
    addr = sender_address(from_header)
    return addr.split("@", 1)[1] if "@" in addr else ""


def domain_matches(domain: str, candidates: list[str]) -> bool:
    """True if *domain* equals or is a subdomain of any entry in *candidates*.

    'mail.acme.com' matches candidate 'acme.com'.
    """
    domain = domain.lower()
    for c in candidates:
        c = c.lower()
        if domain == c or domain.endswith("." + c):
            return True
    return False
