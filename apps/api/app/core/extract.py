"""Indicator extraction with character spans.

Regex is used as a transparent first-pass extractor. Every candidate records
where it came from so an analyst can verify it in the original text. GLiNER
proposals (see docs/ai-models.md) enter through `merge_proposals` and must
pass the same validators.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .normalize import (
    UPI_PSPS,
    normalize_domain,
    normalize_email,
    normalize_handle,
    normalize_phone,
    normalize_upi,
    normalize_url,
)

EXTRACTOR_VERSION = "regex-0.1"

# Indicator types
URL = "url"
DOMAIN = "domain"
UPI = "upi"
PHONE = "phone"
EMAIL = "email"
HANDLE = "handle"
WALLET = "wallet"

# Types that describe a specific actor-controlled identifier (high specificity).
HIGH_SPECIFICITY = {UPI, PHONE, HANDLE, EMAIL, WALLET}
# Types that are shared, non-specific infrastructure. Never a link on their own.
INFRASTRUCTURE = {"ip", "asn", "nameserver", "registrar", "cert_fp"}
# Records that identify a location on the web.
WEB = {URL, DOMAIN}

# Second-level TLDs commonly abused; used to extract bare domains from text.
_GTLD = (
    r"(?:com|in|net|org|co|io|xyz|top|shop|site|online|info|club|app|link|live|"
    r"buzz|icu|ru|tk|ml|ga|cf|gq|example|invalid|test|website|space|store|fun|pro)"
)

_URL_RE = re.compile(r"(?i)\bhttps?://[^\s<>\"'\)\]]+")
_BARE_DOMAIN_RE = re.compile(
    rf"(?i)(?<![\w@.-])((?:[a-z0-9](?:[a-z0-9-]{{0,61}}[a-z0-9])?\.)+{_GTLD})(?![a-z0-9-])(?::\d+)?(?:/[^\s<>\"'\)\]]*)?"
)
_PHONE_RE = re.compile(
    r"(?<![\d+])(?:\+?91[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5}(?!\d)"
)
_AT_TOKEN_RE = re.compile(r"(?i)(?<![\w.+\-])[a-z0-9][a-z0-9._\-+]{0,63}@[a-z][a-z0-9.\-]{1,62}[a-z0-9]")
_HANDLE_RE = re.compile(r"(?<![\w@])@[a-zA-Z][a-zA-Z0-9_]{4,31}\b")
_TRIM_CHARS = ".,;:!?)]}>\"'"

# Basic URLs/emails appear inside longer matches; we resolve overlaps by type.
_PRIORITY = {URL: 5, EMAIL: 4, UPI: 4, HANDLE: 3, PHONE: 2, WALLET: 3, DOMAIN: 1}


@dataclass(frozen=True)
class Indicator:
    type: str
    value: str
    raw: str
    start: int
    end: int
    extractor: str = EXTRACTOR_VERSION
    confidence: float = 1.0

    def as_dict(self) -> dict:
        return asdict(self)


def _spans_overlap(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def is_valid_domain(domain: str) -> bool:
    if not domain or len(domain) > 253 or "." not in domain:
        return False
    labels = domain.split(".")
    if any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", lb) for lb in labels):
        return False
    return not labels[-1].isdigit()


def is_valid_upi(token: str) -> bool:
    """UPI IDs look like `name@psp` with a dot-free PSP handle."""
    if token.count("@") != 1:
        return False
    local, psp = token.split("@")
    if not local or "." in psp or not re.fullmatch(r"[a-z][a-z0-9]{1,31}", psp):
        return False
    # Unknown PSP handles are still accepted only if they look like a handle,
    # otherwise Gmail-style addresses without a dot would be misread as UPI.
    return psp in UPI_PSPS or psp.isalpha()


def is_valid_url(value: str) -> bool:
    m = re.match(r"(?i)^https?://([^/?#:]+)", value)
    return bool(m) and is_valid_domain(normalize_domain(m.group(1)))


def _find_urls(text: str) -> list[Indicator]:
    out = []
    for m in _URL_RE.finditer(text):
        raw = m.group(0).rstrip(_TRIM_CHARS)
        if not raw or not is_valid_url(raw):
            continue
        out.append(Indicator(URL, normalize_url(raw), raw, m.start(), m.start() + len(raw)))
    return out


def _find_bare_domains(text: str, taken: list[Indicator]) -> list[Indicator]:
    out = []
    for m in _BARE_DOMAIN_RE.finditer(text):
        span = (m.start(1), m.end(1))
        if any(_spans_overlap(span, (t.start, t.end)) for t in taken):
            continue
        host = m.group(1)
        domain = normalize_domain(host)
        if not is_valid_domain(domain):
            continue
        out.append(Indicator(DOMAIN, domain, host, span[0], span[1]))
    return out


def _find_phones(text: str) -> list[Indicator]:
    out = []
    for m in _PHONE_RE.finditer(text):
        raw = m.group(0)
        value = normalize_phone(raw)
        if not value.startswith("+91") or len(value) != 13:
            continue
        out.append(Indicator(PHONE, value, raw, m.start(), m.end()))
    return out


def _find_at_tokens(text: str) -> tuple[list[Indicator], list[Indicator]]:
    """Return (upi, email) candidates from `local@domain` tokens."""
    upis, emails = [], []
    for m in _AT_TOKEN_RE.finditer(text):
        raw = m.group(0)
        if "." in raw.split("@", 1)[1]:
            emails.append(Indicator(EMAIL, normalize_email(raw), raw, m.start(), m.end()))
        elif is_valid_upi(raw):
            upis.append(Indicator(UPI, normalize_upi(raw), raw, m.start(), m.end()))
    return upis, emails


def _find_handles(text: str, taken: list[Indicator]) -> list[Indicator]:
    out = []
    for m in _HANDLE_RE.finditer(text):
        span = (m.start(), m.end())
        if any(_spans_overlap(span, (t.start, t.end)) for t in taken):
            continue
        out.append(Indicator(HANDLE, normalize_handle(m.group(0)), m.group(0), *span))
    return out


def _resolve_overlaps(indicators: list[Indicator]) -> list[Indicator]:
    """Drop candidates whose spans are covered by a higher-priority type.

    A URL span contains a domain candidate, so the domain is dropped. Handles
    never overlap UPI/email tokens. `url` vs `domain` is the main conflict.
    """
    ordered = sorted(indicators, key=lambda i: (-_PRIORITY.get(i.type, 0), i.start))
    kept: list[Indicator] = []
    for ind in ordered:
        if any(_spans_overlap((ind.start, ind.end), (k.start, k.end)) for k in kept):
            continue
        kept.append(ind)
    return sorted(kept, key=lambda i: (i.start, i.end, i.type))


def _derive_domains(text: str, indicators: list[Indicator]) -> list[Indicator]:
    """Add a domain indicator for every URL, so shared hosting names link too.

    The domain span points at the host inside the original URL text.
    """
    out = []
    for ind in indicators:
        if ind.type != URL:
            continue
        host = normalize_domain(ind.value)
        # locate the host inside the raw URL as it appeared in the text
        raw_host = re.sub(r"(?i)^https?://", "", ind.raw).split("/", 1)[0]
        raw_host = raw_host.split("?", 1)[0]
        pos = text.find(raw_host, ind.start, ind.end)
        start = pos if pos >= 0 else ind.start
        out.append(Indicator(DOMAIN, host, raw_host, start, start + len(raw_host)))
    return out


def _dedupe(indicators: list[Indicator]) -> list[Indicator]:
    seen: set[tuple[str, str]] = set()
    out = []
    for ind in sorted(indicators, key=lambda i: (i.start, i.end)):
        key = (ind.type, ind.value)
        if key in seen:
            continue
        seen.add(key)
        out.append(ind)
    return out


def extract_indicators(text: str) -> list[Indicator]:
    """Extract indicators from complaint text with source spans."""
    if not text:
        return []
    urls = _find_urls(text)
    phones = _find_phones(text)
    upis, emails = _find_at_tokens(text)
    handles = _find_handles(text, urls + upis + emails)
    domains = _find_bare_domains(text, urls + emails + upis)
    all_inds = urls + phones + upis + emails + handles + domains
    resolved = _resolve_overlaps(all_inds)
    return _dedupe(_derive_domains(text, resolved) + resolved)


def merge_proposals(
    text: str, candidates: list[dict], existing: list[Indicator] | None = None
) -> list[Indicator]:
    """Validate externally proposed entities (e.g. from GLiNER).

    Each candidate is `{"type", "text", "score"}`. Proposals must be found in
    the text and pass the same validators; they can only add new indicators.
    """
    base = list(existing if existing is not None else extract_indicators(text))
    taken = {(i.type, i.value) for i in base}
    out = list(base)
    for cand in candidates:
        ctype = cand.get("type")
        raw = (cand.get("text") or "").strip()
        if not raw or ctype not in _NORMALISERS:
            continue
        start = text.find(raw)
        if start < 0:
            continue
        value = _NORMALISERS[ctype](raw)
        if value is None or (ctype, value) in taken:
            continue
        taken.add((ctype, value))
        out.append(
            Indicator(
                ctype, value, raw, start, start + len(raw),
                extractor=str(cand.get("extractor", "proposal")),
                confidence=float(cand.get("score", 0.5)),
            )
        )
    return _dedupe(_resolve_overlaps(out))


def _norm_domain(raw: str) -> str | None:
    d = normalize_domain(raw)
    return d if is_valid_domain(d) else None


def _norm_url(raw: str) -> str | None:
    return normalize_url(raw) if is_valid_url(raw) else None


def _norm_upi(raw: str) -> str | None:
    return normalize_upi(raw) if is_valid_upi(raw.strip()) else None


def _norm_phone(raw: str) -> str | None:
    v = normalize_phone(raw)
    return v if len(v) == 13 else None


def _norm_email(raw: str) -> str | None:
    return normalize_email(raw) if re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", raw, re.I) else None


def _norm_handle(raw: str) -> str | None:
    return normalize_handle(raw) if re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{4,31}", raw.strip()) else None


_NORMALISERS = {
    URL: _norm_url,
    DOMAIN: _norm_domain,
    UPI: _norm_upi,
    PHONE: _norm_phone,
    EMAIL: _norm_email,
    HANDLE: _norm_handle,
}


def group_by_type(indicators: list[Indicator]) -> dict[str, set[str]]:
    grouped: dict[str, set[str]] = {}
    for ind in indicators:
        grouped.setdefault(ind.type, set()).add(ind.value)
    return grouped
