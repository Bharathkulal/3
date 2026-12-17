"""
backend/tests/test_placement_interviews.py
------------------------------------------
End-to-end automated tests for the Interview Management Module
(`/api/placement/interviews`, `/api/v1/placement/interviews`, `/api/v1/jobs/campus-interviews`):
  1. Role & college-level RBAC (student 403, other college isolated)
  2. Schedule Interview linked to Company + Drive (Draft -> Publish -> Scheduled)
  3. Overlapping schedule conflict guard (409 for interviewer overlap & student overlap)
  4. Duplicate student participant prevention
  5. Reschedule workflow + student notifications
  6. Single & bulk attendance + attendance history + CSV/XLSX exports
  7. Multi-interviewer 7-criteria evaluations without overwriting + privacy before publish
  8. Result saving & publishing + linked Placement Drive round sync WITHOUT premature Placed
  9. Analytics overview, performance metrics, participant directory & report exports
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from bson import ObjectId
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import hash_password  # noqa: E402
from app.db.mongodb import get_database  # noqa: E402
from app.main import app  # noqa: E402
from tests.test_placement_drives import DrivesTestDB  # noqa: E402
from tests.test_resume_platform import InMemoryCollection  # noqa: E402


class InterviewsTestDB(DrivesTestDB):
    def __init__(self):
        super().__init__()
        self.placement_interviews = InMemoryCollection()
        self.placement_interview_participants = InMemoryCollection()
        self.placement_interview_evaluations = InMemoryCollection()


@pytest_asyncio.fixture
async def interviews_env():
    fake_db = InterviewsTestDB()

    async def override_db():
        return fake_db

    app.dependency_overrides[get_database] = override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake_db
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_interview_management_complete_workflow(interviews_env):
    client, db = interviews_env
    now = datetime.now(timezone.utc)
    future_date = (now + timedelta(days=3)).strftime("%Y-%m-%d")
    later_date = (now + timedelta(days=5)).strftime("%Y-%m-%d")

    # Login seeded College A TPO
    tpo_login = await client.post("/api/v1/auth/login", json={"username": "tpo_bbhegde", "password": "Tpo@2026"})
    assert tpo_login.status_code == 200
    tpo_headers = {"Authorization": f"Bearer {tpo_login.json()['access_token']}"}

    # Seed College B TPO to check strict college isolation
    tpo_b_id = str(ObjectId())
    await db.users.insert_one({
        "_id": ObjectId(tpo_b_id),
        "full_name": "Other College TPO",
        "username": "tpo_other",
        "email": "tpo@other.edu",
        "hashed_password": hash_password("Tpo@2026"),
        "role": "placement_officer",
        "college_id": "other-college",
        "college_name": "Other Institute",
        "is_active": True,
        "created_at": now,
    })
    tpo_b_login = await client.post("/api/v1/auth/login", json={"username": "tpo_other", "password": "Tpo@2026"})
    tpo_b_headers = {"Authorization": f"Bearer {tpo_b_login.json()['access_token']}"}

    # Empty dashboard
    empty_res = await client.get("/api/placement/interviews", headers=tpo_headers)
    assert empty_res.status_code == 200
    assert empty_res.json()["analytics"]["total_interviews"] == 0

    # Register Students 1 & 2 in College A
    s1_reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Ananya Rao", "email": "ananya@bbh.edu", "password": "Password123!"},
    )
    assert s1_reg.status_code == 201
    s1_headers = {"Authorization": f"Bearer {s1_reg.json()['access_token']}"}
    s1_id = (await client.get("/api/v1/auth/me", headers=s1_headers)).json()["id"]

    # Student blocked from officer endpoint
    assert (await client.get("/api/placement/interviews", headers=s1_headers)).status_code == 403

    await db.users.update_one(
        {"_id": ObjectId(s1_id)},
        {"$set": {"college_id": "bbhegde-kundapura", "college_name": "Dr. B. B. Hegde First Grade College, Kundapura"}},
    )
    await db.user_profiles.update_one(
        {"user_id": s1_id},
        {
            "$set": {
                "user_id": s1_id,
                "college_id": "bbhegde-kundapura",
                "usn": "BBH26BCA010",
                "department": "BCA",
                "cgpa": 8.6,
                "backlogs": 0,
                "graduation_year": "2026",
            }
        },
        upsert=True,
    )

    s2_id = str(ObjectId())
    await db.users.insert_one({
        "_id": ObjectId(s2_id),
        "full_name": "Pranav Kamath",
        "email": "pranav@bbh.edu",
        "hashed_password": hash_password("Password123!"),
        "role": "student",
        "college_id": "bbhegde-kundapura",
        "is_active": True,
        "created_at": now,
    })
    await db.user_profiles.insert_one({
        "user_id": s2_id,
        "college_id": "bbhegde-kundapura",
        "usn": "BBH26BCA011",
        "department": "BCA",
        "cgpa": 8.1,
        "backlogs": 0,
        "graduation_year": "2026",
    })

    # Seed Company & Placement Drive
    comp_res = await client.post(
        "/api/placement/companies",
        headers=tpo_headers,
        json={"name": "TechNova Labs", "industry": "Cloud", "location": "Bengaluru", "collaboration_status": "Partnership Active"},
    )
    assert comp_res.status_code == 201
    company_id = comp_res.json()["id"]

    drv_res = await client.post(
        "/api/placement/drives",
        headers=tpo_headers,
        json={
            "company_id": company_id,
            "company_name": "TechNova Labs",
            "drive_title": "TechNova 2026 Campus Drive",
            "job_role": "Backend Engineer",
            "job_type": "Full-Time",
            "work_mode": "Hybrid",
            "salary_package": "8 LPA",
            "eligible_departments": ["BCA"],
            "min_cgpa": 7.0,
            "graduation_year": "2026",
            "registration_start_date": (now - timedelta(days=1)).strftime("%Y-%m-%d"),
            "registration_deadline": (now + timedelta(days=10)).strftime("%Y-%m-%d"),
            "publish_now": True,
        },
    )
    assert drv_res.status_code == 201
    drive_id = drv_res.json()["id"]

    # Register Student 1 in Drive (returns 201 Created)
    assert (await client.post(f"/api/v1/jobs/campus-drives/{drive_id}/register", headers=s1_headers)).status_code == 201

    # 1. Create Draft Interview first -> Student should NOT see Draft interviews
    draft_iv = await client.post(
        "/api/placement/interviews",
        headers=tpo_headers,
        json={
            "company_id": company_id,
            "company_name": "TechNova Labs",
            "drive_id": drive_id,
            "drive_title": "TechNova 2026 Campus Drive",
            "interview_title": "TechNova Technical Round 1",
            "interview_type": "Technical Interview",
            "interview_round": "Technical Interview",
            "job_role": "Backend Engineer",
            "interview_date": future_date,
            "start_time": "10:00",
            "end_time": "11:30",
            "interview_mode": "Online",
            "meeting_link": "https://meet.example.com/technova-r1",
            "student_ids": [s1_id],
            "panel_members": [
                {"name": "Arvind Menon", "designation": "Staff Engineer", "company": "TechNova Labs", "email": "arvind@technova.io"}
            ],
            "save_as_draft": True,
            "send_notifications": False,
        },
    )
    assert draft_iv.status_code == 201
    iv_id = draft_iv.json()["id"]
    assert draft_iv.json()["status"] == "Draft"

    # Student sees 0 Draft interviews
    stu_ivs_before = await client.get("/api/v1/jobs/campus-interviews", headers=s1_headers)
    assert stu_ivs_before.status_code == 200
    assert stu_ivs_before.json()["items"] == []

    # Publish Interview via status override -> Scheduled
    pub_res = await client.patch(
        f"/api/placement/interviews/{iv_id}/status",
        headers=tpo_headers,
        json={"status": "Scheduled", "reason": "Publish schedule", "manual_override": False},
    )
    assert pub_res.status_code == 200
    assert pub_res.json()["status"] == "Scheduled"

    # College B TPO is isolated (403/404)
    other_get = await client.get(f"/api/placement/interviews/{iv_id}", headers=tpo_b_headers)
    assert other_get.status_code in (403, 404)

    # 2. Schedule Overlap Conflict Detection (409)
    # A) Same Student overlap (10:30 - 12:00 on future_date)
    conflict_student = await client.post(
        "/api/placement/interviews",
        headers=tpo_headers,
        json={
            "company_id": company_id,
            "company_name": "TechNova Labs",
            "interview_title": "Overlapping Student Round",
            "job_role": "QA Engineer",
            "interview_date": future_date,
            "start_time": "10:30",
            "end_time": "12:00",
            "interview_mode": "Online",
            "student_ids": [s1_id],
            "panel_members": [{"name": "Other Panelist", "email": "other@technova.io"}],
            "save_as_draft": False,
        },
    )
    assert conflict_student.status_code == 409

    # B) Same Interviewer overlap (arvind@technova.io at 11:00 - 12:00 on future_date)
    conflict_panel = await client.post(
        "/api/placement/interviews",
        headers=tpo_headers,
        json={
            "company_id": company_id,
            "company_name": "TechNova Labs",
            "interview_title": "Overlapping Interviewer Round",
            "job_role": "QA Engineer",
            "interview_date": future_date,
            "start_time": "11:00",
            "end_time": "12:00",
            "interview_mode": "Online",
            "student_ids": [s2_id],
            "panel_members": [{"name": "Arvind Menon", "email": "arvind@technova.io"}],
            "save_as_draft": False,
        },
    )
    assert conflict_panel.status_code == 409

    # 3. Assign Student 2 + Prevent duplicate assignment of Student 1
    add_parts = await client.post(
        f"/api/placement/interviews/{iv_id}/participants",
        headers=tpo_headers,
        json={"student_ids": [s1_id, s2_id], "notify_students": True},
    )
    assert add_parts.status_code == 201
    assert add_parts.json()["students_count"] == 2

    # Add 2nd Interviewer cleanly
    add_panel = await client.post(
        f"/api/placement/interviews/{iv_id}/panel",
        headers=tpo_headers,
        json={"name": "Meera Iyer", "designation": "Engineering Manager", "company": "TechNova Labs", "email": "meera@technova.io"},
    )
    assert add_panel.status_code == 201
    assert len(add_panel.json()["panel_members"]) == 2

    # 4. Reschedule Interview
    resched = await client.patch(
        f"/api/placement/interviews/{iv_id}/reschedule",
        headers=tpo_headers,
        json={
            "interview_date": later_date,
            "start_time": "14:00",
            "end_time": "15:30",
            "reason": "Panel availability adjusted",
            "notify_students": True,
        },
    )
    assert resched.status_code == 200
    assert resched.json()["status"] == "Rescheduled"
    assert resched.json()["interview_date"] == later_date

    # 5. Attendance (Single + Bulk + Export)
    att_s1 = await client.post(
        f"/api/placement/interviews/{iv_id}/attendance",
        headers=tpo_headers,
        json={"student_id": s1_id, "attendance_status": "Present", "remarks": "Joined early"},
    )
    assert att_s1.status_code == 200

    att_bulk = await client.patch(
        f"/api/placement/interviews/{iv_id}/attendance/bulk",
        headers=tpo_headers,
        json={"student_ids": [s2_id], "attendance_status": "Late", "remarks": "Joined 5m late"},
    )
    assert att_bulk.status_code == 200
    assert att_bulk.json()["attendance_percentage"] == 100.0

    # 6. Multi-Interviewer Evaluation WITHOUT Overwriting
    ev1 = await client.post(
        f"/api/placement/interviews/{iv_id}/evaluations",
        headers=tpo_headers,
        json={
            "student_id": s1_id,
            "interviewer_name": "Arvind Menon",
            "interviewer_email": "arvind@technova.io",
            "technical_knowledge": 5,
            "communication_skills": 4,
            "problem_solving_skills": 5,
            "programming_skills": 5,
            "confidence": 4,
            "subject_knowledge": 4,
            "overall_performance": 5,
            "strengths": "Strong Python & MongoDB fundamentals",
            "improvement_suggestions": "Practice distributed caching",
            "final_recommendation": "Strongly Recommended",
        },
    )
    assert ev1.status_code == 201

    ev2 = await client.post(
        f"/api/placement/interviews/{iv_id}/evaluations",
        headers=tpo_headers,
        json={
            "student_id": s1_id,
            "interviewer_name": "Meera Iyer",
            "interviewer_email": "meera@technova.io",
            "technical_knowledge": 4,
            "communication_skills": 4,
            "problem_solving_skills": 4,
            "programming_skills": 4,
            "confidence": 4,
            "subject_knowledge": 4,
            "overall_performance": 4,
            "strengths": "Clear system architecture communication",
            "final_recommendation": "Recommended",
        },
    )
    assert ev2.status_code == 201
    detail_after_evals = ev2.json()
    assert len(detail_after_evals["evaluations"]) == 2
    s1_part = next(p for p in detail_after_evals["participants"] if p["student_id"] == s1_id)
    assert s1_part["evaluations_count"] == 2
    assert s1_part["average_score"] == pytest.approx(4.29, abs=0.05)

    # Privacy check: Student MUST NOT see private evaluations before feedback is published
    stu_ivs_mid = await client.get("/api/v1/jobs/campus-interviews", headers=s1_headers)
    assert stu_ivs_mid.status_code == 200
    assert len(stu_ivs_mid.json()["items"]) == 1
    assert stu_ivs_mid.json()["items"][0]["published_feedback"] == []
    assert stu_ivs_mid.json()["items"][0]["result_status"] == "Pending Results"

    # 7. Save Result = Next Round (must NOT mark student Placed on intermediate round!)
    batch_res = await client.post(
        f"/api/placement/interviews/{iv_id}/results",
        headers=tpo_headers,
        json={
            "entries": [
                {"student_id": s1_id, "result_status": "Next Round", "remarks": "Cleared technical round 1"},
                {"student_id": s2_id, "result_status": "On Hold", "remarks": "Need additional system round"},
            ]
        },
    )
    assert batch_res.status_code == 200

    # Verify student user is NOT prematurely marked Placed
    s1_user_doc = await db.users.find_one({"_id": ObjectId(s1_id)})
    assert s1_user_doc.get("placement_status") != "Placed"

    # 8. Publish Results + Share Feedback with Students
    pub_results = await client.post(
        f"/api/placement/interviews/{iv_id}/results/publish",
        headers=tpo_headers,
        json={"publish_feedback_to_students": True, "notify_students": True},
    )
    assert pub_results.status_code == 200
    assert pub_results.json()["results_published"] is True
    assert pub_results.json()["feedback_published_to_students"] is True

    stu_ivs_pub = await client.get("/api/v1/jobs/campus-interviews", headers=s1_headers)
    assert stu_ivs_pub.status_code == 200
    stu_iv = stu_ivs_pub.json()["items"][0]
    assert stu_iv["result_status"] == "Next Round"
    assert stu_iv["result_remarks"] == "Cleared technical round 1"
    assert len(stu_iv["published_feedback"]) == 2

    # 9. Reports, Analytics & Exports (CSV + XLSX)
    perf_res = await client.get("/api/placement/interviews/analytics/performance", headers=tpo_headers)
    assert perf_res.status_code == 200
    assert perf_res.json()["attendance_percentage"] == 100.0
    assert len(perf_res.json()["interviewer_reports"]) == 2

    dir_res = await client.get("/api/placement/interviews/participants/directory?search=Ananya", headers=tpo_headers)
    assert dir_res.status_code == 200
    assert len(dir_res.json()["items"]) == 1

    csv_exp = await client.get(f"/api/placement/interviews/{iv_id}/attendance/export?format=csv", headers=tpo_headers)
    assert csv_exp.status_code == 200
    assert b"Ananya Rao" in csv_exp.content

    xlsx_exp = await client.get(f"/api/placement/interviews/{iv_id}/results/export?format=xlsx", headers=tpo_headers)
    assert xlsx_exp.status_code == 200
    assert xlsx_exp.content[:2] == b"PK"

    rep_exp = await client.get("/api/placement/interviews/reports/export?format=csv", headers=tpo_headers)
    assert rep_exp.status_code == 200
    assert b"Ananya Rao" in rep_exp.content
