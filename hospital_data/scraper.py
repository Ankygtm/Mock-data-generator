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
import time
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

_SPA_ERROR_MARKERS = (
    "something went wrong",
    "please refresh the page",
    "please refresh",
    "please reload",
    "reload the page",
    "reload this page",
    "try again later",
    "failed to load",
    "error loading",
    "unable to load",
    "network error",
    "unexpected error",
    "application error",
    "chunkloaderror",
    "page not found",
    "404 not found",
    "please wait while we load",
)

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

_NOISE_TEXT_PATTERNS = _SPA_ERROR_MARKERS + (
    "send an inquiry",
    "request a call back",
    "we use cookies",
    "accept all",
    "reject all",
    "© 2026 nepal mediciti",
    "© 2025 nepal mediciti",
    "get in touch",
    "nabh international accredited · first in nepal",
    "leave your details and we'll reach out",
    "leave your details and we’ll reach out",
    "fill in the form and our team will get back to you",
    "we're here to help — reach us any time",
    "we’re here to help — reach us any time",
    "tap each pillar to explore",
    "click any document to open it",
    "share doctor profile",
    "talk to our team or book a consultation",
    "book a secure video appointment with a nepal mediciti specialist in just a couple of minutes",
    "get care now",
)

_EXACT_NOISE_TEXTS = {
    "loading",
    "loading...",
    "loading…",
    "please wait",
    "please wait...",
    "please wait…",
    "read more",
    "see more...",
    "see more…",
    "see less",
    "call now",
    "book now",
    "add to health plan",
}


def _clean_text(text: str) -> str:
    unescaped = html_lib.unescape(text or "")
    return re.sub(r"\s+", " ", unescaped).strip()


def _is_noise_text(text: str) -> bool:
    """Return True if text is an SPA error, loading placeholder, or UI boilerplate."""
    cleaned = _clean_text(text)
    if not cleaned:
        return True
    low = cleaned.lower()
    if low in _EXACT_NOISE_TEXTS:
        return True
    if any(marker in low for marker in _NOISE_TEXT_PATTERNS):
        return True
    return False


def _clean_complete_sentences(text: str, max_chars: Optional[int] = None) -> str:
    """Normalize spacing without chopping mid-word; optionally bound at a sentence boundary."""
    cleaned = _clean_text(text)
    cleaned = re.sub(r"\.([A-Z])", r". \1", cleaned)
    if max_chars is None or len(cleaned) <= max_chars:
        return cleaned
    window = cleaned[:max_chars]
    last_end = max(window.rfind("."), window.rfind("!"), window.rfind("?"))
    if last_end >= max_chars // 2:
        return window[: last_end + 1].strip()
    last_space = window.rfind(" ")
    if last_space > 0:
        return window[:last_space].rstrip(",;:-") + "."
    return window


def _detect_spa_error(dom_html: str) -> Optional[str]:
    """Detect client-side React error boundaries, reload prompts, or unready DOMs."""
    soup = BeautifulSoup(dom_html or "", "html.parser")
    root = _strip_chrome_noise(soup)
    visible = _clean_text(root.get_text(" ", strip=True))
    low = visible.lower()

    if len(visible) < 40:
        return f"visible text too short ({len(visible)} chars)"
    if low in ("loading", "loading...", "loading…", "please wait", "please wait..."):
        return f"unhydrated loading placeholder ({visible!r})"

    strong_markers = (
        "something went wrong",
        "please refresh",
        "please reload",
        "reload the page",
        "reload this page",
        "try again later",
        "chunkloaderror",
    )
    for marker in strong_markers:
        if marker in low:
            return f"SPA error marker detected: {marker!r}"

    if len(visible) < 600:
        for marker in _SPA_ERROR_MARKERS:
            if marker in low:
                return f"short error page detected: {marker!r}"

    return None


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
    retries: int = 2,
) -> str:
    """Render a client-side SPA page using headless Google Chrome and return DOM HTML."""
    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        if attempt > 0:
            time.sleep(1.5)
        cur_budget = budget_ms + attempt * 4000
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
                f"--virtual-time-budget={cur_budget}",
                "--dump-dom",
                url,
            ]
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=timeout_sec + attempt * 5,
                    check=False,
                )
                dom = proc.stdout or ""
                if len(dom) > 1500 and '<div id="root"></div>' not in dom:
                    spa_err = _detect_spa_error(dom)
                    if spa_err is None:
                        return dom
                    last_err = RuntimeError(
                        f"SPA error on {url} (attempt {attempt + 1}): {spa_err}"
                    )
                    logger.warning("Retrying %s after SPA error (%s)", url, spa_err)
                else:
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


