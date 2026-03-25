from __future__ import annotations

import contextlib
import re
from pathlib import Path
from shutil import which

import pandas as pd
import pdfplumber
import tabula
import fitz

from po_system.models import CompanyInfo, LineItem, PurchaseOrderData
from po_system.utils import clean_text, parse_float, parse_int, split_po_box

try:
    from pdf2image import convert_from_path
    from rapidocr_onnxruntime import RapidOCR
except Exception:  # pragma: no cover - optional OCR runtime
    convert_from_path = None
    RapidOCR = None

try:
    import pytesseract
except Exception:  # pragma: no cover - optional OCR runtime
    pytesseract = None

try:
    from PIL import Image
except Exception:  # pragma: no cover - optional OCR runtime
    Image = None


ITEM_LINE_PATTERN = re.compile(
    r"^\s*(\d+)\s+\d+\s+(?:[A-Z0-9,./-]+\s+)?(.+?)\s+(\d+(?:\.\d+)?)\s+"
    r"(?:NO|NOS?|PC|PCS|EA|EACH)?\s*([\d,]+\.\d+)\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)\s*$",
    re.IGNORECASE,
)


def _clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [clean_text(str(col)) or f"column_{idx + 1}" for idx, col in enumerate(df.columns)]
    df = df.replace({r"^\s*$": pd.NA}, regex=True)
    df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")
    return df.reset_index(drop=True)


def _trim_rows(df: pd.DataFrame) -> pd.DataFrame:
    keep_rows: list[list[object]] = []
    for _, row in df.iterrows():
        values = [clean_text(str(cell)) for cell in row.tolist() if pd.notna(cell) and clean_text(str(cell))]
        if not values:
            continue
        joined = " ".join(values).lower()
        if "terms and condi" in joined:
            break
        if joined.startswith("sub total") or joined.startswith("subtotal"):
            break
        if sum(len(value) > 80 for value in values) >= 2:
            break
        keep_rows.append(row.tolist())
    return pd.DataFrame(keep_rows, columns=df.columns) if keep_rows else df.iloc[0:0].copy()


def _extract_text(pdf_path: Path) -> str:
    pages: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
    return "\n".join(pages)


def _extract_embedded_pdf_images(pdf_path: Path) -> list[bytes]:
    images: list[bytes] = []
    with contextlib.suppress(Exception):
        pdf = fitz.open(str(pdf_path))
        try:
            for page in pdf:
                for img in page.get_images(full=True):
                    xref = img[0]
                    base = pdf.extract_image(xref)
                    image_bytes = base.get("image")
                    if image_bytes:
                        images.append(image_bytes)
        finally:
            pdf.close()
    return images


def _resolve_tesseract_cmd(configured_path: str = "") -> str:
    candidates = []
    if configured_path:
        candidates.append(Path(configured_path))

    path_hit = which("tesseract")
    if path_hit:
        candidates.append(Path(path_hit))

    candidates.extend(
        [
            Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
            Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
            Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe",
        ]
    )

    for candidate in candidates:
        if candidate and candidate.exists():
            return str(candidate)
    return ""


def _extract_text_with_pytesseract(pdf_path: Path, dpi: int, tesseract_cmd: str = "") -> str:
    if convert_from_path is None or pytesseract is None:
        return ""

    resolved_cmd = _resolve_tesseract_cmd(tesseract_cmd)
    if not resolved_cmd:
        return ""

    with contextlib.suppress(Exception):
        pytesseract.pytesseract.tesseract_cmd = resolved_cmd
        images = convert_from_path(str(pdf_path), dpi=dpi)
        pages: list[str] = []
        for image in images:
            text = pytesseract.image_to_string(image, config="--oem 3 --psm 6")
            text = text.replace("\f", " ")
            cleaned_lines = [clean_text(line) for line in text.splitlines()]
            pages.append("\n".join(line for line in cleaned_lines if line))
        return "\n".join(page for page in pages if page)
    return ""


