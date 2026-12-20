"""Normalisation of indicators.

Normalised values are what correlation matches on. Raw values are always kept
separately by the caller so evidence stays faithful to the source text.
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit

# Common UPI payment service provider handles. A token `x@y` where `y` has no
# dot is treated as a UPI ID candidate; a dotted domain part is an email.
UPI_PSPS = {
    "oksbi", "okhdfcbank", "okicici", "okaxis", "okbizaxis", "paytm", "ybl",
    "ibl", "axl", "upi", "apl", "waaxis", "wahdfcbank", "wasbi", "waicici",
    "airtel", "airtelpaymentsbank", "fbl", "freecharge", "jupiteraxis",
    "indus", "idfcbank", "kotak", "yapl", "sliceaxis", "naviaxis", "tapicici",
}

_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*://", re.I)
_DEFAULT_PORTS = {"http": "80", "https": "443"}


def nfc(text: str) -> str:
    """Unicode NFC normalisation used before hashing complaint text."""
    return unicodedata.normalize("NFC", text)


def to_ascii_lower(text: str) -> str:
    return text.strip().lower()


def normalize_phone(raw: str) -> str:
    """Return E.164-style Indian mobile number `+91XXXXXXXXXX`.

    Accepts `+91 98765 43210`, `09876543210`, `919876543210` and plain
    10-digit forms. Returns the stripped input unchanged if it is not a
    plausible Indian mobile number.
    """
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    elif len(digits) == 13 and digits.startswith("091"):
        digits = digits[3:]
    if len(digits) == 10 and digits[0] in "6789":
        return "+91" + digits
    return raw.strip()


def normalize_upi(raw: str) -> str:
    return to_ascii_lower(raw)


def normalize_email(raw: str) -> str:
    return to_ascii_lower(raw)


def normalize_handle(raw: str) -> str:
    return "@" + raw.strip().lstrip("@").lower()


def normalize_domain(raw: str) -> str:
    host = raw.strip().lower().rstrip(".")
    if "://" in host:
        host = (urlsplit(host).hostname or "").lower()
    if "@" in host:  # tolerate user@host input
        host = host.rsplit("@", 1)[1]
    host = host.split("/", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    host = re.sub(r":\d+$", "", host)
    return host


def normalize_url(raw: str) -> str:
    """Lower-case scheme and host, drop `www.`, default ports and fragments."""
    raw = raw.strip()
    candidate = raw if _SCHEME_RE.match(raw) else "http://" + raw
    parts = urlsplit(candidate)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        return raw.lower()
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = parts.port
    netloc = host
    if port and str(port) != _DEFAULT_PORTS.get(scheme):
        netloc = f"{host}:{port}"
    path = parts.path or "/"
    if len(path) > 1:
        path = path.rstrip("/")
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def domain_from_url(raw: str) -> str:
    return normalize_domain(raw)
