from __future__ import annotations

from pathlib import Path

import pythoncom
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from win32com import client


class WordPDFConverter:
    def convert(self, docx_path: Path) -> Path:
        pdf_path = docx_path.with_suffix(".pdf")
        try:
            pythoncom.CoInitialize()
            word = client.DispatchEx("Word.Application")
            word.Visible = False
            try:
                document = word.Documents.Open(str(docx_path.resolve()))
                try:
                    document.SaveAs(str(pdf_path.resolve()), FileFormat=17)
                finally:
                    document.Close(False)
            finally:
                word.Quit()
                pythoncom.CoUninitialize()
        except Exception:
            self._fallback_convert(docx_path, pdf_path)
        return pdf_path

    def _fallback_convert(self, docx_path: Path, pdf_path: Path) -> None:
        document = Document(docx_path)
        pdf = canvas.Canvas(str(pdf_path), pagesize=A4)
        width, height = A4
        y = height - 40

        def write_line(text: str, bold: bool = False) -> None:
            nonlocal y
            if y < 40:
                pdf.showPage()
                y = height - 40
            pdf.setFont("Helvetica-Bold" if bold else "Helvetica", 10)
            pdf.drawString(40, y, text[:120])
            y -= 14

        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if text:
                write_line(text, bold=False)

        for table in document.tables:
            for row in table.rows:
                text = " | ".join(cell.text.strip() for cell in row.cells)
                write_line(text, bold=False)
            y -= 8

        pdf.save()
