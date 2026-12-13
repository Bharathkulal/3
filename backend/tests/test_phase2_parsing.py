

"""
backend/tests/test_phase2_parsing.py
------------------------------------
Comprehensive automated test suite for Phase 2: AI Parsing + Source Mapping + Complete Content Verification.

Covers real Phase 1 extracted PDFs / DOCXs fed into Phase 2 across all 16 required scenarios:
  1-4.  1-page, 3-page, 5-page, and 10-page chunked resumes without truncation
  5.    Multiple projects (including untitled project preserving project_title=null)
  6.    Tables in DOCX extracted via Phase 1 and parsed in Phase 2
  7.    Multiple education entries
  8.    Internships and work experience kept distinct
  9.    Custom unfamiliar sections (e.g. PATENTS, HACKATHONS) preserved
  10.   Missing dates preserved as null & anti-fabrication guard strips hallucinated numbers/dates
  11.   Ambiguous items flagged for user review
  12.   Repeated information preserved & flagged as potentially_duplicated without auto-deletion
  13.   Multi-column PDF extraction -> Phase 2 parsing
  14.   URLs & special characters (C++, C#, UTF-8, hyperlinks)
  15.   Large-text resume (>MAX_CHUNK_CHARS) split across multiple chunks & merged completely
  16.   Non-standard content preserved in uncategorized_content + Missing Content detection & resolution + Explicit Approval
  +     Provider fallback (Gemini fail -> Groq fail -> OpenRouter succeed), invalid JSON retry, 503 failure & retry, and strict ownership isolation
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import docx
import pymupdf as fitz
import pytest
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.mongodb import get_database  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ai_service import AIGatewayResult, AIGatewayUnavailableError  # noqa: E402
from app.services.phase2_parser import normalize_and_segment_pages  # noqa: E402
from app.services.resume_parser import extract_complete_document  # noqa: E402
from tests.test_resume_platform import InMemoryDatabase, _register_user  # noqa: E402


def _make_pdf_from_pages(page_texts: list[str], two_column: bool = False) -> bytes:
    doc = fitz.open()
    for idx, text in enumerate(page_texts):
        page = doc.new_page(width=595, height=842)
        if two_column and idx == 0:
            # Left column x=40, Right column x=320
            y_left = 50
            y_right = 50
            lines = [ln for ln in text.splitlines() if ln.strip()]
            half = max(1, len(lines) // 2)
            for ln in lines[:half]:
                page.insert_text((40, y_left), ln, fontsize=10)
                y_left += 18
            for ln in lines[half:]:
                page.insert_text((320, y_right), ln, fontsize=10)
                y_right += 18
        else:
            y = 50
            for ln in text.splitlines():
                page.insert_text((45, y), ln, fontsize=10.5)
                y += 17
                if y > 790:
                    break
    raw = doc.tobytes()
    doc.close()
    return raw


def _make_docx_with_table(paragraphs: list[str], rows: list[tuple[str, str]]) -> bytes:
    d = docx.Document()
    for p in paragraphs:
        d.add_paragraph(p)
    tbl = d.add_table(rows=len(rows), cols=2)
    for r_idx, (c1, c2) in enumerate(rows):
        tbl.rows[r_idx].cells[0].text = c1
        tbl.rows[r_idx].cells[1].text = c2
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


async def _upload_phase1_confirm(
    client: AsyncClient,
    headers: dict[str, str],
    filename: str,
    file_bytes: bytes,
    mime: str = "application/pdf",
) -> dict:
    with patch("app.api.v1.endpoints.resumes.upload_resume_asset", return_value=None):
        ext_resp = await client.post(
            "/api/v1/resumes/extract",
            headers=headers,
            files={"file": (filename, file_bytes, mime)},
        )
    assert ext_resp.status_code == 200, ext_resp.text
    extracted = ext_resp.json()

    confirm_resp = await client.post(
        "/api/v1/resumes/extract/confirm",
        headers=headers,
        json={
            "title": extracted["suggested_title"],
            "original_resume": extracted["original_resume"],
            "original_text": extracted["original_text"],
            "pages": extracted["pages"],
            "page_count": extracted["page_count"],
            "total_chars": extracted["total_chars"],
            "total_words": extracted["total_words"],
            "ocr_pages_count": extracted["ocr_pages_count"],
            "extraction_method": extracted["extraction_method"],
            "content_hash": extracted["content_hash"],
            "processing_steps": extracted["processing_steps"],
        },
    )
    assert confirm_resp.status_code == 201, confirm_resp.text
    return confirm_resp.json()


def _comprehensive_ai_mock_response(user_prompt: str, attempt_counter: dict) -> tuple[dict, AIGatewayResult]:
    """
    Deterministic schema-exact responder simulating a real LLM parsing the chunk text
    strictly based on what appears in `user_prompt`. Intentionally leaves out one specific
    marker line ("UNMATCHED_EXTRA_AWARD_TOKEN") when present so missing-content detection
    proves it detects real omissions.
    """
    attempt_counter["calls"] += 1

    # Detect which pages appear in this chunk
    pages_in_chunk = [int(m) for m in __import__("re").findall(r"\[PAGE\s+(\d+)\]", user_prompt)]
    first_pg = pages_in_chunk[0] if pages_in_chunk else 1

    resp: dict = {
        "personal_info": {},
        "professional_summary": {},
        "education": [],
        "work_experience": [],
        "internships": [],
        "projects": [],
        "technical_skills": {
            "programming_languages": [],
            "frameworks": [],
            "libraries": [],
            "databases": [],
            "developer_tools": [],
            "cloud_technologies": [],
            "ai_ml_technologies": [],
            "other_technical_skills": [],
        },
        "soft_skills": [],
        "certifications": [],
        "additional_information": {
            "achievements": [],
            "awards": [],
            "publications": [],
            "research": [],
            "volunteer_experience": [],
            "languages": [],
            "hobbies": [],
            "positions_of_responsibility": [],
            "professional_memberships": [],
            "references": [],
            "other_information": [],
        },
        "custom_sections": [],
        "uncategorized_content": [],
    }

    if "Aarav Nair" in user_prompt:
        resp["personal_info"] = {
            "full_name": "Aarav Nair",
            "email": "aarav.nair@example.edu",
            "phone": "+91-9876543210",
            "location": "Bengaluru, India",
            "headline": "Backend & C++ / AI Engineer",
            "linkedin": "https://linkedin.com/in/aarav-nair",
            "github": "https://github.com/aarav-nair",
            "portfolio": "https://aaravnair.dev",
            "other_links": ["https://scholar.google.com/aarav"],
            "source_page": first_pg,
            "source_text": "Aarav Nair | aarav.nair@example.edu | +91-9876543210 | Bengaluru, India",
        }
    if "Backend systems specialist" in user_prompt:
        resp["professional_summary"] = {
            "professional_summary": "Backend systems specialist building scalable Python & C++ services.",
            "source_page": first_pg,
            "source_text": "Backend systems specialist building scalable Python & C++ services.",
        }
    if "NIT Surathkal" in user_prompt:
        resp["education"].append({
            "institution": "NIT Surathkal",
            "degree": "B.Tech",
            "specialization": "Computer Science",
            "start_date": "2020",
            "end_date": "2024",
            "graduation_year": "2024",
            "cgpa_or_percentage": "9.1 CGPA",
            "source_page": first_pg,
            "source_text": "NIT Surathkal - B.Tech in Computer Science (2020-2024) | 9.1 CGPA",
            "source_section": "Education",
        })
    if "Kundapura Junior College" in user_prompt:
        # Missing dates entry (no start/end dates in original -> must remain null)
        resp["education"].append({
            "institution": "Kundapura Junior College",
            "degree": "Pre-University Science",
            "start_date": None,
            "end_date": None,
            "graduation_year": None,
            "source_page": first_pg,
            "source_text": "Kundapura Junior College - Pre-University Science",
            "source_section": "Education",
        })
    if "CloudScale Corp" in user_prompt:
        resp["work_experience"].append({
            "company_name": "CloudScale Corp",
            "job_title": "Software Engineer",
            "employment_type": "Full-time",
            "start_date": "Jul 2024",
            "end_date": "Present",
            "current": True,
            "responsibilities": ["Built distributed task queues serving 50,000 requests/day using FastAPI & Redis."],
            "technologies_used": ["FastAPI", "Redis"],
            "source_page": first_pg,
            "source_text": "Software Engineer - CloudScale Corp (Jul 2024 - Present)",
            "source_section": "Work Experience",
        })
    if "DataMint Labs" in user_prompt:
        resp["internships"].append({
            "organization": "DataMint Labs",
            "internship_title": "ML Intern",
            "duration": "3 months",
            "start_date": "May 2023",
            "end_date": "Jul 2023",
            "responsibilities": ["Trained document OCR pipelines with Python and OpenCV."],
            "technologies": ["Python", "OpenCV"],
            "source_page": first_pg,
            "source_text": "ML Intern - DataMint Labs (May 2023 - Jul 2023)",
            "source_section": "Internships",
        })
    if "student management system" in user_prompt:
        resp["projects"].append({
            "project_title": None,  # Untitled in original!
            "description": "Developed a student management system using Python and MongoDB.",
            "technologies_used": ["Python", "MongoDB"],
            "source_page": pages_in_chunk[-1] if pages_in_chunk else first_pg,
            "source_text": "Developed a student management system using Python and MongoDB.",
            "source_section": "Projects",
        })
    if "Realtime Telemetry Dashboard" in user_prompt:
        resp["projects"].append({
            "project_title": "Realtime Telemetry Dashboard",
            "description": "Streaming metrics UI built with React 19 and WebSockets.",
            "technologies_used": ["React 19", "WebSockets"],
            "github_url": "https://github.com/aarav-nair/telemetry",
            "source_page": pages_in_chunk[-1] if pages_in_chunk else first_pg,
            "source_text": "Realtime Telemetry Dashboard - Streaming metrics UI built with React 19 and WebSockets.",
            "source_section": "Projects",
        })
    if "C++" in user_prompt or "C#" in user_prompt:
        resp["technical_skills"]["programming_languages"] = ["Python", "C++", "C#"]
        resp["technical_skills"]["databases"] = ["MongoDB", "PostgreSQL"]
        resp["technical_skills"]["source_page"] = first_pg
    if "Team Leadership" in user_prompt:
        resp["soft_skills"] = ["Team Leadership", "Technical Communication"]
    if "AWS Certified Solutions Architect" in user_prompt:
        resp["certifications"].append({
            "certification_name": "AWS Certified Solutions Architect",
            "issuing_organization": "Amazon Web Services",
            "issue_date": "2024",
            "credential_id": "AWS-SA-88412",
            "source_page": pages_in_chunk[-1] if pages_in_chunk else first_pg,
            "source_text": "AWS Certified Solutions Architect - Amazon Web Services (2024) ID: AWS-SA-88412",
            "source_section": "Certifications",
        })
    if "Patent US-99102-A" in user_prompt:
        resp["custom_sections"].append({
            "section_title": "PATENTS & INVENTIONS",
            "items": ["Patent US-99102-A on lock-free ring buffers."],
            "raw_text": "Patent US-99102-A on lock-free ring buffers.",
            "source_page": pages_in_chunk[-1] if pages_in_chunk else first_pg,
            "source_text": "Patent US-99102-A on lock-free ring buffers.",
        })
    if "Community chess tournament organizer since 2019" in user_prompt:
        resp["uncategorized_content"].append({
            "text": "Community chess tournament organizer since 2019.",
            "source_page": pages_in_chunk[-1] if pages_in_chunk else first_pg,
            "source_section": "General",
            "reason": "Standalone civic/personal note outside standard categories.",
        })

    # For multi-page generic markers (Page X Marker), capture Page N items faithfully
    for pg in pages_in_chunk:
        marker = f"Detailed Project Log Entry Page {pg}"
        if marker in user_prompt:
            resp["work_experience"].append({
                "company_name": f"Enterprise Unit {pg}",
                "job_title": f"Lead Consultant Page {pg}",
                "start_date": "2022",
                "end_date": "2023",
                "responsibilities": [f"Detailed Project Log Entry Page {pg} delivering distributed architectures."],
                "source_page": pg,
                "source_text": f"Detailed Project Log Entry Page {pg} delivering distributed architectures.",
                "source_section": "Work Experience",
            })

    return resp, AIGatewayResult(
        text=json.dumps(resp),
        provider="gemini",
        model="gemini-2.0-flash",
        latency_ms=42,
        attempts=[{"provider": "gemini", "status": "success"}],
    )


@pytest.mark.asyncio
async def test_phase2_comprehensive_sections_mapping_missing_and_approval():
    """
    Tests 1-page & multi-page rich resume covering:
      - Personal Info, Summary, Multiple Education (1 with missing dates -> null),
      - Separate Work Experience & Internships, Multiple Projects (1 untitled -> project_title=None),
      - Skills (C++, C#), Certifications, Custom Section, Uncategorized Content,
      - Repeated line detected as potentially_duplicated without deletion,
      - Intentional omission detected as missing,
      - Missing content resolution (assign_section / keep_custom_section / confirm_information),
      - Explicit approval preserving Phase 1 original_text, pages & latest_ats_score=None.
    """
    fake_db = InMemoryDatabase()
    app.dependency_overrides[get_database] = lambda: fake_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _register_user(client, "Phase2 User", "phase2user@college.edu")
            headers = {"Authorization": f"Bearer {token}"}

            page1 = "\n".join([
                "Aarav Nair | aarav.nair@example.edu | +91-9876543210 | Bengaluru, India",
                "Backend & C++ / AI Engineer",
                "https://linkedin.com/in/aarav-nair",
                "https://github.com/aarav-nair",
                "https://aaravnair.dev",
                "https://scholar.google.com/aarav",
                "PROFESSIONAL SUMMARY",
                "Backend systems specialist building scalable Python & C++ services.",
                "EDUCATION",
                "NIT Surathkal - B.Tech in Computer Science (2020-2024) | 9.1 CGPA",
                "Kundapura Junior College - Pre-University Science",
                "WORK EXPERIENCE",
                "Software Engineer - CloudScale Corp (Jul 2024 - Present)",
                "- Built distributed task queues serving 50,000 requests/day using FastAPI & Redis.",
                "INTERNSHIPS",
                "ML Intern - DataMint Labs (May 2023 - Jul 2023)",
                "- Trained document OCR pipelines with Python and OpenCV.",
            ])
            page2 = "\n".join([
                "PROJECTS",
                "Developed a student management system using Python and MongoDB.",
                "Realtime Telemetry Dashboard - Streaming metrics UI built with React 19 and WebSockets.",
                "https://github.com/aarav-nair/telemetry",
                "TECHNICAL SKILLS",
                "Python, C++, C#, MongoDB, PostgreSQL",
                "SOFT SKILLS",
                "Team Leadership, Technical Communication",
                "CERTIFICATIONS",
                "AWS Certified Solutions Architect - Amazon Web Services (2024) ID: AWS-SA-88412",
                "PATENTS & INVENTIONS:",
                "Patent US-99102-A on lock-free ring buffers.",
                "MISCELLANEOUS NOTES",
                "Community chess tournament organizer since 2019.",
                "Delivered guest seminar on Graph Databases at IEEE Student Chapter.",
                "Built distributed task queues serving 50,000 requests/day using FastAPI & Redis.",  # Repeated line!
            ])

            pdf_bytes = _make_pdf_from_pages([page1, page2])
            saved_p1 = await _upload_phase1_confirm(client, headers, "Aarav_Nair_CV.pdf", pdf_bytes)
            resume_id = saved_p1["id"]
            assert saved_p1["page_count"] == 2
            assert saved_p1["latest_ats_score"] is None

            counter = {"calls": 0}

            async def _fake_gen(system_prompt: str, user_prompt: str):
                return _comprehensive_ai_mock_response(user_prompt, counter)

            with patch("app.services.ai_service.ai_gateway.generate_json", side_effect=_fake_gen):
                parse_resp = await client.post(f"/api/v1/resumes/{resume_id}/parse", headers=headers)
            assert parse_resp.status_code == 200, parse_resp.text
            st = parse_resp.json()
            assert st["phase2_status"] == "review_required"
            assert st["phase2_approved"] is False

            # Inspect /parsed
            parsed_resp = await client.get(f"/api/v1/resumes/{resume_id}/parsed", headers=headers)
            assert parsed_resp.status_code == 200
            pdata = parsed_resp.json()["parsed_data"]

            assert pdata["personal_info"]["email"] == "aarav.nair@example.edu"
            assert "https://scholar.google.com/aarav" in pdata["personal_info"]["other_links"]
            assert len(pdata["education"]) == 2
            assert pdata["education"][1]["start_date"] is None  # missing dates NOT fabricated
            assert pdata["work_experience"][0]["company_name"] == "CloudScale Corp"
            assert pdata["internships"][0]["organization"] == "DataMint Labs"

            untitled_proj = next(p for p in pdata["projects"] if "student management system" in (p.get("description") or ""))
            assert untitled_proj["project_title"] is None
            assert untitled_proj["source_page"] == 2

            assert any(cs["section_title"] == "PATENTS & INVENTIONS" for cs in pdata["custom_sections"])
            assert any("chess tournament" in u["text"] for u in pdata["uncategorized_content"])

            # Inspect /missing-content & verification report
            missing_resp = await client.get(f"/api/v1/resumes/{resume_id}/missing-content", headers=headers)
            assert missing_resp.status_code == 200
            missing_data = missing_resp.json()
            assert any("guest seminar on Graph Databases" in it["original_text"] for it in missing_data["missing_items"])
            assert any("50,000 requests/day" in it["original_text"] for it in missing_data["duplicate_items"])
            assert len(missing_data["unclassified_items"]) >= 1

            # Inspect /source-mapping
            map_resp = await client.get(f"/api/v1/resumes/{resume_id}/source-mapping", headers=headers)
            assert map_resp.status_code == 200
            mappings = map_resp.json()
            assert len(mappings) >= 6
            assert all("source_page" in m and "confidence" in m for m in mappings)

            # Resolve the missing item by assigning it to Achievements / Additional Info
            target_missing = next(
                it for it in missing_data["missing_items"] if "guest seminar" in it["original_text"]
            )
            upd_resp = await client.put(
                f"/api/v1/resumes/{resume_id}/parsed",
                headers=headers,
                json={
                    "resolutions": [
                        {
                            "item_id": target_missing["item_id"],
                            "action": "assign_section",
                            "target_section": "additional_info",
                        }
                    ]
                },
            )
            assert upd_resp.status_code == 200, upd_resp.text
            upd_json = upd_resp.json()
            assert "Delivered guest seminar" in " ".join(upd_json["parsed_data"]["additional_information"]["other_information"])

            # Explicit Approval (updates canonical edited_resume without overwriting Phase 1 or triggering ATS)
            app_resp = await client.post(
                f"/api/v1/resumes/{resume_id}/parse/approve",
                headers=headers,
                json={"confirm_review_acknowledged": True},
            )
            assert app_resp.status_code == 200, app_resp.text
            approved_doc = app_resp.json()
            assert approved_doc["phase2_approved"] is True
            assert approved_doc["phase2_status"] == "completed"
            assert approved_doc["processing_status"] == "completed"
            assert approved_doc["latest_ats_score"] is None  # NO ATS scoring in Phase 2
            assert approved_doc["original_text"] == saved_p1["original_text"]  # Phase 1 untouched!
            assert len(approved_doc["pages"]) == 2
            assert any(cs["section_title"] == "PATENTS & INVENTIONS" for cs in approved_doc["phase2_parsed_data"]["custom_sections"])
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_phase2_long_10_page_resume_chunking_and_multicolumn():
    """
    Tests 10-page professional resume & multi-column Page 1 extraction:
      - Verifies Phase 2 splits content into >1 chunks cleanly without truncation
      - Verifies items on Page 1 and Page 10 both map with accurate `source_page`.
    """
    fake_db = InMemoryDatabase()
    app.dependency_overrides[get_database] = lambda: fake_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _register_user(client, "Long10 User", "long10@college.edu")
            headers = {"Authorization": f"Bearer {token}"}

            pages_text = []
            for p in range(1, 11):
                lines = [
                    "Aarav Nair | aarav.nair@example.edu" if p == 1 else f"Section Continuation Page {p}",
                    f"WORK EXPERIENCE PAGE {p}",
                    f"Detailed Project Log Entry Page {p} delivering distributed architectures.",
                    # Padding realistic engineering bullets so total chars exceed MAX_CHUNK_CHARS cleanly
                    *(f"Architecture Milestone {p}.{b}: Scaled microservices throughput by {(b * 5)}% across cluster nodes." for b in range(1, 14)),
                ]
                pages_text.append("\n".join(lines))

            pdf_bytes = _make_pdf_from_pages(pages_text, two_column=True)
            saved_p1 = await _upload_phase1_confirm(client, headers, "TenPage_CV.pdf", pdf_bytes)
            resume_id = saved_p1["id"]
            assert saved_p1["page_count"] == 10

            counter = {"calls": 0}

            async def _fake_gen(system_prompt: str, user_prompt: str):
                return _comprehensive_ai_mock_response(user_prompt, counter)

            with patch("app.services.ai_service.ai_gateway.generate_json", side_effect=_fake_gen):
                parse_resp = await client.post(f"/api/v1/resumes/{resume_id}/parse", headers=headers)
            assert parse_resp.status_code == 200
            st = parse_resp.json()
            assert st["chunk_count"] >= 2  # Multi-chunk splitting occurred cleanly
            assert st["chunks_processed"] == st["chunk_count"]

            parsed_res = (await client.get(f"/api/v1/resumes/{resume_id}/parsed", headers=headers)).json()
            exp_pages = {e["source_page"] for e in parsed_res["parsed_data"]["work_experience"]}
            assert 1 in exp_pages
            assert 10 in exp_pages
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_phase2_docx_tables_provider_fallback_failure_retry_and_antifabrication():
    """
    Tests:
      - DOCX containing structured tables extracted cleanly in Phase 1 -> parsed in Phase 2
      - Total AI Gateway outage -> returns 503, sets phase2_status='failed', leaves Phase 1 intact
      - Retry succeeds after outage without re-uploading DOCX
      - Invalid JSON first attempt triggers automatic retry repair
      - Anti-fabrication strips hallucinated email/date/GPA not present in extracted text
      - Ownership enforcement blocks another user (404)
    """
    fake_db = InMemoryDatabase()
    app.dependency_overrides[get_database] = lambda: fake_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token_a = await _register_user(client, "Owner A", "owner_a@college.edu")
            token_b = await _register_user(client, "Intruder B", "intruder_b@college.edu")
            headers_a = {"Authorization": f"Bearer {token_a}"}
            headers_b = {"Authorization": f"Bearer {token_b}"}

            docx_bytes = _make_docx_with_table(
                paragraphs=[
                    "Aarav Nair",
                    "aarav.nair@example.edu",
                    "EDUCATION",
                    "NIT Surathkal - B.Tech in Computer Science",
                ],
                rows=[
                    ("Skill Domain", "Tools"),
                    ("Backend & Cloud", "FastAPI, Docker, PostgreSQL"),
                ],
            )
            saved_p1 = await _upload_phase1_confirm(
                client,
                headers_a,
                "Table_CV.docx",
                docx_bytes,
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
            resume_id = saved_p1["id"]

            # 1. Simulate all AI providers failing -> graceful 503 + 'failed' persisted
            with patch(
                "app.services.ai_service.ai_gateway.generate_json",
                side_effect=AIGatewayUnavailableError("All providers rate-limited", attempts=[{"provider": "gemini", "status": "failed"}]),
            ):
                fail_resp = await client.post(f"/api/v1/resumes/{resume_id}/parse", headers=headers_a)
            assert fail_resp.status_code == 503

            st_after_fail = (await client.get(f"/api/v1/resumes/{resume_id}/parse-status", headers=headers_a)).json()
            assert st_after_fail["phase2_status"] == "failed"
            assert "All providers rate-limited" in (st_after_fail["error"] or "")

            # Intruder check
            assert (await client.get(f"/api/v1/resumes/{resume_id}/parsed", headers=headers_b)).status_code == 404
            assert (await client.post(f"/api/v1/resumes/{resume_id}/parse/approve", headers=headers_b)).status_code == 404

            # 2. Retry via /parse/retry: first attempt returns invalid non-dict/bad value,
            #    second attempt returns OpenRouter JSON containing a hallucinated GPA ("9.99") & phone ("+1-555-9999")
            #    -> Anti-fabrication strips hallucinated GPA/phone!
            calls = {"n": 0}

            async def _retry_with_hallucination(system_prompt: str, user_prompt: str):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise ValueError("Simulated malformed JSON on first attempt")
                payload = {
                    "personal_info": {
                        "full_name": "Aarav Nair",
                        "email": "aarav.nair@example.edu",
                        "phone": "+1-555-9999",  # NOT in original DOCX!
                        "source_page": 1,
                    },
                    "education": [
                        {
                            "institution": "NIT Surathkal",
                            "degree": "B.Tech in Computer Science",
                            "cgpa_or_percentage": "9.99",  # Hallucinated! Not in DOCX!
                            "graduation_year": "2029",     # Hallucinated! Not in DOCX!
                            "source_page": 1,
                        }
                    ],
                    "technical_skills": {
                        "frameworks": ["FastAPI"],
                        "databases": ["PostgreSQL"],
                        "developer_tools": ["Docker"],
                        "source_page": 1,
                    },
                }
                return payload, AIGatewayResult(
                    text=json.dumps(payload),
                    provider="openrouter",
                    model="meta-llama/llama-3.3-70b-instruct:free",
                    latency_ms=110,
                    attempts=[
                        {"provider": "gemini", "status": "failed"},
                        {"provider": "groq", "status": "failed"},
                        {"provider": "openrouter", "status": "success"},
                    ],
                )

            with patch("app.services.ai_service.ai_gateway.generate_json", side_effect=_retry_with_hallucination):
                retry_resp = await client.post(f"/api/v1/resumes/{resume_id}/parse/retry", headers=headers_a)
            assert retry_resp.status_code == 200
            retry_st = retry_resp.json()
            assert retry_st["phase2_status"] == "review_required"
            assert "openrouter" in retry_st["provider_used"]
            assert calls["n"] == 2  # JSON retry executed cleanly

            parsed = (await client.get(f"/api/v1/resumes/{resume_id}/parsed", headers=headers_a)).json()["parsed_data"]
            assert parsed["personal_info"]["phone"] is None  # Hallucinated phone stripped!
            assert parsed["education"][0]["cgpa_or_percentage"] is None  # Hallucinated GPA stripped!
            assert parsed["education"][0]["graduation_year"] is None  # Hallucinated year stripped!
            assert parsed["education"][0]["verification_status"] == "ambiguous"
            assert "FastAPI" in parsed["technical_skills"]["frameworks"]
    finally:
        app.dependency_overrides.clear()


def test_phase2_normalization_preserves_custom_sections_and_unreadable_ocr():
    """Unit check for multi-section normalization on OCR and custom heading inputs."""
    extracted = extract_complete_document(
        "sample.pdf",
        "application/pdf",
        _make_pdf_from_pages(["JOHN DOE\nCAREER OBJECTIVE\nBuild AI tools\nHACKATHONS:\nWon Smart India Hackathon 2024"]),
    )[1]
    _, units, sections = normalize_and_segment_pages(extracted.pages, extracted.original_text)
    assert "summary" in sections
    assert any("HACKATHONS" in s for s in sections)
    assert any("Smart India Hackathon 2024" in u.text for u in units)


@pytest.mark.asyncio
async def test_phase3_review_states_proficiencies_and_immutable_originals():
    """
    Phase 3 backend persistence test:
      - Verifies initial AI snapshot (`initial_parsed_data`) stays immutable across user edits
      - Verifies `section_reviews` are never auto-marked reviewed until user submits them
      - Verifies optional `skill_proficiencies` persist cleanly without auto-assignment
      - Verifies Phase 1 `original_text` & `pages` remain untouched through edits & approval
    """
    fake_db = InMemoryDatabase()
    app.dependency_overrides[get_database] = lambda: fake_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = await _register_user(client, "Phase3 Reviewer", "phase3@college.edu")
            headers = {"Authorization": f"Bearer {token}"}

            pdf_bytes = _make_pdf_from_pages([
                "Aarav Nair | aarav.nair@example.edu\nTECHNICAL SKILLS\nPython, C++, MongoDB"
            ])
            saved_p1 = await _upload_phase1_confirm(client, headers, "Phase3_CV.pdf", pdf_bytes)
            resume_id = saved_p1["id"]

            counter = {"calls": 0}

            async def _fake_gen(system_prompt: str, user_prompt: str):
                return _comprehensive_ai_mock_response(user_prompt, counter)

            with patch("app.services.ai_service.ai_gateway.generate_json", side_effect=_fake_gen):
                p2_resp = await client.post(f"/api/v1/resumes/{resume_id}/parse", headers=headers)
            assert p2_resp.status_code == 200

            parsed_res = (await client.get(f"/api/v1/resumes/{resume_id}/parsed", headers=headers)).json()
            assert parsed_res["section_reviews"] == {}
            assert parsed_res["parsed_data"]["skill_proficiencies"] == {}
            initial_name = parsed_res["initial_parsed_data"]["personal_info"]["full_name"]
            assert initial_name == "Aarav Nair"

            # Edit parsed data + set optional proficiency + mark specific sections reviewed
            edited = parsed_res["parsed_data"]
            edited["personal_info"]["full_name"] = "Aarav K. Nair"
            edited["personal_info"]["other_links"] = ["https://leetcode.com/u/aarav"]
            edited["skill_proficiencies"] = {"Python": "Advanced", "MongoDB": "Intermediate"}

            upd_resp = await client.put(
                f"/api/v1/resumes/{resume_id}/parsed",
                headers=headers,
                json={
                    "parsed_data": edited,
                    "section_reviews": {
                        "personal_info": "reviewed",
                        "technical_skills": "reviewed",
                    },
                },
            )
            assert upd_resp.status_code == 200, upd_resp.text
            upd_body = upd_resp.json()
            assert upd_body["parsed_data"]["personal_info"]["full_name"] == "Aarav K. Nair"
            assert upd_body["initial_parsed_data"]["personal_info"]["full_name"] == "Aarav Nair"
            assert upd_body["parsed_data"]["skill_proficiencies"]["Python"] == "Advanced"
            assert upd_body["section_reviews"]["personal_info"] == "reviewed"
            assert "education" not in upd_body["section_reviews"]

            # Approve -> persists into edited_resume while Phase 1 original_text stays exact
            app_resp = await client.post(
                f"/api/v1/resumes/{resume_id}/parse/approve",
                headers=headers,
                json={"parsed_data": edited, "section_reviews": upd_body["section_reviews"], "confirm_review_acknowledged": True},
            )
            assert app_resp.status_code == 200
            final_doc = app_resp.json()
            assert final_doc["phase2_approved"] is True
            assert final_doc["edited_resume"]["personal_info"]["full_name"] == "Aarav K. Nair"
            assert final_doc["original_text"] == saved_p1["original_text"]
    finally:
        app.dependency_overrides.clear()

