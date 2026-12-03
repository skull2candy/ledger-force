"""Excel (.xlsx) and PDF export generators for Financial Statements and Registers."""

from io import BytesIO
from typing import Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def build_excel_workbook(
    *,
    title: str,
    subtitle: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    totals_row: Sequence[str] | None = None,
) -> bytes:
    """Build a formatted .xlsx workbook using openpyxl."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = title[:31]

    ws.append([title])
    ws.append([subtitle])
    ws.append([])
    ws.append(list(headers))

    header_row_idx = 4
    header_fill = PatternFill(start_color="065F46", end_color="065F46", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"].font = Font(italic=True, size=9, color="475569")

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=header_row_idx, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for row in rows:
        ws.append(list(row))

    if totals_row is not None:
        ws.append(list(totals_row))
        tot_idx = ws.max_row
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=tot_idx, column=col_idx)
            c.font = Font(bold=True, size=10)
            c.fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")

    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val = str(cell.value or "")
            if len(val) > max_len:
                max_len = len(val)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 46)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf_report(
    *,
    title: str,
    subtitle: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    totals_row: Sequence[str] | None = None,
) -> bytes:
    """Build a crisp A4 printable PDF financial statement using ReportLab."""
    buf = BytesIO()
    use_landscape = len(headers) >= 7
    page_size = landscape(A4) if use_landscape else A4
    doc = SimpleDocTemplate(
        buf,
        pagesize=page_size,
        leftMargin=28,
        rightMargin=28,
        topMargin=28,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>{title}</b>", styles["Heading2"]),
        Paragraph(subtitle, styles["Normal"]),
        Spacer(1, 10),
    ]

    table_data = [list(headers), *[list(r) for r in rows]]
    if totals_row is not None:
        table_data.append(list(totals_row))

    table = Table(table_data, repeatRows=1)
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#065F46")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if totals_row is not None:
        style_cmds.extend(
            [
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ]
        )
    table.setStyle(TableStyle(style_cmds))
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()
