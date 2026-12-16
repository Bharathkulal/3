"""
backend/tests/test_phase7_e2e_and_security.py
---------------------------------------------
Phase 7: Final End-to-End Integration, Security Audit, Cross-User Isolation,
Rate-Limiting, Health Checks, and Phases 1–6 Data Integrity Verification.
"""
from __future__ import annotations

import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import docx
import fitz
import jwt
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.v1.endpoints import auth as auth_ep  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db.mongodb import get_database  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ai_service import AIGatewayResult  # noqa: E402
from app.services.job_sources import build_normalized_job, sanitize_external_url  # noqa: E402
from tests.test_phase5_generation import Phase5InMemoryDB  # noqa: E402
from tests.test_resume_platform import InMemoryCollection  # noqa: E402


class FullPlatformDB(Phase5InMemoryDB):
    def __init__(self):
        super().__init__()
        self.ai_conversations = InMemoryCollection()
        self.saved_jobs = InMemoryCollection()
        self.applications = InMemoryCollection()

    async def command(self, cmd: str):
        if cmd == "ping":
            return {"ok": 1}
        return {"ok": 1}


@pytest_asyncio.fixture
async def e2e_env():
    db = FullPlatformDB()
    auth_ep._AUTH_RATE_BUCKETS.clear()
    app.dependency_overrides[get_database] = lambda: db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, db
    app.dependency_overrides.clear()
    auth_ep._AUTH_RATE_BUCKETS.clear()


async def _register_and_login(client: AsyncClient, name: str, email: str, password: str = "StrongPass#2026") -> str:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": password},
    )
    assert reg.status_code == 201, reg.text
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"]


def _build_realistic_pdf() -> bytes:
    doc = fitz.open()
    unicode_font_path = Path("C:/Windows/Fonts/segoeui.ttf")
    use_ttf = unicode_font_path.exists()
    page1 = doc.new_page()
    if use_ttf:
        page1.insert_font(fontname="F0", fontfile=str(unicode_font_path))
        fname = "F0"
    else:
        fname = "helv"

    page1.insert_text(
        (50, 60),
        "KAVYA SHETTY\nBengaluru, Karnataka | kavya@college.edu | https://github.com/kavyashetty\n"
        "SUMMARY\nBCA AI & ML student experienced in Python, FastAPI, MongoDB, and React.\n"
        "EDUCATION\nBCA in AI & Machine Learning, Dr. B. B. Hegde College, 2026, GPA: 9.1\n"
        "SKILLS\nPython, SQL, FastAPI, React, MongoDB, Docker, Git\n",
        fontsize=10.5,
        fontname=fname,
    )
    page2 = doc.new_page()
    if use_ttf:
        page2.insert_font(fontname="F0", fontfile=str(unicode_font_path))
    currency_val = "₹45,000" if use_ttf else "INR 45,000"
    page2.insert_text(
        (50, 60),
        f"PROJECTS\nBimba Smart Resume Analyzer | Python, FastAPI, MongoDB\n"
        f"- Engineered multi-page document extraction pipeline saving {currency_val} in processing overhead.\n"
        f"EXPERIENCE\nBackend Developer Intern | TechVerve India (May 2025 - Aug 2025)\n"
        f"- Built REST APIs with FastAPI and wrote automated pytest suites achieving 92% coverage.\n",
        fontsize=10.5,
        fontname=fname,
    )
    return doc.tobytes()