def parse_department_detail(dom_html: str, base_dept: dict[str, Any]) -> dict[str, Any]:
    """Enrich a department with complete non-truncated overview and offered services."""
    soup = BeautifulSoup(dom_html, "html.parser")
    root = _strip_chrome_noise(soup)

    dept_name = _clean_text(base_dept.get("name", ""))
    stop_headings = {
        "our consultants",
        "our doctors",
        "more specialties",
        "more specialities",
        "other centers of excellence",
        "ratings & reviews",
        "get care now",
        "request a call back",
        "related",
    }
    sub_section_headers = {
        "overview",
        "services",
        "sub-specialties",
        "sub-specialities",
        "facilities",
        "treatments offered",
        "conditions treated",
        "procedures",
    }
    inline_subheadings = {
        "key procedures",
        "why choose this department",
        "our approach",
        "clinical focus",
    }

    overview_paras: list[str] = []
    services_offered: list[str] = []
    seen_overview_low: set[str] = set()
    seen_services_low: set[str] = set()
    current_mode = "overview"
    pending_bullet: Optional[str] = None

    def _flush_pending_bullet() -> None:
        nonlocal pending_bullet
        if pending_bullet:
            cleaned = pending_bullet.strip()
            low = cleaned.lower()
            if cleaned and not _is_noise_text(cleaned) and low not in seen_services_low:
                seen_services_low.add(low)
                services_offered.append(cleaned)
            pending_bullet = None

    for tag in root.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
        if tag.name == "li" and tag.find(["p", "h2", "h3", "h4"]):
            continue
        txt = _clean_text(tag.get_text(" ", strip=True))
        if not txt or _is_noise_text(txt):
            continue
        low = txt.lower()

        if tag.name == "h1" and low == dept_name.lower():
            continue
        if any(low == sh or low.startswith(sh) for sh in stop_headings):
            _flush_pending_bullet()
            break

        if tag.name in ("h2", "h3", "h4"):
            _flush_pending_bullet()
            if low == "overview":
                current_mode = "overview"
                continue
            if low in ("services", "sub-specialties", "sub-specialities", "facilities", "treatments offered", "conditions treated", "procedures"):
                current_mode = "services"
                continue
            if low in sub_section_headers or low in inline_subheadings:
                continue

        # Skip truncated hero previews ending in ellipsis when full overview follows
        if txt.endswith(("...", "…")) and len(txt) < 320:
            continue

        if current_mode == "overview":
            if low in inline_subheadings or low.startswith("the department delivers") or low.endswith(":"):
                continue
            if len(txt) >= 35 and low not in seen_overview_low:
                # Replace shorter prefix if an expanded paragraph matches
                prefix = low[:45]
                if any(existing.startswith(prefix) or prefix in existing for existing in seen_overview_low):
                    continue
                seen_overview_low.add(low)
                overview_paras.append(txt)
        else:
            # Services / Facilities / Treatments list items
            is_bullet = txt.startswith(("•", "-", "–", "*")) or tag.name == "li"
            clean_item = txt.lstrip("•-–* ").strip()
            if not clean_item:
                continue
            if txt.startswith(("•", "-", "–", "*")):
                _flush_pending_bullet()
                pending_bullet = clean_item
            elif pending_bullet is not None and tag.name == "p" and len(clean_item) < 90 and ":" not in clean_item:
                # Continuation fragment of wrapped bullet line (e.g. "Intervention (PCI), available 24/7")
                pending_bullet = f"{pending_bullet} {clean_item}"
            else:
                _flush_pending_bullet()
                if (is_bullet or ":" in clean_item) and len(clean_item) >= 8:
                    c_low = clean_item.lower()
                    if c_low not in seen_services_low and not c_low.startswith("the department provides"):
                        seen_services_low.add(c_low)
                        services_offered.append(clean_item)

    _flush_pending_bullet()

    enriched = dict(base_dept)
    if overview_paras:
        enriched["description"] = _clean_complete_sentences(" ".join(overview_paras))
    else:
        base_desc = _clean_text(base_dept.get("description", ""))
        if base_desc.endswith(("...", "…")):
            base_desc = _clean_complete_sentences(base_desc.rstrip(".… "))
        enriched["description"] = base_desc
    if services_offered:
        enriched["services_offered"] = services_offered[:30]
    return enriched