def _extract_embedded_image_text_with_pytesseract(pdf_path: Path, tesseract_cmd: str = "") -> str:
    if pytesseract is None or Image is None:
        return ""

    resolved_cmd = _resolve_tesseract_cmd(tesseract_cmd)
    if not resolved_cmd:
        return ""

    with contextlib.suppress(Exception):
        pytesseract.pytesseract.tesseract_cmd = resolved_cmd
        lines: list[str] = []
        for image_bytes in _extract_embedded_pdf_images(pdf_path):
            with Image.open(__import__("io").BytesIO(image_bytes)) as image:
                text = pytesseract.image_to_string(image, config="--oem 3 --psm 6")
                cleaned_lines = [clean_text(line) for line in text.replace("\f", " ").splitlines()]
                lines.extend(line for line in cleaned_lines if line)
        return "\n".join(lines)
    return ""


def _extract_text_with_rapidocr(pdf_path: Path, dpi: int) -> str:
    if convert_from_path is None or RapidOCR is None:
        return ""

    with contextlib.suppress(Exception):
        images = convert_from_path(str(pdf_path), dpi=dpi)
        engine = RapidOCR()
        lines: list[str] = []
        for image in images:
            result, _ = engine(image)
            for entry in result or []:
                text = clean_text(entry[1])
                if text:
                    lines.append(text)
        return "\n".join(lines)
    return ""


def _merge_texts(primary_text: str, secondary_text: str) -> str:
    primary_lines = [clean_text(line) for line in primary_text.splitlines() if clean_text(line)]
    secondary_lines = [clean_text(line) for line in secondary_text.splitlines() if clean_text(line)]
    seen = {line.lower() for line in primary_lines}
    merged = list(primary_lines)
    for line in secondary_lines:
        if line.lower() not in seen:
            merged.append(line)
            seen.add(line.lower())
    return "\n".join(merged)


def _tabula_tables(pdf_path: Path, mode: str) -> list[pd.DataFrame]:
    with contextlib.suppress(Exception):
        tables = tabula.read_pdf(str(pdf_path), pages="all", multiple_tables=True, guess=False, **{mode: True})
        result = []
        for df in tables:
            cleaned = _trim_rows(_clean_dataframe(df))
            if not cleaned.empty:
                result.append(cleaned)
        return result
    return []


def _pdfplumber_tables(pdf_path: Path) -> list[pd.DataFrame]:
    result: list[pd.DataFrame] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            for table in page.find_tables():
                raw = table.extract()
                df = _trim_rows(_clean_dataframe(pd.DataFrame(raw)))
                if not df.empty:
                    result.append(df)
    return result


def _looks_like_item_table(df: pd.DataFrame) -> bool:
    if df.empty or df.shape[1] < 4:
        return False
    numeric_hits = 0
    text_hits = 0
    for _, row in df.iterrows():
        values = [clean_text(str(v)) for v in row.tolist() if pd.notna(v)]
        if not values:
            continue
        number_like = sum(bool(re.search(r"\d", value)) for value in values)
        long_text = sum(len(value) > 8 and not re.fullmatch(r"[\d,.\-]+", value) for value in values)
        if number_like >= 3:
            numeric_hits += 1
        if long_text >= 1:
            text_hits += 1
    return numeric_hits >= 1 and text_hits >= 1


def _score_table(df: pd.DataFrame) -> float:
    if not _looks_like_item_table(df):
        return -1.0
    cells = [clean_text(str(v)) for v in df.astype(object).where(df.notna(), None).to_numpy().ravel() if v is not None]
    numeric_cells = sum(bool(re.fullmatch(r"[\d,.\-]+", cell)) for cell in cells)
    long_cells = sum(len(cell) > 25 for cell in cells)
    return (df.shape[1] * 20) + (len(df) * 6) + numeric_cells - (long_cells * 0.25)


def _pick_item_table(pdf_path: Path) -> pd.DataFrame:
    candidates = _pdfplumber_tables(pdf_path) + _tabula_tables(pdf_path, "stream") + _tabula_tables(pdf_path, "lattice")
    candidates = [df for df in candidates if _looks_like_item_table(df)]
    if not candidates:
        return pd.DataFrame()
    return max(candidates, key=_score_table)


