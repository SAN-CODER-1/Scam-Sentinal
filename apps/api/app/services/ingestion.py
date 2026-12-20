"""Complaint ingestion from CSV exports (stdlib only; XLSX is a planned extra).

Required columns: complaint_id, message, platform, reported_date.
Row-level validation errors are returned, never swallowed.
"""

from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..core.normalize import nfc

REQUIRED_COLUMNS = ("complaint_id", "message", "platform", "reported_date")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
INGEST_VERSION = "ingest-0.1"


@dataclass
class Complaint:
    complaint_id: str
    message: str
    platform: str = ""
    reported_date: str = ""
    source: str = "csv"
    text_hash: str = ""
    language_profile: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class RowError:
    row: int
    complaint_id: str
    error: str


@dataclass
class IngestReport:
    total_rows: int = 0
    accepted: list[Complaint] = field(default_factory=list)
    duplicates: list[Complaint] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)

    def summary(self) -> dict:
        return {
            "total_rows": self.total_rows,
            "accepted": len(self.accepted),
            "duplicates": len(self.duplicates),
            "errors": len(self.errors),
        }


def text_hash(text: str) -> str:
    """Hash of NFC-normalised text with collapsed whitespace and case folded."""
    normalised = re.sub(r"\s+", " ", nfc(text)).strip().casefold()
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def language_profile(text: str) -> str:
    """Coarse script profile: 'latin', 'tamil', 'mixed' or 'other'."""
    tamil = len(re.findall(r"[\u0B80-\u0BFF]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if tamil and latin:
        return "mixed"
    if tamil:
        return "tamil"
    if latin:
        return "latin"
    return "other"


def ingest_rows(rows: list[dict], source: str = "csv") -> IngestReport:
    report = IngestReport()
    seen_ids: set[str] = set()
    seen_hashes: set[str] = set()
    for idx, row in enumerate(rows, start=2):  # row 1 is the header
        report.total_rows += 1
        cid = str(row.get("complaint_id") or "").strip()
        message = str(row.get("message") or "").strip()
        missing = [c for c in REQUIRED_COLUMNS if not str(row.get(c) or "").strip()]
        if missing:
            report.errors.append(RowError(idx, cid, f"missing required field(s): {', '.join(missing)}"))
            continue
        reported = str(row["reported_date"]).strip()
        if not _DATE_RE.match(reported):
            report.errors.append(RowError(idx, cid, "reported_date must be YYYY-MM-DD"))
            continue
        if cid in seen_ids:
            report.errors.append(RowError(idx, cid, "duplicate complaint_id in batch"))
            continue
        if len(message) < 10:
            report.errors.append(RowError(idx, cid, "message too short to be a complaint narrative"))
            continue
        h = text_hash(message)
        complaint = Complaint(
            complaint_id=cid,
            message=nfc(message),
            platform=str(row.get("platform") or "").strip(),
            reported_date=reported,
            source=source,
            text_hash=h,
            language_profile=language_profile(message),
        )
        seen_ids.add(cid)
        if h in seen_hashes:
            report.duplicates.append(complaint)
            continue
        seen_hashes.add(h)
        report.accepted.append(complaint)
    return report


def load_complaints_csv(path: str | Path, source: str = "csv") -> IngestReport:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = reader.fieldnames or []
        missing = [c for c in REQUIRED_COLUMNS if c not in fields]
        if missing:
            raise ValueError(f"{path}: missing required column(s): {', '.join(missing)}")
        return ingest_rows(list(reader), source=source)
