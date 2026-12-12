"""Browser-based public web scraper for Nepal Mediciti (https://www.nepalmediciti.com/)."""

from __future__ import annotations

import argparse
import html as html_lib
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bs4 import BeautifulSoup, Tag

logger = logging.getLogger(__name__)

BASE_URL = "https://www.nepalmediciti.com"
SITEMAP_URL = f"{BASE_URL}/sitemap.xml"
DEFAULT_CHROME_BIN = os.getenv(
    "CHROME_BINARY",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)
DEFAULT_OUTPUT_PATH = (
    Path(__file__).resolve().parent / "scraped_data" / "nepal_mediciti_data.json"
)

INFO_PAGE_PATHS: list[str] = [
    "/",
    "/about-nepal-mediciti",
    "/vision-and-values",
    "/the-mediciti-model-of-care",
    "/quality-patient-safety",
    "/patient-services",
    "/online-doctor-consultation-nepal",
    "/second-opinion",
    "/IME/VisaAppointment",
    "/international-patient",
    "/international-patient/request-estimate",
    "/international-patient/plan-your-trip",
    "/international-patient/help-desk",
    "/international-patient/insurance",
    "/health-risk-assessment",
    "/gate-pass",
    "/Home/Bipanna",
    "/contact-mediciti-the-best-hospital-in-kathmandu-nepal",
    "/procedures",
    "/lab-reports",
]

_STOP_BOILERPLATE_MARKERS = (
    "Send an Inquiry",
    "Request a call back",
    "We use cookies to make this site work",
    "Accept all",
    "Reject all",
    "© 2026 Nepal Mediciti Hospital",
    "© 2025 Nepal Mediciti Hospital",
    "Get in Touch",
    "NABH International Accredited · First in Nepal",
)


def _clean_text(text: str) -> str:
    unescaped = html_lib.unescape(text or "")
    return re.sub(r"\s+", " ", unescaped).strip()


def _parse_npr_amount(text: str) -> Optional[int]:
    m = re.search(r"NPR\s*([\d,]+)", text, flags=re.I)
    if not m:
        return None
    return int(m.group(1).replace(",", ""))


def _fetch_sitemap_urls(sitemap_url: str = SITEMAP_URL) -> list[str]:
    req = urllib.request.Request(
        sitemap_url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; HospitalRAGDemo/1.0)"},
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls: list[str] = []
    for loc in root.findall(".//s:loc", ns):
        if loc.text:
            urls.append(loc.text.strip())
    return urls


def render_dom_with_chrome(
    url: str,
    chrome_bin: str = DEFAULT_CHROME_BIN,
    budget_ms: int = 8500,
    timeout_sec: int = 35,
    retries: int = 1,
) -> str:
    """Render a client-side SPA page using headless Google Chrome and return DOM HTML."""
    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        with tempfile.TemporaryDirectory(prefix="nmc_chrome_") as tmp_dir:
            cmd = [
                chrome_bin,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                "--incognito",
                "--disable-extensions",
                f"--user-data-dir={tmp_dir}",
                f"--virtual-time-budget={budget_ms}",
                "--dump-dom",
                url,
            ]
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=timeout_sec,
                    check=False,
                )
                dom = proc.stdout or ""
                if len(dom) > 1500 and '<div id="root"></div>' not in dom:
                    return dom
                last_err = RuntimeError(
                    f"Empty or unhydrated DOM for {url} (attempt {attempt + 1}, len={len(dom)})"
                )
            except Exception as exc:
                last_err = exc
    raise RuntimeError(f"Failed to render {url}: {last_err}")


def _strip_chrome_noise(soup: BeautifulSoup) -> Tag:
    """Return main content root with header, nav, footer, scripts, and forms removed."""
    for tag_name in ("script", "style", "noscript", "svg", "header", "footer", "nav", "form"):
        for node in soup.find_all(tag_name):
            node.decompose()
    return soup.find("main") or soup.body or soup