def _select_description_column(df: pd.DataFrame) -> str:
    header_hits = [col for col in df.columns if any(keyword in col.lower() for keyword in ("description", "item", "material"))]
    if header_hits:
        return header_hits[0]
    best_column = df.columns[0]
    best_score = -1.0
    for col in df.columns:
        values = [clean_text(str(v)) for v in df[col].dropna().tolist()]
        score = sum(len(value) for value in values if not re.fullmatch(r"[\d,.\-]+", value))
        if score > best_score:
            best_score = score
            best_column = col
    return best_column


def _column_numeric_score(series: pd.Series) -> float:
    values = [clean_text(str(v)) for v in series.dropna().tolist()]
    if not values:
        return -1.0
    return sum(bool(re.search(r"\d", value)) for value in values) / len(values)


def _pick_numeric_columns(df: pd.DataFrame, exclude: set[str]) -> list[str]:
    columns = list(df.columns)
    scored: list[tuple[float, int, str]] = []
    for index, col in enumerate(columns):
        if col in exclude:
            continue
        scored.append((_column_numeric_score(df[col]), index, col))
    return [col for score, _, col in sorted(scored, key=lambda item: (-item[0], item[1])) if score > 0.5]


def _pick_numeric_columns_after(df: pd.DataFrame, start_column: str) -> list[str]:
    columns = list(df.columns)
    start_index = columns.index(start_column)
    return [col for col in columns[start_index + 1 :] if _column_numeric_score(df[col]) > 0.5]


def _normalize_items(df: pd.DataFrame, default_vat: float) -> list[LineItem]:
    if df.empty:
        return []

    description_col = _select_description_column(df)
    numeric_cols = _pick_numeric_columns(df, {description_col})
    trailing_numeric_cols = _pick_numeric_columns_after(df, description_col)
    quantity_col = next((col for col in df.columns if "qty" in col.lower() or "quantity" in col.lower()), None)
    unit_price_col = next((col for col in df.columns if "rate" in col.lower() or "unit price" in col.lower() or "price" in col.lower()), None)
    total_col = next((col for col in df.columns if "amount" in col.lower() or "total" in col.lower()), None)
    vat_col = next((col for col in df.columns if "vat" in col.lower()), None)
    item_id_col = next((col for col in df.columns if clean_text(col).lower() in {"no", "sr", "id"}), None)

    if quantity_col is None and trailing_numeric_cols:
        quantity_col = trailing_numeric_cols[0]
    if total_col is None and trailing_numeric_cols:
        total_col = trailing_numeric_cols[-1]

    if vat_col is None:
        for col in trailing_numeric_cols:
            values = [parse_float(value, 0.0) for value in df[col].tolist()]
            populated = [value for value in values if value != 0.0]
            if populated and max(populated) <= 25:
                vat_col = col

    if unit_price_col is None:
        candidates = [col for col in trailing_numeric_cols if col not in {quantity_col, total_col, vat_col}]
        if candidates:
            unit_price_col = max(
                candidates,
                key=lambda col: sum(parse_float(value, 0.0) for value in df[col].tolist()),
            )
        elif len(numeric_cols) >= 2:
            unit_price_col = numeric_cols[-2]

    items: list[LineItem] = []
    for row_index, (_, row) in enumerate(df.iterrows(), start=1):
        description = clean_text(row.get(description_col))
        quantity = parse_float(row.get(quantity_col), 0.0) if quantity_col else 0.0
        unit_price = parse_float(row.get(unit_price_col), 0.0) if unit_price_col else 0.0
        vat_percent = parse_float(row.get(vat_col), default_vat) if vat_col else default_vat
        total_price = parse_float(row.get(total_col), 0.0) if total_col else 0.0

        if not description:
            continue

        if quantity == 0.0 and unit_price == 0.0 and total_price == 0.0:
            continue

        if total_price == 0.0:
            total_price = quantity * unit_price

        item_id = parse_int(row.get(item_id_col), row_index) if item_id_col else row_index
        items.append(
            LineItem(
                item_id=item_id or row_index,
                description=description,
                quantity=quantity,
                unit_price=unit_price,
                vat_percent=vat_percent,
                total_price=total_price,
            )
        )
    return items