@pytest.mark.asyncio
async def test_phase7_security_headers_health_auth_and_url_sanitization(e2e_env):
    client, _db = e2e_env

    # 1. Health check & HTTP Security Headers
    health = await client.get("/api/v1/health")
    assert health.status_code == 200
    hdata = health.json()
    assert hdata["status"] == "healthy"
    assert hdata["database"] == "connected"
    assert isinstance(hdata["services"]["ai_gemini"], bool)
    assert health.headers.get("X-Content-Type-Options") == "nosniff"
    assert health.headers.get("X-Frame-Options") == "DENY"
    assert "X-Process-Time-Ms" in health.headers

    # 2. Malformed JWT & forged non-ObjectId `sub` safely return 401 (never 500)
    bad_sig = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert bad_sig.status_code == 401

    forged_sub = jwt.encode(
        {"sub": "not-an-object-id"},
        settings.JWT_SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    bad_oid = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged_sub}"})
    assert bad_oid.status_code == 401

    # 3. External URL XSS sanitization
    assert sanitize_external_url("javascript:alert(1)") == ""
    assert sanitize_external_url("data:text/html,<script>alert(1)</script>") == ""
    assert sanitize_external_url("https://jobs.example.com/role/42") == "https://jobs.example.com/role/42"

    # 3b. Testing login credentials (username: bca25008 / password: 29-05-2007)
    t_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "bca25008", "password": "29-05-2007"},
    )
    assert t_login.status_code == 200, t_login.text
    t_tok = t_login.json()["access_token"]
    t_me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t_tok}"})
    assert t_me.status_code == 200
    assert t_me.json()["username"] == "bca25008"

    # Also verify submitting username in `email` field works cleanly
    t_login2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "bca25008", "password": "29-05-2007"},
    )
    assert t_login2.status_code == 200

    # 4. Cross-user isolation across resumes & generated docs
    tok_a = await _register_and_login(client, "User Alpha", "alpha@college.edu")
    tok_b = await _register_and_login(client, "User Beta", "beta@college.edu")

    create_a = await client.post(
        "/api/v1/resumes/",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={
            "title": "Alpha Confidential Resume",
            "resume_data": {"personal_info": {"full_name": "User Alpha", "email": "alpha@college.edu"}},
        },
    )
    assert create_a.status_code == 201
    rid_a = create_a.json()["id"]

    for path in (
        f"/api/v1/resumes/{rid_a}",
        f"/api/v1/resumes/{rid_a}/ats-analysis",
        f"/api/v1/resumes/{rid_a}/documents",
    ):
        cross = await client.get(path, headers={"Authorization": f"Bearer {tok_b}"})
        assert cross.status_code in (403, 404)

    # 5. Auth rate limiter protects login from brute-force
    orig_limit = settings.AUTH_RATE_LIMIT_PER_MIN
    try:
        settings.AUTH_RATE_LIMIT_PER_MIN = 5
        auth_ep._AUTH_RATE_BUCKETS.clear()
        statuses = []
        for _ in range(7):
            r = await client.post(
                "/api/v1/auth/login",
                json={"email": "alpha@college.edu", "password": "wrong"},
            )
            statuses.append(r.status_code)
        assert 429 in statuses
    finally:
        settings.AUTH_RATE_LIMIT_PER_MIN = orig_limit
        auth_ep._AUTH_RATE_BUCKETS.clear()


