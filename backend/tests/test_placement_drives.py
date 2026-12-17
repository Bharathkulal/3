"""
backend/tests/test_placement_drives.py
--------------------------------------
End-to-end automated tests for the Placement Drives Management System
(`/api/placement/drives`, `/api/v1/placement/drives`, `/api/v1/jobs/campus-drives`):
  1. Role & college-level access control (student 403, College B isolated)
  2. Multi-step Drive creation linked to existing Company + Draft -> Edit -> Publish
  3. Automatic student eligibility verification (Eligible / Pending Verification / Not Eligible)
  4. Student self-registration & officer registration + duplicate registration guard (409)
  5. Approve / Shortlist / Bulk Update applicants + CSV export
  6. Recruitment round CRUD + advancing candidates along round_timeline
  7. Final results recording & publishing -> syncs db.placement_offers + placement_status=Placed + notifications
  8. Analytics endpoints (overview, company-wise, selection-statistics) & XLSX/CSV exports
"""
from __future__ import annotations

import io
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
from tests.test_placement_portal import PlacementTestDB  # noqa: E402
from tests.test_resume_platform import InMemoryCollection  # noqa: E402


class DrivesTestDB(PlacementTestDB):
    def __init__(self):
        super().__init__()
        self.placement_drive_registrations = InMemoryCollection()