def parse_center_of_excellence(dom_html: str) -> list[dict[str, str]]:
    """Extract all clinical departments/Centers of Excellence from /CenterOfExcellence."""
    soup = BeautifulSoup(dom_html, "html.parser")
    root = _strip_chrome_noise(soup)

    departments: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    for link in root.find_all("a", href=True):
        href = str(link["href"])
        if "/top-specialities/" not in href and "/sub-specialities/" not in href:
            continue
        full_url = href if href.startswith("http") else f"{BASE_URL}{href}"
        if full_url in seen_urls:
            continue

        # Locate the smallest enclosing card container with heading/title & description
        container: Tag = link
        if len(_clean_text(link.get_text(" ", strip=True))) < 30:
            parent = link.parent
            while parent is not None and parent.name not in ("main", "body"):
                card_links = [
                    a["href"]
                    for a in parent.find_all("a", href=True)
                    if "/top-specialities/" in str(a["href"])
                    or "/sub-specialities/" in str(a["href"])
                ]
                if len(set(card_links)) > 1:
                    break
                container = parent
                parent = parent.parent

        heading = container.find(["h2", "h3", "h4"])
        paragraphs = [_clean_text(p.get_text(" ", strip=True)) for p in container.find_all("p")]
        paragraphs = [p for p in paragraphs if p and p.lower() != "read more"]

        if heading:
            name = _clean_text(heading.get_text(" ", strip=True))
            desc = " ".join(paragraphs)
        else:
            raw_parts = [
                _clean_text(s)
                for s in container.stripped_strings
                if _clean_text(s).lower() != "read more"
            ]
            if not raw_parts:
                continue
            name = raw_parts[0]
            desc = " ".join(raw_parts[1:])

        if not name or len(name) > 120:
            continue

        seen_urls.add(full_url)
        departments.append(
            {
                "name": name,
                "description": desc or f"Department of {name} at Nepal Mediciti.",
                "url": full_url,
            }
        )

    return departments


def parse_wellness_packages(dom_html: str) -> dict[str, Any]:
    """Extract all wellness health packages and filter metadata from /Health-Packages/Wellness."""
    soup = BeautifulSoup(dom_html, "html.parser")
    root = _strip_chrome_noise(soup)

    packages: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for link in root.find_all("a", href=True):
        href = str(link["href"])
        if not re.match(r"^/Health-Packages/[^/]+/\d+$", href, flags=re.I):
            continue
        full_url = f"{BASE_URL}{href}"
        if full_url in seen_urls:
            continue

        container: Optional[Tag] = link
        best_card: Optional[Tag] = None
        while container is not None and container.name not in ("main", "body"):
            txt = container.get_text(" ", strip=True)
            pkg_hrefs = {
                str(a["href"])
                for a in container.find_all("a", href=True)
                if re.match(r"^/Health-Packages/[^/]+/\d+$", str(a["href"]), flags=re.I)
            }
            if len(pkg_hrefs) > 1:
                break
            if "NPR" in txt:
                best_card = container
            container = container.parent

        if best_card is None:
            continue

        seen_urls.add(full_url)
        parts = [_clean_text(s) for s in best_card.stripped_strings]
        parts = [p for p in parts if p]

        discount_label = ""
        if parts and re.search(r"%\s*OFF", parts[0], flags=re.I):
            discount_label = parts[0]
            parts = parts[1:]

        title_raw = ""
        heading = best_card.find(["h2", "h3", "h4"])
        if heading:
            title_raw = _clean_text(heading.get_text(" ", strip=True))
        elif parts:
            title_raw = parts[0]

        if not title_raw:
            continue

        # Normalize ALL-CAPS titles nicely while preserving acronyms like BMD, ECG
        if title_raw.isupper():
            name = " ".join(
                w if w in ("BMD", "ECG", "OPD", "CT", "MRI", "ENT", "PCOS") else w.capitalize()
                for w in title_raw.split()
            )
        else:
            name = title_raw

        desc_candidates = [
            _clean_text(p.get_text(" ", strip=True))
            for p in best_card.find_all("p")
        ]
        description = " ".join(
            d for d in desc_candidates if d and "NPR" not in d and d != title_raw
        )
        if not description:
            for p in parts[1:]:
                if (
                    p not in ("Package price", "Book Now", "Add to Health Plan")
                    and "NPR" not in p
                    and len(p) > 25
                ):
                    description = p
                    break

        card_text = " | ".join(parts)
        npr_matches = [
            int(m.replace(",", ""))
            for m in re.findall(r"NPR\s*([\d,]+)", card_text, flags=re.I)
        ]
        save_match = re.search(r"Save\s*NPR\s*([\d,]+)", card_text, flags=re.I)
        savings_npr = int(save_match.group(1).replace(",", "")) if save_match else None

        price_npr = npr_matches[0] if len(npr_matches) >= 1 else None
        original_price_npr = npr_matches[1] if len(npr_matches) >= 2 else None
        if price_npr is None:
            continue

        packages.append(
            {
                "name": name,
                "description": description or f"{name} preventive screening package at Nepal Mediciti.",
                "price_npr": price_npr,
                "original_price_npr": original_price_npr,
                "savings_npr": savings_npr,
                "discount_label": discount_label,
                "url": full_url,
            }
        )

    return {"packages": packages}


