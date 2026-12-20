"""Evidence hashing and manifests.

Artefacts are addressed by their SHA-256. A manifest lists every artefact with
its hash and a root hash over all of them, so a collection can be verified later
without trusting the storage layer.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

MANIFEST_VERSION = "manifest-0.1"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def content_address(data: bytes, root: str | Path) -> Path:
    """Write bytes to the evidence store under `<sha256>` and return the path."""
    digest = sha256_bytes(data)
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    target = root / digest
    if not target.exists():
        target.write_bytes(data)
    return target


@dataclass
class EvidenceItem:
    name: str
    kind: str
    sha256: str
    size_bytes: int
    source_ref: str = ""
    collected_at: str = field(default_factory=_now)


@dataclass
class Manifest:
    subject_type: str
    subject_id: str
    items: list[EvidenceItem]
    root_hash: str
    created_at: str = field(default_factory=_now)
    version: str = MANIFEST_VERSION

    def as_dict(self) -> dict:
        return {**asdict(self), "items": [asdict(i) for i in self.items]}

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), ensure_ascii=False, indent=2, sort_keys=True)


def compute_root_hash(items: list[EvidenceItem]) -> str:
    """Deterministic root over sorted (sha256, name) pairs."""
    h = hashlib.sha256()
    for item in sorted(items, key=lambda i: (i.sha256, i.name)):
        h.update(f"{item.sha256}  {item.name}\n".encode())
    return h.hexdigest()


def build_manifest(subject_type: str, subject_id: str, items: list[EvidenceItem]) -> Manifest:
    return Manifest(
        subject_type=subject_type,
        subject_id=subject_id,
        items=list(items),
        root_hash=compute_root_hash(items),
    )


def verify_manifest(manifest: Manifest | dict, resolver) -> tuple[bool, list[str]]:
    """Re-hash each item via `resolver(item) -> bytes | Path` and verify the root.

    Returns (ok, problems).
    """
    data = manifest.as_dict() if isinstance(manifest, Manifest) else manifest
    problems: list[str] = []
    items = [EvidenceItem(**i) if isinstance(i, dict) else i for i in data["items"]]
    for item in items:
        try:
            source = resolver(item)
            digest = sha256_file(source) if isinstance(source, (str, Path)) else sha256_bytes(source)
        except Exception as exc:  # noqa: BLE001 - report any resolution failure
            problems.append(f"{item.name}: cannot read ({exc})")
            continue
        if digest != item.sha256:
            problems.append(f"{item.name}: hash mismatch")
    if compute_root_hash(items) != data["root_hash"]:
        problems.append("root hash mismatch")
    return (not problems), problems
