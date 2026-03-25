from __future__ import annotations

import sqlite3
from pathlib import Path

from po_system.models import DocumentRecord
from po_system.utils import ensure_directory


class DocumentRepository:
    def __init__(self, database_path: Path) -> None:
        ensure_directory(database_path.parent)
        self.database_path = database_path
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.database_path)

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS document_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    purchase_order_number TEXT,
                    reference_number TEXT,
                    company_name TEXT,
                    document_date TEXT,
                    folder_path TEXT,
                    source_pdf_path TEXT,
                    tax_docx_path TEXT,
                    tax_pdf_path TEXT,
                    delivery_docx_path TEXT,
                    delivery_pdf_path TEXT,
                    extracted_data_json TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def insert(self, record: DocumentRecord) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO document_records (
                    purchase_order_number,
                    reference_number,
                    company_name,
                    document_date,
                    folder_path,
                    source_pdf_path,
                    tax_docx_path,
                    tax_pdf_path,
                    delivery_docx_path,
                    delivery_pdf_path,
                    extracted_data_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.purchase_order_number,
                    record.reference_number,
                    record.company_name,
                    record.document_date,
                    record.folder_path,
                    record.source_pdf_path,
                    record.tax_docx_path,
                    record.tax_pdf_path,
                    record.delivery_docx_path,
                    record.delivery_pdf_path,
                    record.extracted_data_json,
                ),
            )
