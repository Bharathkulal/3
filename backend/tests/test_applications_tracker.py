"""
backend/tests/test_applications_tracker.py
------------------------------------------
Comprehensive automated tests for the Student Application Tracking Module (`/api/applications` & `/api/v1/applications`):
  1. Manual application CRUD (create, list/search/filter/sort, detail, edit, delete)
  2. Saving jobs/internships directly from Bimba AI Jobs (`/from-job/{job_id}`) without duplicates
  3. 9-stage status pipeline transitions & chronological status_history timeline
  4. Interview scheduling, follow-up reminders & automatic due notifications (`db.notifications`)
  5. Real analytics calculation (KPIs, status_distribution, monthly_activity, jobs vs internships)
  6. Strict per-student ownership isolation (Student B cannot view/edit/delete Student A's data)
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.mongodb import get_database  # noqa: E402
from app.main import app  # noqa: E402
from tests.test_placement_portal import PlacementTestDB  # noqa: E402


async def _register_student(client: AsyncClient, name: str, email: str) -> str:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": "Password123!"},
    )
    assert resp.status_code == 201
    return resp.json()["access_token"]


@pytest_asyncio.fixture
async def tracker_env():
    fake_db = PlacementTestDB()

    async def override_db():
        return fake_db

    app.dependency_overrides[get_database] = override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake_db
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_application_tracker_full_lifecycle_and_isolation(tracker_env):
    client, db = tracker_env
    token_a = await _register_student(client, "Ananya Rao", "ananya@college.edu")
    token_b = await _register_student(client, "Vikram Hegde", "vikram@college.edu")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Empty state analytics returns honest zeros
    an_empty = await client.get("/api/applications/analytics", headers=headers_a)
    assert an_empty.status_code == 200
    assert an_empty.json()["total_applications"] == 0
    assert an_empty.json()["jobs_count"] == 0

    # Student A creates a resume to link
    res_create = await client.post(
        "/api/v1/resumes/",
        headers=headers_a,
        json={
            "title": "Ananya Backend Resume",
            "resume_data": {"personal_info": {"full_name": "Ananya Rao", "email": "ananya@college.edu"}},
        },
    )
    assert res_create.status_code == 201
    resume_id = res_create.json()["id"]

    # 1. Create manual Job application
    today_str = datetime.now(timezone.utc).date().isoformat()
    create_resp = await client.post(
        "/api/applications",
        headers=headers_a,
        json={
            "company_name": "Razorpay",
            "job_title": "Backend Engineer",
            "job_description": "Build distributed payment APIs in Python and Go.",
            "application_type": "Job",
            "company_website": "razorpay.com",
            "application_url": "https://razorpay.com/jobs/123",
            "applied_date": today_str,
            "status": "Applied",
            "location": "Bengaluru",
            "salary": "14 LPA",
            "resume_id": resume_id,
            "notes": "Applied through career portal",
        },
    )
    assert create_resp.status_code == 201
    app1 = create_resp.json()
    app1_id = app1["id"]
    assert app1["company_name"] == "Razorpay"
    assert app1["resume_used"] == "Ananya Backend Resume"
    assert app1["company_website"] == "https://razorpay.com"
    assert len(app1["status_history"]) == 1

    # 2. Save an Internship directly from db.jobs (`/from-job/{job_id}`)
    job_insert = await db.jobs.insert_one({
        "title": "AI Engineering Intern",
        "company_name": "Sarvam AI",
        "description": "LLM fine-tuning and FastAPI evaluation services.",
        "job_type": "Internship",
        "work_mode": "Hybrid",
        "location": "Bengaluru",
        "salary": "₹35,000/month",
        "external_url": "https://sarvam.ai/careers/intern",
        "is_active": True,
        "posted_at": datetime.now(timezone.utc),
    })
    job_id = str(job_insert.inserted_id)

    from_job_resp = await client.post(
        f"/api/v1/applications/from-job/{job_id}",
        headers=headers_a,
        json={"status": "Interested", "resume_id": resume_id, "notes": "Good match for capstone"},
    )
    assert from_job_resp.status_code == 201
    app2 = from_job_resp.json()
    app2_id = app2["id"]
    assert app2["application_type"] == "Internship"
    assert app2["status"] == "Interested"
    assert app2["company_name"] == "Sarvam AI"

    # Saving same job twice updates cleanly without creating duplicate record
    dup_resp = await client.post(
        f"/api/applications/from-job/{job_id}",
        headers=headers_a,
        json={"status": "Applied"},
    )
    assert dup_resp.status_code == 201
    assert dup_resp.json()["id"] == app2_id
    assert dup_resp.json()["status"] == "Applied"

    # 3. Ownership isolation: Student B cannot see, edit, status-update, or delete Student A's application
    list_b = await client.get("/api/applications", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 0
    assert (await client.get(f"/api/applications/{app1_id}", headers=headers_b)).status_code == 404
    assert (
        await client.put(f"/api/applications/{app1_id}", headers=headers_b, json={"location": "Hack"})
    ).status_code == 404
    assert (
        await client.patch(f"/api/applications/{app1_id}/status", headers=headers_b, json={"status": "Selected"})
    ).status_code == 404
    assert (await client.delete(f"/api/applications/{app1_id}", headers=headers_b)).status_code == 404

    # 4. Walk pipeline stages & verify timeline history
    for next_stage, note in [
        ("Under Review", "HR screened profile"),
        ("Shortlisted", "Cleared resume shortlisting"),
        ("Assessment", "HackerRank test received"),
    ]:
        st_resp = await client.patch(
            f"/api/applications/{app1_id}/status",
            headers=headers_a,
            json={"status": next_stage, "note": note},
        )
        assert st_resp.status_code == 200
        assert st_resp.json()["status"] == next_stage

    # 5. Add Interview today (should auto-advance to Interview Scheduled & dispatch notification)
    iv_resp = await client.post(
        f"/api/applications/{app1_id}/interviews",
        headers=headers_a,
        json={
            "round_name": "Technical Round 1",
            "interview_date": today_str,
            "interview_time": "3:00 PM",
            "meeting_link": "https://meet.google.com/abc-xyz",
            "location_or_mode": "Google Meet",
            "prep_notes": "Review Python asyncio and payment idempotency",
            "reminder_enabled": True,
        },
    )
    assert iv_resp.status_code == 201
    iv_data = iv_resp.json()
    assert iv_data["status"] == "Interview Scheduled"
    assert len(iv_data["interviews"]) == 1
    assert len(iv_data["status_history"]) == 5  # Applied + 3 + Interview Scheduled

    # 6. Add Follow-up Reminder for today (dispatches notification)
    rem_resp = await client.post(
        f"/api/applications/{app1_id}/reminders",
        headers=headers_a,
        json={
            "title": "Send thank-you note",
            "remind_date": today_str,
            "remind_time": "6:00 PM",
            "reminder_type": "follow_up",
            "note": "Email recruiter after round 1",
        },
    )
    assert rem_resp.status_code == 201
    rem_id = rem_resp.json()["reminders"][0]["id"]

    # Complete reminder via PATCH
    patch_rem = await client.patch(
        f"/api/applications/{app1_id}/reminders/{rem_id}",
        headers=headers_a,
        json={"is_completed": True},
    )
    assert patch_rem.status_code == 200
    assert patch_rem.json()["reminders"][0]["is_completed"] is True

    # Verify notifications in dashboard bell without duplicates
    notif_resp = await client.get("/api/v1/dashboard/notifications", headers=headers_a)
    assert notif_resp.status_code == 200
    notifs = notif_resp.json()["items"]
    assert any(n["category"] == "interview" and n["application_id"] == app1_id for n in notifs)
    assert any(n["category"] == "reminder" and n["application_id"] == app1_id for n in notifs)

    # 7. Edit details via PUT
    put_resp = await client.put(
        f"/api/applications/{app1_id}",
        headers=headers_a,
        json={"salary": "16 LPA", "notes": "Updated compensation band"},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["salary"] == "16 LPA"

    # 8. Analytics verification
    an_resp = await client.get("/api/applications/analytics", headers=headers_a)
    assert an_resp.status_code == 200
    an = an_resp.json()
    assert an["total_applications"] == 2
    assert an["interview_scheduled"] == 1
    assert an["applied"] == 1
    assert an["jobs_count"] == 1
    assert an["internships_count"] == 1
    assert len(an["upcoming_interviews"]) == 1
    assert len(an["monthly_activity"]) >= 1

    # 9. Search, Filter & Sort
    search_resp = await client.get("/api/applications?search=Sarvam&app_type=Internship", headers=headers_a)
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["company_name"] == "Sarvam AI"

    # 10. Delete second application
    del_resp = await client.delete(f"/api/applications/{app2_id}", headers=headers_a)
    assert del_resp.status_code == 200
    assert (await client.get(f"/api/applications/{app2_id}", headers=headers_a)).status_code == 404
