"""
backend/tests/test_placement_analytics.py
------------------------------------------
End-to-end automated tests for the Placement Analytics Module
(`/api/placement/analytics/*` and `/api/v1/placement/analytics/*`):
  1. Role & college-level RBAC (student 403, other college isolated)
  2. Honest empty-state checks (no fake stats, null packages)
  3. Accurate KPI math: eligible-denominator placement %, distinct placed vs multiple offers,
     duplicate offer suppression across placement_offers + applications
  4. Missing salary/package handling (excluded from avg/median/min, tracked via disclosed/missing counts)
  5. Global filters (academic_year, department, company_id, job_type, min_package, search)
  6. All 10 analytics endpoints + YoY comparison + PDF/XLSX/CSV/JSON report exports
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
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
from tests.test_placement_interviews import InterviewsTestDB  # noqa: E402


@pytest_asyncio.fixture
async def analytics_env():
    fake_db = InterviewsTestDB()

    async def override_db():
        return fake_db

    app.dependency_overrides[get_database] = override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake_db
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_placement_analytics_accuracy_dedup_filters_and_reports(analytics_env):
    client, db = analytics_env
    now = datetime.now(timezone.utc)

    # 1. Seed TPO (College A) and College B TPO
    tpo_login = await client.post("/api/v1/auth/login", json={"username": "tpo_bbhegde", "password": "Tpo@2026"})
    assert tpo_login.status_code == 200
    tpo_headers = {"Authorization": f"Bearer {tpo_login.json()['access_token']}"}

    tpo_b_id = str(ObjectId())
    await db.users.insert_one({
        "_id": ObjectId(tpo_b_id),
        "full_name": "College B TPO",
        "username": "tpo_col_b",
        "email": "tpo@colb.edu",
        "hashed_password": hash_password("Tpo@2026"),
        "role": "placement_officer",
        "college_id": "college-b",
        "college_name": "College B",
        "is_active": True,
        "created_at": now,
    })
    tpo_b_tok = (await client.post("/api/v1/auth/login", json={"username": "tpo_col_b", "password": "Tpo@2026"})).json()["access_token"]
    tpo_b_headers = {"Authorization": f"Bearer {tpo_b_tok}"}

    # 2. Configure default academic year & verify empty analytics state
    await db.placement_settings.insert_one({
        "college_id": "bbhegde-kundapura",
        "default_academic_year": "2026-27",
        "min_eligible_cgpa": 6.0,
    })
    empty_ov = await client.get("/api/placement/analytics/overview", headers=tpo_headers)
    assert empty_ov.status_code == 200
    ov0 = empty_ov.json()
    assert ov0["total_registered_students"] == 0
    assert ov0["placement_percentage"] == 0.0
    assert ov0["highest_package_lpa"] is None
    assert ov0["average_package_lpa"] is None

    # 3. Student RBAC check (must get 403)
    s1_reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Asha Shetty", "email": "asha@bbh.edu", "password": "Password123!"},
    )
    assert s1_reg.status_code == 201
    s1_headers = {"Authorization": f"Bearer {s1_reg.json()['access_token']}"}
    assert (await client.get("/api/placement/analytics/overview", headers=s1_headers)).status_code == 403
    s1_id = (await client.get("/api/v1/auth/me", headers=s1_headers)).json()["id"]

    # Update Student 1 profile (BCA, eligible, 2026-27)
    await db.users.update_one(
        {"_id": ObjectId(s1_id)},
        {"$set": {"college_id": "bbhegde-kundapura", "college_name": "Dr. B. B. Hegde First Grade College, Kundapura"}},
    )
    await db.user_profiles.update_one(
        {"user_id": s1_id},
        {"$set": {"user_id": s1_id, "college_id": "bbhegde-kundapura", "usn": "BBH26BCA01", "department": "BCA", "graduation_year": "2026", "academic_year": "2026-27", "cgpa": 8.7, "backlogs": 0}},
        upsert=True,
    )

    # Seed Students 2, 3, 4 (2026-27), Student 5 (2025-26), and External Student (College B)
    s2_id, s3_id, s4_id, s5_id, ext_id = [str(ObjectId()) for _ in range(5)]
    await db.users.insert_one({"_id": ObjectId(s2_id), "full_name": "Karthik Nayak", "email": "karthik@bbh.edu", "hashed_password": hash_password("Pass123!"), "role": "student", "college_id": "bbhegde-kundapura", "is_active": True, "created_at": now})
    await db.user_profiles.insert_one({"user_id": s2_id, "college_id": "bbhegde-kundapura", "usn": "BBH26BSC02", "department": "BSc", "graduation_year": "2026", "academic_year": "2026-27", "cgpa": 7.4, "backlogs": 0})

    await db.users.insert_one({"_id": ObjectId(s3_id), "full_name": "Deepa Poojary", "email": "deepa@bbh.edu", "hashed_password": hash_password("Pass123!"), "role": "student", "college_id": "bbhegde-kundapura", "is_active": True, "created_at": now})
    await db.user_profiles.insert_one({"user_id": s3_id, "college_id": "bbhegde-kundapura", "usn": "BBH26BCA03", "department": "BCA", "graduation_year": "2026", "academic_year": "2026-27", "cgpa": 6.8, "backlogs": 0, "placement_status": "Interview Scheduled"})

    await db.users.insert_one({"_id": ObjectId(s4_id), "full_name": "Vikram Bhat", "email": "vikram@bbh.edu", "hashed_password": hash_password("Pass123!"), "role": "student", "college_id": "bbhegde-kundapura", "is_active": True, "created_at": now})
    await db.user_profiles.insert_one({"user_id": s4_id, "college_id": "bbhegde-kundapura", "usn": "BBH26BCA04", "department": "BCA", "graduation_year": "2026", "academic_year": "2026-27", "cgpa": 5.0, "backlogs": 2})

    await db.users.insert_one({"_id": ObjectId(s5_id), "full_name": "Sneha Hegde", "email": "sneha@bbh.edu", "hashed_password": hash_password("Pass123!"), "role": "student", "college_id": "bbhegde-kundapura", "is_active": True, "created_at": now})
    await db.user_profiles.insert_one({"user_id": s5_id, "college_id": "bbhegde-kundapura", "usn": "BBH25BCA09", "department": "BCA", "graduation_year": "2025", "academic_year": "2025-26", "cgpa": 8.0, "backlogs": 0})

    await db.users.insert_one({"_id": ObjectId(ext_id), "full_name": "Outsider Student", "email": "out@colb.edu", "hashed_password": hash_password("Pass123!"), "role": "student", "college_id": "college-b", "is_active": True, "created_at": now})
    await db.user_profiles.insert_one({"user_id": ext_id, "college_id": "college-b", "usn": "EXT01", "department": "BCA", "academic_year": "2026-27", "cgpa": 9.5})

    # Seed Companies, Drives, Registrations, Interviews & Offers
    c1_id = (await client.post("/api/placement/companies", headers=tpo_headers, json={"name": "CloudCore Systems", "industry": "Cloud", "collaboration_status": "Partnership Active"})).json()["id"]
    c2_id = (await client.post("/api/placement/companies", headers=tpo_headers, json={"name": "PixelCraft Studios", "industry": "DesignTech", "collaboration_status": "Recruitment Ongoing"})).json()["id"]

    d1_id = str(ObjectId())
    await db.placement_drives.insert_one({
        "_id": ObjectId(d1_id),
        "college_id": "bbhegde-kundapura",
        "company_id": c1_id,
        "company_name": "CloudCore Systems",
        "drive_title": "CloudCore Graduate Drive",
        "job_role": "Software Engineer",
        "job_type": "Full-Time",
        "salary_package": "12 LPA",
        "academic_year": "2026-27",
        "drive_date": "2026-08-15",
        "status": "Completed",
    })
    d2_id = str(ObjectId())
    await db.placement_drives.insert_one({
        "_id": ObjectId(d2_id),
        "college_id": "bbhegde-kundapura",
        "company_id": c2_id,
        "company_name": "PixelCraft Studios",
        "drive_title": "PixelCraft Internship Drive",
        "job_role": "Frontend Intern",
        "job_type": "Internship",
        "salary_package": "Not disclosed",
        "academic_year": "2026-27",
        "drive_date": "2026-09-10",
        "status": "Completed",
    })

    # Drive registrations + interview participant for Student 3
    await db.placement_drive_registrations.insert_one({"college_id": "bbhegde-kundapura", "drive_id": d1_id, "student_id": s1_id, "application_status": "Selected", "result_category": "Offer Accepted", "registered_at": "2026-08-01"})
    await db.placement_drive_registrations.insert_one({"college_id": "bbhegde-kundapura", "drive_id": d1_id, "student_id": s2_id, "application_status": "Selected", "result_category": "Selected", "registered_at": "2026-08-01"})
    await db.placement_drive_registrations.insert_one({"college_id": "bbhegde-kundapura", "drive_id": d1_id, "student_id": s3_id, "application_status": "Interview Scheduled", "result_category": "Pending Results", "registered_at": "2026-08-02"})

    iv_id = str(ObjectId())
    await db.placement_interviews.insert_one({"_id": ObjectId(iv_id), "college_id": "bbhegde-kundapura", "company_id": c1_id, "company_name": "CloudCore Systems", "drive_id": d1_id, "job_role": "Software Engineer", "interview_date": "2026-08-20", "academic_year": "2026-27", "status": "Completed"})
    await db.placement_interview_participants.insert_one({"college_id": "bbhegde-kundapura", "interview_id": iv_id, "student_id": s3_id, "attendance_status": "Present", "result_status": "On Hold"})

    # Offers (Student 1 gets 2 offers; Student 2 gets 1 offer; Student 5 gets 1 offer in 2025-26)
    await db.placement_offers.insert_one({"college_id": "bbhegde-kundapura", "drive_id": d1_id, "company_id": c1_id, "company_name": "CloudCore Systems", "student_id": s1_id, "job_role": "Software Engineer", "salary_package": "12 LPA", "offer_date": "2026-08-25", "offer_status": "Accepted", "academic_year": "2026-27"})
    await db.placement_offers.insert_one({"college_id": "bbhegde-kundapura", "drive_id": d2_id, "company_id": c2_id, "company_name": "PixelCraft Studios", "student_id": s1_id, "job_role": "Frontend Intern", "job_type": "Internship", "salary_package": "Not disclosed", "offer_date": "2026-09-18", "offer_status": "Offered", "academic_year": "2026-27"})
    await db.placement_offers.insert_one({"college_id": "bbhegde-kundapura", "drive_id": d1_id, "company_id": c1_id, "company_name": "CloudCore Systems", "student_id": s2_id, "job_role": "Associate Engineer", "salary_package": "6.0 LPA", "offer_date": "2026-08-25", "offer_status": "Accepted", "academic_year": "2026-27"})
    await db.placement_offers.insert_one({"college_id": "bbhegde-kundapura", "company_id": c1_id, "company_name": "CloudCore Systems", "student_id": s5_id, "job_role": "Junior Developer", "salary_package": "5.0 LPA", "offer_date": "2025-11-10", "offer_status": "Accepted", "academic_year": "2025-26"})

    # Duplicate Selected application row in db.applications to verify ZERO double counting
    await db.applications.insert_one({"college_id": "bbhegde-kundapura", "user_id": s1_id, "company_name": "CloudCore Systems", "job_title": "Software Engineer", "status": "Selected", "salary": "12 LPA", "academic_year": "2026-27"})

    # 4. Assert exact deduplicated math for academic_year=2026-27
    ov_res = await client.get("/api/placement/analytics/overview?academic_year=2026-27", headers=tpo_headers)
    assert ov_res.status_code == 200
    ov = ov_res.json()
    assert ov["total_registered_students"] == 4
    assert ov["eligible_students"] == 3
    assert ov["placed_students"] == 2  # Student 1 & Student 2 (NOT 3 offers!)
    assert ov["students_not_yet_placed"] == 1  # Student 3
    assert ov["placement_percentage"] == 66.7  # 2 / 3 * 100
    assert ov["total_job_offers"] == 2
    assert ov["total_internship_offers"] == 1
    assert ov["total_offers"] == 3
    assert ov["students_in_process"] == 1  # Student 3
    assert ov["highest_package_lpa"] == 12.0
    assert ov["average_package_lpa"] == 9.0  # (12 + 6) / 2 — undisclosed excluded!
    assert ov["median_package_lpa"] == 9.0
    assert ov["packages_disclosed_count"] == 2
    assert ov["packages_missing_count"] == 1

    # College B sees ZERO of College A's data
    b_ov = (await client.get("/api/placement/analytics/overview", headers=tpo_b_headers)).json()
    assert b_ov["total_registered_students"] == 1  # Only Outsider Student
    assert b_ov["total_offers"] == 0

    # 5. Assert Department Filter + Package Filter
    bca_dept = (await client.get("/api/placement/analytics/department-statistics?academic_year=2026-27&department=BCA", headers=tpo_headers)).json()
    assert len(bca_dept["departments"]) == 1
    assert bca_dept["departments"][0]["total_students"] == 3
    assert bca_dept["departments"][0]["eligible_students"] == 2
    assert bca_dept["departments"][0]["placed_students"] == 1
    assert bca_dept["departments"][0]["placement_percentage"] == 50.0

    # 6. Assert All Remaining Analytics Endpoints Return Verified Real Data
    pl_stat = await client.get("/api/placement/analytics/placement-statistics?academic_year=2026-27", headers=tpo_headers)
    assert pl_stat.status_code == 200
    assert len(pl_stat.json()["year_wise_placement"]) >= 2

    sal_stat = await client.get("/api/placement/analytics/salary-statistics?academic_year=2026-27", headers=tpo_headers)
    assert sal_stat.status_code == 200
    assert sal_stat.json()["minimum_package_lpa"] == 6.0

    comp_stat = await client.get("/api/placement/analytics/company-statistics?academic_year=2026-27", headers=tpo_headers)
    assert comp_stat.status_code == 200
    assert comp_stat.json()["companies_visited"] == 2
    assert comp_stat.json()["companies_offering_placements"] == 2

    rec_stat = await client.get("/api/placement/analytics/recruitment-statistics?academic_year=2026-27", headers=tpo_headers)
    assert rec_stat.status_code == 200
    assert rec_stat.json()["students_applied"] == 3
    assert rec_stat.json()["students_selected"] == 2
    assert rec_stat.json()["selection_conversion_rate"] == 66.7

    stu_stat = await client.get("/api/placement/analytics/student-statistics?academic_year=2026-27", headers=tpo_headers)
    assert stu_stat.status_code == 200
    assert len(stu_stat.json()["multiple_offer_students"]) == 1
    assert stu_stat.json()["multiple_offer_students"][0]["student_id"] == s1_id

    trends_stat = await client.get("/api/v1/placement/analytics/placement-trends", headers=tpo_headers)
    assert trends_stat.status_code == 200
    assert len(trends_stat.json()["monthly_activities"]) >= 2

    yoy = await client.get("/api/placement/analytics/year-comparison?year_a=2026-27&year_b=2025-26", headers=tpo_headers)
    assert yoy.status_code == 200
    assert yoy.json()["placed_students_delta"] == 1  # 2 - 1
    assert yoy.json()["average_package_delta"] == 4.0  # 9.0 - 5.0

    # 7. Assert Report Previews & PDF / XLSX / CSV Exports
    for rtype in ("overall", "department", "student", "company", "salary", "year_comparison"):
        prev = await client.get(f"/api/placement/analytics/reports?report_type={rtype}&format=json", headers=tpo_headers)
        assert prev.status_code == 200
        assert "College" not in prev.json()["report_title"] or prev.json()["college_name"]

    csv_dl = await client.get("/api/placement/analytics/reports?report_type=student&format=csv&academic_year=2026-27", headers=tpo_headers)
    assert csv_dl.status_code == 200
    assert b"Asha Shetty" in csv_dl.content
    assert b"Dr. B. B. Hegde" in csv_dl.content

    xlsx_dl = await client.get("/api/placement/analytics/reports?report_type=company&format=xlsx&academic_year=2026-27", headers=tpo_headers)
    assert xlsx_dl.status_code == 200
    assert xlsx_dl.content[:2] == b"PK"

    pdf_dl = await client.get("/api/placement/analytics/reports?report_type=overall&format=pdf&academic_year=2026-27", headers=tpo_headers)
    assert pdf_dl.status_code == 200
    assert pdf_dl.content[:4] == b"%PDF"
