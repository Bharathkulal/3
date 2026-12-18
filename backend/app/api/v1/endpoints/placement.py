"""
app/api/v1/endpoints/placement.py
---------------------------------
Placement Officer Portal API endpoints, strictly protected by:
  1. Valid Bearer JWT (`get_current_user`)
  2. `role == "placement_officer"` (`get_current_placement_officer`)
  3. Strict college-level isolation (`college_id` / normalized `college_name`)

Mounted both at `/api/placement` (exact path `/api/placement/dashboard`)
and `/api/v1/placement` for full consistency with existing API v1 conventions.
"""
from __future__ import annotations

import logging
import math
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from bson import Binary, ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_placement_officer
from app.db.mongodb import get_database
from app.schemas.placement import (
    AIMatchRunResult,
    COMPANY_COLLABORATION_STATUSES,
    CompanyArchivePayload,
    CompanyCommunicationLog,
    CompanyCommunicationPayload,
    CompanyCompleteProfileResponse,
    CompanyCreatePayload,
    CompanyDirectoryItem,
    CompanyDirectoryResponse,
    CompanyDriveCreatePayload,
    CompanyDriveRecord,
    CompanyJobCreatePayload,
    CompanyJobListingSummary,
    CompanyStatusUpdatePayload,
    CompanyUpdatePayload,
    DepartmentStatistic,
    OpportunityApplicationItem,
    OpportunityApplicationUpdatePayload,
    OpportunityCompleteDetailResponse,
    OpportunityCreatePayload,
    OpportunityDirectoryItem,
    OpportunityDirectoryResponse,
    OpportunityStatusPayload,
    OpportunityUpdatePayload,
    PlacementActivityItem,
    PlacementDashboardResponse,
    PlacementOfficerProfileResponse,
    PlacementOverviewStats,
    PlacementSettingsPayload,
    PlacementSettingsResponse,
    PreviousYearComparison,
    StudentCompleteProfileResponse,
    StudentCreatePayload,
    StudentDirectoryItem,
    StudentDirectoryResponse,
    StudentEligibilityConfigPayload,
    StudentImportResult,
    StudentImportRowError,
    StudentPlacementStatusUpdatePayload,
    StudentStatusTogglePayload,
    StudentUpdatePayload,
    UpcomingDriveItem,
)
from app.services.placement_companies_service import (
    build_complete_company_profile,
    export_companies_bytes,
    load_college_companies_dataset,
    normalize_http_url,
    normalize_logo_src,
    validate_company_logo_image,
)
from app.services.placement_opportunities_service import (
    ACTIVE_OPPORTUNITY_STATUSES,
    APPLICATION_STATUS_TO_PLACEMENT,
    EXPIRED_OR_CLOSED_STATUSES,
    build_complete_opportunity_detail,
    export_opportunity_applications_bytes,
    load_college_opportunities_dataset,
    notify_student_application_status,
    notify_students_for_opportunity,
    resolve_effective_opportunity_status,
    run_ai_student_matching_for_opportunity,
)
from app.services.ai_service import AIGatewayUnavailableError
from app.services.placement_students_service import (
    PLACED_RANK,
    build_complete_student_profile,
    create_college_student_record,
    export_import_template_bytes,
    export_students_bytes,
    load_college_students_dataset,
    normalize_placement_status,
    parse_tabular_student_upload,
)
from app.services.storage_service import upload_company_logo_asset
from app.services.placement_settings_service import require_placement_permission, write_audit_log

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/placement", tags=["Placement Officer Portal"])


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return val.isoformat()
    if val is not None and hasattr(val, "isoformat"):
        return str(val.isoformat())
    return str(val or "")


def _setting_min_cgpa(settings_doc: dict) -> float:
    raw = settings_doc.get("min_eligible_cgpa")
    return float(raw) if raw is not None else 6.0


def _setting_max_backlogs(settings_doc: dict) -> Optional[int]:
    raw = settings_doc.get("max_backlogs")
    return int(raw) if raw is not None else None


def _normalize_college_slug(name_or_id: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name_or_id or "").strip().lower()).strip("-")


def _default_academic_year() -> str:
    now = datetime.now(timezone.utc)
    start_yr = now.year if now.month >= 6 else now.year - 1
    return f"{start_yr}-{str(start_yr + 1)[-2:]}"


def _previous_academic_year(ac_year: str) -> Optional[str]:
    m = re.match(r"^(\d{4})-(\d{2,4})$", (ac_year or "").strip())
    if not m:
        return None
    y1 = int(m.group(1))
    prev_start = y1 - 1
    return f"{prev_start}-{str(prev_start + 1)[-2:]}"


def _resolve_officer_college(officer: dict) -> Tuple[str, str]:
    cname = str(officer.get("college_name") or "").strip()
    cid = str(officer.get("college_id") or "").strip()
    if not cid and cname:
        cid = _normalize_college_slug(cname)
    if not cname:
        cname = cid
    return cid, cname


def _belongs_to_college(
    record_college_id: Any,
    record_college_name: Any,
    target_college_id: str,
    target_college_name: str,
) -> bool:
    rcid = str(record_college_id or "").strip().lower()
    rcname = str(record_college_name or "").strip().lower()
    tcid = target_college_id.strip().lower()
    tcname = target_college_name.strip().lower()

    if rcid and tcid and rcid == tcid:
        return True
    if rcname and tcname:
        if rcname == tcname:
            return True
        if _normalize_college_slug(rcname) == _normalize_college_slug(tcname):
            return True
    return False


def _student_matches_year(user_doc: dict, profile_doc: dict, target_year: str, default_year: str) -> bool:
    rec_year = str(profile_doc.get("academic_year") or user_doc.get("academic_year") or "").strip()
    if rec_year:
        return rec_year == target_year
    return target_year == default_year


async def _compute_year_metrics(
    *,
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    target_year: str,
    default_year: str,
    min_cgpa: float,
) -> Dict[str, Any]:
    """Aggregate real college-scoped student, offer, drive & department metrics from MongoDB."""
    profiles_by_uid: Dict[str, dict] = {}
    async for prof in db.user_profiles.find({}):
        uid = str(prof.get("user_id") or "")
        if uid:
            profiles_by_uid[uid] = prof

    college_students: List[Tuple[dict, dict]] = []
    student_ids_set: Set[str] = set()

    async for u in db.users.find({"role": "student"}):
        uid = str(u.get("_id") or "")
        if not uid:
            continue
        prof = profiles_by_uid.get(uid) or {}
        u_cid = u.get("college_id") or prof.get("college_id")
        u_cname = u.get("college_name") or prof.get("college")
        if not _belongs_to_college(u_cid, u_cname, college_id, college_name):
            continue
        if not _student_matches_year(u, prof, target_year, default_year):
            continue
        college_students.append((u, prof))
        student_ids_set.add(uid)

    # Offers for this college & academic year
    offered_student_ids: Set[str] = set()
    total_offers = 0
    async for off in db.placement_offers.find({"college_id": college_id}):
        off_year = str(off.get("academic_year") or default_year).strip()
        if off_year != target_year:
            continue
        st = str(off.get("status") or "offered").strip().lower()
        if st in ("rejected", "declined", "withdrawn"):
            continue
        total_offers += 1
        sid = str(off.get("student_id") or "")
        if sid:
            offered_student_ids.add(sid)

    # Participating students (distinct college students registered in drives or applications)
    participating_ids: Set[str] = set()
    drive_company_names: Set[str] = set()
    active_drives = 0
    upcoming_drives: List[UpcomingDriveItem] = []

    async for drv in db.placement_drives.find({"college_id": college_id}):
        drv_year = str(drv.get("academic_year") or default_year).strip()
        if drv_year != target_year:
            continue
        comp_name = str(drv.get("company_name") or "").strip()
        if comp_name:
            drive_company_names.add(comp_name.lower())

        for rsid in drv.get("registered_student_ids") or []:
            sid_str = str(rsid)
            if sid_str in student_ids_set:
                participating_ids.add(sid_str)

        drv_status = str(drv.get("status") or "upcoming").strip().lower()
        if drv_status in ("upcoming", "ongoing", "active", "registration open", "registration closed"):
            active_drives += 1
            dt_val = drv.get("drive_date")
            dl_val = drv.get("registration_deadline")
            reg_ids = drv.get("registered_student_ids") or []
            reg_count = int(drv.get("registered_count") if drv.get("registered_count") is not None else len(reg_ids))
            upcoming_drives.append(
                UpcomingDriveItem(
                    id=str(drv.get("_id")),
                    company_name=comp_name or "Company",
                    job_role=str(drv.get("job_role") or "Role"),
                    drive_date=dt_val.isoformat() if hasattr(dt_val, "isoformat") else str(dt_val or ""),
                    registration_deadline=dl_val.isoformat() if hasattr(dl_val, "isoformat") else str(dl_val or ""),
                    registered_students_count=reg_count,
                    status=drv_status,
                )
            )

    # Also include participating students from college applications scoped to known drives/students
    async for app_doc in db.applications.find({}):
        sid_str = str(app_doc.get("user_id") or "")
        if sid_str in student_ids_set:
            app_year = str(app_doc.get("academic_year") or default_year).strip()
            if app_year == target_year:
                participating_ids.add(sid_str)

    # Total Companies registered for this college (+ active drive companies scoped to college)
    company_names_seen: Set[str] = set(drive_company_names)
    async for comp in db.companies.find({"college_id": college_id}):
        cn = str(comp.get("name") or "").strip().lower()
        if cn:
            company_names_seen.add(cn)

    # Compute student eligibility, placement & department statistics
    total_students = len(college_students)
    eligible_students = 0
    placed_students = 0
    dept_buckets: Dict[str, Dict[str, int]] = {}

    for u_doc, prof_doc in college_students:
        uid = str(u_doc.get("_id"))
        dept = str(prof_doc.get("department") or prof_doc.get("program") or u_doc.get("department") or "General").strip() or "General"
        bucket = dept_buckets.setdefault(dept, {"total": 0, "eligible": 0, "placed": 0})
        bucket["total"] += 1

        # Eligibility check
        is_eligible: bool = False
        if prof_doc.get("eligible") is not None:
            is_eligible = bool(prof_doc.get("eligible"))
        elif u_doc.get("eligible") is not None:
            is_eligible = bool(u_doc.get("eligible"))
        elif prof_doc.get("cgpa") is not None:
            try:
                is_eligible = float(prof_doc["cgpa"]) >= min_cgpa
            except (TypeError, ValueError):
                is_eligible = False

        if is_eligible:
            eligible_students += 1
            bucket["eligible"] += 1

        p_status = str(prof_doc.get("placement_status") or u_doc.get("placement_status") or "").strip().lower()
        is_placed = (uid in offered_student_ids) or (p_status == "placed")
        if is_placed:
            placed_students += 1
            bucket["placed"] += 1

    unplaced_students = max(0, total_students - placed_students)
    not_yet_placed_eligible = max(0, eligible_students - placed_students)
    placement_percentage = (
        round((placed_students / eligible_students) * 100.0, 1) if eligible_students > 0 else 0.0
    )

    department_statistics = [
        DepartmentStatistic(
            department=dname,
            total_students=vals["total"],
            eligible_students=vals["eligible"],
            placed_students=vals["placed"],
            placement_percentage=round((vals["placed"] / vals["eligible"]) * 100.0, 1)
            if vals["eligible"] > 0
            else 0.0,
        )
        for dname, vals in sorted(dept_buckets.items(), key=lambda item: (-item[1]["total"], item[0]))
    ]

    upcoming_drives.sort(key=lambda d: d.drive_date)

    return {
        "total_students": total_students,
        "eligible_students": eligible_students,
        "placed_students": placed_students,
        "unplaced_students": unplaced_students,
        "participating_students": len(participating_ids),
        "not_yet_placed": not_yet_placed_eligible,
        "total_companies": len(company_names_seen),
        "active_drives": active_drives,
        "total_offers": total_offers,
        "placement_percentage": placement_percentage,
        "department_statistics": department_statistics,
        "upcoming_drives": upcoming_drives[:10],
    }


