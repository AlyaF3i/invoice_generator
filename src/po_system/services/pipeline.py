from __future__ import annotations

import json
import shutil
from pathlib import Path

from po_system.config import Settings
from po_system.models import CompanyInfo
from po_system.models import DocumentRecord, GeneratedArtifacts, PurchaseOrderData
from po_system.services.document_builder import DocumentBuilder
from po_system.services.extractor import PDFExtractor
from po_system.services.pdf_converter import WordPDFConverter
from po_system.services.repository import DocumentRepository
from po_system.utils import ensure_date, ensure_directory, generate_reference, slugify


class DocumentPipeline:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        ignored_names = settings.documents.ignored_input_company_names or [settings.documents.company_display_name]
        self.extractor = PDFExtractor(
            default_vat_percent=settings.app.default_vat_percent,
            ignored_input_company_names=ignored_names,
            ocr_enabled=settings.ocr.enabled,
            ocr_engine=settings.ocr.engine,
            tesseract_cmd=settings.ocr.tesseract_cmd,
            ocr_dpi=settings.ocr.dpi,
            ocr_min_text_length=settings.ocr.min_text_length,
        )
        self.builder = DocumentBuilder(settings)
        self.converter = WordPDFConverter()
        self.repository = DocumentRepository(settings.resolve_path(settings.storage.database_path))

    def _apply_company_defaults(self, company: CompanyInfo) -> CompanyInfo:
        defaults = self.settings.documents.current_company
        return CompanyInfo(
            full_company_name=company.full_company_name or defaults.full_company_name or self.settings.documents.company_display_name,
            location=company.location or defaults.location,
            po_box=company.po_box or defaults.po_box,
            vat_number=company.vat_number or defaults.vat_number,
            telephone=company.telephone or defaults.telephone,
            fax=company.fax or defaults.fax,
            email=company.email or defaults.email,
            address=company.address or defaults.address,
            contact_person=company.contact_person or defaults.contact_person,
        )

    def extract_preview(self, pdf_path: Path) -> PurchaseOrderData:
        data = self.extractor.extract(pdf_path)
        data.company = self._apply_company_defaults(data.company)
        data.document_date = ensure_date(data.document_date)
        data.reference_number = generate_reference(
            self.settings.app.default_document_prefix,
            data.purchase_order_number or pdf_path.stem,
            data.document_date,
        )
        return data

    def generate_documents(self, data: PurchaseOrderData, source_pdf_path: Path | None = None) -> GeneratedArtifacts:
        data.company = self._apply_company_defaults(data.company)
        data.document_date = ensure_date(data.document_date)
        if not data.reference_number:
            data.reference_number = generate_reference(
                self.settings.app.default_document_prefix,
                data.purchase_order_number,
                data.document_date,
            )

        company_dir = slugify(data.company.full_company_name or "unknown_company")
        purchase_dir = slugify(data.purchase_order_number or "unknown_purchase")
        base_dir = self.settings.resolve_path(self.settings.storage.base_output_dir)
        output_dir = ensure_directory(base_dir / company_dir / purchase_dir)

        input_pdf_path = ""
        if source_pdf_path and source_pdf_path.exists() and self.settings.storage.keep_uploaded_pdf_copy:
            target_pdf = output_dir / source_pdf_path.name
            shutil.copy2(source_pdf_path, target_pdf)
            input_pdf_path = str(target_pdf)

        tax_docx_path = self.builder.build_tax_invoice(data, output_dir / "TAX_Invoice.docx")
        delivery_docx_path = self.builder.build_delivery_note(data, output_dir / "Delivery_Note.docx")
        tax_pdf_path = self.converter.convert(tax_docx_path)
        delivery_pdf_path = self.converter.convert(delivery_docx_path)

        artifacts = GeneratedArtifacts(
            folder_path=str(output_dir),
            input_pdf_path=input_pdf_path,
            tax_docx_path=str(tax_docx_path),
            tax_pdf_path=str(tax_pdf_path),
            delivery_docx_path=str(delivery_docx_path),
            delivery_pdf_path=str(delivery_pdf_path),
        )

        self.repository.insert(
            DocumentRecord(
                purchase_order_number=data.purchase_order_number,
                reference_number=data.reference_number,
                company_name=data.company.full_company_name,
                document_date=data.document_date.isoformat(),
                folder_path=artifacts.folder_path,
                source_pdf_path=artifacts.input_pdf_path,
                tax_docx_path=artifacts.tax_docx_path,
                tax_pdf_path=artifacts.tax_pdf_path,
                delivery_docx_path=artifacts.delivery_docx_path,
                delivery_pdf_path=artifacts.delivery_pdf_path,
                extracted_data_json=json.dumps(data.model_dump(mode="json"), indent=2),
            )
        )
        return artifacts
