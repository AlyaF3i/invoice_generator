from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

from po_system.config import Settings
from po_system.models import PurchaseOrderData
from po_system.utils import format_money


def _set_font(document: Document) -> None:
    styles = document.styles
    for style_name in ("Normal", "Title"):
        style = styles[style_name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
        style.font.size = Pt(11 if style_name == "Normal" else 16)


def _cell_text(cell, text: str, *, bold: bool = False, size: int = 11, align: str = "left") -> None:
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.0
    if align == "right":
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    elif align == "center":
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    else:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.name = "Calibri"
    run.font.size = Pt(size)


def _set_cell_shading(cell, fill: str) -> None:
    cell_properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    cell_properties.append(shading)


def _set_table_borders(table) -> None:
    table_xml = table._tbl
    table_properties = table_xml.tblPr
    borders = OxmlElement("w:tblBorders")
    for border_name in ("top", "left", "bottom", "right", "insideH", "insideV"):
        border = OxmlElement(f"w:{border_name}")
        border.set(qn("w:val"), "single")
        border.set(qn("w:sz"), "4")
        border.set(qn("w:space"), "0")
        border.set(qn("w:color"), "000000")
        borders.append(border)
    table_properties.append(borders)


def _set_cell_borders(cell, border_value: str = "single") -> None:
    cell_properties = cell._tc.get_or_add_tcPr()
    borders = cell_properties.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        cell_properties.append(borders)

    for border_name in ("top", "left", "bottom", "right", "insideH", "insideV"):
        border = borders.find(qn(f"w:{border_name}"))
        if border is None:
            border = OxmlElement(f"w:{border_name}")
            borders.append(border)
        border.set(qn("w:val"), border_value)
        if border_value != "nil":
            border.set(qn("w:sz"), "4")
            border.set(qn("w:space"), "0")
            border.set(qn("w:color"), "000000")


def _set_paragraph_spacing(paragraph, *, before: float = 0, after: float = 0, line: float = 1.0) -> None:
    paragraph.paragraph_format.space_before = Pt(before)
    paragraph.paragraph_format.space_after = Pt(after)
    paragraph.paragraph_format.line_spacing = line


def _set_document_margins(document: Document) -> None:
    section = document.sections[0]
    section.top_margin = Inches(0.55)
    section.bottom_margin = Inches(0.55)
    section.left_margin = Inches(0.6)
    section.right_margin = Inches(0.6)


def _add_header_block(document: Document, title: str, data: PurchaseOrderData) -> None:
    title_paragraph = document.add_paragraph()
    title_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_paragraph_spacing(title_paragraph, after=8)
    title_run = title_paragraph.add_run(title)
    title_run.bold = True
    title_run.font.name = "Calibri"
    title_run.font.size = Pt(16)

    table = document.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True

    left = table.cell(0, 0)
    right = table.cell(0, 1)
    left.vertical_alignment = WD_ALIGN_VERTICAL.TOP
    right.vertical_alignment = WD_ALIGN_VERTICAL.TOP

    _cell_text(left, "To:", bold=True, size=12)
    _cell_text(left, data.company.full_company_name.upper(), bold=True, size=13)
    for label, value in (
        ("Location", data.company.location),
        ("P.O Box", data.company.po_box),
        ("VAT No", data.company.vat_number),
        ("Telephone", data.company.telephone),
        ("Fax", data.company.fax),
        ("Email", data.company.email),
    ):
        paragraph = left.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        _set_paragraph_spacing(paragraph, after=1)
        run = paragraph.add_run(f"{label}: {value}")
        run.font.name = "Calibri"
        run.font.size = Pt(11)

    right_lines = [
        ("Date", data.document_date.strftime("%d/%m/%Y")),
        ("Ref", data.reference_number),
        ("Purchase Order", data.purchase_order_number),
    ]
    for label, value in right_lines:
        paragraph = right.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _set_paragraph_spacing(paragraph, after=1)
        run = paragraph.add_run(f"{label}: {value}")
        run.font.name = "Calibri"
        run.font.size = Pt(11)
        run.bold = True


def _add_invoice_message(document: Document) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _set_paragraph_spacing(paragraph, before=8, after=8)
    for line in (
        "Dear Sirs,",
        "We thank you for your inquiry and offer you the required material and services based on the General conditions of Supply and Delivery of Products and Services of Electrical Industry.",
    ):
        run = paragraph.add_run(line + "\n")
        run.font.name = "Calibri"
        run.font.size = Pt(11)


def _format_quantity(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def _add_invoice_table(document: Document, data: PurchaseOrderData) -> None:
    table = document.add_table(rows=1, cols=5)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _set_table_borders(table)
    table.columns[0].width = Inches(0.55)
    table.columns[1].width = Inches(3.95)
    table.columns[2].width = Inches(0.9)
    table.columns[3].width = Inches(1.2)
    table.columns[4].width = Inches(1.2)
    headers = ["ID", "Description", "Quantity", "Unit Price", "Total Price"]
    for idx, header in enumerate(headers):
        cell = table.rows[0].cells[idx]
        _cell_text(cell, header, bold=True, align="center")
        _set_cell_shading(cell, "D9E3F0")

    for item in data.items:
        row = table.add_row().cells
        _cell_text(row[0], str(item.item_id), align="center")
        _cell_text(row[1], item.description)
        _cell_text(row[2], _format_quantity(item.quantity), align="center")
        _cell_text(row[3], format_money(item.unit_price), align="right")
        _cell_text(row[4], format_money(item.total_price), align="right")

    for label, amount in (
        ("Subtotal", data.subtotal),
        ("VAT", data.vat_total),
        ("Total VAT Incl.", data.grand_total),
    ):
        row = table.add_row().cells
        merged_left = row[0].merge(row[1])
        _cell_text(merged_left, "")
        _set_cell_borders(merged_left, "nil")
        _cell_text(row[2], label, bold=True, align="center")
        merged_right = row[3].merge(row[4])
        _cell_text(merged_right, format_money(amount), bold=True, align="right")


def _add_payment_terms(document: Document, settings: Settings) -> None:
    paragraph = document.add_paragraph()
    _set_paragraph_spacing(paragraph, before=14)
    heading = paragraph.add_run("Payment Terms\n")
    heading.bold = True
    heading.font.name = "Calibri"
    heading.font.size = Pt(11)
    for line in settings.documents.payment_terms:
        run = paragraph.add_run(f"- {line}\n")
        run.font.name = "Calibri"
        run.font.size = Pt(11)


def _add_delivery_message(document: Document) -> None:
    paragraph = document.add_paragraph("The below mentioned material is received in good condition:")
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _set_paragraph_spacing(paragraph, before=8, after=8)
    paragraph.runs[0].font.name = "Calibri"
    paragraph.runs[0].font.size = Pt(11)


def _add_delivery_table(document: Document, data: PurchaseOrderData) -> None:
    table = document.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _set_table_borders(table)
    table.columns[0].width = Inches(0.65)
    table.columns[1].width = Inches(5.25)
    table.columns[2].width = Inches(0.65)
    headers = ["Sr", "Description", "Qty"]
    for idx, header in enumerate(headers):
        cell = table.rows[0].cells[idx]
        _cell_text(cell, header, bold=True, align="center")
        _set_cell_shading(cell, "D9E3F0")

    for item in data.items:
        row = table.add_row().cells
        _cell_text(row[0], str(item.item_id), align="center")
        _cell_text(row[1], item.description)
        _cell_text(row[2], _format_quantity(item.quantity), align="center")


def _add_signature_line(document: Document) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _set_paragraph_spacing(paragraph, before=18)
    run = paragraph.add_run("Name: ____________________    Signature: ____________________    Date: ____________________")
    run.font.name = "Calibri"
    run.font.size = Pt(11)


class DocumentBuilder:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def build_tax_invoice(self, data: PurchaseOrderData, output_path: Path) -> Path:
        document = Document()
        _set_font(document)
        _set_document_margins(document)
        _add_header_block(document, "TAX Invoice", data)
        _add_invoice_message(document)
        _add_invoice_table(document, data)
        _add_payment_terms(document, self.settings)
        document.save(output_path)
        return output_path

    def build_delivery_note(self, data: PurchaseOrderData, output_path: Path) -> Path:
        document = Document()
        _set_font(document)
        _set_document_margins(document)
        _add_header_block(document, "Delivery Note", data)
        _add_delivery_message(document)
        _add_delivery_table(document, data)
        _add_signature_line(document)
        document.save(output_path)
        return output_path
