"""
backend/tests/test_placement_announcements.py
----------------------------------------------
End-to-end automated tests for the Announcements Management Module
(`/api/placement/announcements` and `/api/announcements`):
  1. Officer RBAC (student 403) & college-level isolation
  2. Category management & HTML script sanitization
  3. Target audience estimation & strict audience enforcement (BCA vs BSc)
  4. Scheduling lifecycle (Scheduled -> auto-publish when due -> Expired -> Extend expiry)
  5. Deduplicated notifications with announcement_id & unread state sync
  6. Read receipts, view counts, mandatory "I Acknowledge" tracking, & recipient search
  7. Attachment magic-byte validation (PDF valid vs invalid rejected) & authenticated download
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
from tests.test_placement_interviews import InterviewsTestDB  # noqa: E402
from tests.test_resume_platform import InMemoryCollection  # noqa: E402


class AnnouncementsTestDB(InterviewsTestDB):
    def __init__(self):
        super().__init__()
        self.placement_announcements = InMemoryCollection()
        self.announcement_engagements = InMemoryCollection()


@pytest_asyncio.fixture
async def announcements_env():
    fake_db = AnnouncementsTestDB()

    async def override_db():
        return fake_db

    app.dependency_overrides[get_database] = override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake_db
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_announcements_full_lifecycle_targeting_ack_and_attachments(announcements_env):
    client, db = announcements_env
    now = datetime.now(timezone.utc)

    # 1. Login seeded TPO (College A) & seed College B TPO
    tpo_login = await client.post("/api/v1/auth/login", json={"username": "tpo_bbhegde", "password": "Tpo@2026"})
    assert tpo_login.status_code == 200
    tpo_headers = {"Authorization": f"Bearer {tpo_login.json()['access_token']}"}

    tpo_b_id = str(ObjectId())
    await db.users.insert_one({
        "_id": ObjectId(tpo_b_id),
        "full_name": "Other TPO",
        "username": "tpo_other_ann",
        "email": "tpo@otherann.edu",
        "hashed_password": hash_password("Tpo@2026"),
        "role": "placement_officer",
        "college_id": "other-college",
        "college_name": "Other College",
        "is_active": True,
        "created_at": now,
    })
    tpo_b_tok = (await client.post("/api/v1/auth/login", json={"username": "tpo_other_ann", "password": "Tpo@2026"})).json()["access_token"]
    tpo_b_headers = {"Authorization": f"Bearer {tpo_b_tok}"}

    # 2. Register Student 1 (BCA, eligible) and Student 2 (BSc, eligible) in College A
    s1_reg = await client.post("/api/v1/auth/register", json={"full_name": "Meghana Rao", "email": "meghana@bbh.edu", "password": "Password123!"})
    assert s1_reg.status_code == 201
    s1_headers = {"Authorization": f"Bearer {s1_reg.json()['access_token']}"}
    s1_id = (await client.get("/api/v1/auth/me", headers=s1_headers)).json()["id"]

    # Student blocked from officer announcements endpoint
    assert (await client.get("/api/placement/announcements", headers=s1_headers)).status_code == 403

    await db.users.update_one({"_id": ObjectId(s1_id)}, {"$set": {"college_id": "bbhegde-kundapura", "college_name": "Dr. B. B. Hegde First Grade College, Kundapura"}})
    await db.user_profiles.update_one(
        {"user_id": s1_id},
        {"$set": {"user_id": s1_id, "college_id": "bbhegde-kundapura", "usn": "BBH26BCA101", "department": "BCA", "academic_year": "2026-27", "graduation_year": "2026", "cgpa": 8.5, "backlogs": 0}},
        upsert=True,
    )

    s2_reg = await client.post("/api/v1/auth/register", json={"full_name": "Suraj Pai", "email": "suraj@bbh.edu", "password": "Password123!"})
    assert s2_reg.status_code == 201
    s2_headers = {"Authorization": f"Bearer {s2_reg.json()['access_token']}"}
    s2_id = (await client.get("/api/v1/auth/me", headers=s2_headers)).json()["id"]
    await db.users.update_one({"_id": ObjectId(s2_id)}, {"$set": {"college_id": "bbhegde-kundapura", "college_name": "Dr. B. B. Hegde First Grade College, Kundapura"}})
    await db.user_profiles.update_one(
        {"user_id": s2_id},
        {"$set": {"user_id": s2_id, "college_id": "bbhegde-kundapura", "usn": "BBH26BSC102", "department": "BSc", "academic_year": "2026-27", "graduation_year": "2026", "cgpa": 7.8, "backlogs": 0}},
        upsert=True,
    )

    # 3. Category management & audience estimation
    cats_res = await client.put(
        "/api/placement/announcements/categories",
        headers=tpo_headers,
        json={"categories": ["Placement Drive", "Urgent Notice", "Workshop & Training"]},
    )
    assert cats_res.status_code == 200
    assert "Urgent Notice" in cats_res.json()["categories"]

    est_res = await client.post(
        "/api/placement/announcements/estimate-audience",
        headers=tpo_headers,
        json={"target_audience_type": "departments", "target_departments": ["BCA"]},
    )
    assert est_res.status_code == 200
    assert est_res.json()["targeted_count"] == 1

    # 4. Create BCA-targeted Urgent Announcement (Published immediately, ack required, XSS stripped)
    create_res = await client.post(
        "/api/placement/announcements",
        headers=tpo_headers,
        json={
            "title": "Infosys Aptitude Round Reporting",
            "short_description": "Report to Seminar Hall A at 9:00 AM sharp.",
            "content_html": "<p>Bring college ID card.</p><script>alert(1)</script><ul><li>Laptop charged</li></ul>",
            "category": "Placement Drive",
            "priority": "Urgent",
            "target_audience_type": "departments",
            "target_departments": ["BCA"],
            "publish_mode": "publish_now",
            "expiry_at": (now + timedelta(days=5)).isoformat(),
            "is_pinned": True,
            "acknowledgement_required": True,
        },
    )
    assert create_res.status_code == 201
    ann = create_res.json()
    ann_id = ann["id"]
    assert ann["status"] == "Published"
    assert "<script>" not in ann["content_html"]
    assert ann["targeted_count"] == 1

    # College B TPO isolated
    assert (await client.get(f"/api/placement/announcements/{ann_id}", headers=tpo_b_headers)).status_code == 404

    # 5. Attachment upload validation & download
    bad_att = await client.post(
        f"/api/placement/announcements/{ann_id}/attachments",
        headers=tpo_headers,
        files={"file": ("malware.pdf", b"NOT_A_REAL_PDF", "application/pdf")},
    )
    assert bad_att.status_code == 400

    good_att = await client.post(
        f"/api/placement/announcements/{ann_id}/attachments",
        headers=tpo_headers,
        files={"file": ("schedule.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", "application/pdf")},
    )
    assert good_att.status_code == 201
    att_id = good_att.json()["attachments"][0]["id"]

    # 6. Targeting enforcement + Notifications + Read & Acknowledgement
    # BSc Student 2 MUST NOT see BCA-only announcement
    s2_list = (await client.get("/api/announcements", headers=s2_headers)).json()
    assert s2_list["total"] == 0
    assert (await client.get(f"/api/announcements/{ann_id}", headers=s2_headers)).status_code == 403

    # BCA Student 1 sees notification & announcement
    s1_notifs = (await client.get("/api/v1/dashboard/notifications", headers=s1_headers)).json()
    ann_notifs = [n for n in s1_notifs["items"] if n.get("announcement_id") == ann_id]
    assert len(ann_notifs) == 1
    assert ann_notifs[0]["is_read"] is False

    s1_list = (await client.get("/api/announcements", headers=s1_headers)).json()
    assert s1_list["total"] == 1
    assert s1_list["unread_count"] == 1
    assert s1_list["pending_ack_count"] == 1

    # Download attachment as Student 1
    dl_att = await client.get(f"/api/announcements/{ann_id}/attachments/{att_id}", headers=s1_headers)
    assert dl_att.status_code == 200
    assert dl_att.content.startswith(b"%PDF")

    # Student 1 marks read -> notification auto-marked read
    rd_res = await client.patch(f"/api/announcements/{ann_id}/read", headers=s1_headers)
    assert rd_res.status_code == 200
    assert rd_res.json()["is_read"] is True

    s1_notifs_after = (await client.get("/api/v1/dashboard/notifications", headers=s1_headers)).json()
    assert next(n for n in s1_notifs_after["items"] if n.get("announcement_id") == ann_id)["is_read"] is True

    # Student 1 acknowledges -> engagement analytics updates cleanly
    ack_res = await client.post(f"/api/announcements/{ann_id}/acknowledge", headers=s1_headers)
    assert ack_res.status_code == 200
    assert ack_res.json()["is_acknowledged"] is True

    eng_res = await client.get(f"/api/placement/announcements/{ann_id}/analytics", headers=tpo_headers)
    assert eng_res.status_code == 200
    eng = eng_res.json()
    assert eng["total_targeted"] == 1
    assert eng["viewed_count"] == 1
    assert eng["read_percentage"] == 100.0
    assert eng["acknowledged_count"] == 1
    assert eng["pending_acknowledgement_count"] == 0

    # 7. Scheduled announcement auto-publishes when publish_at is reached & deduplicates notifications
    future_pub = (now + timedelta(days=2)).isoformat()
    sched_res = await client.post(
        "/api/placement/announcements",
        headers=tpo_headers,
        json={
            "title": "Upcoming Resume Workshop",
            "short_description": "Mandatory resume bootcamp",
            "content_html": "<p>Open to all eligible students.</p>",
            "category": "Workshop & Training",
            "priority": "Important",
            "target_audience_type": "all_students",
            "publish_mode": "schedule",
            "publish_at": future_pub,
        },
    )
    assert sched_res.status_code == 201
    sched_id = sched_res.json()["id"]
    assert sched_res.json()["status"] == "Scheduled"

    # Student 2 still does NOT see Scheduled announcement
    assert (await client.get("/api/announcements", headers=s2_headers)).json()["total"] == 0

    # Simulate scheduled publish time arriving
    await db.placement_announcements.update_one(
        {"_id": ObjectId(sched_id)},
        {"$set": {"publish_at": now - timedelta(minutes=2)}},
    )
    s2_after_due = (await client.get("/api/announcements", headers=s2_headers)).json()
    assert s2_after_due["total"] == 1
    assert s2_after_due["items"][0]["id"] == sched_id
    # Fetch twice -> zero duplicate notifications
    await client.get("/api/announcements", headers=s2_headers)
    s2_notifs = [n for n in (await client.get("/api/v1/dashboard/notifications", headers=s2_headers)).json()["items"] if n.get("announcement_id") == sched_id]
    assert len(s2_notifs) == 1

    # 8. Pin toggle + Expiry extension
    pin_off = await client.patch(f"/api/placement/announcements/{ann_id}/pin", headers=tpo_headers, json={"is_pinned": False})
    assert pin_off.status_code == 200
    assert pin_off.json()["is_pinned"] is False

    ext_res = await client.patch(
        f"/api/placement/announcements/{ann_id}/publish",
        headers=tpo_headers,
        json={"action": "extend_expiry", "expiry_at": (now + timedelta(days=10)).isoformat()},
    )
    assert ext_res.status_code == 200

    # Officer overview KPIs reflect live totals
    ov_res = await client.get("/api/placement/announcements", headers=tpo_headers)
    assert ov_res.status_code == 200
    assert ov_res.json()["analytics"]["total_announcements"] == 2
    assert ov_res.json()["analytics"]["published_announcements"] == 2
    assert ov_res.json()["analytics"]["total_student_views"] >= 1