def _normalize_text_items(text: str, default_vat: float) -> list[LineItem]:
    items: list[LineItem] = []
    for raw_line in text.splitlines():
        line = clean_text(raw_line)
        if not line:
            continue
        match = ITEM_LINE_PATTERN.match(line)
        if match:
            item_id, description, quantity, unit_price, _, vat_percent, total_price = match.groups()
            items.append(
                LineItem(
                    item_id=parse_int(item_id, len(items) + 1),
                    description=clean_text(description),
                    quantity=parse_float(quantity, 0.0),
                    unit_price=parse_float(unit_price, 0.0),
                    vat_percent=parse_float(vat_percent, default_vat),
                    total_price=parse_float(total_price, 0.0),
                )
            )
            continue

        if items and not re.match(r"^\d+\s", line) and not re.search(r"terms|subtotal|total amount|vat amount", line, re.IGNORECASE):
            items[-1].description = clean_text(f"{items[-1].description} {line}")

    return items


def _match_value(text: str, patterns: list[str]) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            value = clean_text(match.group(1))
            if value:
                return value
    return ""


def _match_block(text: str, patterns: list[str]) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
        if match:
            value = match.group(0)
            if clean_text(value):
                return value
    return ""


def _match_last_value(text: str, patterns: list[str]) -> str:
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE | re.MULTILINE)
        if matches:
            for candidate in reversed(matches):
                value = clean_text(candidate)
                if value:
                    return value
    return ""


def _normalize_company_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", clean_text(value).lower())


def _normalize_phone_number(value: str) -> str:
    text = clean_text(value)
    if not text:
        return ""
    text = text.replace("O", "0").replace("o", "0")
    text = re.sub(r"[^+\d\s-]+", "", text).strip()
    if text.startswith("4971 "):
        text = "+971 " + text[5:]
    elif text.startswith("4971"):
        text = "+971" + text[4:]
    return text


def _is_ignored_company(name: str, ignored_names: list[str]) -> bool:
    lowered_name = clean_text(name).lower()
    normalized_name = _normalize_company_name(name)
    if not lowered_name and not normalized_name:
        return False

    for ignored in ignored_names:
        lowered_ignored = clean_text(ignored).lower()
        normalized_ignored = _normalize_company_name(ignored)

        if lowered_ignored and lowered_ignored in lowered_name:
            return True

        if normalized_ignored and normalized_name and normalized_ignored in normalized_name:
            return True

    return False


def _parse_header_company_info(text: str, ignored_names: list[str]) -> CompanyInfo:
    lines = [clean_text(line) for line in text.splitlines() if clean_text(line)]
    if not lines:
        return CompanyInfo()

    company_name = ""
    location = ""
    po_box = ""
    telephone = ""
    fax = ""
    vat_number = ""

    for line in lines:
        lowered = line.lower()
        if not company_name and not any(token in lowered for token in ("purchase order", "subject", "quote-no", "po creation date", "to :")):
            if not _is_ignored_company(line, ignored_names) and any(token in lowered for token in ("llc", "l.l.c", "company", "construction", "trading", "services", "infra")):
                company_name = line
                continue

        if not location and any(token in lowered for token in ("plot", "industrial", "area", "road", "street", "mussafah", "mafraq")):
            location = line
            continue

        if not po_box and re.search(r"p\.?\s*o\.?\s*box", line, re.IGNORECASE):
            match = re.search(r"(P\.?\s*O\.?\s*Box\s*[A-Z0-9-]*)", line, re.IGNORECASE)
            po_box = clean_text(match.group(1)) if match else clean_text(line)
            continue

        if not telephone:
            match = re.search(r"tel\s*[:.]?\s*([+\d\s-]+)", line, re.IGNORECASE)
            if match:
                telephone = _normalize_phone_number(match.group(1))
                continue

        if not fax:
            match = re.search(r"fax\s*[:.]?\s*([+\d\s-]+)", line, re.IGNORECASE)
            if match:
                fax = _normalize_phone_number(match.group(1))
                continue

        if not vat_number:
            match = re.search(r"vat(?:\s*no)?\s*[:.]?\s*([A-Z0-9-]+)", line, re.IGNORECASE)
            if match:
                vat_number = clean_text(match.group(1))
                continue

    if not company_name:
        return CompanyInfo()

    return CompanyInfo(
        full_company_name=company_name,
        location=location,
        po_box=po_box,
        vat_number=vat_number,
        telephone=telephone,
        fax=fax,
        address=clean_text(f"{location} {po_box}"),
    )