def parse_package_detail(dom_html: str, base_pkg: dict[str, Any]) -> dict[str, Any]:
    """Enrich a health package with complete description, tests, and preparation tips."""
    soup = BeautifulSoup(dom_html, "html.parser")
    root = _strip_chrome_noise(soup)

    pkg_name_low = _clean_text(base_pkg.get("name", "")).lower()
    stop_headings = (
        "more wellness packages",
        "more health packages",
        "related packages",
        "other packages",
        "get care now",
        "request a call back",
    )
    prep_cues = (
        "fast for",
        "fasting",
        "stay hydrated",
        "drink plenty",
        "avoid strenuous",
        "avoid consuming",
        "do not consume",
        "empty stomach",
        "hours before",
        "24 hours before",
    )

    overview_paras: list[str] = []
    included_tests: list[str] = []
    preparation_tips: list[str] = []
    seen_overview_low: set[str] = set()
    seen_tests_low: set[str] = set()
    seen_prep_low: set[str] = set()

    section = "top"
    for tag in root.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
        if tag.name == "li" and tag.find(["p", "h2", "h3", "h4"]):
            continue
        txt = _clean_text(tag.get_text(" ", strip=True))
        if not txt or _is_noise_text(txt):
            continue
        low = txt.lower()

        if any(low == sh or low.startswith(sh) for sh in stop_headings):
            break

        if tag.name in ("h2", "h3", "h4"):
            if "what's included" in low or "whats included" in low or "included" == low:
                section = "included"
                continue
            if "overview" in low:
                section = "overview"
                continue
            if low in ("do's", "dos", "don'ts", "donts", "preparation", "instructions"):
                section = "prep"
                continue
            if "how it works" in low or "relevant for" in low:
                section = "meta"
                continue

        # Skip truncated hero preview ending in ellipsis
        if txt.endswith(("...", "…")) and len(txt) < 350:
            continue

        if section == "included" and tag.name == "li":
            if (
                len(txt) < 140
                and "package" not in low
                and low != pkg_name_low
                and not any(cue in low for cue in prep_cues)
                and low not in seen_tests_low
            ):
                seen_tests_low.add(low)
                included_tests.append(txt)
        elif section == "overview" and tag.name == "p" and len(txt) > 35 and "NPR" not in txt:
            if low not in seen_overview_low:
                seen_overview_low.add(low)
                overview_paras.append(txt)
        elif section == "prep" or (len(txt) < 220 and any(cue in low for cue in prep_cues)):
            if len(txt) >= 15 and low not in seen_prep_low:
                seen_prep_low.add(low)
                preparation_tips.append(txt)

    # Fallback if a package page lacked an explicit <h2> Overview heading
    if not overview_paras:
        for tag in root.find_all("p"):
            txt = _clean_text(tag.get_text(" ", strip=True))
            if not txt or _is_noise_text(txt) or "NPR" in txt:
                continue
            if txt.endswith(("...", "…")) or any(c in txt.lower() for c in prep_cues):
                continue
            if len(txt) > 60 and txt.lower() not in seen_overview_low:
                seen_overview_low.add(txt.lower())
                overview_paras.append(txt)

    enriched = dict(base_pkg)
    if overview_paras:
        enriched["description"] = _clean_complete_sentences(" ".join(overview_paras))
    if included_tests:
        enriched["included_tests"] = included_tests[:35]
    if preparation_tips:
        enriched["preparation_tips"] = preparation_tips[:15]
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
    qualifications = [q for q in sections.get("Education & Qualifications", []) if not _is_noise_text(q)]
    area_of_focus = [a for a in sections.get("Area of Focus", focus_items) if not _is_noise_text(a)]
    biography_parts = [b for b in sections.get("Professional Biography", []) if not _is_noise_text(b)]
    biography = _clean_complete_sentences(" ".join(biography_parts))
    clinical_interests = [c for c in sections.get("Special Clinical Interests", []) if not _is_noise_text(c)]
    languages = [lg for lg in sections.get("Languages Spoken", []) if not _is_noise_text(lg)]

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
        "biography": biography,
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
    seen_lower: set[str] = set()
    for node in root.find_all(["h2", "h3", "h4", "p", "li", "dt", "dd"]):
        if node.name == "li" and node.find(["p", "h2", "h3", "h4"]):
            continue
        txt = _clean_text(node.get_text(" ", strip=True))
        if not txt or len(txt) < 20:
            continue
        if _is_noise_text(txt):
            continue
        low = txt.lower()
        if low in seen_lower:
            continue
        # Avoid adjacent duplicate where one element wraps/repeats the other
        if paragraphs:
            prev = paragraphs[-1]
            prev_low = prev.lower()
            if low in prev_low:
                continue
            if prev_low in low:
                paragraphs[-1] = txt
                seen_lower.add(low)
                continue
        seen_lower.add(low)
        paragraphs.append(txt)

    if not paragraphs:
        logger.warning("No clean informational paragraphs extracted from %s", url)

    return {
        "url": url,
        "title": page_title,
        "heading": heading,
        "paragraphs": paragraphs[:250],
    }