@router.get("/dashboard", response_model=PlacementDashboardResponse)
async def get_placement_dashboard(
    academic_year: Optional[str] = Query(None, max_length=20),
    activities_limit: int = Query(15, ge=1, le=50),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """
    Aggregated, college-isolated Placement Officer Dashboard backed strictly by MongoDB.
    """
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}

    fallback_year = _default_academic_year()
    configured_default_year = str(settings_doc.get("default_academic_year") or fallback_year).strip()
    target_year = (academic_year or configured_default_year).strip()
    min_cgpa = _setting_min_cgpa(settings_doc)

    metrics = await _compute_year_metrics(
        db=db,
        college_id=college_id,
        college_name=college_name,
        target_year=target_year,
        default_year=configured_default_year,
        min_cgpa=min_cgpa,
    )

    # Optional previous-year comparison ONLY when historical records exist in DB
    prev_comparison: Optional[PreviousYearComparison] = None
    prev_year = _previous_academic_year(target_year)
    if prev_year:
        prev_metrics = await _compute_year_metrics(
            db=db,
            college_id=college_id,
            college_name=college_name,
            target_year=prev_year,
            default_year=configured_default_year,
            min_cgpa=min_cgpa,
        )
        if prev_metrics["total_students"] > 0 or prev_metrics["total_offers"] > 0:
            prev_comparison = PreviousYearComparison(
                previous_academic_year=prev_year,
                previous_placed_students=prev_metrics["placed_students"],
                previous_eligible_students=prev_metrics["eligible_students"],
                previous_placement_percentage=prev_metrics["placement_percentage"],
                percentage_delta=round(
                    metrics["placement_percentage"] - prev_metrics["placement_percentage"], 1
                ),
            )

    # Recent placement activities strictly scoped to officer's college & academic year
    activities_raw: List[dict] = []
    async for act in (
        db.placement_activities.find({"college_id": college_id})
        .sort("created_at", -1)
        .limit(activities_limit * 2)
    ):
        act_year = str(act.get("academic_year") or configured_default_year).strip()
        if act_year != target_year:
            continue
        activities_raw.append(act)
        if len(activities_raw) >= activities_limit:
            break

    recent_activities = [
        PlacementActivityItem(
            id=str(act.get("_id")),
            activity_type=str(act.get("activity_type") or "activity"),
            title=str(act.get("title") or "Placement Activity"),
            description=str(act.get("description") or ""),
            created_at=act["created_at"].isoformat()
            if hasattr(act.get("created_at"), "isoformat")
            else str(act.get("created_at") or ""),
        )
        for act in activities_raw
    ]

    # Discover real academic years present in DB for selector
    years_found: Set[str] = {configured_default_year, target_year}
    if prev_comparison:
        years_found.add(prev_comparison.previous_academic_year)
    async for drv in db.placement_drives.find({"college_id": college_id}):
        if drv.get("academic_year"):
            years_found.add(str(drv["academic_year"]).strip())
    async for off in db.placement_offers.find({"college_id": college_id}):
        if off.get("academic_year"):
            years_found.add(str(off["academic_year"]).strip())

    return PlacementDashboardResponse(
        officer_name=str(current_officer.get("full_name") or "Placement Officer"),
        officer_email=str(current_officer.get("email") or ""),
        college_id=college_id,
        college_name=college_name,
        academic_year=target_year,
        available_academic_years=sorted(years_found, reverse=True),
        total_students=metrics["total_students"],
        eligible_students=metrics["eligible_students"],
        placed_students=metrics["placed_students"],
        unplaced_students=metrics["unplaced_students"],
        total_companies=metrics["total_companies"],
        active_drives=metrics["active_drives"],
        total_offers=metrics["total_offers"],
        placement_percentage=metrics["placement_percentage"],
        previous_year_comparison=prev_comparison,
        placement_overview=PlacementOverviewStats(
            placed=metrics["placed_students"],
            unplaced=metrics["unplaced_students"],
            participating_in_recruitment=metrics["participating_students"],
            not_yet_placed=metrics["not_yet_placed"],
        ),
        department_statistics=metrics["department_statistics"],
        recent_activities=recent_activities,
        upcoming_drives=metrics["upcoming_drives"],
    )