def parse_package_detail(dom_html: str, base_pkg: dict[str, Any]) -> dict[str, Any]:
    """Enrich a health package with full description & test inclusions from its detail page."""
    soup = BeautifulSoup(dom_html, "html.parser")
    root = _strip_chrome_noise(soup)
    lines = [_clean_text(s) for s in root.stripped_strings]
    lines = [ln for ln in lines if ln and not any(m in ln for m in _STOP_BOILERPLATE_MARKERS)]

    included_tests: list[str] = []
    full_desc_parts: list[str] = []
    for ln in lines:
        if len(ln) > 45 and "NPR" not in ln and ln not in full_desc_parts:
            full_desc_parts.append(ln)
        if any(
            kw in ln.lower()
            for kw in (
                "cbc", "lipid", "liver", "renal", "thyroid", "urine", "ecg",
                "x-ray", "ultrasound", "usg", "hba1c", "glucose", "cholesterol",
                "vitamin", "echo", "tmt", "pft", "creatinine", "bmd", "pap",
            )
        ) and len(ln) < 140:
            if ln not in included_tests:
                included_tests.append(ln)

    enriched = dict(base_pkg)
    if full_desc_parts:
        # Take concise overview (up to ~600 chars) without boilerplate
        enriched["description"] = " ".join(full_desc_parts[:3])[:700]
    if included_tests:
        enriched["included_tests"] = included_tests[:25]
    return enriched


