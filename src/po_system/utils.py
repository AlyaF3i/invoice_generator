from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from pathlib import Path


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    value = str(value).replace("\r", " ").replace("\n", " ")
    return re.sub(r"\s+", " ", value).strip()


def parse_float(value: object, default: float = 0.0) -> float:
    if value is None:
        return default
    text = clean_text(str(value))
    if not text:
        return default
    text = text.replace(",", "")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return default
    return float(match.group(0))


def parse_int(value: object, default: int = 0) -> int:
    try:
        return int(parse_float(value, float(default)))
    except Exception:
        return default


def slugify(value: str, default: str = "unknown") -> str:
    text = clean_text(value).lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text or default


def ensure_directory(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def format_money(value: float) -> str:
    return f"{value:,.2f}"


def ensure_date(value: object) -> date:
    if isinstance(value, date):
        return value
    text = clean_text(str(value))
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return date.today()


def generate_reference(prefix: str, purchase_order_number: str, current_date: date) -> str:
    base = f"{purchase_order_number}|{current_date.isoformat()}"
    token = hashlib.sha1(base.encode("utf-8")).hexdigest()[:6].upper()
    return f"{prefix}/{current_date.year}/{current_date.month:02d}/{token}"


def split_po_box(address: str) -> tuple[str, str]:
    text = clean_text(address)
    if not text:
        return "", ""
    match = re.search(r"(P\.?\s*O\.?\s*BOX(?:\s*NO)?\s*[:#]?\s*[A-Z0-9-]+)", text, re.IGNORECASE)
    if not match:
        return "", text
    po_box = clean_text(match.group(1))
    location = clean_text(text.replace(match.group(1), "").strip(" ,"))
    return po_box, location