@router.get("/profile", response_model=PlacementOfficerProfileResponse)
async def get_placement_officer_profile(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    uid = str(current_officer["_id"])
    college_id, college_name = _resolve_officer_college(current_officer)
    prof = await db.user_profiles.find_one({"user_id": uid}) or {}
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    return PlacementOfficerProfileResponse(
        user_id=uid,
        full_name=str(current_officer.get("full_name") or ""),
        email=str(current_officer.get("email") or ""),
        username=current_officer.get("username"),
        role=str(current_officer.get("role") or "placement_officer"),
        college_id=college_id,
        college_name=college_name,
        designation=str(prof.get("designation") or "Training & Placement Officer"),
        phone=str(prof.get("phone") or ""),
        default_academic_year=str(settings_doc.get("default_academic_year") or _default_academic_year()),
    )


@router.get("/settings", response_model=PlacementSettingsResponse)
async def get_placement_settings(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    ts = doc.get("updated_at")
    return PlacementSettingsResponse(
        college_id=college_id,
        college_name=college_name,
        default_academic_year=str(doc.get("default_academic_year") or _default_academic_year()),
        min_eligible_cgpa=_setting_min_cgpa(doc),
        max_backlogs=_setting_max_backlogs(doc),
        email_notifications=bool(doc.get("email_notifications", True)),
        updated_at=_iso_str(ts),
    )


@router.put("/settings", response_model=PlacementSettingsResponse)
async def update_placement_settings(
    payload: PlacementSettingsPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    now = datetime.now(timezone.utc)
    update_doc = {
        "college_id": college_id,
        "college_name": college_name,
        "default_academic_year": payload.default_academic_year.strip(),
        "min_eligible_cgpa": payload.min_eligible_cgpa,
        "max_backlogs": payload.max_backlogs,
        "email_notifications": payload.email_notifications,
        "updated_at": now,
    }
    await db.placement_settings.update_one(
        {"college_id": college_id},
        {"$set": update_doc, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )
    return PlacementSettingsResponse(
        college_id=college_id,
        college_name=college_name,
        default_academic_year=update_doc["default_academic_year"],
        min_eligible_cgpa=update_doc["min_eligible_cgpa"],
        max_backlogs=update_doc["max_backlogs"],
        email_notifications=update_doc["email_notifications"],
        updated_at=now.isoformat(),
    )


# ── Placement Student Management Helpers & Endpoints ──────────────────────────


def _resolve_student_oid(student_id: str) -> ObjectId:
    try:
        return ObjectId(student_id)
    except (InvalidId, Exception):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid student ID.")


async def _get_college_student_pair(
    db: AsyncIOMotorDatabase,
    student_id: str,
    college_id: str,
    college_name: str,
) -> Tuple[dict, dict]:
    oid = _resolve_student_oid(student_id)
    user_doc = await db.users.find_one({"_id": oid, "role": "student"})
    if not user_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    profile_doc = await db.user_profiles.find_one({"user_id": str(oid)}) or {}
    u_cid = user_doc.get("college_id") or profile_doc.get("college_id")
    u_cname = user_doc.get("college_name") or profile_doc.get("college")
    if not _belongs_to_college(u_cid, u_cname, college_id, college_name):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Student belongs to another institution.",
        )
    return user_doc, profile_doc


async def _record_placement_activity(
    db: AsyncIOMotorDatabase,
    *,
    college_id: str,
    academic_year: str,
    activity_type: str,
    title: str,
    description: str,
) -> None:
    now = datetime.now(timezone.utc)
    await db.placement_activities.insert_one({
        "college_id": college_id,
        "academic_year": academic_year,
        "activity_type": activity_type,
        "title": title,
        "description": description,
        "created_at": now,
    })


def _filter_and_sort_students(
    items: List[StudentDirectoryItem],
    *,
    search: str = "",
    department: str = "",
    semester: str = "",
    min_cgpa: Optional[float] = None,
    max_backlogs: Optional[int] = None,
    placement_status: str = "",
    eligibility: str = "all",
    active_only: str = "all",
    sort_by: str = "name",
    sort_order: str = "asc",
) -> List[StudentDirectoryItem]:
    filtered = items

    q = (search or "").strip().lower()
    if q:
        filtered = [
            s
            for s in filtered
            if q in s.full_name.lower()
            or q in s.usn.lower()
            or q in s.email.lower()
            or q in (s.username or "").lower()
            or q in s.department.lower()
        ]

    dept_f = (department or "").strip().lower()
    if dept_f and dept_f != "all":
        filtered = [s for s in filtered if s.department.strip().lower() == dept_f]

    sem_f = (semester or "").strip().lower()
    if sem_f and sem_f != "all":
        filtered = [s for s in filtered if s.semester.strip().lower() == sem_f]

    if min_cgpa is not None:
        filtered = [s for s in filtered if s.cgpa is not None and float(s.cgpa) >= float(min_cgpa)]

    if max_backlogs is not None:
        filtered = [s for s in filtered if int(s.backlogs) <= int(max_backlogs)]

    status_f = (placement_status or "").strip().lower()
    if status_f and status_f != "all":
        filtered = [s for s in filtered if s.placement_status.strip().lower() == status_f]

    elig_f = (eligibility or "all").strip().lower()
    if elig_f == "eligible":
        filtered = [s for s in filtered if s.eligible]
    elif elig_f == "ineligible":
        filtered = [s for s in filtered if not s.eligible]

    act_f = (active_only or "all").strip().lower()
    if act_f == "active":
        filtered = [s for s in filtered if s.is_active]
    elif act_f == "inactive":
        filtered = [s for s in filtered if not s.is_active]

    reverse = (sort_order or "asc").strip().lower() == "desc"
    sb = (sort_by or "name").strip().lower()

    def _sort_key(s: StudentDirectoryItem):
        if sb == "usn":
            return (s.usn.lower(), s.full_name.lower())
        if sb == "department":
            return (s.department.lower(), s.full_name.lower())
        if sb == "semester":
            sem_num = int(s.semester) if s.semester.isdigit() else 999
            return (sem_num, s.semester.lower(), s.full_name.lower())
        if sb == "cgpa":
            return (s.cgpa if s.cgpa is not None else -1.0, s.full_name.lower())
        if sb == "placement_status":
            return (PLACED_RANK.get(s.placement_status, -1), s.full_name.lower())
        if sb == "created_at":
            return (s.created_at, s.full_name.lower())
        return (s.full_name.lower(), s.usn.lower())

    return sorted(filtered, key=_sort_key, reverse=reverse)


@router.get("/students", response_model=StudentDirectoryResponse)
async def list_college_students(
    search: str = Query("", max_length=120),
    department: str = Query("", max_length=100),
    semester: str = Query("", max_length=20),
    min_cgpa: Optional[float] = Query(None, ge=0.0, le=10.0),
    max_backlogs: Optional[int] = Query(None, ge=0, le=50),
    placement_status: str = Query("", max_length=40),
    eligibility: str = Query("all", max_length=20),
    active_only: str = Query("all", max_length=20),
    criteria_min_cgpa: Optional[float] = Query(None, ge=0.0, le=10.0),
    criteria_max_backlogs: Optional[int] = Query(None, ge=0, le=50),
    allowed_departments: str = Query("", max_length=300),
    require_resume: bool = Query(False),
    sort_by: str = Query("name", max_length=30),
    sort_order: str = Query("asc", max_length=10),
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    college_min_cgpa = _setting_min_cgpa(settings_doc)
    college_max_backlogs = _setting_max_backlogs(settings_doc)

    allowed_dept_list = [d.strip() for d in allowed_departments.split(",") if d.strip()]
    custom_criteria_active = any([
        criteria_min_cgpa is not None,
        criteria_max_backlogs is not None,
        len(allowed_dept_list) > 0,
        require_resume,
    ])
    effective_min_cgpa = criteria_min_cgpa if criteria_min_cgpa is not None else college_min_cgpa
    effective_max_backlogs = criteria_max_backlogs if criteria_max_backlogs is not None else college_max_backlogs

    dataset = await load_college_students_dataset(
        db=db,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
        min_cgpa=effective_min_cgpa,
        max_backlogs=effective_max_backlogs,
        allowed_departments=allowed_dept_list,
        require_resume=require_resume,
        custom_criteria_active=custom_criteria_active,
    )

    filtered = _filter_and_sort_students(
        dataset["items"],
        search=search,
        department=department,
        semester=semester,
        min_cgpa=min_cgpa,
        max_backlogs=max_backlogs,
        placement_status=placement_status,
        eligibility=eligibility,
        active_only=active_only,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    total = len(filtered)
    total_pages = max(1, math.ceil(total / page_size))
    safe_page = min(page, total_pages)
    start = (safe_page - 1) * page_size
    page_items = filtered[start : start + page_size]

    return StudentDirectoryResponse(
        items=page_items,
        total=total,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
        analytics=dataset["analytics"],
        departments=dataset["departments"],
        semesters=dataset["semesters"],
        min_eligible_cgpa=college_min_cgpa,
        max_allowed_backlogs=college_max_backlogs,
        company_drives=dataset["company_drives"],
    )


@router.get("/students/export")
async def export_college_students(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    template: bool = Query(False),
    search: str = Query("", max_length=120),
    department: str = Query("", max_length=100),
    semester: str = Query("", max_length=20),
    min_cgpa: Optional[float] = Query(None, ge=0.0, le=10.0),
    max_backlogs: Optional[int] = Query(None, ge=0, le=50),
    placement_status: str = Query("", max_length=40),
    eligibility: str = Query("all", max_length=20),
    active_only: str = Query("all", max_length=20),
    current_officer: dict = Depends(require_placement_permission("reports_export", "export")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    if template:
        raw, media_type, fname = export_import_template_bytes(format)
        return Response(
            content=raw,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    college_min_cgpa = _setting_min_cgpa(settings_doc)
    college_max_backlogs = _setting_max_backlogs(settings_doc)

    dataset = await load_college_students_dataset(
        db=db,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
        min_cgpa=college_min_cgpa,
        max_backlogs=college_max_backlogs,
    )
    filtered = _filter_and_sort_students(
        dataset["items"],
        search=search,
        department=department,
        semester=semester,
        min_cgpa=min_cgpa,
        max_backlogs=max_backlogs,
        placement_status=placement_status,
        eligibility=eligibility,
        active_only=active_only,
    )
    raw, media_type, fname = export_students_bytes(filtered, format)
    return Response(
        content=raw,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post("/students/import", response_model=StudentImportResult)
async def import_college_students(
    file: UploadFile = File(...),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    min_cgpa = _setting_min_cgpa(settings_doc)
    max_backlogs = _setting_max_backlogs(settings_doc)

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    try:
        rows = parse_tabular_student_upload(file.filename or "", file_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    imported_students: List[StudentDirectoryItem] = []
    errors: List[StudentImportRowError] = []
    skipped_duplicates = 0

    for entry in rows:
        row_num = entry["row_number"]
        r = entry["data"]
        full_name = str(r.get("full_name") or r.get("name") or r.get("student_name") or "").strip()
        email = str(r.get("email") or r.get("email_address") or "").strip().lower()
        usn = str(r.get("usn") or r.get("roll_number") or r.get("reg_no") or "").strip().upper()
        department = str(r.get("department") or r.get("branch") or r.get("program") or "").strip()
        semester = str(r.get("semester") or r.get("sem") or "").strip()
        phone = str(r.get("phone") or r.get("mobile") or "").strip()
        grad_year = str(r.get("graduation_year") or r.get("passing_year") or "").strip()
        ac_year = str(r.get("academic_year") or default_year).strip()

        if not full_name or not email:
            errors.append(
                StudentImportRowError(
                    row_number=row_num,
                    email=email,
                    usn=usn,
                    reason="Missing required full_name or email.",
                )
            )
            continue

        raw_cgpa = r.get("cgpa")
        cgpa_val: Optional[float] = None
        if raw_cgpa is not None and str(raw_cgpa).strip() != "":
            try:
                cgpa_val = float(raw_cgpa)
                if cgpa_val < 0 or cgpa_val > 10:
                    raise ValueError("out of range")
            except (TypeError, ValueError):
                errors.append(
                    StudentImportRowError(
                        row_number=row_num, email=email, usn=usn, reason=f"Invalid CGPA '{raw_cgpa}' (must be 0-10)."
                    )
                )
                continue

        raw_bl = r.get("backlogs")
        backlogs_val = 0
        if raw_bl is not None and str(raw_bl).strip() != "":
            try:
                backlogs_val = max(0, int(float(raw_bl)))
            except (TypeError, ValueError):
                backlogs_val = 0

        raw_status = normalize_placement_status(r.get("placement_status"))

        try:
            payload = StudentCreatePayload(
                full_name=full_name,
                email=email,
                usn=usn,
                department=department,
                program=department,
                semester=semester,
                cgpa=cgpa_val,
                backlogs=backlogs_val,
                phone=phone,
                graduation_year=grad_year,
                academic_year=ac_year,
                placement_status=raw_status,
            )
        except Exception as exc:
            errors.append(
                StudentImportRowError(row_number=row_num, email=email, usn=usn, reason=f"Validation failed: {exc}")
            )
            continue

        try:
            u_doc, p_doc = await create_college_student_record(
                db=db,
                payload=payload,
                college_id=college_id,
                college_name=college_name,
                default_academic_year=default_year,
                min_cgpa=min_cgpa,
            )
            complete = await build_complete_student_profile(
                db=db,
                user_doc=u_doc,
                profile_doc=p_doc,
                college_id=college_id,
                college_name=college_name,
                default_academic_year=default_year,
                min_cgpa=min_cgpa,
                max_backlogs=max_backlogs,
            )
            imported_students.append(StudentDirectoryItem(**complete.model_dump()))
        except ValueError as dup_exc:
            skipped_duplicates += 1
            errors.append(
                StudentImportRowError(row_number=row_num, email=email, usn=usn, reason=str(dup_exc))
            )

    if imported_students:
        await _record_placement_activity(
            db,
            college_id=college_id,
            academic_year=default_year,
            activity_type="student_registered",
            title=f"Imported {len(imported_students)} student(s)",
            description=f"Batch imported via {file.filename or 'spreadsheet'} ({skipped_duplicates} duplicate(s) skipped).",
        )

    return StudentImportResult(
        imported_count=len(imported_students),
        skipped_duplicate_count=skipped_duplicates,
        error_count=len(errors),
        errors=errors,
        imported_students=imported_students,
    )


@router.put("/students/eligibility-config", response_model=PlacementSettingsResponse)
async def update_student_eligibility_config(
    payload: StudentEligibilityConfigPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    now = datetime.now(timezone.utc)
    existing = await db.placement_settings.find_one({"college_id": college_id}) or {}
    ac_year = str(existing.get("default_academic_year") or _default_academic_year()).strip()
    email_notif = bool(existing.get("email_notifications", True))

    await db.placement_settings.update_one(
        {"college_id": college_id},
        {
            "$set": {
                "college_id": college_id,
                "college_name": college_name,
                "default_academic_year": ac_year,
                "min_eligible_cgpa": payload.min_eligible_cgpa,
                "max_backlogs": payload.max_allowed_backlogs,
                "email_notifications": email_notif,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )

    # Keep stored `eligible` flag synchronized for students without manual override
    profiles_by_uid: Dict[str, dict] = {}
    async for p in db.user_profiles.find({}):
        uid = str(p.get("user_id") or "")
        if uid:
            profiles_by_uid[uid] = p

    async for u in db.users.find({"role": "student"}):
        uid = str(u["_id"])
        p = profiles_by_uid.get(uid) or {}
        if not _belongs_to_college(
            u.get("college_id") or p.get("college_id"),
            u.get("college_name") or p.get("college"),
            college_id,
            college_name,
        ):
            continue
        if p.get("eligible_override") is not None or p.get("cgpa") is None:
            continue
        try:
            cgpa_val = float(p["cgpa"])
            bl_val = int(p.get("backlogs") or 0)
        except (TypeError, ValueError):
            continue
        new_elig = bool(u.get("is_active", True)) and cgpa_val >= float(payload.min_eligible_cgpa)
        if payload.max_allowed_backlogs is not None and bl_val > int(payload.max_allowed_backlogs):
            new_elig = False
        await db.user_profiles.update_one(
            {"user_id": uid},
            {"$set": {"eligible": new_elig, "updated_at": now}},
        )

    return PlacementSettingsResponse(
        college_id=college_id,
        college_name=college_name,
        default_academic_year=ac_year,
        min_eligible_cgpa=payload.min_eligible_cgpa,
        max_backlogs=payload.max_allowed_backlogs,
        email_notifications=email_notif,
        updated_at=now.isoformat(),
    )


@router.get("/students/{student_id}", response_model=StudentCompleteProfileResponse)
async def get_college_student_profile(
    student_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    min_cgpa = _setting_min_cgpa(settings_doc)
    max_backlogs = _setting_max_backlogs(settings_doc)

    user_doc, profile_doc = await _get_college_student_pair(db, student_id, college_id, college_name)
    return await build_complete_student_profile(
        db=db,
        user_doc=user_doc,
        profile_doc=profile_doc,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
        min_cgpa=min_cgpa,
        max_backlogs=max_backlogs,
    )


@router.post("/students", response_model=StudentCompleteProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_college_student(
    payload: StudentCreatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    min_cgpa = _setting_min_cgpa(settings_doc)
    max_backlogs = _setting_max_backlogs(settings_doc)

    try:
        user_doc, profile_doc = await create_college_student_record(
            db=db,
            payload=payload,
            college_id=college_id,
            college_name=college_name,
            default_academic_year=default_year,
            min_cgpa=min_cgpa,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    await _record_placement_activity(
        db,
        college_id=college_id,
        academic_year=(payload.academic_year or default_year).strip(),
        activity_type="student_registered",
        title=f"Added student {user_doc['full_name']}",
        description=f"USN: {profile_doc.get('usn') or 'N/A'} • Department: {profile_doc.get('department') or 'General'}",
    )

    return await build_complete_student_profile(
        db=db,
        user_doc=user_doc,
        profile_doc=profile_doc,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
        min_cgpa=min_cgpa,
        max_backlogs=max_backlogs,
    )


@router.put("/students/{student_id}", response_model=StudentCompleteProfileResponse)
async def update_college_student(
    student_id: str,
    payload: StudentUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    min_cgpa = _setting_min_cgpa(settings_doc)
    max_backlogs = _setting_max_backlogs(settings_doc)

    user_doc, profile_doc = await _get_college_student_pair(db, student_id, college_id, college_name)
    oid = user_doc["_id"]
    uid = str(oid)
    now = datetime.now(timezone.utc)

    user_updates: Dict[str, Any] = {"updated_at": now}
    profile_updates: Dict[str, Any] = {
        "college": college_name,
        "college_id": college_id,
        "updated_at": now,
    }

    if payload.full_name is not None:
        user_updates["full_name"] = payload.full_name.strip()

    if payload.email is not None:
        new_email = payload.email.strip().lower()
        existing_email = await db.users.find_one({"email": new_email})
        if existing_email and str(existing_email["_id"]) != uid:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Another account already uses email '{new_email}'.",
            )
        user_updates["email"] = new_email

    if payload.usn is not None:
        clean_usn = payload.usn.strip().upper()
        if clean_usn:
            existing_uname = await db.users.find_one({"username": clean_usn.lower()})
            if existing_uname and str(existing_uname["_id"]) != uid:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Another account already uses USN / username '{clean_usn}'.",
                )
            user_updates["username"] = clean_usn.lower()
        profile_updates["usn"] = clean_usn

    if payload.department is not None:
        profile_updates["department"] = payload.department.strip()
        if payload.program is None and not profile_doc.get("program"):
            profile_updates["program"] = payload.department.strip()
    if payload.program is not None:
        profile_updates["program"] = payload.program.strip()
    if payload.semester is not None:
        profile_updates["semester"] = payload.semester.strip()
    if payload.cgpa is not None:
        profile_updates["cgpa"] = payload.cgpa
    if payload.backlogs is not None:
        profile_updates["backlogs"] = payload.backlogs
    if payload.phone is not None:
        profile_updates["phone"] = payload.phone.strip()
    if payload.location is not None:
        profile_updates["location"] = payload.location.strip()
    if payload.headline is not None:
        profile_updates["headline"] = payload.headline.strip()
    if payload.graduation_year is not None:
        profile_updates["graduation_year"] = payload.graduation_year.strip()
    if payload.academic_year is not None:
        profile_updates["academic_year"] = payload.academic_year.strip()
    if payload.placement_status is not None:
        profile_updates["placement_status"] = payload.placement_status
    if payload.skills is not None:
        profile_updates["skills"] = [s.strip() for s in payload.skills if s.strip()]

    if payload.clear_eligible_override:
        profile_updates["eligible_override"] = None
    elif payload.eligible_override is not None:
        profile_updates["eligible_override"] = payload.eligible_override

    # Recompute `eligible` mirror field cleanly
    eff_override = (
        None
        if payload.clear_eligible_override
        else (payload.eligible_override if payload.eligible_override is not None else profile_doc.get("eligible_override"))
    )
    eff_cgpa = payload.cgpa if payload.cgpa is not None else profile_doc.get("cgpa")
    eff_bl = payload.backlogs if payload.backlogs is not None else int(profile_doc.get("backlogs") or 0)
    if eff_override is not None:
        profile_updates["eligible"] = bool(eff_override)
    elif eff_cgpa is not None:
        elig_calc = bool(user_doc.get("is_active", True)) and float(eff_cgpa) >= min_cgpa
        if max_backlogs is not None and int(eff_bl) > max_backlogs:
            elig_calc = False
        profile_updates["eligible"] = elig_calc

    await db.users.update_one({"_id": oid}, {"$set": user_updates})
    await db.user_profiles.update_one(
        {"user_id": uid},
        {"$set": profile_updates, "$setOnInsert": {"created_at": now, "education": [], "experience": [], "skills": []}},
        upsert=True,
    )

    updated_user, updated_profile = await _get_college_student_pair(db, student_id, college_id, college_name)
    return await build_complete_student_profile(
        db=db,
        user_doc=updated_user,
        profile_doc=updated_profile,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
        min_cgpa=min_cgpa,
        max_backlogs=max_backlogs,
    )


@router.patch("/students/{student_id}/status", response_model=StudentCompleteProfileResponse)
async def toggle_college_student_active_status(
    student_id: str,
    payload: StudentStatusTogglePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    min_cgpa = _setting_min_cgpa(settings_doc)
    max_backlogs = _setting_max_backlogs(settings_doc)

    user_doc, _profile_doc = await _get_college_student_pair(db, student_id, college_id, college_name)
    now = datetime.now(timezone.utc)
    await db.users.update_one(
        {"_id": user_doc["_id"]},
        {"$set": {"is_active": payload.is_active, "updated_at": now}},
    )
    await _record_placement_activity(
        db,
        college_id=college_id,
        academic_year=default_year,
        activity_type="student_status_changed",
        title=f"{'Activated' if payload.is_active else 'Deactivated'} {user_doc.get('full_name', 'student')}",
        description="Student account activation status updated by Placement Officer.",
    )
    updated_user, updated_profile = await _get_college_student_pair(db, student_id, college_id, college_name)
    return await build_complete_student_profile(
        db=db,
        user_doc=updated_user,
        profile_doc=updated_profile,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
        min_cgpa=min_cgpa,
        max_backlogs=max_backlogs,
    )


@router.patch("/students/{student_id}/placement-status", response_model=StudentCompleteProfileResponse)
async def update_college_student_placement_status(
    student_id: str,
    payload: StudentPlacementStatusUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    min_cgpa = _setting_min_cgpa(settings_doc)
    max_backlogs = _setting_max_backlogs(settings_doc)

    user_doc, _profile_doc = await _get_college_student_pair(db, student_id, college_id, college_name)
    now = datetime.now(timezone.utc)
    uid = str(user_doc["_id"])

    await db.user_profiles.update_one(
        {"user_id": uid},
        {
            "$set": {
                "placement_status": payload.placement_status,
                "college": college_name,
                "college_id": college_id,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now, "education": [], "experience": [], "skills": []},
        },
        upsert=True,
    )

    act_type = "offer_recorded" if payload.placement_status in ("Selected", "Placed") else (
        "shortlisted" if payload.placement_status == "Shortlisted" else "interview_updated"
    )
    comp_suffix = f" ({payload.company_name.strip()})" if payload.company_name.strip() else ""
    await _record_placement_activity(
        db,
        college_id=college_id,
        academic_year=default_year,
        activity_type=act_type,
        title=f"{user_doc.get('full_name', 'Student')} → {payload.placement_status}{comp_suffix}",
        description=payload.notes.strip() or f"Placement progress updated to {payload.placement_status}.",
    )

    updated_user, updated_profile = await _get_college_student_pair(db, student_id, college_id, college_name)
    return await build_complete_student_profile(
        db=db,
        user_doc=updated_user,
        profile_doc=updated_profile,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
        min_cgpa=min_cgpa,
        max_backlogs=max_backlogs,
    )


# ── Placement Company Management Helpers & Endpoints ──────────────────────────


_COMPANY_STATUS_RANK = {label: idx for idx, label in enumerate(COMPANY_COLLABORATION_STATUSES)}


def _resolve_company_oid(company_id: str) -> ObjectId:
    try:
        return ObjectId(company_id)
    except (InvalidId, Exception):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid company ID.")


async def _get_college_company_doc(
    db: AsyncIOMotorDatabase,
    company_id: str,
    college_id: str,
) -> dict:
    oid = _resolve_company_oid(company_id)
    doc = await db.companies.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    if str(doc.get("college_id") or "").strip().lower() != college_id.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Company belongs to another institution.",
        )
    return doc


def _filter_and_sort_companies(
    items: List[CompanyDirectoryItem],
    *,
    search: str = "",
    industry: str = "",
    location: str = "",
    collaboration_status: str = "",
    archived_filter: str = "active",
    sort_by: str = "name",
    sort_order: str = "asc",
) -> List[CompanyDirectoryItem]:
    filtered = items

    q = (search or "").strip().lower()
    if q:
        filtered = [
            c
            for c in filtered
            if q in c.name.lower()
            or q in c.industry.lower()
            or q in c.location.lower()
            or q in c.hr_name.lower()
            or q in c.hr_email.lower()
        ]

    ind_f = (industry or "").strip().lower()
    if ind_f and ind_f != "all":
        filtered = [c for c in filtered if c.industry.strip().lower() == ind_f]

    loc_f = (location or "").strip().lower()
    if loc_f and loc_f != "all":
        filtered = [c for c in filtered if c.location.strip().lower() == loc_f]

    st_f = (collaboration_status or "").strip().lower()
    if st_f and st_f != "all":
        filtered = [c for c in filtered if c.collaboration_status.strip().lower() == st_f]

    arch_f = (archived_filter or "active").strip().lower()
    if arch_f == "active":
        filtered = [c for c in filtered if not c.is_archived]
    elif arch_f == "archived":
        filtered = [c for c in filtered if c.is_archived]

    reverse = (sort_order or "asc").strip().lower() == "desc"
    sb = (sort_by or "name").strip().lower()

    def _sort_key(c: CompanyDirectoryItem):
        if sb == "industry":
            return (c.industry.lower(), c.name.lower())
        if sb == "location":
            return (c.location.lower(), c.name.lower())
        if sb == "collaboration_status":
            return (_COMPANY_STATUS_RANK.get(c.collaboration_status, 99), c.name.lower())
        if sb == "jobs_offered":
            return (c.total_openings_count, c.name.lower())
        if sb == "students_hired":
            return (c.students_hired, c.drives_count, c.name.lower())
        if sb == "created_at":
            return (c.created_at, c.name.lower())
        return (c.name.lower(), c.industry.lower())

    return sorted(filtered, key=_sort_key, reverse=reverse)


@router.get("/companies", response_model=CompanyDirectoryResponse)
async def list_college_companies(
    search: str = Query("", max_length=120),
    industry: str = Query("", max_length=120),
    location: str = Query("", max_length=150),
    collaboration_status: str = Query("", max_length=40),
    archived: str = Query("active", max_length=20),
    sort_by: str = Query("name", max_length=30),
    sort_order: str = Query("asc", max_length=10),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    dataset = await load_college_companies_dataset(
        db=db,
        college_id=college_id,
        college_name=college_name,
    )
    filtered = _filter_and_sort_companies(
        dataset["items"],
        search=search,
        industry=industry,
        location=location,
        collaboration_status=collaboration_status,
        archived_filter=archived,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    total = len(filtered)
    total_pages = max(1, math.ceil(total / page_size))
    safe_page = min(page, total_pages)
    start = (safe_page - 1) * page_size
    page_items = filtered[start : start + page_size]

    return CompanyDirectoryResponse(
        items=page_items,
        total=total,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
        analytics=dataset["analytics"],
        industries=dataset["industries"],
        locations=dataset["locations"],
    )


@router.get("/companies/export")
async def export_college_companies(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    search: str = Query("", max_length=120),
    industry: str = Query("", max_length=120),
    location: str = Query("", max_length=150),
    collaboration_status: str = Query("", max_length=40),
    archived: str = Query("all", max_length=20),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    dataset = await load_college_companies_dataset(
        db=db,
        college_id=college_id,
        college_name=college_name,
    )
    filtered = _filter_and_sort_companies(
        dataset["items"],
        search=search,
        industry=industry,
        location=location,
        collaboration_status=collaboration_status,
        archived_filter=archived,
    )
    raw, media_type, fname = export_companies_bytes(filtered, format)
    return Response(
        content=raw,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post("/companies/upload-logo")
async def upload_company_logo(
    file: UploadFile = File(...),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _college_name = _resolve_officer_college(current_officer)
    file_bytes = await file.read()
    try:
        mime_type = validate_company_logo_image(file.filename or "logo.png", file_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    cloud = upload_company_logo_asset(
        file_bytes=file_bytes,
        filename=file.filename or "company_logo.png",
        college_id=college_id,
    )
    if cloud and cloud.get("url"):
        return {
            "logo_url": cloud["url"],
            "public_id": cloud.get("public_id"),
            "storage": "cloudinary",
        }

    now = datetime.now(timezone.utc)
    logo_doc = {
        "college_id": college_id,
        "filename": file.filename or "logo.png",
        "content_type": mime_type,
        "data": Binary(file_bytes),
        "created_at": now,
    }
    res = await db.company_logos.insert_one(logo_doc)
    logo_id = str(res.inserted_id)
    return {
        "logo_url": f"/api/placement/companies/logos/{logo_id}",
        "public_id": logo_id,
        "storage": "mongodb",
    }


@router.get("/companies/logos/{logo_id}")
async def get_company_logo_binary(
    logo_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    oid = _resolve_company_oid(logo_id)
    doc = await db.company_logos.find_one({"_id": oid})
    if not doc or not doc.get("data"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Logo not found.")
    return Response(
        content=bytes(doc["data"]),
        media_type=str(doc.get("content_type") or "image/png"),
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/companies/{company_id}", response_model=CompanyCompleteProfileResponse)
async def get_college_company_profile(
    company_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()
    comp_doc = await _get_college_company_doc(db, company_id, college_id)
    return await build_complete_company_profile(
        db=db,
        company_doc=comp_doc,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
    )


@router.post("/companies", response_model=CompanyCompleteProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_college_company(
    payload: CompanyCreatePayload,
    current_officer: dict = Depends(require_placement_permission("company_management", "create")),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    clean_name = re.sub(r"\s+", " ", payload.name.strip())
    norm_key = clean_name.lower()

    # Duplicate check within same college
    async for existing in db.companies.find({"college_id": college_id}):
        ex_name = re.sub(r"\s+", " ", str(existing.get("name") or "").strip()).lower()
        if ex_name == norm_key:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Company '{existing.get('name')}' is already registered for your college.",
            )

    try:
        website_url = normalize_http_url(payload.website)
        linkedin_url = normalize_http_url(payload.linkedin_url)
        logo_url = normalize_logo_src(payload.logo_url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    now = datetime.now(timezone.utc)
    is_archived = payload.collaboration_status == "Inactive"
    doc = {
        "college_id": college_id,
        "college_name": college_name,
        "name": clean_name,
        "name_normalized": norm_key,
        "logo_url": logo_url,
        "industry": payload.industry.strip(),
        "domain": payload.industry.strip(),
        "website": website_url,
        "description": payload.description.strip(),
        "location": payload.location.strip(),
        "company_size": payload.company_size.strip(),
        "hr_name": payload.hr_name.strip(),
        "hr_email": str(payload.hr_email).strip().lower() if payload.hr_email else "",
        "hr_phone": payload.hr_phone.strip(),
        "linkedin_url": linkedin_url,
        "collaboration_status": payload.collaboration_status,
        "is_archived": is_archived,
        "follow_up_date": payload.follow_up_date.strip(),
        "partnership_agreement": payload.partnership_agreement.strip(),
        "notes": payload.notes.strip(),
        "communication_logs": [],
        "created_at": now,
        "updated_at": now,
    }
    res = await db.companies.insert_one(doc)
    doc["_id"] = res.inserted_id
    cid = str(res.inserted_id)

    await db.placement_activities.insert_one({
        "college_id": college_id,
        "company_id": cid,
        "academic_year": default_year,
        "activity_type": "company_registered",
        "title": f"Registered company {clean_name}",
        "description": f"Industry: {payload.industry.strip() or 'General'} • Status: {payload.collaboration_status}",
        "created_at": now,
    })

    return await build_complete_company_profile(
        db=db,
        company_doc=doc,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
    )


@router.put("/companies/{company_id}", response_model=CompanyCompleteProfileResponse)
async def update_college_company(
    company_id: str,
    payload: CompanyUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    comp_doc = await _get_college_company_doc(db, company_id, college_id)
    oid = comp_doc["_id"]
    now = datetime.now(timezone.utc)
    updates: Dict[str, Any] = {"updated_at": now}

    if payload.name is not None:
        clean_name = re.sub(r"\s+", " ", payload.name.strip())
        norm_key = clean_name.lower()
        async for existing in db.companies.find({"college_id": college_id}):
            if str(existing["_id"]) == company_id:
                continue
            if re.sub(r"\s+", " ", str(existing.get("name") or "").strip()).lower() == norm_key:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Another company named '{existing.get('name')}' already exists.",
                )
        updates["name"] = clean_name
        updates["name_normalized"] = norm_key

    try:
        if payload.website is not None:
            updates["website"] = normalize_http_url(payload.website)
        if payload.linkedin_url is not None:
            updates["linkedin_url"] = normalize_http_url(payload.linkedin_url)
        if payload.logo_url is not None:
            updates["logo_url"] = normalize_logo_src(payload.logo_url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if payload.industry is not None:
        updates["industry"] = payload.industry.strip()
        updates["domain"] = payload.industry.strip()
    if payload.description is not None:
        updates["description"] = payload.description.strip()
    if payload.location is not None:
        updates["location"] = payload.location.strip()
    if payload.company_size is not None:
        updates["company_size"] = payload.company_size.strip()
    if payload.hr_name is not None:
        updates["hr_name"] = payload.hr_name.strip()
    if "hr_email" in payload.model_fields_set:
        updates["hr_email"] = str(payload.hr_email).strip().lower() if payload.hr_email else ""
    if payload.hr_phone is not None:
        updates["hr_phone"] = payload.hr_phone.strip()
    if payload.collaboration_status is not None:
        updates["collaboration_status"] = payload.collaboration_status
        updates["is_archived"] = payload.collaboration_status == "Inactive"
    if payload.follow_up_date is not None:
        updates["follow_up_date"] = payload.follow_up_date.strip()
    if payload.partnership_agreement is not None:
        updates["partnership_agreement"] = payload.partnership_agreement.strip()
    if payload.notes is not None:
        updates["notes"] = payload.notes.strip()

    await db.companies.update_one({"_id": oid}, {"$set": updates})
    updated_doc = await _get_college_company_doc(db, company_id, college_id)
    return await build_complete_company_profile(
        db=db,
        company_doc=updated_doc,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
    )


@router.patch("/companies/{company_id}/status", response_model=CompanyCompleteProfileResponse)
async def update_college_company_status(
    company_id: str,
    payload: CompanyStatusUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    comp_doc = await _get_college_company_doc(db, company_id, college_id)
    now = datetime.now(timezone.utc)
    is_archived = payload.collaboration_status == "Inactive"

    await db.companies.update_one(
        {"_id": comp_doc["_id"]},
        {
            "$set": {
                "collaboration_status": payload.collaboration_status,
                "is_archived": is_archived,
                "updated_at": now,
            }
        },
    )
    await db.placement_activities.insert_one({
        "college_id": college_id,
        "company_id": company_id,
        "academic_year": default_year,
        "activity_type": "company_status_updated",
        "title": f"{comp_doc.get('name')} → {payload.collaboration_status}",
        "description": payload.notes.strip() or f"Collaboration status updated to {payload.collaboration_status}.",
        "created_at": now,
    })
    updated_doc = await _get_college_company_doc(db, company_id, college_id)
    return await build_complete_company_profile(
        db=db,
        company_doc=updated_doc,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
    )


@router.patch("/companies/{company_id}/archive", response_model=CompanyCompleteProfileResponse)
async def archive_or_restore_college_company(
    company_id: str,
    payload: CompanyArchivePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    comp_doc = await _get_college_company_doc(db, company_id, college_id)
    now = datetime.now(timezone.utc)
    next_status = "Inactive" if payload.is_archived else (
        "Prospect" if comp_doc.get("collaboration_status") == "Inactive" else comp_doc.get("collaboration_status", "Prospect")
    )

    await db.companies.update_one(
        {"_id": comp_doc["_id"]},
        {
            "$set": {
                "is_archived": payload.is_archived,
                "collaboration_status": next_status,
                "updated_at": now,
            }
        },
    )
    await db.placement_activities.insert_one({
        "college_id": college_id,
        "company_id": company_id,
        "academic_year": default_year,
        "activity_type": "company_archived" if payload.is_archived else "company_restored",
        "title": f"{'Archived' if payload.is_archived else 'Restored'} {comp_doc.get('name')}",
        "description": "Historical drives and hiring records remain preserved.",
        "created_at": now,
    })
    updated_doc = await _get_college_company_doc(db, company_id, college_id)
    return await build_complete_company_profile(
        db=db,
        company_doc=updated_doc,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
    )


@router.post("/companies/{company_id}/communications", response_model=CompanyCompleteProfileResponse)
async def add_company_communication_log(
    company_id: str,
    payload: CompanyCommunicationPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    comp_doc = await _get_college_company_doc(db, company_id, college_id)
    now = datetime.now(timezone.utc)
    entry = CompanyCommunicationLog(
        id=str(uuid.uuid4())[:12],
        log_type=payload.log_type,
        summary=payload.summary.strip(),
        discussed_by=str(current_officer.get("full_name") or "Placement Officer"),
        meeting_date=payload.meeting_date.strip() or now.date().isoformat(),
        follow_up_date=payload.follow_up_date.strip(),
        created_at=now.isoformat(),
    ).model_dump()

    logs = list(comp_doc.get("communication_logs") or [])
    logs.append(entry)

    set_fields: Dict[str, Any] = {
        "communication_logs": logs,
        "updated_at": now,
    }
    if payload.follow_up_date.strip():
        set_fields["follow_up_date"] = payload.follow_up_date.strip()
    if payload.partnership_agreement is not None:
        set_fields["partnership_agreement"] = payload.partnership_agreement.strip()

    await db.companies.update_one({"_id": comp_doc["_id"]}, {"$set": set_fields})
    await db.placement_activities.insert_one({
        "college_id": college_id,
        "company_id": company_id,
        "academic_year": default_year,
        "activity_type": "company_communication",
        "title": f"{comp_doc.get('name')} • {payload.log_type.title()}",
        "description": payload.summary.strip()[:200],
        "created_at": now,
    })
    updated_doc = await _get_college_company_doc(db, company_id, college_id)
    return await build_complete_company_profile(
        db=db,
        company_doc=updated_doc,
        college_id=college_id,
        college_name=college_name,
        default_academic_year=default_year,
    )


@router.post("/companies/{company_id}/drives", response_model=CompanyDriveRecord, status_code=status.HTTP_201_CREATED)
async def create_company_recruitment_drive(
    company_id: str,
    payload: CompanyDriveCreatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    comp_doc = await _get_college_company_doc(db, company_id, college_id)
    cname = str(comp_doc.get("name") or "")
    ac_year = (payload.academic_year or default_year).strip()
    now = datetime.now(timezone.utc)

    drive_doc = {
        "college_id": college_id,
        "company_id": company_id,
        "company_name": cname,
        "title": f"{cname} — {payload.job_role.strip()}",
        "job_role": payload.job_role.strip(),
        "drive_date": payload.drive_date.strip(),
        "registration_deadline": payload.registration_deadline.strip(),
        "vacancies": payload.vacancies,
        "salary_package": payload.salary_package.strip(),
        "min_cgpa": payload.min_cgpa,
        "max_backlogs": payload.max_backlogs,
        "branches_eligible": [b.strip() for b in payload.branches_eligible if b.strip()],
        "registered_student_ids": [],
        "shortlisted_student_ids": [],
        "selected_student_ids": [],
        "status": payload.status,
        "academic_year": ac_year,
        "created_at": now,
        "updated_at": now,
    }
    res = await db.placement_drives.insert_one(drive_doc)

    if payload.status in ("upcoming", "ongoing") and comp_doc.get("collaboration_status") in ("Prospect", "Contacted", "Interested"):
        await db.companies.update_one(
            {"_id": comp_doc["_id"]},
            {"$set": {"collaboration_status": "Recruitment Ongoing", "is_archived": False, "updated_at": now}},
        )

    await db.placement_activities.insert_one({
        "college_id": college_id,
        "company_id": company_id,
        "academic_year": ac_year,
        "activity_type": "drive_created",
        "title": f"Drive scheduled: {cname} ({payload.job_role.strip()})",
        "description": f"Drive Date: {payload.drive_date.strip()} • Vacancies: {payload.vacancies}",
        "created_at": now,
    })

    return CompanyDriveRecord(
        id=str(res.inserted_id),
        company_id=company_id,
        company_name=cname,
        job_role=drive_doc["job_role"],
        title=drive_doc["title"],
        drive_date=drive_doc["drive_date"],
        registration_deadline=drive_doc["registration_deadline"],
        vacancies=drive_doc["vacancies"],
        salary_package=drive_doc["salary_package"],
        min_cgpa=drive_doc["min_cgpa"],
        max_backlogs=drive_doc["max_backlogs"],
        branches_eligible=drive_doc["branches_eligible"],
        status=drive_doc["status"],
        academic_year=ac_year,
    )


@router.post("/companies/{company_id}/jobs", response_model=CompanyJobListingSummary, status_code=status.HTTP_201_CREATED)
async def create_company_job_or_internship(
    company_id: str,
    payload: CompanyJobCreatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    comp_doc = await _get_college_company_doc(db, company_id, college_id)
    cname = str(comp_doc.get("name") or "")
    now = datetime.now(timezone.utc)

    job_doc: Dict[str, Any] = {
        "college_id": college_id,
        "college_name": _college_name,
        "company_id": company_id,
        "company_name": cname,
        "title": payload.title.strip(),
        "job_type": payload.job_type,
        "work_mode": payload.work_mode,
        "location": (payload.location or comp_doc.get("location") or "").strip(),
        "salary": payload.salary.strip(),
        "description": payload.description.strip(),
        "skills_required": [s.strip() for s in payload.skills_required if s.strip()],
        "vacancies": payload.vacancies,
        "external_url": str(comp_doc.get("website") or ""),
        "source": "college_placement",
        "opportunity_type": "internship" if payload.job_type == "Internship" else "job",
        "opportunity_status": "Applications Open",
        "employment_type": payload.job_type,
        "is_active": True,
        "posted_at": now,
        "created_at": now,
        "updated_at": now,
    }
    res = await db.jobs.insert_one(job_doc)

    await db.placement_activities.insert_one({
        "college_id": college_id,
        "company_id": company_id,
        "academic_year": default_year,
        "activity_type": "job_posted",
        "title": f"Opening added: {cname} — {payload.title.strip()}",
        "description": f"{payload.job_type} • {payload.work_mode} • {payload.vacancies} vacancy(ies)",
        "created_at": now,
    })

    return CompanyJobListingSummary(
        id=str(res.inserted_id),
        title=job_doc["title"],
        job_type=job_doc["job_type"],
        work_mode=job_doc["work_mode"],
        location=job_doc["location"],
        salary=job_doc["salary"],
        skills_required=job_doc["skills_required"],
        vacancies=job_doc["vacancies"],
        applicants_count=0,
        is_active=True,
        posted_at=now.isoformat(),
    )


# ── Placement Job & Internship Opportunity Management Endpoints ───────────────


def _resolve_opp_oid(opp_id: str) -> ObjectId:
    try:
        return ObjectId(opp_id)
    except (InvalidId, Exception):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid opportunity ID.")


async def _get_college_opportunity_doc(
    db: AsyncIOMotorDatabase,
    opp_id: str,
    college_id: str,
) -> dict:
    oid = _resolve_opp_oid(opp_id)
    doc = await db.jobs.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found.")
    if str(doc.get("college_id") or "").strip().lower() != college_id.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Opportunity belongs to another institution.",
        )
    return doc


@router.get("/opportunities", response_model=OpportunityDirectoryResponse)
async def list_college_opportunities(
    search: str = Query("", max_length=120),
    opportunity_type: str = Query("all", max_length=20),
    opp_status: str = Query("all", max_length=40),
    company_id: str = Query("", max_length=80),
    department: str = Query("", max_length=100),
    sort_by: str = Query("created_at", max_length=30),
    sort_order: str = Query("desc", max_length=10),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    dataset = await load_college_opportunities_dataset(
        db=db, college_id=college_id, college_name=college_name
    )

    filtered: List[OpportunityDirectoryItem] = dataset["items"]
    q = (search or "").strip().lower()
    if q:
        filtered = [
            o
            for o in filtered
            if q in o.title.lower()
            or q in o.company_name.lower()
            or q in o.job_category.lower()
            or q in o.location.lower()
            or any(q in s.lower() for s in o.skills_required)
        ]

    ot_f = (opportunity_type or "all").strip().lower()
    if ot_f in ("job", "internship"):
        filtered = [o for o in filtered if o.opportunity_type == ot_f]

    st_f = (opp_status or "all").strip().lower()
    if st_f and st_f != "all":
        filtered = [o for o in filtered if o.opportunity_status.lower() == st_f]

    cid_f = (company_id or "").strip()
    if cid_f and cid_f != "all":
        filtered = [o for o in filtered if o.company_id == cid_f]

    dept_f = (department or "").strip().lower()
    if dept_f and dept_f != "all":
        filtered = [
            o
            for o in filtered
            if not o.eligible_departments
            or any(d.lower() == dept_f for d in o.eligible_departments)
        ]

    reverse = (sort_order or "desc").strip().lower() == "desc"
    sb = (sort_by or "created_at").strip().lower()

    def _sort_key(o: OpportunityDirectoryItem):
        if sb == "title":
            return (o.title.lower(), o.company_name.lower())
        if sb == "company":
            return (o.company_name.lower(), o.title.lower())
        if sb == "applications":
            return (o.applications_count, o.title.lower())
        if sb == "deadline":
            return (o.application_deadline or "9999-12-31", o.title.lower())
        return (o.created_at, o.title.lower())

    filtered = sorted(filtered, key=_sort_key, reverse=reverse)

    total = len(filtered)
    total_pages = max(1, math.ceil(total / page_size))
    safe_page = min(page, total_pages)
    start = (safe_page - 1) * page_size
    page_items = filtered[start : start + page_size]

    return OpportunityDirectoryResponse(
        items=page_items,
        total=total,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
        analytics=dataset["analytics"],
        companies=dataset["companies"],
        departments=dataset["departments"],
    )


@router.post("/opportunities", response_model=OpportunityCompleteDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_college_opportunity(
    payload: OpportunityCreatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    comp_doc = await _get_college_company_doc(db, payload.company_id, college_id)
    cname = str(comp_doc.get("name") or "").strip()
    now = datetime.now(timezone.utc)

    is_internship = payload.opportunity_type == "internship"
    job_type_str = "Internship" if is_internship else (
        payload.employment_type if payload.employment_type != "Internship" else "Full-Time"
    )
    comp_salary = (payload.stipend or payload.salary) if is_internship else payload.salary
    is_active = payload.opportunity_status in ACTIVE_OPPORTUNITY_STATUSES

    opp_doc: Dict[str, Any] = {
        "college_id": college_id,
        "college_name": college_name,
        "company_id": str(comp_doc["_id"]),
        "company_name": cname,
        "company_logo_url": str(comp_doc.get("logo_url") or ""),
        "opportunity_type": payload.opportunity_type,
        "title": payload.title.strip(),
        "description": payload.description.strip(),
        "job_category": payload.job_category.strip(),
        "skills_required": [s.strip() for s in payload.skills_required if s.strip()],
        "soft_skills_required": [s.strip() for s in payload.soft_skills_required if s.strip()],
        "required_qualifications": payload.required_qualifications.strip(),
        "eligible_departments": [d.strip() for d in payload.eligible_departments if d.strip()],
        "min_cgpa": payload.min_cgpa,
        "max_backlogs": payload.max_backlogs,
        "graduation_year": payload.graduation_year.strip(),
        "location": (payload.location or str(comp_doc.get("location") or "")).strip(),
        "work_mode": payload.work_mode,
        "job_type": job_type_str,
        "employment_type": job_type_str,
        "salary": comp_salary.strip(),
        "stipend": (payload.stipend or comp_salary).strip() if is_internship else "",
        "duration": payload.duration.strip() if is_internship else "",
        "start_date": payload.start_date.strip() if is_internship else "",
        "ppo_possible": bool(payload.ppo_possible) if is_internship else False,
        "application_deadline": payload.application_deadline.strip(),
        "vacancies": payload.vacancies,
        "selection_process": payload.selection_process.strip(),
        "additional_requirements": payload.additional_requirements.strip(),
        "opportunity_status": payload.opportunity_status,
        "external_url": str(comp_doc.get("website") or ""),
        "source": "college_placement",
        "is_active": is_active,
        "posted_at": now,
        "created_at": now,
        "updated_at": now,
    }
    res = await db.jobs.insert_one(opp_doc)
    opp_doc["_id"] = res.inserted_id

    if is_active:
        notified = await notify_students_for_opportunity(
            db=db,
            opp_doc=opp_doc,
            college_id=college_id,
            college_name=college_name,
            kind="opportunity_published",
        )
        await _record_placement_activity(
            db,
            college_id=college_id,
            academic_year=default_year,
            activity_type="opportunity_published",
            title=f"Published {payload.opportunity_type}: {opp_doc['title']} @ {cname}",
            description=f"{payload.vacancies} opening(s) • Notified {notified} student(s).",
        )

    return await build_complete_opportunity_detail(
        db=db, opp_doc=opp_doc, college_id=college_id, college_name=college_name
    )


@router.post("/opportunities/archive-expired")
async def archive_expired_college_opportunities(
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, _college_name = _resolve_officer_college(current_officer)
    now = datetime.now(timezone.utc)
    archived_count = 0
    async for doc in db.jobs.find({"college_id": college_id}):
        eff = resolve_effective_opportunity_status(doc) if hasattr(doc, "get") else ""
        if eff in ("Deadline Passed", "Closed"):
            await db.jobs.update_one(
                {"_id": doc["_id"]},
                {"$set": {"opportunity_status": "Archived", "is_active": False, "updated_at": now}},
            )
            archived_count += 1
    return {"archived_count": archived_count}


@router.get("/opportunities/{opp_id}", response_model=OpportunityCompleteDetailResponse)
async def get_college_opportunity_detail(
    opp_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    opp_doc = await _get_college_opportunity_doc(db, opp_id, college_id)
    return await build_complete_opportunity_detail(
        db=db, opp_doc=opp_doc, college_id=college_id, college_name=college_name
    )


@router.put("/opportunities/{opp_id}", response_model=OpportunityCompleteDetailResponse)
async def update_college_opportunity(
    opp_id: str,
    payload: OpportunityUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    opp_doc = await _get_college_opportunity_doc(db, opp_id, college_id)
    was_active = str(opp_doc.get("opportunity_status") or "") in ACTIVE_OPPORTUNITY_STATUSES
    now = datetime.now(timezone.utc)

    updates: Dict[str, Any] = {"updated_at": now}
    if payload.company_id is not None:
        comp_doc = await _get_college_company_doc(db, payload.company_id, college_id)
        updates["company_id"] = str(comp_doc["_id"])
        updates["company_name"] = str(comp_doc.get("name") or "")
        updates["company_logo_url"] = str(comp_doc.get("logo_url") or "")
    if payload.opportunity_type is not None:
        updates["opportunity_type"] = payload.opportunity_type
    if payload.title is not None:
        updates["title"] = payload.title.strip()
    if payload.description is not None:
        updates["description"] = payload.description.strip()
    if payload.job_category is not None:
        updates["job_category"] = payload.job_category.strip()
    if payload.skills_required is not None:
        updates["skills_required"] = [s.strip() for s in payload.skills_required if s.strip()]
    if payload.soft_skills_required is not None:
        updates["soft_skills_required"] = [s.strip() for s in payload.soft_skills_required if s.strip()]
    if payload.required_qualifications is not None:
        updates["required_qualifications"] = payload.required_qualifications.strip()
    if payload.eligible_departments is not None:
        updates["eligible_departments"] = [d.strip() for d in payload.eligible_departments if d.strip()]
    if "min_cgpa" in payload.model_fields_set:
        updates["min_cgpa"] = payload.min_cgpa
    if "max_backlogs" in payload.model_fields_set:
        updates["max_backlogs"] = payload.max_backlogs
    if payload.graduation_year is not None:
        updates["graduation_year"] = payload.graduation_year.strip()
    if payload.location is not None:
        updates["location"] = payload.location.strip()
    if payload.work_mode is not None:
        updates["work_mode"] = payload.work_mode
    if payload.employment_type is not None:
        updates["employment_type"] = payload.employment_type
        updates["job_type"] = payload.employment_type
    if payload.salary is not None:
        updates["salary"] = payload.salary.strip()
    if payload.stipend is not None:
        updates["stipend"] = payload.stipend.strip()
        if (payload.opportunity_type or opp_doc.get("opportunity_type")) == "internship" and not payload.salary:
            updates["salary"] = payload.stipend.strip()
    if payload.duration is not None:
        updates["duration"] = payload.duration.strip()
    if payload.start_date is not None:
        updates["start_date"] = payload.start_date.strip()
    if payload.ppo_possible is not None:
        updates["ppo_possible"] = payload.ppo_possible
    if payload.application_deadline is not None:
        updates["application_deadline"] = payload.application_deadline.strip()
    if payload.vacancies is not None:
        updates["vacancies"] = payload.vacancies
    if payload.selection_process is not None:
        updates["selection_process"] = payload.selection_process.strip()
    if payload.additional_requirements is not None:
        updates["additional_requirements"] = payload.additional_requirements.strip()
    if payload.opportunity_status is not None:
        updates["opportunity_status"] = payload.opportunity_status
        updates["is_active"] = payload.opportunity_status in ACTIVE_OPPORTUNITY_STATUSES

    await db.jobs.update_one({"_id": opp_doc["_id"]}, {"$set": updates})
    updated_doc = await _get_college_opportunity_doc(db, opp_id, college_id)

    now_active = str(updated_doc.get("opportunity_status") or "") in ACTIVE_OPPORTUNITY_STATUSES
    if not was_active and now_active:
        await notify_students_for_opportunity(
            db=db,
            opp_doc=updated_doc,
            college_id=college_id,
            college_name=college_name,
            kind="opportunity_published",
        )

    return await build_complete_opportunity_detail(
        db=db, opp_doc=updated_doc, college_id=college_id, college_name=college_name
    )


@router.patch("/opportunities/{opp_id}/status", response_model=OpportunityCompleteDetailResponse)
async def update_college_opportunity_status(
    opp_id: str,
    payload: OpportunityStatusPayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    opp_doc = await _get_college_opportunity_doc(db, opp_id, college_id)
    was_active = str(opp_doc.get("opportunity_status") or "") in ACTIVE_OPPORTUNITY_STATUSES
    now_active = payload.status in ACTIVE_OPPORTUNITY_STATUSES
    now = datetime.now(timezone.utc)

    set_fields: Dict[str, Any] = {
        "opportunity_status": payload.status,
        "is_active": now_active,
        "updated_at": now,
    }
    if not was_active and now_active:
        set_fields["posted_at"] = now

    await db.jobs.update_one({"_id": opp_doc["_id"]}, {"$set": set_fields})
    updated_doc = await _get_college_opportunity_doc(db, opp_id, college_id)

    if not was_active and now_active:
        notified = await notify_students_for_opportunity(
            db=db,
            opp_doc=updated_doc,
            college_id=college_id,
            college_name=college_name,
            kind="opportunity_published",
        )
        await _record_placement_activity(
            db,
            college_id=college_id,
            academic_year=default_year,
            activity_type="opportunity_published",
            title=f"Opened applications: {updated_doc.get('title')} @ {updated_doc.get('company_name')}",
            description=f"Status: {payload.status} • Notified {notified} student(s).",
        )

    return await build_complete_opportunity_detail(
        db=db, opp_doc=updated_doc, college_id=college_id, college_name=college_name
    )


@router.post("/opportunities/{opp_id}/duplicate", response_model=OpportunityCompleteDetailResponse, status_code=status.HTTP_201_CREATED)
async def duplicate_college_opportunity(
    opp_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    src = await _get_college_opportunity_doc(db, opp_id, college_id)
    now = datetime.now(timezone.utc)

    cloned = {
        k: v
        for k, v in src.items()
        if k not in ("_id", "ai_match_result", "created_at", "updated_at", "posted_at")
    }
    cloned["title"] = f"{src.get('title', 'Opportunity')} (Copy)"[:180]
    cloned["opportunity_status"] = "Draft"
    cloned["is_active"] = False
    cloned["created_at"] = now
    cloned["updated_at"] = now
    cloned["posted_at"] = now

    res = await db.jobs.insert_one(cloned)
    cloned["_id"] = res.inserted_id
    return await build_complete_opportunity_detail(
        db=db, opp_doc=cloned, college_id=college_id, college_name=college_name
    )


@router.post("/opportunities/{opp_id}/ai-match", response_model=AIMatchRunResult)
async def ai_match_students_for_opportunity(
    opp_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    opp_doc = await _get_college_opportunity_doc(db, opp_id, college_id)
    try:
        return await run_ai_student_matching_for_opportunity(
            db=db, opp_doc=opp_doc, college_id=college_id, college_name=college_name
        )
    except AIGatewayUnavailableError as exc:
        logger.warning("AI student matching unavailable for opportunity %s: %s", opp_id, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"AI matching providers (Gemini, Groq, OpenRouter) failed or are unavailable: {exc}",
        )


@router.post("/opportunities/{opp_id}/notify-deadline")
async def send_opportunity_deadline_notifications(
    opp_id: str,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    opp_doc = await _get_college_opportunity_doc(db, opp_id, college_id)
    count = await notify_students_for_opportunity(
        db=db,
        opp_doc=opp_doc,
        college_id=college_id,
        college_name=college_name,
        kind="deadline_reminder",
    )
    return {"notified_count": count}


@router.patch("/opportunities/{opp_id}/applications/{app_id}", response_model=OpportunityApplicationItem)
async def update_opportunity_student_application(
    opp_id: str,
    app_id: str,
    payload: OpportunityApplicationUpdatePayload,
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    default_year = str(settings_doc.get("default_academic_year") or _default_academic_year()).strip()

    opp_doc = await _get_college_opportunity_doc(db, opp_id, college_id)
    app_oid = _resolve_opp_oid(app_id)
    app_doc = await db.applications.find_one({"_id": app_oid, "job_id": opp_id})
    if not app_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found for this opportunity.")

    student_uid = str(app_doc.get("user_id") or "")
    now = datetime.now(timezone.utc)
    history = list(app_doc.get("status_history") or [])
    if not history and app_doc.get("status"):
        history.append({
            "id": str(ObjectId()),
            "status": str(app_doc.get("status") or "Applied"),
            "previous_status": None,
            "note": str(app_doc.get("notes") or "Application submitted"),
            "changed_by": "Student",
            "changed_at": app_doc.get("applied_at") or now,
        })
    history.append({
        "id": str(ObjectId()),
        "status": payload.status,
        "previous_status": str(app_doc.get("status") or "Applied"),
        "note": payload.reason.strip() or f"Updated by Placement Officer to '{payload.status}'",
        "changed_by": "Placement Officer",
        "changed_at": now,
    })
    upd: Dict[str, Any] = {
        "status": payload.status,
        "status_history": history,
        "updated_at": now,
    }
    if payload.status == "Rejected":
        upd["rejection_reason"] = payload.reason.strip()
    elif payload.reason.strip():
        upd["notes"] = payload.reason.strip()

    await db.applications.update_one({"_id": app_oid}, {"$set": upd})

    mapped_placement_status = APPLICATION_STATUS_TO_PLACEMENT.get(payload.status)
    if mapped_placement_status and student_uid:
        await db.user_profiles.update_one(
            {"user_id": student_uid},
            {"$set": {"placement_status": mapped_placement_status, "updated_at": now}},
        )

    await notify_student_application_status(
        db=db,
        student_id=student_uid,
        college_id=college_id,
        opportunity_id=opp_id,
        title=str(opp_doc.get("title") or "Opportunity"),
        company_name=str(opp_doc.get("company_name") or "Company"),
        new_status=payload.status,
        reason=payload.reason,
    )

    await _record_placement_activity(
        db,
        college_id=college_id,
        academic_year=default_year,
        activity_type="shortlisted" if payload.status == "Shortlisted" else "interview_updated",
        title=f"Application → {payload.status} ({opp_doc.get('title')})",
        description=payload.reason.strip() or f"Updated status for student {student_uid} at {opp_doc.get('company_name')}.",
    )

    detail = await build_complete_opportunity_detail(
        db=db, opp_doc=opp_doc, college_id=college_id, college_name=college_name
    )
    match = next((a for a in detail.applications if a.id == app_id), None)
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Updated application not found.")
    return match


@router.get("/opportunities/{opp_id}/applications/export")
async def export_opportunity_applications(
    opp_id: str,
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    current_officer: dict = Depends(get_current_placement_officer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    college_id, college_name = _resolve_officer_college(current_officer)
    opp_doc = await _get_college_opportunity_doc(db, opp_id, college_id)
    detail = await build_complete_opportunity_detail(
        db=db, opp_doc=opp_doc, college_id=college_id, college_name=college_name
    )
    raw, media_type, fname = export_opportunity_applications_bytes(
        detail.title, detail.applications, format
    )
    return Response(
        content=raw,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