def _extract_doctor_appointment_schedule(soup: BeautifulSoup) -> dict[str, Any]:
    """Extract real calendar working days and time slots from a doctor's Book an Appointment panel."""
    empty: dict[str, Any] = {
        "calendar_month": None,
        "available_days_of_month": [],
        "working_weekdays": [],
        "available_time_slots": [],
        "slot_duration_minutes": 15,
        "session_windows": [],
    }

    target_heading: Optional[Tag] = None
    for h in soup.find_all(["h2", "h3", "h4"]):
        if "book an appointment" in _clean_text(h.get_text(" ", strip=True)).lower():
            target_heading = h
            break
    if target_heading is None:
        return empty

    widget_box: Optional[Tag] = None
    cur: Optional[Tag] = target_heading
    for _ in range(5):
        if cur is None or cur.parent is None or cur.parent.name in ("main", "body"):
            break
        cur = cur.parent
        txt = _clean_text(cur.get_text(" ", strip=True))
        if len(cur.find_all("button")) >= 5 and (
            re.search(r"\b(?:AM|PM)\b", txt, flags=re.I)
            or re.search(
                r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}",
                txt,
            )
        ):
            widget_box = cur
            break

    if widget_box is None:
        return empty

    box_text = _clean_text(widget_box.get_text(" ", strip=True))
    month_match = re.search(
        r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}",
        box_text,
    )
    calendar_month = month_match.group(0) if month_match else None

    available_days: list[int] = []
    time_points: list[datetime] = []
    anchor_date = datetime(2000, 1, 1)

    for btn in widget_box.find_all("button"):
        label = _clean_text(btn.get_text(" ", strip=True))
        if not label or btn.has_attr("disabled"):
            continue
        if label.isdigit():
            day_num = int(label)
            if 1 <= day_num <= 31 and day_num not in available_days:
                available_days.append(day_num)
        elif re.fullmatch(r"\d{1,2}:\d{2}\s*(?:AM|PM)", label, flags=re.I):
            try:
                parsed_t = datetime.strptime(label.upper(), "%I:%M %p")
                time_points.append(anchor_date.replace(hour=parsed_t.hour, minute=parsed_t.minute))
            except ValueError:
                pass

    working_weekdays: list[int] = []
    if calendar_month and available_days:
        wd_set: set[int] = set()
        for day_num in available_days:
            try:
                dt = datetime.strptime(f"{calendar_month} {day_num}", "%B %Y %d")
                wd_set.add(dt.weekday())
            except ValueError:
                continue
        working_weekdays = sorted(wd_set)

    # Deduplicate and sort time slots chronologically
    unique_times = sorted(set(time_points))
    available_time_slots = [t.strftime("%H:%M") for t in unique_times]

    # Infer slot duration from consecutive slot gaps
    slot_duration = 15
    if len(unique_times) >= 2:
        diffs = [
            int((unique_times[i + 1] - unique_times[i]).total_seconds() // 60)
            for i in range(len(unique_times) - 1)
        ]
        positive_diffs = [d for d in diffs if d > 0]
        if positive_diffs:
            raw_min = min(positive_diffs)
            valid_durations = (10, 15, 20, 30, 45, 60)
            slot_duration = min(valid_durations, key=lambda v: abs(v - raw_min))

    # Merge contiguous time slots into OPD session windows
    session_windows: list[dict[str, str]] = []
    if unique_times:
        from datetime import timedelta as _td

        blocks: list[tuple[datetime, datetime]] = []
        block_start = unique_times[0]
        block_end = unique_times[0] + _td(minutes=slot_duration)
        for cur_t in unique_times[1:]:
            if cur_t == block_end:
                block_end = cur_t + _td(minutes=slot_duration)
            else:
                blocks.append((block_start, block_end))
                block_start = cur_t
                block_end = cur_t + _td(minutes=slot_duration)
        blocks.append((block_start, block_end))

        used_labels: set[str] = set()
        for idx, (b_start, b_end) in enumerate(blocks, start=1):
            if b_start.hour < 12:
                base_lbl = "morning"
            elif b_start.hour < 17:
                base_lbl = "afternoon"
            else:
                base_lbl = "evening"
            lbl = base_lbl if base_lbl not in used_labels else f"{base_lbl}_{idx}"
            used_labels.add(lbl)
            session_windows.append(
                {
                    "session_type": lbl,
                    "start": b_start.strftime("%H:%M"),
                    "end": b_end.strftime("%H:%M"),
                }
            )

    return {
        "calendar_month": calendar_month,
        "available_days_of_month": available_days,
        "working_weekdays": working_weekdays,
        "available_time_slots": available_time_slots,
        "slot_duration_minutes": slot_duration,
        "session_windows": session_windows,
    }


def parse_doctor_profile(dom_html: str, url: str) -> Optional[dict[str, Any]]:
    """Extract structured doctor details and appointment slots from a doctor profile page."""
    soup = BeautifulSoup(dom_html, "html.parser")
    appointment_schedule = _extract_doctor_appointment_schedule(soup)
    root = _strip_chrome_noise(soup)

    h1 = root.find("h1")
    if not h1:
        return None
    name = _clean_text(h1.get_text(" ", strip=True))
    if not name or "find a doctor" in name.lower():
        return None

    # Walk up two levels from h1 to capture designation, department, focus line
    header_container: Tag = h1.parent
    if header_container and header_container.parent:
        header_container = header_container.parent

    header_lines = [_clean_text(s) for s in header_container.stripped_strings]
    header_lines = [ln for ln in header_lines if ln]

    designation = ""
    department = ""
    focus_items: list[str] = []

    try:
        name_idx = header_lines.index(name)
    except ValueError:
        name_idx = 0

    meta_lines: list[str] = []
    for ln in header_lines[name_idx + 1 :]:
        if ln in ("Share Doctor Profile", "Call Now", "Book an Appointment") or re.fullmatch(
            r"\d\.\d", ln
        ):
            break
        meta_lines.append(ln)

    if len(meta_lines) >= 1:
        designation = meta_lines[0]
    if len(meta_lines) >= 2:
        department = meta_lines[1]
    if len(meta_lines) >= 3:
        focus_items = [_clean_text(x) for x in meta_lines[2].split("·") if _clean_text(x)]

    # Extract h2 sections
    sections: dict[str, list[str]] = {}
    for h2 in root.find_all("h2"):
        sec_title = _clean_text(h2.get_text(" ", strip=True))
        if sec_title.startswith("More specialists") or sec_title == "Ratings & Reviews":
            continue
        items: list[str] = []
        sib = h2.find_next_sibling()
        while sib is not None and sib.name != "h2":
            for txt in sib.stripped_strings:
                cleaned = _clean_text(txt)
                if cleaned and cleaned not in ("See More...", "See Less"):
                    items.append(cleaned)
            sib = sib.find_next_sibling()
        if items:
            sections[sec_title] = items

    qualifications = sections.get("Education & Qualifications", [])
    area_of_focus = sections.get("Area of Focus", focus_items)
    biography = " ".join(sections.get("Professional Biography", []))
    clinical_interests = sections.get("Special Clinical Interests", [])
    languages = sections.get("Languages Spoken", [])

    id_match = re.search(r"/(\d+)$", url.rstrip("/"))
    source_id = int(id_match.group(1)) if id_match else None

    return {
        "source_id": source_id,
        "name": name,
        "designation": designation or "Consultant",
        "department": department or "General Medicine",
        "area_of_focus": area_of_focus,
        "qualifications": qualifications,
        "clinical_interests": clinical_interests,
        "languages": languages,
        "biography": biography[:1800],
        "profile_url": url,
        "appointment_schedule": appointment_schedule,
    }


def parse_info_page(dom_html: str, url: str) -> dict[str, Any]:
    """Extract clean informational content from hospital overview/service pages."""
    soup = BeautifulSoup(dom_html, "html.parser")
    page_title = _clean_text(soup.title.get_text(" ", strip=True)) if soup.title else ""
    root = _strip_chrome_noise(soup)

    h1 = root.find("h1")
    heading = _clean_text(h1.get_text(" ", strip=True)) if h1 else page_title

    paragraphs: list[str] = []
    seen: set[str] = set()
    for node in root.find_all(["h2", "h3", "p", "li"]):
        txt = _clean_text(node.get_text(" ", strip=True))
        if not txt or len(txt) < 20:
            continue
        if any(m in txt for m in _STOP_BOILERPLATE_MARKERS):
            continue
        if txt not in seen:
            seen.add(txt)
            paragraphs.append(txt)

    return {
        "url": url,
        "title": page_title,
        "heading": heading,
        "paragraphs": paragraphs[:60],
    }


def _slug_to_title(url: str) -> str:
    path = url.split("nepalmediciti.com/", 1)[-1].strip("/")
    parts = path.split("/")
    slug = parts[1] if len(parts) >= 2 else parts[0]
    slug = re.sub(
        r"^(best-hospital-for-|best-|top-)?",
        "",
        slug,
        flags=re.I,
    )
    slug = re.sub(r"-in-kathmandu-nepal(-asia)?$", "", slug, flags=re.I)
    return _clean_text(slug.replace("-", " ").title())


def scrape_nepal_mediciti(
    output_path: Path = DEFAULT_OUTPUT_PATH,
    chrome_bin: str = DEFAULT_CHROME_BIN,
    max_doctors: int = 0,
    max_workers: int = 6,
    enrich_packages: bool = True,
    enrich_doctors_only: bool = False,
) -> dict[str, Any]:
    """Scrape public Nepal Mediciti pages via headless Chrome and write structured JSON."""
    if not Path(chrome_bin).exists():
        raise FileNotFoundError(f"Google Chrome binary not found at {chrome_bin}")

    existing_payload: Optional[dict[str, Any]] = None
    if enrich_doctors_only and output_path.is_file():
        existing_payload = json.loads(output_path.read_text(encoding="utf-8"))

    logger.info("Fetching sitemap from %s...", SITEMAP_URL)
    sitemap_urls = _fetch_sitemap_urls(SITEMAP_URL)
    logger.info("Discovered %d URLs in sitemap.xml", len(sitemap_urls))

    doctor_urls = [
        u for u in sitemap_urls if re.search(r"/doctor-mediciti/[^/]+/\d+$", u)
    ]
    if max_doctors > 0:
        doctor_urls = doctor_urls[:max_doctors]

    info_urls = [f"{BASE_URL}{p}" if p != "/" else f"{BASE_URL}/" for p in INFO_PAGE_PATHS]

    if existing_payload is not None:
        departments = existing_payload.get("departments", [])
        packages = existing_payload.get("health_packages", [])
        existing_info = existing_payload.get("info_pages", [])
        # Also fetch /lab-reports if missing from existing_info
        existing_info_urls = {p.get("url") for p in existing_info}
        lab_url = f"{BASE_URL}/lab-reports"
        if lab_url not in existing_info_urls:
            logger.info("Scraping /lab-reports info page...")
            lab_dom = render_dom_with_chrome(lab_url, chrome_bin=chrome_bin)
            existing_info.append(parse_info_page(lab_dom, lab_url))
        info_pages = existing_info
    else:
        # 1. Scrape Centers of Excellence
        logger.info("Scraping Centers of Excellence (/CenterOfExcellence)...")
        coe_dom = render_dom_with_chrome(f"{BASE_URL}/CenterOfExcellence", chrome_bin=chrome_bin)
        departments = parse_center_of_excellence(coe_dom)
        logger.info("Extracted %d departments.", len(departments))

        # 2. Scrape Health Packages
        logger.info("Scraping Health Packages (/Health-Packages/Wellness)...")
        pkg_dom = render_dom_with_chrome(f"{BASE_URL}/Health-Packages/Wellness", chrome_bin=chrome_bin)
        packages = parse_wellness_packages(pkg_dom)["packages"]
        logger.info("Extracted %d wellness health packages.", len(packages))

        if enrich_packages and packages:
            logger.info("Enriching %d health package descriptions in parallel...", len(packages))
            enriched_pkgs: list[dict[str, Any]] = []
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                future_map = {
                    pool.submit(render_dom_with_chrome, pkg["url"], chrome_bin): pkg
                    for pkg in packages
                }
                for fut in as_completed(future_map):
                    base_pkg = future_map[fut]
                    try:
                        dom = fut.result()
                        enriched_pkgs.append(parse_package_detail(dom, base_pkg))
                    except Exception as exc:
                        logger.warning("Package enrichment skipped for %s: %s", base_pkg["url"], exc)
                        enriched_pkgs.append(base_pkg)
            by_url = {p["url"]: p for p in enriched_pkgs}
            packages = [by_url.get(p["url"], p) for p in packages]

        # 3. Scrape Info Pages in parallel
        logger.info("Scraping %d core hospital info pages...", len(info_urls))
        info_pages = []
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_map = {
                pool.submit(render_dom_with_chrome, u, chrome_bin): u for u in info_urls
            }
            for fut in as_completed(future_map):
                u = future_map[fut]
                try:
                    info_pages.append(parse_info_page(fut.result(), u))
                except Exception as exc:
                    logger.warning("Failed scraping info page %s: %s", u, exc)
        info_order = {u: idx for idx, u in enumerate(info_urls)}
        info_pages.sort(key=lambda p: info_order.get(p["url"], 999))

    # 4. Scrape Doctor Profiles in parallel
    logger.info("Scraping %d doctor profiles (workers=%d)...", len(doctor_urls), max_workers)
    doctors: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {
            pool.submit(render_dom_with_chrome, u, chrome_bin): u for u in doctor_urls
        }
        completed = 0
        for fut in as_completed(future_map):
            completed += 1
            u = future_map[fut]
            try:
                doc = parse_doctor_profile(fut.result(), u)
                if doc:
                    doctors.append(doc)
            except Exception as exc:
                logger.warning("Failed scraping doctor %s: %s", u, exc)
            if completed % 30 == 0 or completed == len(doctor_urls):
                logger.info("Doctor scraping progress: %d/%d", completed, len(doctor_urls))

    doctors.sort(key=lambda d: (d.get("source_id") or 999999, d["name"]))

    # 5. Sitemap catalog summaries (procedures, treatments, technologies, symptoms)
    def _collect_catalog(prefix: str) -> list[dict[str, str]]:
        seen: set[str] = set()
        items: list[dict[str, str]] = []
        for u in sitemap_urls:
            if f"/{prefix}/" in u:
                title = _slug_to_title(u)
                if title and title.lower() not in seen:
                    seen.add(title.lower())
                    items.append({"name": title, "url": u})
        return sorted(items, key=lambda x: x["name"])

    sitemap_catalogs = {
        "procedures": _collect_catalog("procedure"),
        "treatments": _collect_catalog("treatment"),
        "technologies": _collect_catalog("technology"),
        "symptoms": _collect_catalog("symptom"),
        "sub_specialities": _collect_catalog("sub-specialities"),
    }

    hospital_info = {
        "name": "Nepal Mediciti Hospital",
        "location": "Nakhu, Bhaisepati, Lalitpur, Kathmandu Valley, Nepal",
        "accreditation": "Nepal's 1st NABH International Accredited Hospital",
        "reception_phone": "+977-01-421 7766",
        "emergency_hotline": "1134",
        "heli_rescue_phone": "+977-9858 777 111",
        "email": "info@nepalmediciti.com",
        "opd_hours": "Sunday to Friday, 8:00 AM - 8:00 PM (Emergency & ICU 24/7)",
        "website": BASE_URL,
    }

    payload: dict[str, Any] = {
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "source_url": BASE_URL,
        "hospital_info": hospital_info,
        "counts": {
            "departments": len(departments),
            "doctors": len(doctors),
            "health_packages": len(packages),
            "info_pages": len(info_pages),
            "procedures": len(sitemap_catalogs["procedures"]),
            "treatments": len(sitemap_catalogs["treatments"]),
            "technologies": len(sitemap_catalogs["technologies"]),
            "symptoms": len(sitemap_catalogs["symptoms"]),
        },
        "departments": departments,
        "doctors": doctors,
        "health_packages": packages,
        "info_pages": info_pages,
        "sitemap_catalogs": sitemap_catalogs,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Saved scraped Nepal Mediciti dataset to %s", output_path)
    return payload


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Scrape public data from https://www.nepalmediciti.com/ via headless Chrome."
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_PATH),
        help="Output JSON file path.",
    )
    parser.add_argument(
        "--chrome-bin",
        default=DEFAULT_CHROME_BIN,
        help="Path to Google Chrome / Chromium executable.",
    )
    parser.add_argument(
        "--max-doctors",
        type=int,
        default=0,
        help="Limit number of doctor profiles to scrape (0 = all).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=6,
        help="Number of parallel headless Chrome workers (default: 6).",
    )
    parser.add_argument(
        "--skip-package-details",
        action="store_true",
        help="Skip fetching individual package detail pages.",
    )
    parser.add_argument(
        "--enrich-doctors-only",
        action="store_true",
        help="Reuse existing departments/packages/info pages and re-scrape /lab-reports + all doctor profiles/slots.",
    )
    args = parser.parse_args(argv)

    result = scrape_nepal_mediciti(
        output_path=Path(args.output),
        chrome_bin=args.chrome_bin,
        max_doctors=args.max_doctors,
        max_workers=args.workers,
        enrich_packages=not args.skip_package_details,
        enrich_doctors_only=args.enrich_doctors_only,
    )
    print("Scrape complete:", json.dumps(result["counts"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