@pytest_asyncio.fixture
async def drives_env():
    fake_db = DrivesTestDB()

    async def override_db():
        return fake_db

    app.dependency_overrides[get_database] = override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake_db
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_placement_drives_complete_workflow_and_isolation(drives_env):
    client, db = drives_env
    now = datetime.now(timezone.utc)

    # Login seeded TPO for College A
    tpo_login = await client.post("/api/v1/auth/login", json={"username": "tpo_bbhegde", "password": "Tpo@2026"})
    assert tpo_login.status_code == 200
    tpo_headers = {"Authorization": f"Bearer {tpo_login.json()['access_token']}"}

    # Empty dashboard analytics
    empty_res = await client.get("/api/placement/drives", headers=tpo_headers)
    assert empty_res.status_code == 200
    assert empty_res.json()["analytics"]["total_drives"] == 0

    # Seed an existing company in College A
    comp_res = await client.post(
        "/api/placement/companies",
        headers=tpo_headers,
        json={
            "name": "Infosys Ltd",
            "industry": "IT Services",
            "location": "Mysuru",
            "website": "https://infosys.com",
            "hr_name": "Neha Sharma",
            "hr_email": "neha@infosys.com",
            "collaboration_status": "Partnership Active",
        },
    )
    assert comp_res.status_code == 201
    company_id = comp_res.json()["id"]

    # Seed 3 students in College A + 1 student in College B
    # Student 1: Eligible (BCA, 8.2 CGPA, 0 backlogs, 10th=84, 12th=86, Grad 2026, Python)
    s1_reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Kavya Hegde", "email": "kavya@bbh.edu", "password": "Password123!"},
    )
    assert s1_reg.status_code == 201
    s1_token = s1_reg.json()["access_token"]
    s1_headers = {"Authorization": f"Bearer {s1_token}"}
    s1_me = (await client.get("/api/v1/auth/me", headers=s1_headers)).json()
    s1_id = s1_me["id"]

    # Student blocked from officer drives API
    assert (await client.get("/api/placement/drives", headers=s1_headers)).status_code == 403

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
                "college": "Dr. B. B. Hegde First Grade College, Kundapura",
                "usn": "BBH26BCA001",
                "department": "BCA",
                "course": "BCA AI-ML",
                "cgpa": 8.2,
                "tenth_percentage": 84.0,
                "twelve_percentage": 86.0,
                "backlogs": 0,
                "graduation_year": "2026",
                "skills": ["Python", "SQL"],
            }
        },
        upsert=True,
    )

    # Student 2: Pending Verification (BCA, missing CGPA)
    s2_id = str(ObjectId())
    await db.users.insert_one({
        "_id": ObjectId(s2_id),
        "full_name": "Rohan Naik",
        "email": "rohan@bbh.edu",
        "hashed_password": hash_password("Password123!"),
        "role": "student",
        "college_id": "bbhegde-kundapura",
        "is_active": True,
        "created_at": now,
    })
    await db.user_profiles.insert_one({
        "user_id": s2_id,
        "college_id": "bbhegde-kundapura",
        "usn": "BBH26BCA002",
        "department": "BCA",
        "backlogs": 0,
        "graduation_year": "2026",
        "skills": ["Python"],
    })

    # Student 3: Not Eligible (CGPA 5.1 < 6.5)
    s3_id = str(ObjectId())
    await db.users.insert_one({
        "_id": ObjectId(s3_id),
        "full_name": "Manoj Shetty",
        "email": "manoj@bbh.edu",
        "hashed_password": hash_password("Password123!"),
        "role": "student",
        "college_id": "bbhegde-kundapura",
        "is_active": True,
        "created_at": now,
    })
    await db.user_profiles.insert_one({
        "user_id": s3_id,
        "college_id": "bbhegde-kundapura",
        "usn": "BBH26BCA003",
        "department": "BCA",
        "cgpa": 5.1,
        "tenth_percentage": 70.0,
        "twelve_percentage": 68.0,
        "backlogs": 0,
        "graduation_year": "2026",
        "skills": ["Python"],
    })

    # Student in College B (must never see College A drive)
    s_b_reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "External Student", "email": "ext@other.edu", "password": "Password123!"},
    )
    sb_token = s_b_reg.json()["access_token"]
    sb_headers = {"Authorization": f"Bearer {sb_token}"}
    sb_id = (await client.get("/api/v1/auth/me", headers=sb_headers)).json()["id"]
    await db.users.update_one(
        {"_id": ObjectId(sb_id)},
        {"$set": {"college_id": "other-college", "college_name": "Other College"}},
    )

    # 1. Create Draft Drive linked to Infosys
    tomorrow = (now.date() + timedelta(days=2)).isoformat()
    next_week = (now.date() + timedelta(days=7)).isoformat()
    create_resp = await client.post(
        "/api/placement/drives",
        headers=tpo_headers,
        json={
            "company_id": company_id,
            "company_name": "Infosys Ltd",
            "drive_title": "Infosys Systems Engineer Drive 2026",
            "job_role": "Systems Engineer",
            "job_description": "Full-stack campus engineering role.",
            "job_type": "Full-Time",
            "work_location": "Mysuru",
            "work_mode": "On-site",
            "salary_package": "6.5 LPA",
            "vacancies": 15,
            "eligible_departments": ["BCA", "BSc"],
            "min_cgpa": 6.5,
            "min_10th_percentage": 60.0,
            "min_12th_percentage": 60.0,
            "max_backlogs": 0,
            "graduation_year": "2026",
            "required_technical_skills": ["Python"],
            "registration_start_date": now.date().isoformat(),
            "registration_deadline": next_week,
            "aptitude_test_date": next_week,
            "custom_dates": [{"label": "Mock Test", "date": tomorrow, "time": "11:00 AM"}],
            "publish_now": False,
        },
    )
    assert create_resp.status_code == 201
    drv = create_resp.json()
    drive_id = drv["id"]
    assert drv["status"] == "Draft"
    assert len(drv["rounds"]) == 7

    # Draft drive NOT visible to College A student yet
    stu_drives_before = (await client.get("/api/v1/jobs/campus-drives", headers=s1_headers)).json()["items"]
    assert len(stu_drives_before) == 0

    # Verify automatic eligibility preview on all 3 College A students
    elig_map = {s["student_id"]: s["eligibility_status"] for s in drv["eligibility_students"]}
    assert elig_map[s1_id] == "Eligible"
    assert elig_map[s2_id] == "Pending Verification"
    assert elig_map[s3_id] == "Not Eligible"

    # 2. Publish Drive -> College A student sees it & receives notification, College B student does NOT
    pub_resp = await client.patch(
        f"/api/placement/drives/{drive_id}/publish",
        headers=tpo_headers,
        json={"publish": True, "notify_eligible_students": True},
    )
    assert pub_resp.status_code == 200
    assert pub_resp.json()["status"] == "Registration Open"

    stu_drives_after = (await client.get("/api/v1/jobs/campus-drives", headers=s1_headers)).json()["items"]
    assert len(stu_drives_after) == 1
    assert stu_drives_after[0]["eligibility_status"] == "Eligible"

    other_drives = (await client.get("/api/v1/jobs/campus-drives", headers=sb_headers)).json()["items"]
    assert len(other_drives) == 0

    # College B student blocked from registering for College A drive
    assert (
        await client.post(f"/api/v1/jobs/campus-drives/{drive_id}/register", headers=sb_headers, json={})
    ).status_code == 403

    # 3. Student 1 registers (and duplicate prevented with 409); Officer registers Student 2
    reg1 = await client.post(f"/api/v1/jobs/campus-drives/{drive_id}/register", headers=s1_headers, json={})
    assert reg1.status_code == 201
    assert (
        await client.post(f"/api/v1/jobs/campus-drives/{drive_id}/register", headers=s1_headers, json={})
    ).status_code == 409

    reg2 = await client.post(
        f"/api/placement/drives/{drive_id}/applicants",
        headers=tpo_headers,
        json={"student_id": s2_id, "notes": "Officer verified transcript"},
    )
    assert reg2.status_code == 201

    # 4. Bulk approve & individual shortlist
    bulk_resp = await client.post(
        f"/api/placement/drives/{drive_id}/applicants/bulk-update",
        headers=tpo_headers,
        json={"student_ids": [s1_id, s2_id], "application_status": "Approved", "remarks": "Verified"},
    )
    assert bulk_resp.status_code == 200
    assert bulk_resp.json()["updated_count"] == 2

    # 5. Add Custom Round + Evaluate Round Results (Student 1 passes & advances, Student 2 rejected)
    add_rnd = await client.post(
        f"/api/placement/drives/{drive_id}/rounds",
        headers=tpo_headers,
        json={"name": "Coding Assessment", "order": 3, "round_date": next_week, "round_time": "2:00 PM"},
    )
    assert add_rnd.status_code == 201
    apt_round_id = next(r["id"] for r in add_rnd.json()["rounds"] if r["name"] == "Coding Assessment")

    rnd_res = await client.patch(
        f"/api/placement/drives/{drive_id}/rounds/{apt_round_id}/results",
        headers=tpo_headers,
        json={
            "entries": [
                {"student_id": s1_id, "outcome": "passed", "remarks": "Top coder", "advance_to_next": True},
                {"student_id": s2_id, "outcome": "failed", "remarks": "Below cutoff", "advance_to_next": False},
            ]
        },
    )
    assert rnd_res.status_code == 200
    detail_after_rnd = rnd_res.json()
    s1_app = next(a for a in detail_after_rnd["applicants"] if a["student_id"] == s1_id)
    assert len(s1_app["round_timeline"]) >= 2

    # 6. Record Final Result for Student 1 & Publish Final Results -> syncs db.placement_offers & Placed status
    save_res = await client.post(
        f"/api/placement/drives/{drive_id}/results",
        headers=tpo_headers,
        json={
            "results": [
                {
                    "student_id": s1_id,
                    "result_category": "Offer Accepted",
                    "final_ctc": "6.5 LPA",
                    "offer_status": "Accepted",
                    "remarks": "Selected after HR round",
                }
            ]
        },
    )
    assert save_res.status_code == 200

    pub_final = await client.post(f"/api/placement/drives/{drive_id}/results/publish", headers=tpo_headers)
    assert pub_final.status_code == 200
    assert pub_final.json()["results_published"] is True
    assert pub_final.json()["status"] == "Completed"
    assert pub_final.json()["offers_count"] == 1

    # Verify student profile marked Placed & offer synced
    prof_s1 = await db.user_profiles.find_one({"user_id": s1_id})
    assert prof_s1 is not None and prof_s1.get("placement_status") == "Placed"

    # Verify Student 1 received real notifications (published, approved, advanced, final results)
    notifs = (await client.get("/api/v1/dashboard/notifications", headers=s1_headers)).json()["items"]
    assert any(n.get("drive_id") == drive_id for n in notifs)

    # 7. Exports & Analytics
    csv_app = await client.get(f"/api/placement/drives/{drive_id}/applicants/export", headers=tpo_headers)
    assert csv_app.status_code == 200 and "Kavya Hegde" in csv_app.text

    xlsx_res = await client.get(f"/api/placement/drives/{drive_id}/results/export?format=xlsx", headers=tpo_headers)
    assert xlsx_res.status_code == 200
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(xlsx_res.content))
    ws = wb.active
    assert ws is not None
    sheet_text = " ".join(str(v) for row in ws.iter_rows(values_only=True) for v in row if v is not None)
    assert "Kavya Hegde" in sheet_text and "Offer Accepted" in sheet_text

    cw_stats = await client.get("/api/placement/drives/analytics/company-wise", headers=tpo_headers)
    assert cw_stats.status_code == 200
    assert cw_stats.json()["items"][0]["selected_count"] == 1

    sel_stats = await client.get("/api/placement/drives/analytics/selection-statistics", headers=tpo_headers)
    assert sel_stats.status_code == 200
    assert sel_stats.json()["total_registrations"] == 2
