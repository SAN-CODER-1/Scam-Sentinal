"""Website and content fingerprints used for campaign correlation.

- DOM skeleton hash: structure with text, scripts, styles and volatile
  attributes removed. Equal hashes mean the same page template.
- SimHash (64-bit): near-duplicate detection over visible text.
- dHash (64-bit): perceptual hash of a screenshot, when Pillow is available.

None of these are proof of common ownership; they are similarity signals.
"""

from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser

FINGERPRINT_VERSION = "fp-0.1"

_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_SKIP_CONTENT = {"script", "style", "noscript", "template", "svg"}
_VOLATILE_ATTRS = {
    "nonce", "integrity", "crossorigin", "srcset", "sizes", "style", "id", "class",
    "data-reactid", "data-reactroot", "fetchpriority", "loading", "decoding",
}
_VOLATILE_ATTR_PREFIXES = ("on", "data-v-", "data-react", "data-next", "data-nuxt", "data-hid")
_VOLATILE_VALUE_RE = re.compile(
    r"(?:[0-9a-f]{8,}|\b\d{10,}\b|\?v=[\w.]+|&(?:amp;)?v=[\w.]+|/static/[\w./-]+\.(?:js|css))", re.I
)
_BUILD_ASSET_RE = re.compile(r"(?:/static/|/assets/|/build/|/_next/)[\w./-]+\.(?:js|css|woff2?)", re.I)


class _SkeletonParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _SKIP_CONTENT:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        kept = []
        for name, value in attrs:
            name_l = name.lower()
            if name_l in _VOLATILE_ATTRS or name_l.startswith(_VOLATILE_ATTR_PREFIXES):
                continue
            if name_l in ("href", "src") and value and _BUILD_ASSET_RE.search(value):
                kept.append(f"{name_l}=<asset>")
            elif name_l in ("href", "src", "action"):
                cleaned = _VOLATILE_VALUE_RE.sub("<v>", value or "")
                kept.append(f"{name_l}={cleaned}")
            elif name_l in ("name", "rel", "type", "property", "http-equiv", "method", "role"):
                kept.append(f"{name_l}={value or ''}")
        kept.sort()
        self.parts.append(f"<{tag}{(' ' + ' '.join(kept)) if kept else ''}>")
        if tag in _VOID:
            self.parts.append("</>")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _SKIP_CONTENT:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if tag in _VOID or self._skip_depth:
            return
        self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        # Text is intentionally excluded: templates are compared by structure.
        return


def dom_skeleton(html: str) -> str:
    parser = _SkeletonParser()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:  # malformed markup never crashes inspection
        pass
    return "".join(parser.parts)


def dom_hash(html: str) -> str:
    return hashlib.sha256(dom_skeleton(html).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- text

_TAG_RE = re.compile(r"(?is)<(script|style)[^>]*>.*?</\1>|<[^>]+>")
_WS_RE = re.compile(r"\s+")


def visible_text(html_or_text: str) -> str:
    text = _TAG_RE.sub(" ", html_or_text or "")
    return _WS_RE.sub(" ", text).strip()


def _tokens(text: str) -> list[str]:
    words = re.findall(r"\w+", visible_text(text).lower())
    return words


def simhash64(text: str) -> int:
    """64-bit SimHash over word unigrams and character 4-grams."""
    feats: dict[str, int] = {}
    words = _tokens(text)
    for w in words:
        feats[w] = feats.get(w, 0) + 1
    compact = "".join(words)
    for i in range(max(0, len(compact) - 3)):
        g = compact[i : i + 4]
        feats[g] = feats.get(g, 0) + 1
    if not feats:
        return 0
    vector = [0] * 64
    for feat, weight in feats.items():
        h = int.from_bytes(hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest(), "big")
        for bit in range(64):
            vector[bit] += weight if (h >> bit) & 1 else -weight
    out = 0
    for bit in range(64):
        if vector[bit] > 0:
            out |= 1 << bit
    return out


def hamming64(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def simhash_hex(value: int) -> str:
    return f"{value:016x}"


def simhash_similarity(a: int, b: int) -> float:
    return 1.0 - hamming64(a, b) / 64.0


# --------------------------------------------------------------------------- image


def dhash64(image_bytes: bytes) -> int | None:
    """64-bit difference hash of an image. Requires Pillow (optional extra)."""
    try:
        import io

        from PIL import Image
    except Exception:
        return None
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("L").resize((9, 8))
        pixels = list(img.getdata())
    except Exception:
        return None
    bits = 0
    for row in range(8):
        for col in range(8):
            left = pixels[row * 9 + col]
            right = pixels[row * 9 + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return bits