@pytest.mark.asyncio
async def test_phase7_complete_e2e_user_journey_phases_1_to_6(e2e_env):
    """
    Execute full journey across Phases 1 -> 2 -> 3 -> 4 -> 5 -> 6 -> Dashboard persistence.
    """
    client, _db = e2e_env
    token = await _register_and_login(client, "Kavya Shetty", "kavya@college.edu")
    headers = {"Authorization": f"Bearer {token}"}

    # Phase 1: Upload & Complete Extraction of 2-page PDF with Unicode '₹'
    pdf_bytes = _build_realistic_pdf()
    with patch(
        "app.api.v1.endpoints.resumes.upload_resume_asset",
        return_value={"url": "https://res.cloudinary.com/demo/raw/upload/kavya_cv.pdf", "public_id": "bimba/kavya"},
    ):
        extract_resp = await client.post(
            "/api/v1/resumes/extract",
            headers=headers,
            files={"file": ("kavya_cv.pdf", pdf_bytes, "application/pdf")},
        )
    assert extract_resp.status_code == 200, extract_resp.text
    ex = extract_resp.json()
    assert ex["page_count"] == 2
    assert "₹45,000" in ex["original_text"]

    confirm_resp = await client.post(
        "/api/v1/resumes/extract/confirm",
        headers=headers,
        json={
            "title": "Kavya Phase 7 E2E Resume",
            "original_resume": ex["original_resume"],
            "original_text": ex["original_text"],
            "pages": ex["pages"],
            "page_count": ex["page_count"],
            "total_chars": ex["total_chars"],
            "total_words": ex["total_words"],
            "ocr_pages_count": ex["ocr_pages_count"],
            "extraction_method": ex["extraction_method"],
            "content_hash": ex["content_hash"],
            "processing_steps": ex["processing_steps"],
            "is_default": True,
        },
    )
    assert confirm_resp.status_code == 201, confirm_resp.text
    rid = confirm_resp.json()["id"]

    # Phase 2 & 3: AI Parsing + Verification + Approval
    ai_parsed_dict = {
        "personal_info": {
            "full_name": "Kavya Shetty",
            "email": "kavya@college.edu",
            "location": "Bengaluru, Karnataka",
            "headline": "Python & FastAPI Developer",
            "github": "https://github.com/kavyashetty",
        },
        "professional_summary": {
            "professional_summary": "BCA AI & ML student experienced in Python, FastAPI, MongoDB, and React.",
            "source_page": 1,
            "source_text": "BCA AI & ML student experienced in Python, FastAPI, MongoDB, and React.",
        },
        "education": [
            {
                "institution": "Dr. B. B. Hegde College",
                "degree": "BCA",
                "field_of_study": "AI & Machine Learning",
                "end_date": "2026",
                "cgpa_or_percentage": "9.1",
                "source_page": 1,
                "source_text": "BCA in AI & Machine Learning, Dr. B. B. Hegde College, 2026, GPA: 9.1",
            }
        ],
        "work_experience": [],
        "internships": [
            {
                "organization": "TechVerve India",
                "internship_title": "Backend Developer Intern",
                "start_date": "May 2025",
                "end_date": "Aug 2025",
                "responsibilities": ["Built REST APIs with FastAPI and wrote automated pytest suites achieving 92% coverage."],
                "technologies": ["FastAPI"],
                "source_page": 2,
                "source_text": "Backend Developer Intern | TechVerve India (May 2025 - Aug 2025)",
            }
        ],
        "projects": [
            {
                "project_title": "Bimba Smart Resume Analyzer",
                "technologies_used": ["Python", "FastAPI", "MongoDB"],
                "description": "Engineered multi-page document extraction pipeline saving ₹45,000 in processing overhead.",
                "source_page": 2,
                "source_text": "Bimba Smart Resume Analyzer | Python, FastAPI, MongoDB",
            }
        ],
        "technical_skills": {
            "programming_languages": ["Python", "SQL"],
            "frameworks": ["FastAPI", "React"],
            "databases": ["MongoDB"],
            "tools": ["Docker", "Git"],
        },
    }
    with patch(
        "app.services.ai_service.ai_gateway.generate_json",
        new=AsyncMock(
            return_value=(
                ai_parsed_dict,
                AIGatewayResult(text=json.dumps(ai_parsed_dict), provider="gemini", model="gemini-2.0-flash", latency_ms=80),
            )
        ),
    ):
        p2_resp = await client.post(f"/api/v1/resumes/{rid}/parse", headers=headers)
    assert p2_resp.status_code == 200, p2_resp.text

    parsed_get = await client.get(f"/api/v1/resumes/{rid}/parsed", headers=headers)
    assert parsed_get.status_code == 200
    parsed_payload = parsed_get.json()["parsed_data"]

    approve_resp = await client.post(
        f"/api/v1/resumes/{rid}/parse/approve",
        headers=headers,
        json={"parsed_data": parsed_payload, "confirm_review_acknowledged": True},
    )
    assert approve_resp.status_code == 200, approve_resp.text
    approved = approve_resp.json()
    assert approved["phase2_approved"] is True

    # Phase 4: AI Assist preview + Explicit Edit + 6-Category ATS + JD Comparison
    assist_mock = (
        {
            "suggested_content": "<p>BCA AI &amp; ML developer skilled in Python, FastAPI, MongoDB, and React with API delivery experience.</p>",
            "rationale": "Stronger technical phrasing without inventing facts.",
            "requires_user_input": False,
        },
        AIGatewayResult(text="{}", provider="groq", model="llama-3.3-70b-versatile", latency_ms=65),
    )
    with patch(
        "app.api.v1.endpoints.resumes.ai_gateway.generate_json",
        new=AsyncMock(return_value=assist_mock),
    ):
        ai_assist = await client.post(
            f"/api/v1/resumes/{rid}/ai-assist",
            headers=headers,
            json={
                "section_type": "summary",
                "action_type": "improve_summary",
                "content": approved["edited_resume"]["summary_html"],
            },
        )
    assert ai_assist.status_code == 200, ai_assist.text
    assert "FastAPI" in ai_assist.json()["suggested_content"]

    ats_resp = await client.post(
        f"/api/v1/resumes/{rid}/ats-analyze",
        headers=headers,
        json={
            "target_role": "Python Backend Developer",
            "job_description": "Seeking Python, FastAPI, MongoDB, SQL, and Docker developer for API services.",
        },
    )
    assert ats_resp.status_code == 200, ats_resp.text
    ats = ats_resp.json()
    assert sum(c["score"] for c in ats["category_details"]) == ats["overall_score"]
    assert ats["overall_score"] >= 60

    # Phase 5: Multi-Page PDF + Editable DOCX Generation & Download Verification
    gen_resp = await client.post(
        f"/api/v1/resumes/{rid}/documents/generate",
        headers=headers,
        json={
            "formatting": {
                "template_id": "technical-developer",
                "accent_color": "#EA580C",
                "show_page_numbers": True,
            },
            "version_label": "v1.0 E2E",
        },
    )
    assert gen_resp.status_code == 201, gen_resp.text
    gen_doc = gen_resp.json()
    assert gen_doc["verification_report"]["verified"] is True
    assert gen_doc["verification_report"]["missing_count"] == 0
    doc_id = gen_doc["document_id"]

    pdf_dl = await client.get(f"/api/v1/resumes/{rid}/documents/{doc_id}/download?format=pdf", headers=headers)
    assert pdf_dl.status_code == 200
    fitz_pdf = fitz.open(stream=pdf_dl.content, filetype="pdf")
    pdf_txt = "\n".join(str(p.get_text("text")) for p in fitz_pdf)
    fitz_pdf.close()
    assert "Kavya Shetty" in pdf_txt
    assert "Bimba Smart Resume Analyzer" in pdf_txt
    assert "₹45,000" in pdf_txt

    docx_dl = await client.get(f"/api/v1/resumes/{rid}/documents/{doc_id}/download?format=docx", headers=headers)
    assert docx_dl.status_code == 200
    word_doc = docx.Document(io.BytesIO(docx_dl.content))
    docx_txt = "\n".join(p.text for p in word_doc.paragraphs)
    assert "Kavya Shetty" in docx_txt
    assert "TechVerve India" in docx_txt

    # Phase 6: Preferences + Real Normalized Jobs + 5-Category Match + Save + Apply + Dashboard
    await client.put(
        "/api/v1/jobs/preferences",
        headers=headers,
        json={
            "career_interests": ["Backend Developer", "Python Developer"],
            "preferred_locations": ["Bengaluru", "Remote"],
            "employment_types": ["Internship", "Full-Time"],
        },
    )

    real_jobs = [
        build_normalized_job(
            external_id="remotive:e2e-1",
            title="Python FastAPI Backend Intern",
            company_name="Apex Systems",
            location="Bengaluru / Remote",
            description="<p>Build FastAPI microservices using Python, MongoDB, SQL and Docker.</p>",
            external_url="https://apex.example.com/jobs/1",
            source="Remotive",
            raw_job_type="Internship",
            is_remote=True,
            explicit_tags=["Python", "FastAPI", "MongoDB"],
            raw_salary="₹35,000/month",
            posted_at=datetime.now(timezone.utc),
        )
    ]
    with patch(
        "app.api.v1.endpoints.jobs._fetch_live_jobs_from_apis",
        new=AsyncMock(return_value=(real_jobs, ["Remotive"], [])),
    ):
        sync = await client.post("/api/v1/jobs/sync", headers=headers)
    assert sync.status_code == 200

    jobs_resp = await client.get("/api/v1/jobs/", headers=headers)
    assert jobs_resp.status_code == 200
    jobs = jobs_resp.json()
    assert len(jobs) == 1
    assert jobs[0]["match_percentage"] >= 80
    jid = jobs[0]["id"]

    assert (await client.post(f"/api/v1/jobs/{jid}/save", headers=headers)).status_code == 201
    assert (await client.post(f"/api/v1/jobs/{jid}/apply", headers=headers, json={"resume_id": rid})).status_code == 201

    # Verify Dashboard reflects real aggregated state across all phases
    dash = await client.get("/api/v1/dashboard/", headers=headers)
    assert dash.status_code == 200
    d = dash.json()
    assert d["resumes_count"] == 1
    assert d["latest_ats_score"] == ats["overall_score"]
    assert d["saved_jobs_count"] == 1
    assert d["applications_count"] == 1
    assert len(d["recommended_internships"]) == 1

    # Returning User Check: re-login & verify immutable original_text is untouched
    re_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "kavya@college.edu", "password": "StrongPass#2026"},
    )
    assert re_login.status_code == 200
    fresh_headers = {"Authorization": f"Bearer {re_login.json()['access_token']}"}
    persisted_resume = await client.get(f"/api/v1/resumes/{rid}", headers=fresh_headers)
    assert persisted_resume.status_code == 200
    assert persisted_resume.json()["original_text"] == ex["original_text"]