def _company_blocks(text: str) -> list[tuple[int, str, str]]:
    blocks: list[tuple[int, str, str]] = []
    for label in ("To", "Receiver", "Supplier"):
        for match in re.finditer(
            rf"{label}[ \t]*:.*?(?=\| Delivery Contact|Delivery Address|No Material|Terms and Conditions|Sub Total Amount|\Z)",
            text,
            re.IGNORECASE | re.MULTILINE | re.DOTALL,
        ):
            blocks.append((match.start(), label.lower(), match.group(0)))
    return sorted(blocks, key=lambda item: item[0])


def _select_company_source(text: str, ignored_names: list[str]) -> str:
    for _, label, block in _company_blocks(text):
        company_name = _match_value(block, [rf"{label}[ \t]*:[ \t]*([^\n]+)"])
        if label in {"to", "receiver"} and _is_ignored_company(company_name, ignored_names):
            continue
        return block
    return ""


def _parse_company_info(text: str, ignored_names: list[str], image_text: str = "") -> CompanyInfo:
    header_company = _parse_header_company_info(image_text, ignored_names) if image_text else CompanyInfo()
    if header_company.full_company_name:
        return header_company

    source = _select_company_source(text, ignored_names)
    if not source:
        return CompanyInfo()
    address = _match_value(source, [r"Address[ \t]*:[ \t]*([^\n]+)", r"Delivery Address[ \t]*:[ \t]*([^\n]+)"])
    po_box, location = split_po_box(address)
    return CompanyInfo(
        full_company_name=_match_value(source, [r"To[ \t]*:[ \t]*([^\n]+)", r"Supplier[ \t]*:[ \t]*([^\n]+)"]),
        location=location,
        po_box=po_box,
        vat_number=_match_value(source, [r"VAT(?: Number| No\.?)?[ \t]*:[ \t]*([A-Z0-9-]+)"]),
        telephone=_match_value(source, [r"Telephone[ \t]*:[ \t]*([^\n]+)", r"Tel[ \t]*:[ \t]*([^\n]+)"]),
        fax=_match_value(source, [r"Fax[ \t]*:[ \t]*([^\n]+)"]),
        email=_match_last_value(source, [r"Email[ \t]*:[ \t]*([^\s]+@[^\s]+)"]),
        address=address,
        contact_person=_match_value(source, [r"Contact[ \t]*:[ \t]*\"?([^\n\"]+)\"?"]),
    )


def _parse_totals(text: str) -> tuple[float, float, float]:
    subtotal = parse_float(_match_value(text, [r"^Sub Total Amount[ \t]*:[ \t]*([\d,\.]+)", r"^Subtotal[ \t]*:[ \t]*([\d,\.]+)"]))
    vat_total = parse_float(_match_value(text, [r"^VAT Amount[ \t]*:[ \t]*([\d,\.]+)", r"^VAT Total[ \t]*:[ \t]*([\d,\.]+)"]))
    grand_total = parse_float(_match_value(text, [r"^Total Amount[ \t]*:[ \t]*([\d,\.]+)", r"^Grand Total[ \t]*:[ \t]*([\d,\.]+)"]))
    return subtotal, vat_total, grand_total


