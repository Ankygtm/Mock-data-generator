"""Tests for the Nepal Mediciti scraper error filtering and RAG Q&A PDF builder."""

from __future__ import annotations

import json
from pathlib import Path

from hospital_data.generate_rag_pdf import (
    DEFAULT_INPUT_JSON,
    RagChunk,
    build_rag_chunks,
    generate_rag_qa_pdf,
)
from hospital_data.scraper import (
    _detect_spa_error,
    _slug_to_title,
    parse_department_detail,
    parse_info_page,
    parse_package_detail,
)


def test_detect_spa_error_flags_reload_and_loading_pages() -> None:
    err_html = """
    <html><body><main>
      <h2>Something went wrong.</h2>
      <p>Please refresh the page or try again later.</p>
    </main></body></html>
    """
    assert _detect_spa_error(err_html) is not None

    reload_html = "<html><body><main><p>Please reload this page to continue.</p></main></body></html>"
    assert _detect_spa_error(reload_html) is not None

    loading_html = "<html><body><main><p>Loading...</p></main></body></html>"
    assert _detect_spa_error(loading_html) is not None

    not_found_html = "<html><body><main><h1>404 Not Found</h1><p>Page not found</p></main></body></html>"
    assert _detect_spa_error(not_found_html) is not None

    valid_html = """
    <html><body><main>
      <h1>About Nepal Mediciti</h1>
      <p>Nepal Mediciti is Nepal's first NABH International accredited multi-specialty hospital in Bhaisepati, Lalitpur.</p>
    </main></body></html>
    """
    assert _detect_spa_error(valid_html) is None


def test_parse_info_page_strips_noise_and_nested_duplicates() -> None:
    html = """
    <html>
      <head><title>Patient Services | Nepal Mediciti</title></head>
      <body>
        <main>
          <h1>Patient Services</h1>
          <p>Nepal Mediciti offers 24/7 emergency care, lab diagnostics, and online consultations.</p>
          <ul>
            <li><p>Consult specialists in person or online from home.</p></li>
            <li><p>Please refresh the page or try again later.</p></li>
            <li><p>Leave your details and we'll reach out.</p></li>
          </ul>
          <p>Tap each pillar to explore how we bring world-class healthcare home to Nepal.</p>
        </main>
      </body>
    </html>
    """
    parsed = parse_info_page(html, "https://www.nepalmediciti.com/patient-services")
    joined = " ".join(parsed["paragraphs"]).lower()
    assert "24/7 emergency care" in joined
    assert "consult specialists in person" in joined
    assert parsed["paragraphs"].count("Consult specialists in person or online from home.") == 1
    assert "please refresh" not in joined
    assert "leave your details" not in joined
    assert "tap each pillar" not in joined


def test_parse_department_detail_extracts_full_description_and_services() -> None:
    html = """
    <html><body><main>
      <h1>Cardiology</h1>
      <p>The Department of Cardiology at Nepal Mediciti is dedicated to comprehensive…</p>
      <h2>Overview</h2>
      <p>The Department of Cardiology at Nepal Mediciti is dedicated to providing comprehensive cardiovascular care.</p>
      <p>Patients receive round-the-clock heart care from experienced cardiologists.</p>
      <h2>Services</h2>
      <h3>Treatments Offered</h3>
      <p>• Electrocardiogram (ECG): standard and advanced</p>
      <p>• Coronary Angioplasty: primary and elective Percutaneous Coronary</p>
      <p>Intervention (PCI), available 24/7</p>
      <h2>Our Consultants</h2>
      <p>Meet the specialists.</p>
    </main></body></html>
    """
    base = {"name": "Cardiology", "description": "Truncated…", "url": "https://www.nepalmediciti.com/top-specialities/cardiology/2"}
    enriched = parse_department_detail(html, base)
    assert not enriched["description"].endswith(("…", "..."))
    assert "experienced cardiologists." in enriched["description"]
    assert "Meet the specialists." not in enriched["description"]
    assert any("Coronary Angioplasty" in s and "Intervention (PCI)" in s for s in enriched["services_offered"])


