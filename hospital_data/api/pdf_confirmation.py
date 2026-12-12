"""ReportLab generator for downloadable OPD appointment confirmation PDFs."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PRIMARY_PURPLE = colors.HexColor("#5B2173")
ACCENT_TEAL = colors.HexColor("#0F6E7A")
LIGHT_BG = colors.HexColor("#F5F0F8")
BADGE_BG = colors.HexColor("#E8F5E9")
BADGE_TEXT = colors.HexColor("#1B5E20")
BORDER_GRAY = colors.HexColor("#D6D3DC")
TEXT_DARK = colors.HexColor("#1F242D")
TEXT_MUTED = colors.HexColor("#4B5563")


def _esc(val: Any) -> str:
    return escape(str(val if val is not None else "N/A"))


def generate_appointment_confirmation_pdf(
    confirmation_data: dict[str, Any],
    output_dir: Path,
) -> Path:
    """Render a printable A4 appointment confirmation slip PDF and return its file path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    appt_code = str(confirmation_data["appointment_code"])
    pdf_path = output_dir / f"{appt_code}.pdf"

    base = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ConfirmTitle",
        parent=base["Title"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=PRIMARY_PURPLE,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "ConfirmSubtitle",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=TEXT_MUTED,
        spaceAfter=10,
    )
    section_style = ParagraphStyle(
        "ConfirmSection",
        parent=base["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=15,
        textColor=PRIMARY_PURPLE,
        spaceBefore=10,
        spaceAfter=4,
    )
    badge_style = ParagraphStyle(
        "ConfirmBadge",
        parent=base["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=14,
        textColor=BADGE_TEXT,
    )
    note_style = ParagraphStyle(
        "ConfirmNote",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=TEXT_DARK,
        spaceBefore=6,
    )

    story: list[Any] = [
        Paragraph("Nepal Mediciti Hospital — OPD Appointment Confirmation", title_style),
        Paragraph(
            "Nakhu, Bhaisepati, Lalitpur, Kathmandu Valley, Nepal | "
            "Reception: +977-01-421 7766 | 24/7 Emergency: 1134 | info@nepalmediciti.com",
            subtitle_style,
        ),
    ]

    status_banner = Table(
        [
            [
                Paragraph(
                    f"STATUS: {_esc(str(confirmation_data['confirmation_status']).upper())} "
                    f"| APPOINTMENT CODE: {_esc(appt_code)}",
                    badge_style,
                )
            ]
        ],
        colWidths=[174 * mm],
    )
    status_banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BADGE_BG),
                ("BOX", (0, 0), (-1, -1), 0.75, BADGE_TEXT),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(status_banner)
    story.append(Spacer(1, 8))

    def _build_kv_table(rows: list[tuple[str, str]]) -> Table:
        table_rows = [
            [
                Paragraph(f"<b>{_esc(label)}</b>", note_style),
                Paragraph(_esc(value), note_style),
            ]
            for label, value in rows
        ]
        tbl = Table(table_rows, colWidths=[52 * mm, 122 * mm])
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        return tbl

    story.append(Paragraph("1. Patient Details", section_style))
    allergies_text = ", ".join(confirmation_data.get("allergy_summary") or []) or "None recorded"
    patient_rows = [
        ("Patient Name", str(confirmation_data["patient_name"])),
        ("Patient Code", str(confirmation_data["patient_code"])),
        ("Phone Number", str(confirmation_data["patient_phone"])),
        ("Email", str(confirmation_data.get("patient_email") or "Not provided")),
        ("Recorded Allergies", allergies_text),
    ]
    story.append(_build_kv_table(patient_rows))

    story.append(Paragraph("2. Appointment & Doctor Details", section_style))
    appt_rows = [
        ("Department", str(confirmation_data["department_name"])),
        ("Doctor", str(confirmation_data["doctor_name"])),
        ("Designation", str(confirmation_data.get("doctor_designation") or "Consultant")),
        ("Qualification", str(confirmation_data.get("doctor_qualification") or "")),
        ("Appointment Date", str(confirmation_data["appointment_date"])),
        (
            "Appointment Time",
            f"{confirmation_data['appointment_time']} - {confirmation_data['slot_end_time']} "
            f"({confirmation_data['slot_duration_minutes']} mins)",
        ),
        (
            "Consultation Fee",
            f"{confirmation_data.get('currency', 'NPR')} {confirmation_data['consultation_fee_npr']:,.2f}",
        ),
        ("Reason for Visit", str(confirmation_data["reason_for_visit"])),
        ("Booking Channel", str(confirmation_data["booking_channel"])),
        ("Booked Timestamp", str(confirmation_data["booking_timestamp"])),
    ]
    story.append(_build_kv_table(appt_rows))

    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "<b>Check-in Instructions:</b> Please arrive at the OPD reception desk at least 15 minutes "
            "prior to your scheduled consultation time and present this confirmation code "
            f"<b>{_esc(appt_code)}</b> along with any prior diagnostic reports or medications.",
            note_style,
        )
    )
    story.append(
        Paragraph(
            "<i>Note: Generated by the Nepal Mediciti Hospital OPD Demo Booking API. "
            "Synthetic/demo records are intended solely for demonstration workflows.</i>",
            subtitle_style,
        )
    )

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Appointment Confirmation - {appt_code}",
        author="Nepal Mediciti OPD Booking API",
    )
    doc.build(story)
    return pdf_path
