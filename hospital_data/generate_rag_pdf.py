"""Generate a structured Q&A RAG knowledge-base PDF from scraped Nepal Mediciti data."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

logger = logging.getLogger(__name__)

DEFAULT_INPUT_JSON = (
    Path(__file__).resolve().parent / "scraped_data" / "nepal_mediciti_data.json"
)
DEFAULT_OUTPUT_PDF = (
    Path(__file__).resolve().parent / "output" / "nepal_mediciti_rag_qa.pdf"
)

PRIMARY_PURPLE = colors.HexColor("#5B2173")
ACCENT_TEAL = colors.HexColor("#0F6E7A")
LIGHT_BG = colors.HexColor("#F5F0F8")
BORDER_GRAY = colors.HexColor("#D6D3DC")
TEXT_DARK = colors.HexColor("#1F242D")
TEXT_MUTED = colors.HexColor("#4B5563")


def _esc(text: Any) -> str:
    """Escape text for ReportLab Paragraph XML markup."""
    return escape(str(text or "").strip())


def _build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "RagTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=PRIMARY_PURPLE,
            spaceAfter=6,
        ),
        "subtitle": ParagraphStyle(
            "RagSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10.5,
            leading=14,
            textColor=TEXT_MUTED,
            spaceAfter=14,
        ),
        "section": ParagraphStyle(
            "RagSection",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=13.5,
            leading=18,
            textColor=PRIMARY_PURPLE,
            spaceBefore=12,
            spaceAfter=6,
        ),
        "question": ParagraphStyle(
            "RagQuestion",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10.2,
            leading=13.5,
            textColor=ACCENT_TEAL,
            spaceBefore=4,
            spaceAfter=2,
        ),
        "answer": ParagraphStyle(
            "RagAnswer",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.6,
            leading=13.5,
            textColor=TEXT_DARK,
            leftIndent=8,
            spaceAfter=7,
        ),
        "meta": ParagraphStyle(
            "RagMeta",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.8,
            leading=12,
            textColor=TEXT_MUTED,
        ),
    }


def _qa_block(
    question: str,
    answer: str,
    styles: dict[str, ParagraphStyle],
) -> KeepTogether:
    """Create an atomic Q&A block that stays paired across page breaks for clean RAG chunking."""
    q_para = Paragraph(f"<b>Q:</b> {_esc(question)}", styles["question"])
    a_para = Paragraph(f"<b>A:</b> {_esc(answer)}", styles["answer"])
    return KeepTogether([q_para, a_para])


def _find_info_text(info_pages: list[dict[str, Any]], path_fragment: str, max_paras: int = 4) -> str:
    for page in info_pages:
        if path_fragment in page.get("url", ""):
            paras = [p for p in page.get("paragraphs", []) if len(p) > 40]
            if paras:
                return " ".join(paras[:max_paras])
    return ""


def _draw_page_chrome(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(TEXT_MUTED)
    canvas.drawString(
        18 * mm,
        A4[1] - 12 * mm,
        "Nepal Mediciti Hospital — RAG Q&A Knowledge Base (https://www.nepalmediciti.com/)",
    )
    canvas.line(18 * mm, A4[1] - 14 * mm, A4[0] - 18 * mm, A4[1] - 14 * mm)
    canvas.drawRightString(A4[0] - 18 * mm, 11 * mm, f"Page {doc.page}")
    canvas.drawString(
        18 * mm,
        11 * mm,
        "Source: Public pages from nepalmediciti.com (for AI Demo & RAG Retrieval)",
    )
    canvas.restoreState()


def generate_rag_qa_pdf(
    input_json_path: Path = DEFAULT_INPUT_JSON,
    output_pdf_path: Path = DEFAULT_OUTPUT_PDF,
) -> Path:
    """Build a structured Q&A RAG PDF grounded in scraped Nepal Mediciti data."""
    if not input_json_path.is_file():
        raise FileNotFoundError(
            f"Scraped data file not found at {input_json_path}. Run hospital_data/scraper.py first."
        )

    data = json.loads(input_json_path.read_text(encoding="utf-8"))
    info = data.get("hospital_info", {})
    departments: list[dict[str, Any]] = data.get("departments", [])
    doctors: list[dict[str, Any]] = data.get("doctors", [])
    info_pages: list[dict[str, Any]] = data.get("info_pages", [])
    catalogs: dict[str, list[dict[str, str]]] = data.get("sitemap_catalogs", {})

    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _build_styles()
    story: list[Any] = []

    # Cover Header & Summary Table
    story.append(Paragraph("Nepal Mediciti Hospital — Q&A RAG Knowledge Base", styles["title"]))
    story.append(
        Paragraph(
            f"Evergreen Question &amp; Answer reference compiled from public hospital pages on "
            f"{_esc(data.get('source_url', 'https://www.nepalmediciti.com/'))}. "
            f"Real-time operational data (current doctor schedules, appointment slots, consultation fees, "
            f"and health package pricing) is maintained in the hospital database rather than this static RAG document.",
            styles["subtitle"],
        )
    )

    summary_rows = [
        ["Hospital Name", info.get("name", "Nepal Mediciti Hospital")],
        ["Location", info.get("location", "Nakhu, Bhaisepati, Lalitpur, Nepal")],
        ["Accreditation", info.get("accreditation", "NABH International Accredited")],
        ["General OPD Hours", info.get("opd_hours", "Sun–Fri, 8:00 AM – 8:00 PM")],
        ["Reception / Helpline", info.get("reception_phone", "+977-01-421 7766")],
        ["Emergency (24/7)", info.get("emergency_hotline", "1134")],
        ["Heli-Ambulance Rescue", info.get("heli_rescue_phone", "+977-9858 777 111")],
        ["Email / Website", f"{info.get('email', 'info@nepalmediciti.com')} | {info.get('website', 'https://www.nepalmediciti.com')}"],
    ]
    tbl = Table(summary_rows, colWidths=[45 * mm, 128 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
                ("TEXTCOLOR", (0, 0), (0, -1), PRIMARY_PURPLE),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 8))

    # Section 1: Hospital Overview, Infrastructure & Accreditation
    story.append(Paragraph("1. Hospital Overview, Infrastructure & Accreditation", styles["section"]))
    about_text = _find_info_text(info_pages, "/about-nepal-mediciti", max_paras=5)
    vision_text = _find_info_text(info_pages, "/vision-and-values", max_paras=4)
    model_text = _find_info_text(info_pages, "/the-mediciti-model-of-care", max_paras=4)
    quality_text = _find_info_text(info_pages, "/quality-patient-safety", max_paras=4)

    section_1_qas = [
        (
            "What is Nepal Mediciti Hospital and where is it located?",
            f"Nepal Mediciti Hospital is Nepal's first NABH International accredited quaternary care, "
            f"multi-specialty super-specialty hospital located in Nakhu, Bhaisepati, Lalitpur, Kathmandu Valley, Nepal. "
            f"{about_text[:700]}",
        ),
        (
            "What accreditation does Nepal Mediciti hold?",
            "Nepal Mediciti is the first hospital in Nepal to receive NABH International (National Accreditation "
            "Board for Hospitals & Healthcare Providers) accreditation, practicing Safe and Evidence-Based Medicine "
            "aligned with international NABH and JCI protocols.",
        ),
        (
            "What medical infrastructure, beds, ICU capacity, and diagnostic technology are available at Nepal Mediciti?",
            "Nepal Mediciti operates with 300 active beds (with a proposed capacity of 750 beds), 17 modular operation "
            "theatres with HEPA filters and gas scavenging systems, up to 60 OPDs across specialties, over 75 critical care "
            "ICU beds, Siemens Skyra 3.0 Tesla MRI, interventional radiology, Category 'A' automated laboratory medicine, "
            "ECMO life-support, neuro-navigation for complex neurosurgery, and both rooftop and ground helipads for air evacuation.",
        ),
        (
            "What are Nepal Mediciti's vision, core values, and model of care?",
            (vision_text or model_text or "Nepal Mediciti promotes a healthy nation through compassionate, affordable, evidence-based super-specialty care.")[:800],
        ),
        (
            "How does Nepal Mediciti ensure quality and patient safety?",
            (quality_text or "Nepal Mediciti follows NABH International quality, infection control, and patient safety standards across clinical and surgical units.")[:800],
        ),
    ]
    for q, a in section_1_qas:
        story.append(_qa_block(q, a, styles))

    # Section 2: Contact Details, Location, OPD Hours & Emergency
    story.append(Paragraph("2. Contact Details, OPD Hours & Emergency Services", styles["section"]))
    bipanna_text = _find_info_text(info_pages, "/Home/Bipanna", max_paras=3)
    gatepass_text = _find_info_text(info_pages, "/gate-pass", max_paras=3)
    section_2_qas = [
        (
            "What are Nepal Mediciti's OPD consultation hours and emergency hours?",
            f"Outpatient Department (OPD) hours are {info.get('opd_hours', 'Sunday to Friday, 8:00 AM to 8:00 PM')}. "
            "Emergency Medicine, Trauma Care, and Intensive Care Units (ICU) operate 24 hours a day, 7 days a week.",
        ),
        (
            "What are the phone numbers and email address for Nepal Mediciti Hospital?",
            f"Hospital Reception & General Inquiries: {info.get('reception_phone', '+977-01-421 7766')}. "
            f"24/7 Emergency Hotline (within Nepal): {info.get('emergency_hotline', '1134')}. "
            f"Heli-Ambulance & Air Rescue: {info.get('heli_rescue_phone', '+977-9858 777 111')}. "
            f"Email: {info.get('email', 'info@nepalmediciti.com')}. Address: {info.get('location', 'Nakhu, Bhaisepati, Lalitpur, Nepal')}.",
        ),
        (
            "Does Nepal Mediciti provide air ambulance or heli-rescue services?",
            "Yes. Nepal Mediciti provides both ground ambulances and dedicated heli-ambulance air medical evacuation "
            "from anywhere in Nepal, supported by a rooftop helipad and a ground helipad. Call +977-9858 777 111 or Emergency 1134.",
        ),
        (
            "What is the Bipanna / underprivileged patient support program at Nepal Mediciti?",
            (bipanna_text or "Nepal Mediciti maintains a Bipanna support portal and protocol to support eligible underprivileged patients under government and hospital welfare schemes.")[:700],
        ),
        (
            "How do visitor gate passes work at Nepal Mediciti?",
            (gatepass_text or "Visitors can obtain and manage visitor gate passes through Nepal Mediciti's visitor gate pass portal and reception desk to maintain ICU and inpatient ward safety.")[:600],
        ),
    ]
    for q, a in section_2_qas:
        story.append(_qa_block(q, a, styles))

    # Section 3: Appointment Booking, Telemedicine & Patient Services
    story.append(Paragraph("3. Appointment Booking, Online Consultation & Patient Services", styles["section"]))
    services_text = _find_info_text(info_pages, "/patient-services", max_paras=4)
    online_text = _find_info_text(info_pages, "/online-doctor-consultation-nepal", max_paras=4)
    second_op_text = _find_info_text(info_pages, "/second-opinion", max_paras=4)
    visa_text = _find_info_text(info_pages, "/IME/VisaAppointment", max_paras=4)
    hra_text = _find_info_text(info_pages, "/health-risk-assessment", max_paras=4)

    section_3_qas = [
        (
            "How can a patient book an OPD appointment at Nepal Mediciti?",
            "Patients can book an appointment online through the Nepal Mediciti website (Find a Doctor / Book Appointment), "
            "use the Self Symptom Checker to identify the right specialty, call reception at +977-01-421 7766, or book via AI/digital booking channels.",
        ),
        (
            "What patient services are offered at Nepal Mediciti?",
            (services_text or "Nepal Mediciti offers outpatient consultations, inpatient wards, 24/7 emergency care, Category 'A' diagnostic laboratories, pharmacy, radiology, preventive health packages, online consultations, and international patient support.")[:750],
        ),
        (
            "Does Nepal Mediciti offer online doctor consultations (telemedicine)?",
            (online_text or "Yes. Nepal Mediciti offers online doctor consultations ('Mediciti Anywhere') allowing patients to consult specialists remotely and receive digital follow-up guidance.")[:750],
        ),
        (
            "Can patients request a medical second opinion at Nepal Mediciti?",
            (second_op_text or "Yes. Nepal Mediciti provides a dedicated Second Opinion service where patients can submit medical reports for specialist multidisciplinary review.")[:700],
        ),
        (
            "Does Nepal Mediciti conduct IME / Visa medical appointments and Health Risk Assessments?",
            f"Visa/IME Medical Appointments: {(visa_text or 'Available through the Nepal Mediciti Visa Appointment portal.')[:350]} "
            f"Health Risk Assessment: {(hra_text or 'Online health risk screening is available on the hospital website.')[:350]}",
        ),
        (
            "How can a patient view and download their laboratory reports online?",
            "Patients can view and download their laboratory reports online at https://www.nepalmediciti.com/lab-reports "
            "by entering their SID (Sample Number) and the password printed on their laboratory bill or receipt.",
        ),
        (
            "How can a patient view appointment slots for a specific doctor?",
            "On each doctor's public profile page (and via the Interactive Doctor Search or Self Symptom Checker at "
            "https://www.nepalmediciti.com/doctor-mediciti/self-symptom-checker), patients can select an available date "
            "on the 'Book an Appointment' calendar to view Morning and Afternoon time slots. Live slot availability and "
            "booking status are stored in and queried from the hospital database.",
        ),
        (
            "Where can patients check current health checkup packages, consultation fees, and live slot availability?",
            "Preventive health checkup packages (package inclusions and current NPR pricing), consultation fees, "
            "and real-time OPD slot availability are dynamic operational records queried directly from the hospital "
            "database rather than this static RAG document.",
        ),
    ]
    for q, a in section_3_qas:
        story.append(_qa_block(q, a, styles))

    # Section 4: International Patient Services & Insurance
    story.append(Paragraph("4. International Patient Services & Insurance", styles["section"]))
    intl_main = _find_info_text(info_pages, "/international-patient", max_paras=4)
    intl_trip = _find_info_text(info_pages, "/international-patient/plan-your-trip", max_paras=3)
    intl_ins = _find_info_text(info_pages, "/international-patient/insurance", max_paras=3)
    intl_est = _find_info_text(info_pages, "/international-patient/request-estimate", max_paras=3)

    section_4_qas = [
        (
            "What support does Nepal Mediciti provide for international patients?",
            (intl_main or "Nepal Mediciti provides an International Patient Help Desk assisting with medical travel coordination, airport transfers, interpreter support, accommodation, and treatment scheduling.")[:750],
        ),
        (
            "How can international patients plan their trip and request a treatment cost estimate?",
            f"Trip Planning: {(intl_trip or 'Dedicated coordinators help with visa letters, travel logistics, and hotel bookings.')[:380]} "
            f"Cost Estimates: {(intl_est or 'Patients can request preliminary treatment estimates prior to travel.')[:380]}",
        ),
        (
            "What insurance options are supported for international and domestic patients?",
            (intl_ins or "Nepal Mediciti coordinates with partner insurance providers for cashless/reimbursement processing; patients should verify policy coverage with the International Help Desk or Insurance desk before admission.")[:700],
        ),
    ]
    for q, a in section_4_qas:
        story.append(_qa_block(q, a, styles))

    # Section 5: Centers of Excellence & Clinical Departments
    story.append(PageBreak())
    story.append(
        Paragraph(
            f"5. Centers of Excellence & Clinical Departments ({len(departments)} Departments)",
            styles["section"],
        )
    )
    dept_names_list = ", ".join(d["name"] for d in departments)
    story.append(
        _qa_block(
            "What medical departments and Centers of Excellence are available at Nepal Mediciti?",
            f"Nepal Mediciti offers {len(departments)} Centers of Excellence and clinical departments: {dept_names_list}. "
            "For current specialists, schedules, and open slots in any department, query the live hospital booking database.",
            styles,
        )
    )
    for dept in departments:
        d_name = dept["name"]
        d_desc = dept.get("description", "")
        story.append(
            _qa_block(
                f"What services does the {d_name} department at Nepal Mediciti provide?",
                d_desc,
                styles,
            )
        )

    # Section 6: Public Doctor Descriptions & Biographies
    story.append(PageBreak())
    story.append(
        Paragraph(
            f"6. Public Doctor Profiles & Biographies ({len(doctors)} Specialists)",
            styles["section"],
        )
    )
    story.append(
        _qa_block(
            "What doctor profile information is included in this RAG knowledge base?",
            "This section contains the public clinical biographies, designations, departments, qualifications, "
            "areas of focus, clinical interests, and spoken languages published on nepalmediciti.com. "
            "Real-time appointment slots and consultation fees are retrieved from the live database.",
            styles,
        )
    )
    for doc in doctors:
        quals = ", ".join(doc.get("qualifications", [])) or "Medical Specialist"
        focus = ", ".join(doc.get("area_of_focus", [])) or doc.get("department", "")
        interests = ", ".join(doc.get("clinical_interests", [])[:8])
        langs = ", ".join(doc.get("languages", []))
        bio = (doc.get("biography") or "").strip()
        if len(bio) > 750:
            bio = bio[:747] + "..."
        ans_parts = [
            f"{doc['name']} is {doc.get('designation', 'a Consultant')} in the Department of {doc.get('department', 'General Medicine')} at Nepal Mediciti.",
            f"Qualifications: {quals}.",
            f"Areas of focus: {focus}.",
        ]
        if interests:
            ans_parts.append(f"Special clinical interests: {interests}.")
        if langs:
            ans_parts.append(f"Languages spoken: {langs}.")
        if bio:
            ans_parts.append(f"Professional biography: {bio}")
        story.append(
            _qa_block(
                f"What are the qualifications, specialty, and background of {doc['name']} at Nepal Mediciti?",
                " ".join(ans_parts),
                styles,
            )
        )

    # Section 7: Procedures, Treatments & Medical Technologies
    story.append(PageBreak())
    story.append(Paragraph("7. Procedures, Treatments, Symptoms & Medical Technologies", styles["section"]))
    procs = [p["name"] for p in catalogs.get("procedures", [])]
    treats = [t["name"] for t in catalogs.get("treatments", [])]
    techs = [t["name"] for t in catalogs.get("technologies", [])]
    syms = [s["name"] for s in catalogs.get("symptoms", [])]

    if procs:
        story.append(
            _qa_block(
                "What major surgical and medical procedures are listed at Nepal Mediciti?",
                f"Nepal Mediciti lists {len(procs)} specialized procedures including: {', '.join(procs[:45])}"
                + (f", and {len(procs) - 45} additional procedures." if len(procs) > 45 else "."),
                styles,
            )
        )
    if treats:
        story.append(
            _qa_block(
                "What specialized treatments and therapies are offered at Nepal Mediciti?",
                f"Listed treatments include ({len(treats)} total): {', '.join(treats)}.",
                styles,
            )
        )
    if techs:
        story.append(
            _qa_block(
                "What advanced medical technologies and diagnostic machines does Nepal Mediciti use?",
                f"Listed technologies include ({len(techs)} total): {', '.join(techs)}.",
                styles,
            )
        )
    if syms:
        story.append(
            _qa_block(
                "What kinds of symptoms does Nepal Mediciti's Self Symptom Checker cover?",
                f"The hospital's symptom directory covers {len(syms)} symptoms to help route patients to the right department, "
                f"including: {', '.join(syms[:45])}"
                + (f", and {len(syms) - 45} more." if len(syms) > 45 else "."),
                styles,
            )
        )

    doc = SimpleDocTemplate(
        str(output_pdf_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title="Nepal Mediciti Hospital - RAG Q&A Knowledge Base",
        author="Hospital Data Generator",
    )
    doc.build(story, onFirstPage=_draw_page_chrome, onLaterPages=_draw_page_chrome)
    logger.info("Generated RAG Q&A PDF at %s", output_pdf_path)
    return output_pdf_path


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Generate a Q&A RAG knowledge-base PDF from scraped Nepal Mediciti data."
    )
    parser.add_argument(
        "--input",
        default=str(DEFAULT_INPUT_JSON),
        help="Path to nepal_mediciti_data.json.",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_PDF),
        help="Output PDF file path.",
    )
    args = parser.parse_args(argv)

    out_pdf = generate_rag_qa_pdf(
        input_json_path=Path(args.input),
        output_pdf_path=Path(args.output),
    )
    print(f"RAG Q&A PDF written to: {out_pdf}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