def _needs_ocr(raw_text: str, item_table: pd.DataFrame, min_text_length: int) -> bool:
    compact_text = clean_text(raw_text)
    if len(compact_text) < min_text_length:
        return True
    if item_table.empty:
        return True
    if not _match_value(raw_text, [r"Purchase Order(?:\(s\))?\s*#?[:.\s]*([A-Z0-9-]+)"]):
        return True
    return False


class PDFExtractor:
    def __init__(
        self,
        default_vat_percent: float = 0.0,
        ignored_input_company_names: list[str] | None = None,
        ocr_enabled: bool = True,
        ocr_engine: str = "pytesseract",
        tesseract_cmd: str = "",
        ocr_dpi: int = 200,
        ocr_min_text_length: int = 500,
    ) -> None:
        self.default_vat_percent = default_vat_percent
        self.ignored_input_company_names = ignored_input_company_names or []
        self.ocr_enabled = ocr_enabled
        self.ocr_engine = ocr_engine
        self.tesseract_cmd = tesseract_cmd
        self.ocr_dpi = ocr_dpi
        self.ocr_min_text_length = ocr_min_text_length

    def extract(self, pdf_path: Path) -> PurchaseOrderData:
        raw_text = _extract_text(pdf_path)
        item_table = _pick_item_table(pdf_path)
        embedded_image_text = ""
        ocr_text = ""
        if self.ocr_enabled:
            if self.ocr_engine == "pytesseract":
                embedded_image_text = _extract_embedded_image_text_with_pytesseract(pdf_path, self.tesseract_cmd)
                ocr_text = _extract_text_with_pytesseract(pdf_path, self.ocr_dpi, self.tesseract_cmd)
                if not ocr_text and _needs_ocr(raw_text, item_table, self.ocr_min_text_length):
                    ocr_text = _extract_text_with_rapidocr(pdf_path, self.ocr_dpi)
            else:
                ocr_text = _extract_text_with_rapidocr(pdf_path, self.ocr_dpi)
                if not ocr_text and _needs_ocr(raw_text, item_table, self.ocr_min_text_length):
                    ocr_text = _extract_text_with_pytesseract(pdf_path, self.ocr_dpi, self.tesseract_cmd)

        effective_text = raw_text
        if embedded_image_text:
            effective_text = _merge_texts(effective_text, embedded_image_text)
        if ocr_text:
            effective_text = _merge_texts(raw_text, ocr_text)
            if embedded_image_text:
                effective_text = _merge_texts(effective_text, embedded_image_text)

        items = _normalize_items(item_table, self.default_vat_percent)
        if not items and ocr_text:
            items = _normalize_text_items(ocr_text, self.default_vat_percent)

        subtotal, vat_total, grand_total = _parse_totals(effective_text)

        if subtotal == 0.0:
            subtotal = sum(item.quantity * item.unit_price for item in items)
        if vat_total == 0.0:
            vat_total = sum((item.quantity * item.unit_price) * (item.vat_percent / 100.0) for item in items)
        if grand_total == 0.0:
            grand_total = subtotal + vat_total

        return PurchaseOrderData(
            purchase_order_number=_match_value(effective_text, [r"Purchase Order(?:\(s\))?\s*#?[:.\s]*([A-Z0-9-]+)"]),
            quote_number=_match_value(effective_text, [r"Quote-No[ \t]*:[ \t]*([^\n]*)"]),
            po_creation_date=_match_value(effective_text, [r"PO Creation Date[ \t]*:[ \t]*([0-9]{2}/[0-9]{2}/[0-9]{4})"]),
            company=_parse_company_info(effective_text, self.ignored_input_company_names, embedded_image_text),
            items=items,
            subtotal=subtotal,
            vat_total=vat_total,
            grand_total=grand_total,
            source_pdf_name=pdf_path.name,
            raw_text=effective_text,
        )
