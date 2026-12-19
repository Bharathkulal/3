"""
backend/tests/test_placement_settings.py
------------------------------------------
End-to-end automated tests for the Placement Settings & RBAC Module:
  1. Role-based authorization (Student blocked 403) & college-level isolation
  2. Overview & General settings, logo upload, reset-to-defaults, notifications, security policy, data retention & export
  3. Password policy enforcement on officer creation and password reset
  4. User & Role CRUD + Last Active Super Admin protection (cannot demote/deactivate)
  5. Dynamic Backend RBAC Enforcement:
     - Viewer can view analytics (`200`), blocked from exporting/creating/modifying (`403`)
     - Super Admin edits role permissions -> immediate backend enforcement on `/me/permissions` and protected endpoints
     - Restricting Super Admin permissions is rejected (`400`)
  6. Department CRUD + coordinator assignment + active toggle + real student counts
  7. Academic Year CRUD + setting current year syncs legacy `default_academic_year` & `min_eligible_cgpa`
  8. Security login activity (success + failed login) & immutable Audit Logs + CSV export (`PUT`/`DELETE` -> `405`)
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
from tests.test_placement_announcements import AnnouncementsTestDB  # noqa: E402
from tests.test_resume_platform import InMemoryCollection  # noqa: E402


class SettingsTestDB(AnnouncementsTestDB):
    def __init__(self):
        super().__init__()
        self.placement_roles = InMemoryCollection()
        self.placement_departments = InMemoryCollection()
        self.placement_academic_years = InMemoryCollection()
        self.placement_audit_logs = InMemoryCollection()
        self.placement_login_activity = InMemoryCollection()


@pytest_asyncio.fixture
async def settings_env():
    fake_db = SettingsTestDB()

    async def override_db():
        return fake_db

    app.dependency_overrides[get_database] = override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake_db
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_settings_rbac_users_depts_years_security_and_audit(settings_env):
    client, db = settings_env
    now = datetime.now(timezone.utc)

    # 1. Seeded Super Admin login + Student registration
    tpo_login = await client.post("/api/v1/auth/login", json={"username": "tpo_bbhegde", "password": "Tpo@2026"})
    assert tpo_login.status_code == 200
    tpo_headers = {"Authorization": f"Bearer {tpo_login.json()['access_token']}"}
    tpo_me = (await client.get("/api/v1/auth/me", headers=tpo_headers)).json()

    # Verify a failed login attempt is recorded cleanly without breaking login flow
    bad_login = await client.post("/api/v1/auth/login", json={"username": "tpo_bbhegde", "password": "WrongPassword1"})
    assert bad_login.status_code == 401

    s_reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Kiran Shetty", "email": "kiran.settings@bbh.edu", "password": "Password123!"},
    )
    assert s_reg.status_code == 201
    s_headers = {"Authorization": f"Bearer {s_reg.json()['access_token']}"}
    s_id = (await client.get("/api/v1/auth/me", headers=s_headers)).json()["id"]
    await db.user_profiles.update_one(
        {"user_id": s_id},
        {"$set": {
            "department": "BCA",
            "semester": "6",
            "cgpa": 8.4,
            "backlogs": 0,
            "college_id": tpo_me["college_id"],
            "college": tpo_me["college_name"],
        }},
    )

    # Student blocked from placement settings endpoints
    assert (await client.get("/api/placement/settings", headers=s_headers)).status_code == 403
    assert (await client.get("/api/placement/settings/users", headers=s_headers)).status_code == 403
    assert (await client.get("/api/placement/settings/audit-logs", headers=s_headers)).status_code == 403

    # 2. Settings overview (legacy fields + extended overview)
    ov_res = await client.get("/api/placement/settings", headers=tpo_headers)
    assert ov_res.status_code == 200
    ov = ov_res.json()
    assert ov["college_id"] == tpo_me["college_id"]
    assert ov["my_role"] == "Super Admin"
    assert "default_academic_year" in ov
    assert "min_eligible_cgpa" in ov
    assert ov["summary"]["total_admin_users"] >= 1

    # Combined PUT general + notifications + security + data retention
    upd_res = await client.put(
        "/api/placement/settings",
        headers=tpo_headers,
        json={
            "general": {
                "college_name": "BB Hegde First Grade College",
                "college_address": "Kundapura, Karnataka",
                "contact_email": "placements@bbhegde.edu",
                "contact_number": "+91 9876543210",
                "institution_website": "https://bbhegde.edu",
                "placement_department_info": "Career & Placement Cell",
                "current_academic_year": "2026-27",
                "graduation_batch": "2027",
            },
            "min_eligible_cgpa": 6.5,
            "max_backlogs": 1,
            "notifications": {
                "in_app_notifications": True,
                "email_notifications": True,
                "placement_drive_notifications": True,
                "interview_reminders": True,
                "announcement_notifications": True,
                "application_status_notifications": False,
            },
        },
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["college_name"] == "BB Hegde First Grade College"
    assert upd_res.json()["default_academic_year"] == "2026-27"
    assert upd_res.json()["min_eligible_cgpa"] == 6.5
    assert upd_res.json()["notifications"]["application_status_notifications"] is False

    # Upload college logo (minimal valid 1x1 PNG)
    tiny_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x00\x00"
        b"\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    logo_res = await client.post(
        "/api/placement/settings/logo",
        headers=tpo_headers,
        files={"file": ("logo.png", tiny_png, "image/png")},
    )
    assert logo_res.status_code == 200
    assert logo_res.json()["general"]["college_logo"] != ""

    # Reset general settings to defaults
    reset_res = await client.post("/api/placement/settings/general/reset", headers=tpo_headers)
    assert reset_res.status_code == 200
    assert reset_res.json()["general"]["college_logo"] == ""

    # Update security policy (require special char) & data retention
    sec_res = await client.put(
        "/api/placement/settings/security",
        headers=tpo_headers,
        json={
            "min_password_length": 8,
            "require_uppercase": True,
            "require_number": True,
            "require_special_char": True,
            "session_timeout_minutes": 180,
            "max_failed_login_attempts": 5,
            "lockout_minutes": 15,
            "optional_two_factor_auth": True,
            "track_login_activity": True,
        },
    )
    assert sec_res.status_code == 200
    assert sec_res.json()["security"]["require_special_char"] is True

    ret_res = await client.put(
        "/api/placement/settings/data-management",
        headers=tpo_headers,
        json={
            "audit_retention_days": 730,
            "student_archive_retention_years": 7,
            "backup_schedule_label": "Automated Daily Atlas Snapshot",
        },
    )
    assert ret_res.status_code == 200
    assert ret_res.json()["data_management"]["audit_retention_days"] == 730

    # 3. Last active Super Admin protection
    users_list = (await client.get("/api/placement/settings/users", headers=tpo_headers)).json()
    super_admin_id = users_list[0]["id"]
    assert users_list[0]["admin_role"] == "Super Admin"
    assert "hashed_password" not in users_list[0]

    demote_last = await client.put(
        f"/api/placement/settings/users/{super_admin_id}",
        headers=tpo_headers,
        json={"admin_role": "Viewer"},
    )
    assert demote_last.status_code == 400

    deactivate_last = await client.patch(
        f"/api/placement/settings/users/{super_admin_id}/toggle-active?is_active=false",
        headers=tpo_headers,
    )
    assert deactivate_last.status_code == 400

    # 4. Password policy enforcement on creating Viewer officer & password reset
    weak_user = await client.post(
        "/api/placement/settings/users",
        headers=tpo_headers,
        json={
            "full_name": "Viewer User",
            "email": "viewer@bbhegde.edu",
            "username": "viewer_bbh",
            "password": "Password1",  # missing special char required by policy
            "admin_role": "Viewer",
        },
    )
    assert weak_user.status_code == 400

    viewer_res = await client.post(
        "/api/placement/settings/users",
        headers=tpo_headers,
        json={
            "full_name": "Viewer User",
            "email": "viewer@bbhegde.edu",
            "username": "viewer_bbh",
            "password": "Viewer@2026",
            "admin_role": "Viewer",
            "designation": "Auditor",
        },
    )
    assert viewer_res.status_code == 201
    viewer_id = viewer_res.json()["id"]

    # Reset password against policy
    bad_reset = await client.post(
        f"/api/placement/settings/users/{viewer_id}/reset-password",
        headers=tpo_headers,
        json={"new_password": "SimplePassword1"},
    )
    assert bad_reset.status_code == 400

    good_reset = await client.post(
        f"/api/placement/settings/users/{viewer_id}/reset-password",
        headers=tpo_headers,
        json={"new_password": "ViewerNew@2026"},
    )
    assert good_reset.status_code == 200

    # Login as Viewer with new password
    viewer_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "viewer_bbh", "password": "ViewerNew@2026"},
    )
    assert viewer_login.status_code == 200
    viewer_headers = {"Authorization": f"Bearer {viewer_login.json()['access_token']}"}

    # 5. Dynamic Backend RBAC Enforcement
    # Viewer can view analytics (`200`), cannot export CSV (`403`), cannot create companies (`403`),
    # cannot create announcements (`403`), cannot edit settings (`403`), cannot edit permissions (`403`).
    assert (await client.get("/api/placement/analytics/overview", headers=viewer_headers)).status_code == 200
    assert (await client.get("/api/placement/analytics/reports?format=csv", headers=viewer_headers)).status_code == 403
    assert (await client.post("/api/placement/companies", headers=viewer_headers, json={"name": "Blocked Corp"})).status_code == 403
    assert (await client.post(
        "/api/placement/announcements",
        headers=viewer_headers,
        json={"title": "Test", "content": "<p>Test</p>", "category": "General Announcement", "priority": "Normal"},
    )).status_code == 403
    assert (await client.put("/api/placement/settings/notifications", headers=viewer_headers, json={"email_notifications": False})).status_code == 403

    # Viewer also cannot modify RBAC matrix or create custom role
    assert (await client.post(
        "/api/placement/settings/roles",
        headers=viewer_headers,
        json={"role_name": "Unauthorized Role", "permissions": {}},
    )).status_code == 403

    # Attempting to restrict Super Admin permissions is rejected (`400`)
    perm_matrix = (await client.get("/api/placement/settings/permissions", headers=tpo_headers)).json()
    super_perms = dict(next(r for r in perm_matrix["roles"] if r["role_name"] == "Super Admin")["permissions"])
    super_perms["settings"] = {a: False for a in perm_matrix["actions"]}
    restrict_super = await client.put(
        "/api/placement/settings/permissions",
        headers=tpo_headers,
        json={"role_name": "Super Admin", "permissions": super_perms},
    )
    assert restrict_super.status_code == 400

    # Super Admin grants `reports_export.export = True` to `Viewer` -> takes effect immediately!
    viewer_perms = dict(next(r for r in perm_matrix["roles"] if r["role_name"] == "Viewer")["permissions"])
    viewer_perms["reports_export"] = {**viewer_perms.get("reports_export", {}), "view": True, "export": True}
    upd_perm = await client.put(
        "/api/placement/settings/permissions",
        headers=tpo_headers,
        json={"role_name": "Viewer", "permissions": viewer_perms},
    )
    assert upd_perm.status_code == 200
    me_perms = (await client.get("/api/placement/settings/me/permissions", headers=viewer_headers)).json()
    assert me_perms["permissions"]["reports_export"]["export"] is True
    assert (await client.get("/api/placement/settings/data-management/export-students?format=csv", headers=viewer_headers)).status_code == 200

    # Create a custom role as Super Admin
    custom_role = await client.post(
        "/api/placement/settings/roles",
        headers=tpo_headers,
        json={
            "role_name": "Alumni Liaison",
            "description": "Manages companies and analytics",
            "permissions": {"dashboard": {"view": True}, "company_management": {"view": True, "create": True}},
        },
    )
    assert custom_role.status_code == 201
    assert custom_role.json()["is_system_role"] is False

    # 6. Department Management (with live student count from Kiran Shetty in BCA)
    coord_res = await client.post(
        "/api/placement/settings/users",
        headers=tpo_headers,
        json={
            "full_name": "Prof. Asha Rao",
            "email": "asha.coord@bbhegde.edu",
            "password": "Coord@2026",
            "admin_role": "Department Coordinator",
            "assigned_departments": ["BCA"],
        },
    )
    assert coord_res.status_code == 201
    coord_id = coord_res.json()["id"]

    depts = (await client.get("/api/placement/settings/departments", headers=tpo_headers)).json()
    bca_dept = next(d for d in depts if d["code"] == "BCA")
    assert bca_dept["students_count"] >= 1

    new_dept = await client.post(
        "/api/placement/settings/departments",
        headers=tpo_headers,
        json={
            "name": "Master of Computer Applications",
            "code": "MCA",
            "description": "Postgraduate computer applications",
            "coordinator_user_id": coord_id,
            "access_scope": "department_only",
            "is_active": True,
        },
    )
    assert new_dept.status_code == 201
    mca_id = new_dept.json()["id"]
    assert new_dept.json()["coordinator_name"] == "Prof. Asha Rao"

    toggled = await client.patch(
        f"/api/placement/settings/departments/{mca_id}/toggle-active?is_active=false",
        headers=tpo_headers,
    )
    assert toggled.status_code == 200
    assert toggled.json()["is_active"] is False

    # 7. Academic Year & Batch Settings (setting is_current syncs placement_settings)
    ay_res = await client.post(
        "/api/placement/settings/academic-years",
        headers=tpo_headers,
        json={
            "year_label": "2027-28",
            "admission_year": "2024",
            "graduation_batches": ["2027", "2028"],
            "is_current": True,
            "is_active": True,
            "min_eligible_cgpa": 7.0,
            "max_backlogs": 0,
            "department_eligibility": [{"department": "BCA", "min_cgpa": 6.8, "max_backlogs": 0}],
        },
    )
    assert ay_res.status_code == 201
    ay_id = ay_res.json()["id"]

    # Deleting current academic year is rejected (`400`)
    assert (await client.delete(f"/api/placement/settings/academic-years/{ay_id}", headers=tpo_headers)).status_code == 400

    ov_after_ay = (await client.get("/api/placement/settings", headers=tpo_headers)).json()
    assert ov_after_ay["default_academic_year"] == "2027-28"
    assert ov_after_ay["min_eligible_cgpa"] == 7.0
    assert ov_after_ay["max_backlogs"] == 0

    # 8. Login activity, Data Management & Immutable Audit Logs
    login_acts = (await client.get("/api/placement/settings/security/login-activity", headers=tpo_headers)).json()
    assert any(a["status"] == "failed" for a in login_acts)
    assert any(a["status"] == "success" for a in login_acts)

    dm = (await client.get("/api/placement/settings/data-management", headers=tpo_headers)).json()
    assert dm["database_status"] == "connected"
    assert "companies" in dm["collection_counts"]
    assert "placement_drives" in dm["collection_counts"]

    # Student CSV + XLSX exports
    assert "text/csv" in (await client.get("/api/placement/settings/data-management/export-students?format=csv", headers=tpo_headers)).headers["content-type"]
    xlsx_res = await client.get("/api/placement/settings/data-management/export-students?format=xlsx", headers=tpo_headers)
    assert xlsx_res.status_code == 200
    assert xlsx_res.content[:2] == b"PK"

    logs_res = await client.get("/api/placement/settings/audit-logs?page=1&page_size=25", headers=tpo_headers)
    assert logs_res.status_code == 200
    logs_data = logs_res.json()
    assert logs_data["total"] >= 5
    actions = {item["action"] for item in logs_data["items"]}
    assert "Permissions Updated" in actions
    assert "Admin Account Created" in actions

    logs_csv = await client.get("/api/placement/settings/audit-logs/export", headers=tpo_headers)
    assert logs_csv.status_code == 200
    assert "Timestamp,User,Role,Module,Action,Description" in logs_csv.text

    # Audit logs must be immutable (no PUT/DELETE routes)
    assert (await client.delete("/api/placement/settings/audit-logs", headers=tpo_headers)).status_code == 405
    assert (await client.put("/api/placement/settings/audit-logs", headers=tpo_headers, json={})).status_code == 405

    # Cross-college isolation: Officer B does NOT see BB Hegde departments/users/logs
    await db.users.insert_one({
        "_id": ObjectId(),
        "full_name": "Other College Admin",
        "username": "other_settings_tpo",
        "email": "other@settings.edu",
        "hashed_password": hash_password("Tpo@2026"),
        "role": "placement_officer",
        "admin_role": "Super Admin",
        "college_id": "other-settings-college",
        "college_name": "Other Settings College",
        "is_active": True,
        "created_at": now,
    })
    other_tok = (await client.post("/api/v1/auth/login", json={"username": "other_settings_tpo", "password": "Tpo@2026"})).json()["access_token"]
    other_headers = {"Authorization": f"Bearer {other_tok}"}
    other_users = (await client.get("/api/placement/settings/users", headers=other_headers)).json()
    assert len(other_users) == 1
    assert other_users[0]["username"] == "other_settings_tpo"
