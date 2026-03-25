from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class CompanyInfo(BaseModel):
    full_company_name: str = ""
    location: str = ""
    po_box: str = ""
    vat_number: str = ""
    telephone: str = ""
    fax: str = ""
    email: str = ""
    address: str = ""
    contact_person: str = ""


class LineItem(BaseModel):
    item_id: int = 0
    description: str = ""
    quantity: float = 0.0
    unit_price: float = 0.0
    vat_percent: float = 0.0
    total_price: float = 0.0


class PurchaseOrderData(BaseModel):
    purchase_order_number: str = ""
    quote_number: str = ""
    po_creation_date: str = ""
    document_date: date = Field(default_factory=date.today)
    reference_number: str = ""
    company: CompanyInfo = Field(default_factory=CompanyInfo)
    items: list[LineItem] = Field(default_factory=list)
    subtotal: float = 0.0
    vat_total: float = 0.0
    grand_total: float = 0.0
    source_pdf_name: str = ""
    raw_text: str = ""


class GeneratedArtifacts(BaseModel):
    folder_path: str
    input_pdf_path: str = ""
    tax_docx_path: str
    tax_pdf_path: str = ""
    delivery_docx_path: str
    delivery_pdf_path: str = ""


class DocumentRecord(BaseModel):
    purchase_order_number: str
    reference_number: str
    company_name: str
    document_date: str
    folder_path: str
    source_pdf_path: str = ""
    tax_docx_path: str
    tax_pdf_path: str = ""
    delivery_docx_path: str
    delivery_pdf_path: str = ""
    extracted_data_json: str

