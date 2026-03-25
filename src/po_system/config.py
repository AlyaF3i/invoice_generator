from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class AppSettings(BaseModel):
    title: str = "Purchase Order Document Builder"
    default_document_prefix: str = "ESE/QU"
    default_vat_percent: float = 0.0
    temp_dir: str = "./tmp"


class StorageSettings(BaseModel):
    base_output_dir: str = "./system"
    database_path: str = "./system/documents.db"
    keep_uploaded_pdf_copy: bool = True


class OCRSettings(BaseModel):
    enabled: bool = True
    engine: str = "pytesseract"
    tesseract_cmd: str = ""
    dpi: int = 200
    min_text_length: int = 500


class CompanyProfileSettings(BaseModel):
    full_company_name: str = ""
    location: str = ""
    po_box: str = ""
    vat_number: str = ""
    telephone: str = ""
    fax: str = ""
    email: str = ""
    address: str = ""
    contact_person: str = ""


class DocumentSettings(BaseModel):
    company_display_name: str = "EMIRATES SERVICES ESTABLISHMENT"
    ignored_input_company_names: list[str] = Field(default_factory=list)
    current_company: CompanyProfileSettings = Field(default_factory=CompanyProfileSettings)
    payment_terms: list[str] = Field(default_factory=list)


class Settings(BaseModel):
    app: AppSettings = Field(default_factory=AppSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    ocr: OCRSettings = Field(default_factory=OCRSettings)
    documents: DocumentSettings = Field(default_factory=DocumentSettings)

    def resolve_path(self, value: str) -> Path:
        return Path(value).expanduser().resolve()


def load_settings(config_path: str | Path = "config.yaml") -> Settings:
    path = Path(config_path)
    if not path.exists():
        return Settings()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Settings.model_validate(raw)