_CATALOG_ACRONYMS = {
    "CT", "MRI", "ENT", "ECG", "EEG", "EMG", "ICU", "NICU", "PICU",
    "CABG", "ERCP", "IVF", "OPD", "ACL", "PCL", "ALND", "DBS", "BMD",
    "TB", "HIV", "APD", "GERD", "PCOS", "UTI", "LASIK", "TAVI", "ECMO",
    "TURP", "PCNL", "PRP", "HPV", "DNA", "PET", "DSA", "ORIF", "TKR",
    "THR", "GI", "HPB", "RCT", "EUS", "UGI", "FESS", "TMS", "TMT",
    "PFT", "USG", "LFT", "RFT", "TFT", "CBC",
}

_CATALOG_TYPO_FIXES = {
    "Beast Radiation": "Breast Radiation",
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
    words = _clean_text(slug.replace("-", " ")).split()
    formatted = [
        w.upper() if w.upper() in _CATALOG_ACRONYMS else w.capitalize()
        for w in words
    ]
    title = " ".join(formatted)
    return _CATALOG_TYPO_FIXES.get(title, title)


def _enrich_departments_parallel(
    departments: list[dict[str, Any]],
    chrome_bin: str,
    max_workers: int,
) -> list[dict[str, Any]]:
    """Fetch full department detail pages in parallel while preserving list order."""
    if not departments:
        return departments
    logger.info("Enriching %d department descriptions in parallel...", len(departments))
    enriched_depts: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {
            pool.submit(render_dom_with_chrome, dept["url"], chrome_bin): dept
            for dept in departments
            if dept.get("url")
        }
        for fut in as_completed(future_map):
            base_dept = future_map[fut]
            try:
                dom = fut.result()
                enriched_depts.append(parse_department_detail(dom, base_dept))
            except Exception as exc:
                logger.warning("Department enrichment skipped for %s: %s", base_dept.get("url"), exc)
                enriched_depts.append(base_dept)
    by_url = {d["url"]: d for d in enriched_depts if d.get("url")}
    return [by_url.get(d.get("url", ""), d) for d in departments]


def _enrich_packages_parallel(
    packages: list[dict[str, Any]],
    chrome_bin: str,
    max_workers: int,
) -> list[dict[str, Any]]:
    """Fetch full health package detail pages in parallel while preserving list order."""
    if not packages:
        return packages
    logger.info("Enriching %d health package descriptions in parallel...", len(packages))
    enriched_pkgs: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {
            pool.submit(render_dom_with_chrome, pkg["url"], chrome_bin): pkg
            for pkg in packages
            if pkg.get("url")
        }
        for fut in as_completed(future_map):
            base_pkg = future_map[fut]
            try:
                dom = fut.result()
                enriched_pkgs.append(parse_package_detail(dom, base_pkg))
            except Exception as exc:
                logger.warning("Package enrichment skipped for %s: %s", base_pkg.get("url"), exc)
                enriched_pkgs.append(base_pkg)
    by_url = {p["url"]: p for p in enriched_pkgs if p.get("url")}
    return [by_url.get(p.get("url", ""), p) for p in packages]


def _scrape_info_pages_parallel(
    info_urls: list[str],
    chrome_bin: str,
    max_workers: int,
) -> list[dict[str, Any]]:
    """Scrape core hospital informational pages, dropping any that render SPA errors or empty content."""
    logger.info("Scraping %d core hospital info pages...", len(info_urls))
    info_pages: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {
            pool.submit(render_dom_with_chrome, u, chrome_bin): u for u in info_urls
        }
        for fut in as_completed(future_map):
            u = future_map[fut]
            try:
                parsed = parse_info_page(fut.result(), u)
                if parsed.get("paragraphs"):
                    info_pages.append(parsed)
                else:
                    logger.warning("Skipping info page %s with no clean content.", u)
            except Exception as exc:
                logger.warning("Failed scraping info page %s (omitted cleanly): %s", u, exc)
    info_order = {u: idx for idx, u in enumerate(info_urls)}
    info_pages.sort(key=lambda p: info_order.get(p["url"], 999))
    return info_pages


def _doctor_needs_refresh(doc: dict[str, Any]) -> bool:
    bio = (doc.get("biography") or "").strip()
    if not bio:
        return True
    if len(bio) >= 1790:
        return True
    if not bio.endswith((".", "!", "?")):
        return True
    return False


def scrape_nepal_mediciti(
    output_path: Path = DEFAULT_OUTPUT_PATH,
    chrome_bin: str = DEFAULT_CHROME_BIN,
    max_doctors: int = 0,
    max_workers: int = 6,
    enrich_packages: bool = True,
    enrich_departments: bool = True,
    enrich_doctors_only: bool = False,
    refresh_incomplete: bool = False,
) -> dict[str, Any]:
    """Scrape public Nepal Mediciti pages via headless Chrome and write structured JSON."""
    if not Path(chrome_bin).exists():
        raise FileNotFoundError(f"Google Chrome binary not found at {chrome_bin}")

    existing_payload: Optional[dict[str, Any]] = None
    if (enrich_doctors_only or refresh_incomplete) and output_path.is_file():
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

    if refresh_incomplete and existing_payload is not None:
        departments = existing_payload.get("departments", [])
        if not departments:
            coe_dom = render_dom_with_chrome(f"{BASE_URL}/CenterOfExcellence", chrome_bin=chrome_bin)
            departments = parse_center_of_excellence(coe_dom)
        if enrich_departments:
            departments = _enrich_departments_parallel(departments, chrome_bin, max_workers)

        packages = existing_payload.get("health_packages", [])
        if not packages:
            pkg_dom = render_dom_with_chrome(f"{BASE_URL}/Health-Packages/Wellness", chrome_bin=chrome_bin)
            packages = parse_wellness_packages(pkg_dom)["packages"]
        if enrich_packages:
            packages = _enrich_packages_parallel(packages, chrome_bin, max_workers)

        info_pages = _scrape_info_pages_parallel(info_urls, chrome_bin, max_workers)

        existing_docs_by_url = {
            d["profile_url"]: d for d in existing_payload.get("doctors", []) if d.get("profile_url")
        }
        urls_to_fetch = [
            u
            for u in doctor_urls
            if u not in existing_docs_by_url or _doctor_needs_refresh(existing_docs_by_url[u])
        ]
        logger.info(
            "Refreshing %d/%d doctor profiles with incomplete/truncated bios...",
            len(urls_to_fetch),
            len(doctor_urls),
        )
        doctors_by_url = dict(existing_docs_by_url)
        if urls_to_fetch:
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                future_map = {
                    pool.submit(render_dom_with_chrome, u, chrome_bin): u for u in urls_to_fetch
                }
                for completed, fut in enumerate(as_completed(future_map), start=1):
                    u = future_map[fut]
                    try:
                        doc = parse_doctor_profile(fut.result(), u)
                        if doc:
                            doctors_by_url[u] = doc
                    except Exception as exc:
                        logger.warning("Failed refreshing doctor %s: %s", u, exc)
                    if completed % 20 == 0 or completed == len(urls_to_fetch):
                        logger.info("Doctor refresh progress: %d/%d", completed, len(urls_to_fetch))
        doctors = [doctors_by_url[u] for u in doctor_urls if u in doctors_by_url]
        # Preserve any existing doctors whose URL wasn't in sliced doctor_urls when max_doctors > 0
        if max_doctors == 0:
            for u, doc in existing_docs_by_url.items():
                if u not in set(doctor_urls):
                    doctors.append(doc)
        doctors.sort(key=lambda d: (d.get("source_id") or 999999, d["name"]))
    else:
        if enrich_doctors_only and existing_payload is not None:
            departments = existing_payload.get("departments", [])
            packages = existing_payload.get("health_packages", [])
            existing_info = existing_payload.get("info_pages", [])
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
            if enrich_departments:
                departments = _enrich_departments_parallel(departments, chrome_bin, max_workers)

            # 2. Scrape Health Packages
            logger.info("Scraping Health Packages (/Health-Packages/Wellness)...")
            pkg_dom = render_dom_with_chrome(f"{BASE_URL}/Health-Packages/Wellness", chrome_bin=chrome_bin)
            packages = parse_wellness_packages(pkg_dom)["packages"]
            logger.info("Extracted %d wellness health packages.", len(packages))
            if enrich_packages:
                packages = _enrich_packages_parallel(packages, chrome_bin, max_workers)

            # 3. Scrape Info Pages in parallel
            info_pages = _scrape_info_pages_parallel(info_urls, chrome_bin, max_workers)

        # 4. Scrape Doctor Profiles in parallel
        logger.info("Scraping %d doctor profiles (workers=%d)...", len(doctor_urls), max_workers)
        doctors = []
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
        "--skip-department-details",
        action="store_true",
        help="Skip fetching individual department detail pages.",
    )
    parser.add_argument(
        "--enrich-doctors-only",
        action="store_true",
        help="Reuse existing departments/packages/info pages and re-scrape /lab-reports + all doctor profiles/slots.",
    )
    parser.add_argument(
        "--refresh-incomplete",
        action="store_true",
        help="Re-scrape info pages, department/package details, and only truncated/incomplete doctor profiles.",
    )
    args = parser.parse_args(argv)

    result = scrape_nepal_mediciti(
        output_path=Path(args.output),
        chrome_bin=args.chrome_bin,
        max_doctors=args.max_doctors,
        max_workers=args.workers,
        enrich_packages=not args.skip_package_details,
        enrich_departments=not args.skip_department_details,
        enrich_doctors_only=args.enrich_doctors_only,
        refresh_incomplete=args.refresh_incomplete,
    )
    print("Scrape complete:", json.dumps(result["counts"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
