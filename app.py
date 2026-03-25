from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from po_system.config import load_settings
from po_system.models import CompanyInfo, LineItem, PurchaseOrderData
from po_system.services.pipeline import DocumentPipeline
from po_system.utils import ensure_date, ensure_directory, generate_reference, parse_float


st.set_page_config(page_title="Purchase Order Document Builder", page_icon="📄", layout="wide")

EXTRACTION_CACHE_VERSION = "2026-03-18-embedded-image-ocr-v1"


CUSTOM_CSS = """
<style>
    .stApp {
        background: linear-gradient(180deg, #f7f7f2 0%, #f0eee5 100%);
    }
    .block-container {
        padding-top: 1.25rem;
        padding-bottom: 3rem;
        max-width: 1200px;
    }
    .hero {
        background: white;
        color: #171717;
        border: 1px solid #ddd7c8;
        border-radius: 18px;
        padding: 18px 22px;
        margin-bottom: 14px;
        box-shadow: 0 10px 24px rgba(0, 0, 0, 0.05);
    }
    .hero h1 {
        margin: 0;
        font-size: 1.8rem;
    }
    .hero p {
        margin: 6px 0 0 0;
        font-size: 0.98rem;
    }
    .step-card {
        background: white;
        border: 1px solid #ddd7c8;
        border-radius: 14px;
        padding: 12px 16px;
        margin-bottom: 12px;
    }
    .step-title {
        font-size: 1.05rem;
        font-weight: 700;
        margin-bottom: 2px;
    }
    .muted {
        color: #4e5a61;
        font-size: 0.9rem;
    }
</style>
"""


@st.cache_resource
def get_pipeline() -> tuple:
    settings = load_settings()
    pipeline = DocumentPipeline(settings)
    return settings, pipeline


def save_uploaded_pdf(uploaded_file, temp_dir: Path) -> Path:
    ensure_directory(temp_dir)
    target_path = temp_dir / uploaded_file.name
    target_path.write_bytes(uploaded_file.getbuffer())
    return target_path


def purchase_order_to_frame(data: PurchaseOrderData) -> pd.DataFrame:
    if not data.items:
        return pd.DataFrame(
            [
                {
                    "ID": 1,
                    "Description": "",
                    "Quantity": 0.0,
                    "Unit Price": 0.0,
                    "VAT %": 0.0,
                    "Total Price": 0.0,
                }
            ]
        )
    return pd.DataFrame(
        [
            {
                "ID": item.item_id,
                "Description": item.description,
                "Quantity": item.quantity,
                "Unit Price": item.unit_price,
                "VAT %": item.vat_percent,
                "Total Price": item.total_price,
            }
            for item in data.items
        ]
    )


def frame_to_items(frame: pd.DataFrame) -> list[LineItem]:
    items: list[LineItem] = []
    for index, row in frame.iterrows():
        description = str(row.get("Description", "")).strip()
        if not description:
            continue
        quantity = parse_float(row.get("Quantity"), 0.0)
        unit_price = parse_float(row.get("Unit Price"), 0.0)
        vat_percent = parse_float(row.get("VAT %"), 0.0)
        total_price = parse_float(row.get("Total Price"), 0.0)
        if total_price == 0.0:
            total_price = quantity * unit_price
        items.append(
            LineItem(
                item_id=int(parse_float(row.get("ID"), index + 1)),
                description=description,
                quantity=quantity,
                unit_price=unit_price,
                vat_percent=vat_percent,
                total_price=total_price,
            )
        )
    return items


def recompute_totals(items: list[LineItem]) -> tuple[float, float, float]:
    subtotal = sum(item.quantity * item.unit_price for item in items)
    vat_total = sum((item.quantity * item.unit_price) * (item.vat_percent / 100.0) for item in items)
    return subtotal, vat_total, subtotal + vat_total


def collect_missing_fields(data: PurchaseOrderData) -> list[str]:
    missing: list[str] = []
    if not data.company.full_company_name:
        missing.append("Company name")
    if not data.purchase_order_number:
        missing.append("Purchase order number")
    if not data.items:
        missing.append("At least one line item")
    if not data.company.location:
        missing.append("Location")
    if not data.company.vat_number:
        missing.append("VAT number")
    return missing