def test_parse_package_detail_separates_tests_and_prep_without_chopping() -> None:
    html = """
    <html><body><main>
      <h1>BASIC HEALTH PACKAGE</h1>
      <p>Basic Health Package helps you to avoid a wide number of diseases…</p>
      <h2>What's included</h2>
      <ul>
        <li>CBC</li>
        <li>Lipid Profile</li>
        <li>Urea, Serum</li>
        <li>Physician Consultation</li>
      </ul>
      <h2>Overview</h2>
      <p>Basic Health Package helps you detect common health conditions early through routine blood tests, imaging, and a doctor review.</p>
      <h3>Do's</h3>
      <p>Stay hydrated by drinking plenty of water before urine tests and ultrasound examinations.</p>
      <h3>Don'ts</h3>
      <p>Avoid strenuous exercise or physical activities before tests like ECG and blood tests.</p>
      <h2>More wellness packages</h2>
      <h3>OBESITY PACKAGE - BMD</h3>
    </main></body></html>
    """
    base = {"name": "Basic Health Package", "price_npr": 8500, "url": "https://www.nepalmediciti.com/Health-Packages/basic-health-package/1"}
    enriched = parse_package_detail(html, base)
    assert enriched["description"].endswith("doctor review.")
    assert "OBESITY PACKAGE - BMD" not in enriched["included_tests"]
    assert "Urea, Serum" in enriched["included_tests"]
    assert "Physician Consultation" in enriched["included_tests"]
    assert all("hydrated" not in t.lower() for t in enriched["included_tests"])
    assert len(enriched["preparation_tips"]) == 2


def test_slug_to_title_preserves_acronyms_and_fixes_typos() -> None:
    assert _slug_to_title("https://www.nepalmediciti.com/treatment/beast-radiation/12") == "Breast Radiation"
    assert _slug_to_title("https://www.nepalmediciti.com/technology/computed-tomography-ct-scan/4") == "Computed Tomography CT Scan"
    assert _slug_to_title("https://www.nepalmediciti.com/procedure/root-canal-treatment-rct/8") == "Root Canal Treatment RCT"


def test_rag_chunks_complete_plain_language_and_noise_free(tmp_path: Path) -> None:
    assert DEFAULT_INPUT_JSON.is_file(), f"Missing scraped JSON at {DEFAULT_INPUT_JSON}"
    data = json.loads(DEFAULT_INPUT_JSON.read_text(encoding="utf-8"))
    doc_meta, chunks = build_rag_chunks(data)

    assert len(chunks) >= 240
    assert doc_meta["document_id"] == "NMC-KB-RAG-001"

    section_ids = {c.section_id for c in chunks}
    expected_sections = {f"SEC-{i:02d}" for i in range(1, 11)}
    assert section_ids == expected_sections

    forbidden_noise = (
        "something went wrong",
        "please refresh",
        "please reload",
        "try again later",
        "tap each pillar",
        "leave your details",
        "beast radiation",
    )

    for ch in chunks:
        assert isinstance(ch, RagChunk)
        assert ch.chunk_id
        assert ch.question.endswith("?")
        assert len(ch.aliases) >= 2
        assert "Nepal Mediciti" in ch.answer
        assert not ch.answer.endswith(("...", "…"))
        blob = " ".join([ch.question, ch.answer, *ch.key_facts, *ch.aliases]).lower()
        for bad in forbidden_noise:
            assert bad not in blob, f"Noise {bad!r} found in chunk {ch.chunk_id}"

    # Verify full coverage of all departments, doctors, and health packages
    dept_chunks = [c for c in chunks if c.chunk_id.startswith("SEC-08-DEPT-") and c.chunk_id != "SEC-08-DEPT-00"]
    assert len(dept_chunks) == len(data["departments"])

    doc_chunks = [c for c in chunks if c.chunk_id.startswith("SEC-09-DOC-")]
    assert len(doc_chunks) == len(data["doctors"])

    pkg_blob = " ".join(
        " ".join([c.answer, *c.key_facts]) for c in chunks if c.section_id == "SEC-07"
    ).lower()
    for pkg in data["health_packages"]:
        assert pkg["name"].lower() in pkg_blob

    # Verify PDF builds cleanly without ReportLab LayoutError
    out_pdf = tmp_path / "test_rag.pdf"
    result_path = generate_rag_qa_pdf(input_json_path=DEFAULT_INPUT_JSON, output_pdf_path=out_pdf)
    assert result_path.is_file()
    assert result_path.stat().st_size > 100_000