def main() -> None:
    settings, pipeline = get_pipeline()
    temp_dir = settings.resolve_path(settings.app.temp_dir)

    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    st.markdown(
        """
        <div class="hero">
            <h1>Purchase Order Document Builder</h1>
            <p>Upload PDF, review, then save documents.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="step-card"><div class="step-title">Step 1. Upload PDF</div></div>', unsafe_allow_html=True)
    uploaded = st.file_uploader("Choose a purchase order PDF", type=["pdf"], label_visibility="collapsed")

    if uploaded is None:
        return

    config_signature = settings.model_dump_json()
    file_signature = f"{uploaded.name}:{uploaded.size}:{config_signature}:{EXTRACTION_CACHE_VERSION}"
    if st.session_state.get("current_file_signature") != file_signature:
        pdf_path = save_uploaded_pdf(uploaded, temp_dir)
        with st.spinner("Reading the PDF and finding the fields..."):
            extracted = pipeline.extract_preview(pdf_path)
        st.session_state.current_file_signature = file_signature
        st.session_state.source_pdf_path = str(pdf_path)
        st.session_state.preview_data = extracted.model_dump(mode="json")

    preview = PurchaseOrderData.model_validate(st.session_state.preview_data)

    st.markdown('<div class="step-card"><div class="step-title">Step 2. Review</div></div>', unsafe_allow_html=True)

    left, right = st.columns([1.4, 1.0], gap="large")
    with left:
        st.subheader("Company Information")
        company_name = st.text_input("Company name", value=preview.company.full_company_name)
        location = st.text_input("Location", value=preview.company.location)
        po_box = st.text_input("P.O Box", value=preview.company.po_box)
        vat_number = st.text_input("VAT number", value=preview.company.vat_number)
        telephone = st.text_input("Telephone", value=preview.company.telephone)
        fax = st.text_input("Fax", value=preview.company.fax)
        email = st.text_input("Email", value=preview.company.email)
    with right:
        st.subheader("Document Information")
        purchase_order_number = st.text_input("Purchase order number", value=preview.purchase_order_number)
        quote_number = st.text_input("Quote number", value=preview.quote_number)
        po_creation_date = st.text_input("PO creation date", value=preview.po_creation_date)
        document_date = st.date_input("Document date", value=ensure_date(preview.document_date))
        reference_number = st.text_input(
            "Reference number",
            value=preview.reference_number or generate_reference(settings.app.default_document_prefix, purchase_order_number, document_date),
        )

    st.subheader("Items")
    items_frame = purchase_order_to_frame(preview)
    edited_items = st.data_editor(
        items_frame,
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        column_config={
            "ID": st.column_config.NumberColumn(format="%d", step=1),
            "Description": st.column_config.TextColumn(width="large"),
            "Quantity": st.column_config.NumberColumn(format="%.2f"),
            "Unit Price": st.column_config.NumberColumn(format="%.2f"),
            "VAT %": st.column_config.NumberColumn(format="%.2f"),
            "Total Price": st.column_config.NumberColumn(format="%.2f"),
        },
    )

    items = frame_to_items(pd.DataFrame(edited_items))
    subtotal, vat_total, grand_total = recompute_totals(items)
    metric_a, metric_b, metric_c = st.columns(3)
    metric_a.metric("Subtotal", f"{subtotal:,.2f}")
    metric_b.metric("VAT", f"{vat_total:,.2f}")
    metric_c.metric("Grand Total", f"{grand_total:,.2f}")

    current_data = PurchaseOrderData(
        purchase_order_number=purchase_order_number,
        quote_number=quote_number,
        po_creation_date=po_creation_date,
        document_date=document_date,
        reference_number=reference_number,
        company=CompanyInfo(
            full_company_name=company_name,
            location=location,
            po_box=po_box,
            vat_number=vat_number,
            telephone=telephone,
            fax=fax,
            email=email,
            address=preview.company.address,
            contact_person=preview.company.contact_person,
        ),
        items=items,
        subtotal=subtotal,
        vat_total=vat_total,
        grand_total=grand_total,
        source_pdf_name=preview.source_pdf_name,
        raw_text=preview.raw_text,
    )

    missing_fields = collect_missing_fields(current_data)
    if missing_fields:
        st.warning("Blank or missing fields: " + ", ".join(missing_fields))

    st.markdown('<div class="step-card"><div class="step-title">Step 3. Save</div></div>', unsafe_allow_html=True)

    if st.button("Generate and Save Documents", type="primary", use_container_width=True):
        try:
            artifacts = pipeline.generate_documents(current_data, Path(st.session_state.source_pdf_path))
        except Exception as exc:
            st.error(f"Failed to generate documents: {exc}")
            return

        st.success("Documents saved successfully.")
        st.write(f"Folder: `{artifacts.folder_path}`")
        st.write(f"TAX Invoice DOCX: `{artifacts.tax_docx_path}`")
        st.write(f"TAX Invoice PDF: `{artifacts.tax_pdf_path}`")
        st.write(f"Delivery Note DOCX: `{artifacts.delivery_docx_path}`")
        st.write(f"Delivery Note PDF: `{artifacts.delivery_pdf_path}`")


if __name__ == "__main__":
    main()
