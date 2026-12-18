"""
app/services/placement_analytics_service.py
-------------------------------------------
Service layer for Placement Officer Analytics & Reports
(`/placement/analytics` and `/api/placement/analytics`).

Computes college-isolated, deduplicated metrics strictly from live MongoDB
collections (`users`, `user_profiles`, `companies`, `jobs`, `placement_drives`,
`placement_drive_registrations`, `placement_interviews`,
`placement_interview_participants`, `placement_offers`, `applications`,
`placement_settings`), using MongoDB aggregation pipelines when running against
Motor collections and cleanly degrading for in-memory test collections.
"""
from __future__ import annotations

import csv
import io
import math
import re
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import openpyxl
from openpyxl.styles import Font, PatternFill
from motor.motor_asyncio import AsyncIOMotorDatabase
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas.placement_analytics import (
    AnalyticsAppliedFilters,
    AnalyticsFilterOptions,
    AnalyticsOverviewResponse,
    AnalyticsReportPreviewResponse,
    CompanyAnalyticsRow,
    CompanySalarySummaryItem,
    CompanyStatisticsResponse,
    DepartmentAnalyticsRow,
    DepartmentImprovementPoint,
    DepartmentSalaryComparisonItem,
    DepartmentStatisticsResponse,
    FunnelStageItem,
    InternshipVsFullTimePoint,
    MonthlyTrendPoint,
    PlacementSplitItem,
    PlacementStatisticsResponse,
    PlacementTrendsResponse,
    RecruitmentStatisticsResponse,
    SalaryDistributionBucket,
    SalaryStatisticsResponse,
    StudentAnalyticsItem,
    StudentStatisticsResponse,
    YearComparisonResponse,
    YearPlacementStatItem,
)
from app.services.placement_students_service import (
    belongs_to_college,
    extract_student_department,
    extract_student_usn,
    normalize_placement_status,
)


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return val.isoformat()
    if val is not None and hasattr(val, "isoformat"):
        return str(val.isoformat())
    return str(val or "")


def default_academic_year() -> str:
    now = datetime.now(timezone.utc)
    start_yr = now.year if now.month >= 6 else now.year - 1
    return f"{start_yr}-{str(start_yr + 1)[-2:]}"


def previous_academic_year(ac_year: str) -> Optional[str]:
    m = re.match(r"^(\d{4})-(\d{2,4})$", (ac_year or "").strip())
    if not m:
        return None
    y1 = int(m.group(1))
    prev = y1 - 1
    return f"{prev}-{str(prev + 1)[-2:]}"


def infer_academic_year_from_date(raw_date: Any, fallback: str) -> str:
    s = str(raw_date or "").strip()[:10]
    m = re.match(r"^(\d{4})-(\d{2})", s)
    if not m:
        return fallback
    yr = int(m.group(1))
    mo = int(m.group(2))
    start_yr = yr if mo >= 6 else yr - 1
    return f"{start_yr}-{str(start_yr + 1)[-2:]}"


def normalize_job_type(raw_type: Any, role_title: Any = "") -> str:
    text = f"{raw_type or ''} {role_title or ''}".strip().lower()
    if "intern" in text:
        return "Internship"
    return "Full-Time"


def parse_package_lpa(raw_val: Any, job_type: str = "Full-Time") -> Optional[float]:
    """
    Convert package/CTC strings or numbers into annual LPA (`float > 0`),
    returning `None` when package information is missing or undisclosed so
    missing salaries are never counted as 0 LPA.
    """
    if raw_val is None or isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, (int, float)):
        num = float(raw_val)
        if num <= 0 or math.isnan(num) or math.isinf(num):
            return None
        if num >= 10000:
            return round(num / 100000.0, 2)
        return round(num, 2)

    s = str(raw_val).strip()
    if not s:
        return None
    low = s.lower()
    if any(tok in low for tok in ("not disclosed", "undisclosed", "tbd", "n/a", "na", "unpaid", "none")):
        return None

    # Monthly internship stipends without explicit LPA/annum should not distort LPA stats
    if ("/mo" in low or "per month" in low or "monthly" in low or "stipend" in low) and "lpa" not in low:
        return None

    cleaned = s.replace(",", "").replace("₹", "").replace("Rs.", "").replace("INR", "")
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", cleaned)]
    if not nums:
        return None

    # Handle ranges like "6 - 8 LPA" -> midpoint; otherwise first value
    val = (nums[0] + nums[1]) / 2.0 if len(nums) >= 2 and ("-" in cleaned or "to" in low) else nums[0]
    if val <= 0:
        return None

    if "lpa" in low or "lakh" in low or "lac" in low:
        return round(val, 2)
    if val >= 10000:
        return round(val / 100000.0, 2)
    return round(val, 2)


async def _aggregate_or_scan(
    col: Any,
    pipeline: List[Dict[str, Any]],
    fallback_filter: Optional[Dict[str, Any]] = None,
) -> List[dict]:
    """Run native MongoDB aggregation pipeline when available, else scan cleanly."""
    if hasattr(col, "aggregate"):
        cursor = col.aggregate(pipeline)
        return await cursor.to_list(length=None)
    return [doc async for doc in col.find(fallback_filter or {})]


async def _load_college_analytics_state(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
) -> Dict[str, Any]:
    """
    Gather and normalize all college-scoped entities via MongoDB aggregation pipelines
    once per request, guaranteeing zero cross-college leakage and zero double counting.
    """
    settings_doc = await db.placement_settings.find_one({"college_id": college_id}) or {}
    min_cgpa = float(settings_doc.get("min_eligible_cgpa") if settings_doc.get("min_eligible_cgpa") is not None else 6.0)
    max_backlogs = settings_doc.get("max_backlogs")
    current_ac_year = str(settings_doc.get("default_academic_year") or default_academic_year()).strip()

    # 1. Students & Profiles
    raw_users = await _aggregate_or_scan(
        db.users,
        [{"$match": {"role": "student"}}],
        {"role": "student"},
    )
    raw_profiles = await _aggregate_or_scan(db.user_profiles, [{"$match": {}}], {})
    profiles_by_uid: Dict[str, dict] = {}
    for p in raw_profiles:
        uid = str(p.get("user_id") or "")
        if uid:
            profiles_by_uid[uid] = p

    students_map: Dict[str, Dict[str, Any]] = {}
    ac_years_set: Set[str] = {current_ac_year}
    depts_set: Set[str] = set()
    grad_years_set: Set[str] = set()

    for u in raw_users:
        uid = str(u.get("_id") or "")
        if not uid:
            continue
        prof = profiles_by_uid.get(uid) or {}
        if not belongs_to_college(
            u.get("college_id") or prof.get("college_id"),
            u.get("college_name") or prof.get("college"),
            college_id,
            college_name,
        ):
            continue
        if u.get("is_active") is False:
            continue

        dept = extract_student_department(u, prof) or "General"
        grad_year = str(prof.get("graduation_year") or u.get("graduation_year") or "").strip()
        ac_year = str(prof.get("academic_year") or u.get("academic_year") or current_ac_year).strip()

        raw_cgpa = prof.get("cgpa") if prof.get("cgpa") is not None else u.get("cgpa")
        try:
            cgpa_val: Optional[float] = round(float(raw_cgpa), 2) if raw_cgpa is not None and str(raw_cgpa).strip() != "" else None
        except (TypeError, ValueError):
            cgpa_val = None

        raw_bl = prof.get("backlogs") if prof.get("backlogs") is not None else u.get("backlogs")
        try:
            bl_val: Optional[int] = int(raw_bl) if raw_bl is not None and str(raw_bl).strip() != "" else None
        except (TypeError, ValueError):
            bl_val = None

        if prof.get("eligible") is not None:
            is_eligible = bool(prof.get("eligible"))
        elif u.get("eligible") is not None:
            is_eligible = bool(u.get("eligible"))
        elif cgpa_val is not None:
            is_eligible = cgpa_val >= min_cgpa and (
                max_backlogs is None or bl_val is None or bl_val <= int(max_backlogs)
            )
        else:
            is_eligible = False

        raw_status = prof.get("placement_status") or u.get("placement_status") or "Registered"
        norm_status = normalize_placement_status(raw_status) or str(raw_status or "Registered")

        ac_years_set.add(ac_year)
        if dept:
            depts_set.add(dept)
        if grad_year:
            grad_years_set.add(grad_year)

        students_map[uid] = {
            "student_id": uid,
            "full_name": str(u.get("full_name") or u.get("name") or "Student"),
            "usn": extract_student_usn(u, prof),
            "department": dept,
            "graduation_year": grad_year,
            "academic_year": ac_year,
            "cgpa": cgpa_val,
            "eligible": is_eligible,
            "placement_status": norm_status,
        }

    # 2. Companies
    raw_companies = await _aggregate_or_scan(
        db.companies,
        [{"$match": {"college_id": college_id}}],
        {"college_id": college_id},
    )
    companies_by_id: Dict[str, dict] = {}
    company_id_by_name: Dict[str, str] = {}
    for c in raw_companies:
        cid = str(c.get("_id") or "")
        cname = str(c.get("name") or "").strip()
        if cid:
            companies_by_id[cid] = c
        if cname:
            company_id_by_name[cname.lower()] = cid

    # 3. Drives & Drive Registrations
    raw_drives = await _aggregate_or_scan(
        db.placement_drives,
        [{"$match": {"college_id": college_id}}],
        {"college_id": college_id},
    )
    drives_by_id: Dict[str, dict] = {}
    for d in raw_drives:
        did = str(d.get("_id") or "")
        if did:
            drives_by_id[did] = d
        ay = str(d.get("academic_year") or current_ac_year).strip()
        if ay:
            ac_years_set.add(ay)

    raw_drive_regs = await _aggregate_or_scan(
        db.placement_drive_registrations,
        [{"$match": {"college_id": college_id}}],
        {"college_id": college_id},
    )

    # 4. College Jobs (Opportunities) & Student Applications
    raw_jobs = await _aggregate_or_scan(
        db.jobs,
        [{"$match": {"college_id": college_id}}],
        {"college_id": college_id},
    )
    jobs_by_id: Dict[str, dict] = {str(j["_id"]): j for j in raw_jobs if j.get("_id")}
    all_apps = await _aggregate_or_scan(db.applications, [{"$match": {}}], {})

    college_apps: List[dict] = []
    for app_doc in all_apps:
        uid = str(app_doc.get("user_id") or "")
        jid = str(app_doc.get("job_id") or "")
        belongs_via_job = jid in jobs_by_id
        belongs_via_col = str(app_doc.get("college_id") or "") == college_id
        if (belongs_via_job or belongs_via_col) and (uid in students_map):
            college_apps.append(app_doc)

    # 5. Interviews & Participants
    raw_interviews = await _aggregate_or_scan(
        db.placement_interviews,
        [{"$match": {"college_id": college_id}}],
        {"college_id": college_id},
    )
    interviews_by_id: Dict[str, dict] = {str(iv["_id"]): iv for iv in raw_interviews if iv.get("_id")}
    raw_iv_parts = await _aggregate_or_scan(
        db.placement_interview_participants,
        [{"$match": {"college_id": college_id}}],
        {"college_id": college_id},
    )

    # 6. Deduplicated Offers (`placement_offers` + Selected college job applications)
    raw_offers = await _aggregate_or_scan(
        db.placement_offers,
        [{"$match": {"college_id": college_id}}],
        {"college_id": college_id},
    )

    dedup_offers: List[Dict[str, Any]] = []
    seen_offer_keys: Set[Tuple[str, str, str]] = set()

    for off in raw_offers:
        sid = str(off.get("student_id") or "")
        if sid not in students_map:
            continue
        st = str(off.get("offer_status") or off.get("status") or "offered").strip().lower()
        if st in ("rejected", "declined", "withdrawn"):
            continue

        drv = drives_by_id.get(str(off.get("drive_id") or ""), {})
        cname = str(off.get("company_name") or drv.get("company_name") or "Company").strip()
        cid = str(off.get("company_id") or drv.get("company_id") or company_id_by_name.get(cname.lower(), "")).strip()
        role = str(off.get("job_role") or drv.get("job_role") or "Role").strip()
        jtype = normalize_job_type(off.get("job_type") or drv.get("job_type"), role)

        raw_pkg = (
            off.get("package_lpa")
            if off.get("package_lpa") is not None
            else (off.get("salary_package") or off.get("package") or off.get("final_ctc") or drv.get("salary_package"))
        )
        pkg_lpa = parse_package_lpa(raw_pkg, jtype)

        ay = str(off.get("academic_year") or drv.get("academic_year") or students_map[sid]["academic_year"] or current_ac_year).strip()
        ac_years_set.add(ay)
        o_date = _iso_str(off.get("offer_date") or off.get("created_at") or "")[:10]

        key = (sid, cname.lower(), role.lower())
        if key in seen_offer_keys:
            continue
        seen_offer_keys.add(key)
        dedup_offers.append({
            "id": str(off.get("_id") or ""),
            "student_id": sid,
            "company_id": cid or cname.lower(),
            "company_name": cname,
            "drive_id": str(off.get("drive_id") or ""),
            "job_role": role,
            "job_type": jtype,
            "package_lpa": pkg_lpa,
            "academic_year": ay,
            "offer_date": o_date,
            "status": off.get("offer_status") or off.get("status") or "Offered",
        })

    # Include Selected applications from campus job opportunities not already in placement_offers
    for app_doc in college_apps:
        ast = str(app_doc.get("status") or "").strip().lower()
        if ast != "selected":
            continue
        sid = str(app_doc.get("user_id") or "")
        job_doc = jobs_by_id.get(str(app_doc.get("job_id") or ""), {})
        cname = str(app_doc.get("company_name") or app_doc.get("company") or job_doc.get("company") or "Company").strip()
        cid = str(app_doc.get("company_id") or job_doc.get("company_id") or company_id_by_name.get(cname.lower(), "")).strip()
        role = str(app_doc.get("job_title") or app_doc.get("title") or job_doc.get("title") or "Role").strip()
        key = (sid, cname.lower(), role.lower())
        if key in seen_offer_keys:
            continue
        seen_offer_keys.add(key)

        jtype = normalize_job_type(app_doc.get("application_type") or job_doc.get("job_type"), role)
        raw_pkg = app_doc.get("salary") or job_doc.get("salary_package") or job_doc.get("salary")
        pkg_lpa = parse_package_lpa(raw_pkg, jtype)
        o_date = _iso_str(app_doc.get("updated_at") or app_doc.get("applied_date") or app_doc.get("created_at") or "")[:10]
        ay = str(app_doc.get("academic_year") or infer_academic_year_from_date(o_date, current_ac_year)).strip()
        ac_years_set.add(ay)
        dedup_offers.append({
            "id": str(app_doc.get("_id") or ""),
            "student_id": sid,
            "company_id": cid or cname.lower(),
            "company_name": cname,
            "drive_id": "",
            "job_role": role,
            "job_type": jtype,
            "package_lpa": pkg_lpa,
            "academic_year": ay,
            "offer_date": o_date,
            "status": "Selected",
        })

    # Company list for dropdown filters
    comp_filter_map: Dict[str, str] = {}
    for c in raw_companies:
        cid = str(c.get("_id") or "")
        cname = str(c.get("name") or "").strip()
        if cid and cname:
            comp_filter_map[cid] = cname
    for d in raw_drives:
        cid = str(d.get("company_id") or "").strip()
        cname = str(d.get("company_name") or "").strip()
        key = cid or cname.lower()
        if key and cname and key not in comp_filter_map:
            comp_filter_map[key] = cname
    for o in dedup_offers:
        key = str(o["company_id"])
        if key and key not in comp_filter_map:
            comp_filter_map[key] = o["company_name"]

    available_filters = AnalyticsFilterOptions(
        academic_years=sorted(ac_years_set, reverse=True),
        departments=sorted(depts_set),
        graduation_years=sorted(grad_years_set, reverse=True),
        companies=[
            {"id": k, "name": v}
            for k, v in sorted(comp_filter_map.items(), key=lambda item: item[1].lower())
        ],
        job_types=["Full-Time", "Internship"],
        placement_statuses=[
            "Not Registered",
            "Registered",
            "Eligible",
            "Applied",
            "Shortlisted",
            "Interview Scheduled",
            "Selected",
            "Rejected",
            "Placed",
        ],
    )

    return {
        "college_id": college_id,
        "college_name": college_name,
        "current_academic_year": current_ac_year,
        "students_map": students_map,
        "companies_by_id": companies_by_id,
        "company_id_by_name": company_id_by_name,
        "drives_by_id": drives_by_id,
        "drive_regs": raw_drive_regs,
        "jobs_by_id": jobs_by_id,
        "college_apps": college_apps,
        "interviews_by_id": interviews_by_id,
        "interview_parts": raw_iv_parts,
        "offers": dedup_offers,
        "available_filters": available_filters,
    }


def _package_stats(packages: List[float]) -> Dict[str, Optional[float]]:
    if not packages:
        return {"highest": None, "average": None, "median": None, "minimum": None}
    return {
        "highest": round(max(packages), 2),
        "average": round(sum(packages) / len(packages), 2),
        "median": round(float(statistics.median(packages)), 2),
        "minimum": round(min(packages), 2),
    }


def _company_matches(filter_company_id: str, rec_cid: str, rec_cname: str, company_id_by_name: Dict[str, str]) -> bool:
    fc = (filter_company_id or "all").strip()
    if not fc or fc == "all":
        return True
    resolved_cid = rec_cid or company_id_by_name.get(rec_cname.strip().lower(), "")
    return fc == resolved_cid or fc.lower() == rec_cname.strip().lower()


def _compute_filtered_analytics(
    state: Dict[str, Any],
    filters: AnalyticsAppliedFilters,
) -> Dict[str, Any]:
    students_map: Dict[str, Dict[str, Any]] = state["students_map"]
    company_id_by_name: Dict[str, str] = state["company_id_by_name"]
    drives_by_id: Dict[str, dict] = state["drives_by_id"]
    interviews_by_id: Dict[str, dict] = state["interviews_by_id"]
    jobs_by_id: Dict[str, dict] = state["jobs_by_id"]
    current_ay: str = state["current_academic_year"]

    ac_filter = (filters.academic_year or "all").strip()
    dept_filter = (filters.department or "all").strip().lower()
    grad_filter = (filters.graduation_year or "all").strip()
    comp_filter = (filters.company_id or "all").strip()
    jtype_filter = (filters.job_type or "all").strip()
    pstatus_filter = (filters.placement_status or "all").strip().lower()
    search_q = (filters.search or "").strip().lower()
    min_pkg = filters.min_package
    max_pkg = filters.max_package

    has_offer_slice_filter = (
        comp_filter != "all"
        or jtype_filter != "all"
        or min_pkg is not None
        or max_pkg is not None
    )

    # 1. Base student demographic filter (academic year, dept, grad year)
    scoped_sids: Set[str] = set()
    for sid, stu in students_map.items():
        if ac_filter != "all" and stu["academic_year"] != ac_filter:
            continue
        if dept_filter != "all" and stu["department"].lower() != dept_filter:
            continue
        if grad_filter != "all" and stu["graduation_year"] != grad_filter:
            continue
        scoped_sids.add(sid)

    # 2. Filter Offers to active slice
    filtered_offers: List[Dict[str, Any]] = []
    offers_by_sid: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for off in state["offers"]:
        sid = off["student_id"]
        if sid not in scoped_sids:
            continue
        if ac_filter != "all" and off["academic_year"] != ac_filter:
            continue
        if not _company_matches(comp_filter, off["company_id"], off["company_name"], company_id_by_name):
            continue
        if jtype_filter != "all" and off["job_type"].lower() != jtype_filter.lower():
            continue
        if min_pkg is not None and (off["package_lpa"] is None or off["package_lpa"] < min_pkg):
            continue
        if max_pkg is not None and (off["package_lpa"] is None or off["package_lpa"] > max_pkg):
            continue
        filtered_offers.append(off)
        offers_by_sid[sid].append(off)

    # 3. Recruitment Funnel Signals across Drives, Campus Apps & Interviews
    applied_sids: Set[str] = set()
    shortlisted_sids: Set[str] = set()
    interviewed_sids: Set[str] = set()
    rejected_sids: Set[str] = set()
    in_process_sids: Set[str] = set()
    total_application_records = 0

    company_funnel: Dict[str, Dict[str, Any]] = {}

    def _get_comp_bucket(cid: str, cname: str) -> Dict[str, Any]:
        resolved_id = cid or company_id_by_name.get(cname.lower(), "") or cname.lower()
        comp_meta = state["companies_by_id"].get(resolved_id, {})
        b = company_funnel.get(resolved_id)
        if not b:
            b = {
                "company_id": resolved_id,
                "company_name": str(comp_meta.get("name") or cname or "Company"),
                "industry": str(comp_meta.get("industry") or "General"),
                "location": str(comp_meta.get("location") or ""),
                "collaboration_status": str(comp_meta.get("collaboration_status") or "Prospect"),
                "drive_ids": set(),
                "reg_sids": set(),
                "short_sids": set(),
                "iv_sids": set(),
                "sel_sids": set(),
                "offers": [],
            }
            company_funnel[resolved_id] = b
        return b

    # Seed registered college companies when company filter matches (or all)
    for cid, comp_doc in state["companies_by_id"].items():
        cname = str(comp_doc.get("name") or "Company")
        if _company_matches(comp_filter, cid, cname, company_id_by_name):
            _get_comp_bucket(cid, cname)

    # Drives in filter scope
    active_drive_ids: Set[str] = set()
    for did, drv in drives_by_id.items():
        ay = str(drv.get("academic_year") or current_ay).strip()
        if ac_filter != "all" and ay != ac_filter:
            continue
        cname = str(drv.get("company_name") or "").strip()
        cid = str(drv.get("company_id") or "").strip()
        if not _company_matches(comp_filter, cid, cname, company_id_by_name):
            continue
        jtype = normalize_job_type(drv.get("job_type"), drv.get("job_role"))
        if jtype_filter != "all" and jtype.lower() != jtype_filter.lower():
            continue
        active_drive_ids.add(did)
        if cname or cid:
            b = _get_comp_bucket(cid, cname)
            b["drive_ids"].add(did)

    # Drive registrations
    drives_count_by_sid: Dict[str, Set[str]] = defaultdict(set)
    for reg in state["drive_regs"]:
        sid = str(reg.get("student_id") or "")
        did = str(reg.get("drive_id") or "")
        if sid not in scoped_sids or did not in active_drive_ids:
            continue
        drv = drives_by_id.get(did, {})
        cname = str(drv.get("company_name") or "")
        cid = str(drv.get("company_id") or "")
        cb = _get_comp_bucket(cid, cname)

        total_application_records += 1
        applied_sids.add(sid)
        drives_count_by_sid[sid].add(did)
        cb["reg_sids"].add(sid)

        ast = str(reg.get("application_status") or "").strip()
        rcat = str(reg.get("result_category") or "").strip()

        if ast in ("Shortlisted", "Interview Scheduled", "Selected") or rcat in ("Selected", "Offer Accepted", "Offer Declined", "Waitlisted"):
            shortlisted_sids.add(sid)
            cb["short_sids"].add(sid)
        if ast == "Interview Scheduled":
            interviewed_sids.add(sid)
            cb["iv_sids"].add(sid)
        if ast == "Rejected" or rcat == "Rejected":
            rejected_sids.add(sid)
        elif rcat not in ("Selected", "Offer Accepted", "Offer Declined"):
            in_process_sids.add(sid)

    # Campus job applications
    for app_doc in state["college_apps"]:
        sid = str(app_doc.get("user_id") or "")
        if sid not in scoped_sids:
            continue
        job_doc = jobs_by_id.get(str(app_doc.get("job_id") or ""), {})
        o_dt = _iso_str(app_doc.get("applied_date") or app_doc.get("created_at") or "")[:10]
        ay = str(app_doc.get("academic_year") or infer_academic_year_from_date(o_dt, current_ay)).strip()
        if ac_filter != "all" and ay != ac_filter:
            continue
        cname = str(app_doc.get("company_name") or app_doc.get("company") or job_doc.get("company") or "").strip()
        cid = str(app_doc.get("company_id") or job_doc.get("company_id") or "").strip()
        if not _company_matches(comp_filter, cid, cname, company_id_by_name):
            continue
        jtype = normalize_job_type(app_doc.get("application_type") or job_doc.get("job_type"), app_doc.get("job_title") or job_doc.get("title"))
        if jtype_filter != "all" and jtype.lower() != jtype_filter.lower():
            continue

        cb = _get_comp_bucket(cid, cname)
        total_application_records += 1
        applied_sids.add(sid)
        cb["reg_sids"].add(sid)

        ast = str(app_doc.get("status") or "").strip().lower()
        if ast in ("shortlisted", "interview scheduled", "interview_scheduled", "selected", "offer accepted"):
            shortlisted_sids.add(sid)
            cb["short_sids"].add(sid)
        if ast in ("interview scheduled", "interview_scheduled", "selected", "offer accepted"):
            interviewed_sids.add(sid)
            cb["iv_sids"].add(sid)
        if ast == "rejected":
            rejected_sids.add(sid)
        elif ast in ("applied", "under review", "shortlisted", "assessment", "interview scheduled", "interview_scheduled"):
            in_process_sids.add(sid)

    # Interviews & interview participants
    interviews_count_by_sid: Dict[str, Set[str]] = defaultdict(set)
    for part in state["interview_parts"]:
        sid = str(part.get("student_id") or "")
        iid = str(part.get("interview_id") or "")
        iv = interviews_by_id.get(iid)
        if not iv or sid not in scoped_sids:
            continue
        ay = str(iv.get("academic_year") or current_ay).strip()
        if ac_filter != "all" and ay != ac_filter:
            continue
        cname = str(iv.get("company_name") or "").strip()
        cid = str(iv.get("company_id") or "").strip()
        if not _company_matches(comp_filter, cid, cname, company_id_by_name):
            continue
        jtype = normalize_job_type("", iv.get("job_role"))
        if jtype_filter != "all" and jtype.lower() != jtype_filter.lower():
            continue

        cb = _get_comp_bucket(cid, cname)
        applied_sids.add(sid)
        shortlisted_sids.add(sid)
        cb["short_sids"].add(sid)
        att = str(part.get("attendance_status") or "Pending")
        if att in ("Present", "Late") or str(iv.get("status") or "") == "Completed":
            interviewed_sids.add(sid)
            interviews_count_by_sid[sid].add(iid)
            cb["iv_sids"].add(sid)
        elif att == "Pending":
            interviewed_sids.add(sid)
            cb["iv_sids"].add(sid)

        res_st = str(part.get("result_status") or "")
        if res_st == "Rejected":
            rejected_sids.add(sid)
        elif res_st in ("Pending Evaluation", "Next Round", "On Hold"):
            in_process_sids.add(sid)

    # Link offers to company buckets & ensure selected students are in funnel
    selected_sids: Set[str] = set()
    for off in filtered_offers:
        sid = off["student_id"]
        selected_sids.add(sid)
        applied_sids.add(sid)
        shortlisted_sids.add(sid)
        cb = _get_comp_bucket(off["company_id"], off["company_name"])
        cb["sel_sids"].add(sid)
        cb["offers"].append(off)

    # 4. Build final filtered Student list (applying placement_status, package & search filters cleanly)
    filtered_students: List[StudentAnalyticsItem] = []
    for sid in scoped_sids:
        stu = students_map[sid]
        stu_offers = offers_by_sid.get(sid, [])
        is_placed = len(stu_offers) > 0 or (not has_offer_slice_filter and stu["placement_status"].lower() == "placed")

        effective_status = "Placed" if is_placed else stu["placement_status"]
        if is_placed:
            selected_sids.add(sid)
        if not is_placed and effective_status in ("Applied", "Shortlisted", "Interview Scheduled", "Selected"):
            in_process_sids.add(sid)

        # Apply optional placement_status & package filter at student level
        if pstatus_filter != "all":
            if effective_status.lower() != pstatus_filter:
                continue
        if (min_pkg is not None or max_pkg is not None) and len(stu_offers) == 0:
            continue
        if (comp_filter != "all" or jtype_filter != "all") and not (
            len(stu_offers) > 0
            or sid in applied_sids
            or sid in interviewed_sids
        ):
            continue

        pkgs = [o["package_lpa"] for o in stu_offers if o["package_lpa"] is not None]
        highest_pkg = max(pkgs) if pkgs else None
        job_off_cnt = sum(1 for o in stu_offers if o["job_type"] == "Full-Time")
        intern_off_cnt = sum(1 for o in stu_offers if o["job_type"] == "Internship")
        companies_offered = list(dict.fromkeys([o["company_name"] for o in stu_offers]))
        roles_offered = list(dict.fromkeys([o["job_role"] for o in stu_offers]))

        item = StudentAnalyticsItem(
            student_id=sid,
            full_name=stu["full_name"],
            usn=stu["usn"],
            department=stu["department"],
            graduation_year=stu["graduation_year"],
            academic_year=stu["academic_year"],
            cgpa=stu["cgpa"],
            eligible=stu["eligible"],
            placement_status=effective_status,
            is_placed=is_placed,
            offers_count=len(stu_offers),
            job_offers_count=job_off_cnt,
            internship_offers_count=intern_off_cnt,
            highest_package_lpa=highest_pkg,
            companies_offered=companies_offered,
            job_roles=roles_offered,
            drives_participated=len(drives_count_by_sid.get(sid, set())),
            interviews_attended=len(interviews_count_by_sid.get(sid, set())),
        )
        if search_q:
            hay = f"{item.full_name} {item.usn} {item.department} {' '.join(companies_offered)}".lower()
            if search_q not in hay:
                continue
        filtered_students.append(item)

    filtered_students.sort(key=lambda x: (x.is_placed, x.highest_package_lpa or 0.0, x.cgpa or 0.0), reverse=True)
    filtered_sid_set = {s.student_id for s in filtered_students}

    # Reconcile KPI totals across filtered_students
    total_registered = len(filtered_students)
    eligible_count = sum(1 for s in filtered_students if s.eligible)
    placed_count = sum(1 for s in filtered_students if s.is_placed)
    unplaced_total = max(0, total_registered - placed_count)
    not_yet_placed = max(0, eligible_count - placed_count)
    placement_pct = round((placed_count / eligible_count) * 100.0, 1) if eligible_count > 0 else 0.0

    final_offers = [o for o in filtered_offers if o["student_id"] in filtered_sid_set]
    total_job_offers = sum(1 for o in final_offers if o["job_type"] == "Full-Time")
    total_internship_offers = sum(1 for o in final_offers if o["job_type"] == "Internship")
    total_offers = len(final_offers)

    disclosed_pkgs = [o["package_lpa"] for o in final_offers if o["package_lpa"] is not None]
    missing_pkgs = len(final_offers) - len(disclosed_pkgs)
    pkg_summary = _package_stats(disclosed_pkgs)

    active_in_process = sum(1 for s in filtered_students if (not s.is_placed and s.student_id in in_process_sids))

    # Build Company analytics rows
    company_rows: List[CompanyAnalyticsRow] = []
    companies_visited_count = 0
    companies_offering_count = 0
    for cb in company_funnel.values():
        c_offers = [o for o in cb["offers"] if o["student_id"] in filtered_sid_set]
        c_pkgs = [o["package_lpa"] for o in c_offers if o["package_lpa"] is not None]
        c_pkg_stat = _package_stats(c_pkgs)
        visits = len(cb["drive_ids"])
        if visits == 0 and (len(cb["reg_sids"]) > 0 or len(cb["iv_sids"]) > 0 or len(c_offers) > 0):
            visits = 1
        visited_flag = (
            visits > 0
            or len(c_offers) > 0
            or cb["collaboration_status"] in ("Partnership Active", "Recruitment Ongoing", "Contacted")
        )
        if visited_flag:
            companies_visited_count += 1
        if len(c_offers) > 0:
            companies_offering_count += 1

        company_rows.append(
            CompanyAnalyticsRow(
                company_id=cb["company_id"],
                company_name=cb["company_name"],
                industry=cb["industry"],
                location=cb["location"],
                collaboration_status=cb["collaboration_status"],
                recruitment_visits=visits,
                students_registered=len(cb["reg_sids"] & filtered_sid_set),
                students_shortlisted=len(cb["short_sids"] & filtered_sid_set),
                students_interviewed=len(cb["iv_sids"] & filtered_sid_set),
                students_selected=len({o["student_id"] for o in c_offers}),
                total_offers=len(c_offers),
                job_offers=sum(1 for o in c_offers if o["job_type"] == "Full-Time"),
                internship_offers=sum(1 for o in c_offers if o["job_type"] == "Internship"),
                average_package_lpa=c_pkg_stat["average"],
                highest_package_lpa=c_pkg_stat["highest"],
            )
        )

    company_rows.sort(key=lambda c: (-c.total_offers, -c.students_selected, -c.recruitment_visits, c.company_name.lower()))

    # Department breakdown
    dept_students: Dict[str, List[StudentAnalyticsItem]] = defaultdict(list)
    for s in filtered_students:
        dept_students[s.department].append(s)

    dept_offers_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for o in final_offers:
        dname = students_map[o["student_id"]]["department"]
        dept_offers_map[dname].append(o)

    department_rows: List[DepartmentAnalyticsRow] = []
    for dname, slist in dept_students.items():
        tot_d = len(slist)
        el_d = sum(1 for s in slist if s.eligible)
        pl_d = sum(1 for s in slist if s.is_placed)
        doffs = dept_offers_map.get(dname, [])
        dpkgs = [o["package_lpa"] for o in doffs if o["package_lpa"] is not None]
        dstat = _package_stats(dpkgs)
        department_rows.append(
            DepartmentAnalyticsRow(
                department=dname,
                total_students=tot_d,
                eligible_students=el_d,
                placed_students=pl_d,
                unplaced_students=max(0, tot_d - pl_d),
                not_yet_placed_eligible=max(0, el_d - pl_d),
                placement_percentage=round((pl_d / el_d) * 100.0, 1) if el_d > 0 else 0.0,
                total_offers=len(doffs),
                job_offers=sum(1 for o in doffs if o["job_type"] == "Full-Time"),
                internship_offers=sum(1 for o in doffs if o["job_type"] == "Internship"),
                average_package_lpa=dstat["average"],
                highest_package_lpa=dstat["highest"],
                median_package_lpa=dstat["median"],
                minimum_package_lpa=dstat["minimum"],
            )
        )
    department_rows.sort(key=lambda d: (-d.placement_percentage, -d.placed_students, -d.total_students, d.department))

    # Funnel reconciliation scoped to filtered students
    f_applied = applied_sids & filtered_sid_set
    f_short = shortlisted_sids & filtered_sid_set
    f_iv = interviewed_sids & filtered_sid_set
    f_sel = selected_sids & filtered_sid_set
    f_rej = (rejected_sids & filtered_sid_set) - f_sel

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "filtered_students": filtered_students,
        "filtered_offers": final_offers,
        "total_registered_students": total_registered,
        "eligible_students": eligible_count,
        "placed_students": placed_count,
        "students_not_yet_placed": not_yet_placed,
        "unplaced_total_students": unplaced_total,
        "placement_percentage": placement_pct,
        "total_companies_visited": companies_visited_count,
        "companies_offering_placements": companies_offering_count,
        "total_job_offers": total_job_offers,
        "total_internship_offers": total_internship_offers,
        "total_offers": total_offers,
        "students_in_process": active_in_process,
        "pkg_summary": pkg_summary,
        "packages_disclosed_count": len(disclosed_pkgs),
        "packages_missing_count": missing_pkgs,
        "company_rows": company_rows,
        "department_rows": department_rows,
        "funnel": {
            "students_applied": len(f_applied),
            "students_shortlisted": len(f_short),
            "students_interviewed": len(f_iv),
            "students_selected": len(f_sel),
            "students_rejected": len(f_rej),
            "total_applications": total_application_records,
            "selection_conversion_rate": round((len(f_sel) / len(f_applied)) * 100.0, 1) if len(f_applied) > 0 else 0.0,
        },
    }


def _compute_year_buckets(state: Dict[str, Any], filters: AnalyticsAppliedFilters) -> List[YearPlacementStatItem]:
    years = sorted(state["available_filters"].academic_years)
    out: List[YearPlacementStatItem] = []
    for yr in years:
        yf = filters.model_copy(update={"academic_year": yr})
        comp = _compute_filtered_analytics(state, yf)
        out.append(
            YearPlacementStatItem(
                academic_year=yr,
                total_students=comp["total_registered_students"],
                eligible_students=comp["eligible_students"],
                placed_students=comp["placed_students"],
                unplaced_students=comp["unplaced_total_students"],
                total_offers=comp["total_offers"],
                job_offers=comp["total_job_offers"],
                internship_offers=comp["total_internship_offers"],
                companies_visited=comp["total_companies_visited"],
                placement_percentage=comp["placement_percentage"],
                average_package_lpa=comp["pkg_summary"]["average"],
                highest_package_lpa=comp["pkg_summary"]["highest"],
            )
        )
    return out


# ── Public Endpoint Services ──────────────────────────────────────────────────


async def get_analytics_overview(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    filters: AnalyticsAppliedFilters,
) -> AnalyticsOverviewResponse:
    state = await _load_college_analytics_state(db, college_id, college_name)
    comp = _compute_filtered_analytics(state, filters)
    return AnalyticsOverviewResponse(
        college_id=college_id,
        college_name=college_name,
        current_academic_year=state["current_academic_year"],
        generated_at=comp["generated_at"],
        applied_filters=filters,
        available_filters=state["available_filters"],
        total_registered_students=comp["total_registered_students"],
        eligible_students=comp["eligible_students"],
        placed_students=comp["placed_students"],
        students_not_yet_placed=comp["students_not_yet_placed"],
        unplaced_total_students=comp["unplaced_total_students"],
        placement_percentage=comp["placement_percentage"],
        total_companies_visited=comp["total_companies_visited"],
        total_job_offers=comp["total_job_offers"],
        total_internship_offers=comp["total_internship_offers"],
        total_offers=comp["total_offers"],
        students_in_process=comp["students_in_process"],
        highest_package_lpa=comp["pkg_summary"]["highest"],
        average_package_lpa=comp["pkg_summary"]["average"],
        median_package_lpa=comp["pkg_summary"]["median"],
        minimum_package_lpa=comp["pkg_summary"]["minimum"],
        packages_disclosed_count=comp["packages_disclosed_count"],
        packages_missing_count=comp["packages_missing_count"],
    )


async def get_placement_statistics(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    filters: AnalyticsAppliedFilters,
) -> PlacementStatisticsResponse:
    state = await _load_college_analytics_state(db, college_id, college_name)
    comp = _compute_filtered_analytics(state, filters)
    tot = comp["total_registered_students"]
    pl = comp["placed_students"]
    unpl = comp["unplaced_total_students"]
    year_stats = _compute_year_buckets(state, filters)

    return PlacementStatisticsResponse(
        college_name=college_name,
        generated_at=comp["generated_at"],
        applied_filters=filters,
        total_vs_placed=[
            PlacementSplitItem(name="Total Registered", value=tot, percentage=100.0 if tot > 0 else 0.0),
            PlacementSplitItem(
                name="Placed Students",
                value=pl,
                percentage=round((pl / tot) * 100.0, 1) if tot > 0 else 0.0,
            ),
        ],
        placed_vs_unplaced=[
            PlacementSplitItem(name="Placed", value=pl, percentage=round((pl / tot) * 100.0, 1) if tot > 0 else 0.0),
            PlacementSplitItem(name="Unplaced", value=unpl, percentage=round((unpl / tot) * 100.0, 1) if tot > 0 else 0.0),
        ],
        year_wise_placement=year_stats,
        department_performance=comp["department_rows"],
    )


async def get_department_statistics(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    filters: AnalyticsAppliedFilters,
) -> DepartmentStatisticsResponse:
    state = await _load_college_analytics_state(db, college_id, college_name)
    comp = _compute_filtered_analytics(state, filters)
    return DepartmentStatisticsResponse(
        college_name=college_name,
        generated_at=comp["generated_at"],
        applied_filters=filters,
        departments=comp["department_rows"],
    )


async def get_salary_statistics(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    filters: AnalyticsAppliedFilters,
) -> SalaryStatisticsResponse:
    state = await _load_college_analytics_state(db, college_id, college_name)
    comp = _compute_filtered_analytics(state, filters)
    offers = comp["filtered_offers"]

    ranges = [
        ("0 - 3 LPA", 0.0, 3.0),
        ("3 - 6 LPA", 3.0, 6.0),
        ("6 - 10 LPA", 6.0, 10.0),
        ("10 - 15 LPA", 10.0, 15.0),
        ("15+ LPA", 15.0, float("inf")),
    ]
    buckets: List[SalaryDistributionBucket] = []
    for label, lo, hi in ranges:
        matched = [
            o for o in offers
            if o["package_lpa"] is not None
            and (o["package_lpa"] >= lo)
            and (o["package_lpa"] < hi if hi != float("inf") else True)
        ]
        buckets.append(
            SalaryDistributionBucket(
                range_label=label,
                offers_count=len(matched),
                students_count=len({o["student_id"] for o in matched}),
            )
        )

    dept_comp = [
        DepartmentSalaryComparisonItem(
            department=d.department,
            offers_with_package=sum(
                1 for o in offers
                if state["students_map"][o["student_id"]]["department"] == d.department and o["package_lpa"] is not None
            ),
            average_package_lpa=d.average_package_lpa,
            highest_package_lpa=d.highest_package_lpa,
            median_package_lpa=d.median_package_lpa,
            minimum_package_lpa=d.minimum_package_lpa,
        )
        for d in comp["department_rows"]
    ]

    comp_pkgs_map: Dict[str, List[float]] = defaultdict(list)
    comp_offers_map: Dict[str, int] = defaultdict(int)
    for o in offers:
        comp_offers_map[o["company_name"]] += 1
        if o["package_lpa"] is not None:
            comp_pkgs_map[o["company_name"]].append(o["package_lpa"])

    company_salary = []
    for cname, cnt in comp_offers_map.items():
        st = _package_stats(comp_pkgs_map.get(cname, []))
        company_salary.append(
            CompanySalarySummaryItem(
                company_name=cname,
                offers_count=cnt,
                average_package_lpa=st["average"],
                highest_package_lpa=st["highest"],
                minimum_package_lpa=st["minimum"],
            )
        )
    company_salary.sort(key=lambda x: (x.highest_package_lpa or 0.0, x.offers_count), reverse=True)

    return SalaryStatisticsResponse(
        college_name=college_name,
        generated_at=comp["generated_at"],
        applied_filters=filters,
        highest_package_lpa=comp["pkg_summary"]["highest"],
        average_package_lpa=comp["pkg_summary"]["average"],
        median_package_lpa=comp["pkg_summary"]["median"],
        minimum_package_lpa=comp["pkg_summary"]["minimum"],
        packages_disclosed_count=comp["packages_disclosed_count"],
        packages_missing_count=comp["packages_missing_count"],
        distribution=buckets,
        department_comparison=dept_comp,
        company_comparison=company_salary[:20],
    )


async def get_company_statistics(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    filters: AnalyticsAppliedFilters,
) -> CompanyStatisticsResponse:
    state = await _load_college_analytics_state(db, college_id, college_name)
    comp = _compute_filtered_analytics(state, filters)
    rows = comp["company_rows"]
    top = [c for c in rows if c.total_offers > 0 or c.students_selected > 0][:10]
    if not top:
        top = rows[:10]
    return CompanyStatisticsResponse(
        college_name=college_name,
        generated_at=comp["generated_at"],
        applied_filters=filters,
        companies_visited=comp["total_companies_visited"],
        companies_offering_placements=comp["companies_offering_placements"],
        companies=rows,
        top_recruiting_companies=top,
    )


async def get_recruitment_statistics(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    filters: AnalyticsAppliedFilters,
) -> RecruitmentStatisticsResponse:
    state = await _load_college_analytics_state(db, college_id, college_name)
    comp = _compute_filtered_analytics(state, filters)
    f = comp["funnel"]
    app_n = f["students_applied"]

    def _pct(v: int) -> float:
        return round((v / app_n) * 100.0, 1) if app_n > 0 else 0.0

    stages = [
        FunnelStageItem(stage="Applied", students_count=f["students_applied"], records_count=f["total_applications"], percentage_of_applied=100.0 if app_n > 0 else 0.0),
        FunnelStageItem(stage="Shortlisted", students_count=f["students_shortlisted"], records_count=f["students_shortlisted"], percentage_of_applied=_pct(f["students_shortlisted"])),
        FunnelStageItem(stage="Interviewed", students_count=f["students_interviewed"], records_count=f["students_interviewed"], percentage_of_applied=_pct(f["students_interviewed"])),
        FunnelStageItem(stage="Selected", students_count=f["students_selected"], records_count=comp["total_offers"], percentage_of_applied=_pct(f["students_selected"])),
        FunnelStageItem(stage="Rejected", students_count=f["students_rejected"], records_count=f["students_rejected"], percentage_of_applied=_pct(f["students_rejected"])),
    ]

    return RecruitmentStatisticsResponse(
        college_name=college_name,
        generated_at=comp["generated_at"],
        applied_filters=filters,
        students_applied=f["students_applied"],
        students_shortlisted=f["students_shortlisted"],
        students_interviewed=f["students_interviewed"],
        students_selected=f["students_selected"],
        students_rejected=f["students_rejected"],
        total_applications=f["total_applications"],
        selection_conversion_rate=f["selection_conversion_rate"],
        funnel_stages=stages,
    )


async def get_student_statistics(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    filters: AnalyticsAppliedFilters,
    page: int = 1,
    page_size: int = 20,
) -> StudentStatisticsResponse:
    state = await _load_college_analytics_state(db, college_id, college_name)
    comp = _compute_filtered_analytics(state, filters)
    all_students: List[StudentAnalyticsItem] = comp["filtered_students"]

    placed_list = [s for s in all_students if s.is_placed]
    top_placed = sorted(placed_list, key=lambda s: ((s.highest_package_lpa or 0.0), s.offers_count, (s.cgpa or 0.0)), reverse=True)[:15]
    multi_offers = sorted([s for s in placed_list if s.offers_count > 1], key=lambda s: (-s.offers_count, -(s.highest_package_lpa or 0.0)))
    awaiting = [s for s in all_students if s.eligible and not s.is_placed]
    in_proc = [s for s in all_students if not s.is_placed and (s.drives_participated > 0 or s.placement_status in ("Applied", "Shortlisted", "Interview Scheduled"))]
    highest_pkgs = sorted([s for s in placed_list if s.highest_package_lpa is not None], key=lambda s: -(s.highest_package_lpa or 0.0))[:15]

    dept_top: List[Dict[str, Any]] = []
    for d in comp["department_rows"]:
        dept_stu = [s for s in placed_list if s.department == d.department]
        top_s = sorted(dept_stu, key=lambda s: ((s.highest_package_lpa or 0.0), (s.cgpa or 0.0)), reverse=True)[:3]
        dept_top.append({
            "department": d.department,
            "placed_students": d.placed_students,
            "placement_percentage": d.placement_percentage,
            "top_students": [{"student_id": t.student_id, "full_name": t.full_name, "highest_package_lpa": t.highest_package_lpa, "companies": t.companies_offered} for t in top_s],
        })

    total_m = len(all_students)
    total_pages = max(1, math.ceil(total_m / page_size))
    safe_page = min(max(1, page), total_pages)
    start = (safe_page - 1) * page_size

    return StudentStatisticsResponse(
        college_name=college_name,
        generated_at=comp["generated_at"],
        applied_filters=filters,
        total_matching=total_m,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
        top_placed_students=top_placed,
        multiple_offer_students=multi_offers,
        students_awaiting_placement=awaiting[:25],
        students_in_process=in_proc[:25],
        highest_package_students=highest_pkgs,
        department_top_performers=dept_top,
        students=all_students[start : start + page_size],
    )


async def get_placement_trends(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    filters: AnalyticsAppliedFilters,
) -> PlacementTrendsResponse:
    state = await _load_college_analytics_state(db, college_id, college_name)
    comp = _compute_filtered_analytics(state, filters)
    yearly_trends = _compute_year_buckets(state, filters)
    curr_yr = state["current_academic_year"]
    prev_yr = previous_academic_year(curr_yr)

    # Monthly activity timeline across drives, interviews, registrations, offers
    m_buckets: Dict[str, Dict[str, int]] = defaultdict(lambda: {"drives": 0, "interviews": 0, "regs": 0, "offers": 0})
    ac_f = (filters.academic_year or "all").strip()
    comp_f = (filters.company_id or "all").strip()

    for d in state["drives_by_id"].values():
        if ac_f != "all" and str(d.get("academic_year") or curr_yr).strip() != ac_f:
            continue
        if not _company_matches(comp_f, str(d.get("company_id") or ""), str(d.get("company_name") or ""), state["company_id_by_name"]):
            continue
        ym = _iso_str(d.get("drive_date") or d.get("registration_start_date") or d.get("created_at") or "")[:7]
        if len(ym) == 7:
            m_buckets[ym]["drives"] += 1

    for iv in state["interviews_by_id"].values():
        if ac_f != "all" and str(iv.get("academic_year") or curr_yr).strip() != ac_f:
            continue
        if not _company_matches(comp_f, str(iv.get("company_id") or ""), str(iv.get("company_name") or ""), state["company_id_by_name"]):
            continue
        ym = _iso_str(iv.get("interview_date") or iv.get("created_at") or "")[:7]
        if len(ym) == 7:
            m_buckets[ym]["interviews"] += 1

    for r in state["drive_regs"]:
        did = str(r.get("drive_id") or "")
        drv = state["drives_by_id"].get(did, {})
        if ac_f != "all" and str(drv.get("academic_year") or curr_yr).strip() != ac_f:
            continue
        ym = _iso_str(r.get("registered_at") or r.get("created_at") or "")[:7]
        if len(ym) == 7:
            m_buckets[ym]["regs"] += 1

    for o in comp["filtered_offers"]:
        ym = str(o.get("offer_date") or "")[:7]
        if len(ym) == 7:
            m_buckets[ym]["offers"] += 1

    monthly = [
        MonthlyTrendPoint(
            month=m,
            drives_count=v["drives"],
            interviews_count=v["interviews"],
            registrations_count=v["regs"],
            offers_count=v["offers"],
        )
        for m, v in sorted(m_buckets.items())
    ]

    # Department YoY improvements (prev vs current)
    dept_imp = _build_department_yoy(state, filters, prev_yr or "", curr_yr) if prev_yr else []

    comp_part_trends = [
        {
            "academic_year": y.academic_year,
            "companies_visited": y.companies_visited,
            "total_offers": y.total_offers,
        }
        for y in yearly_trends
    ]
    intern_vs_ft = [
        InternshipVsFullTimePoint(
            academic_year=y.academic_year,
            full_time_offers=y.job_offers,
            internship_offers=y.internship_offers,
        )
        for y in yearly_trends
    ]

    return PlacementTrendsResponse(
        college_name=college_name,
        generated_at=comp["generated_at"],
        applied_filters=filters,
        current_academic_year=curr_yr,
        previous_academic_year=prev_yr,
        monthly_activities=monthly,
        yearly_trends=yearly_trends,
        department_improvements=dept_imp,
        company_participation_trends=comp_part_trends,
        internship_vs_fulltime_trends=intern_vs_ft,
    )


def _build_department_yoy(
    state: Dict[str, Any],
    base_filters: AnalyticsAppliedFilters,
    year_b: str,
    year_a: str,
) -> List[DepartmentImprovementPoint]:
    comp_a = _compute_filtered_analytics(state, base_filters.model_copy(update={"academic_year": year_a}))
    comp_b = _compute_filtered_analytics(state, base_filters.model_copy(update={"academic_year": year_b})) if year_b else None
    map_a = {d.department: d for d in comp_a["department_rows"]}
    map_b = {d.department: d for d in (comp_b["department_rows"] if comp_b else [])}
    all_depts = sorted(set(map_a.keys()) | set(map_b.keys()))
    out: List[DepartmentImprovementPoint] = []
    for dname in all_depts:
        da = map_a.get(dname)
        db_row = map_b.get(dname)
        pct_a = da.placement_percentage if da else 0.0
        pct_b = db_row.placement_percentage if db_row else 0.0
        pl_a = da.placed_students if da else 0
        pl_b = db_row.placed_students if db_row else 0
        out.append(
            DepartmentImprovementPoint(
                department=dname,
                previous_year_pct=pct_b,
                current_year_pct=pct_a,
                percentage_point_delta=round(pct_a - pct_b, 1),
                previous_placed=pl_b,
                current_placed=pl_a,
            )
        )
    return out


async def get_year_comparison(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    filters: AnalyticsAppliedFilters,
    year_a: Optional[str] = None,
    year_b: Optional[str] = None,
) -> YearComparisonResponse:
    state = await _load_college_analytics_state(db, college_id, college_name)
    curr = (year_a or state["current_academic_year"]).strip()
    prev = (year_b or previous_academic_year(curr) or curr).strip()

    comp_a = _compute_filtered_analytics(state, filters.model_copy(update={"academic_year": curr}))
    comp_b = _compute_filtered_analytics(state, filters.model_copy(update={"academic_year": prev}))

    metrics_a = YearPlacementStatItem(
        academic_year=curr,
        total_students=comp_a["total_registered_students"],
        eligible_students=comp_a["eligible_students"],
        placed_students=comp_a["placed_students"],
        unplaced_students=comp_a["unplaced_total_students"],
        total_offers=comp_a["total_offers"],
        job_offers=comp_a["total_job_offers"],
        internship_offers=comp_a["total_internship_offers"],
        companies_visited=comp_a["total_companies_visited"],
        placement_percentage=comp_a["placement_percentage"],
        average_package_lpa=comp_a["pkg_summary"]["average"],
        highest_package_lpa=comp_a["pkg_summary"]["highest"],
    )
    metrics_b = YearPlacementStatItem(
        academic_year=prev,
        total_students=comp_b["total_registered_students"],
        eligible_students=comp_b["eligible_students"],
        placed_students=comp_b["placed_students"],
        unplaced_students=comp_b["unplaced_total_students"],
        total_offers=comp_b["total_offers"],
        job_offers=comp_b["total_job_offers"],
        internship_offers=comp_b["total_internship_offers"],
        companies_visited=comp_b["total_companies_visited"],
        placement_percentage=comp_b["placement_percentage"],
        average_package_lpa=comp_b["pkg_summary"]["average"],
        highest_package_lpa=comp_b["pkg_summary"]["highest"],
    )

    avg_delta = (
        round(metrics_a.average_package_lpa - metrics_b.average_package_lpa, 2)
        if metrics_a.average_package_lpa is not None and metrics_b.average_package_lpa is not None
        else None
    )

    return YearComparisonResponse(
        college_name=college_name,
        generated_at=comp_a["generated_at"],
        year_a=curr,
        year_b=prev,
        metrics_a=metrics_a,
        metrics_b=metrics_b,
        placement_percentage_growth=round(metrics_a.placement_percentage - metrics_b.placement_percentage, 1),
        placed_students_delta=metrics_a.placed_students - metrics_b.placed_students,
        total_offers_delta=metrics_a.total_offers - metrics_b.total_offers,
        companies_visited_delta=metrics_a.companies_visited - metrics_b.companies_visited,
        average_package_delta=avg_delta,
        department_comparison=_build_department_yoy(state, filters, prev, curr),
    )


# ── Report Builder + CSV / XLSX / PDF Exports ───────────────────────────────


REPORT_TITLES = {
    "overall": "Overall Placement Report",
    "department": "Department-wise Placement Report",
    "student": "Student Placement Report",
    "company": "Company-wise Recruitment Report",
    "salary": "Salary Statistics Report",
    "year_comparison": "Academic Year Comparison Report",
}


async def build_analytics_report_preview(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    filters: AnalyticsAppliedFilters,
    report_type: str = "overall",
    year_a: Optional[str] = None,
    year_b: Optional[str] = None,
) -> AnalyticsReportPreviewResponse:
    rtype = report_type if report_type in REPORT_TITLES else "overall"
    state = await _load_college_analytics_state(db, college_id, college_name)
    comp = _compute_filtered_analytics(state, filters)
    ac_label = "All Academic Years" if filters.academic_year == "all" else filters.academic_year

    summary_metrics = {
        "Total Registered Students": comp["total_registered_students"],
        "Eligible Students": comp["eligible_students"],
        "Placed Students": comp["placed_students"],
        "Placement Percentage": f"{comp['placement_percentage']}%",
        "Total Job Offers": comp["total_job_offers"],
        "Total Internship Offers": comp["total_internship_offers"],
        "Companies Visited": comp["total_companies_visited"],
        "Highest Package": f"{comp['pkg_summary']['highest']} LPA" if comp["pkg_summary"]["highest"] is not None else "Not Disclosed",
        "Average Package": f"{comp['pkg_summary']['average']} LPA" if comp["pkg_summary"]["average"] is not None else "Not Disclosed",
    }

    columns: List[str] = []
    rows: List[List[Any]] = []

    if rtype == "overall":
        columns = ["Department", "Registered", "Eligible", "Placed", "Not Placed (Elig.)", "Placement %", "Total Offers", "Avg Package (LPA)", "Highest (LPA)"]
        for d in comp["department_rows"]:
            rows.append([
                d.department,
                d.total_students,
                d.eligible_students,
                d.placed_students,
                d.not_yet_placed_eligible,
                f"{d.placement_percentage}%",
                d.total_offers,
                d.average_package_lpa if d.average_package_lpa is not None else "Not Disclosed",
                d.highest_package_lpa if d.highest_package_lpa is not None else "Not Disclosed",
            ])
    elif rtype == "department":
        columns = ["Department", "Total", "Eligible", "Placed", "Unplaced", "Placement %", "Job Offers", "Internship Offers", "Min (LPA)", "Median (LPA)", "Avg (LPA)", "Highest (LPA)"]
        for d in comp["department_rows"]:
            rows.append([
                d.department,
                d.total_students,
                d.eligible_students,
                d.placed_students,
                d.unplaced_students,
                f"{d.placement_percentage}%",
                d.job_offers,
                d.internship_offers,
                d.minimum_package_lpa if d.minimum_package_lpa is not None else "N/A",
                d.median_package_lpa if d.median_package_lpa is not None else "N/A",
                d.average_package_lpa if d.average_package_lpa is not None else "N/A",
                d.highest_package_lpa if d.highest_package_lpa is not None else "N/A",
            ])
    elif rtype == "student":
        columns = ["Student Name", "USN", "Department", "Grad Year", "CGPA", "Eligible", "Status", "Offers", "Highest Pkg (LPA)", "Companies"]
        for s in comp["filtered_students"]:
            rows.append([
                s.full_name,
                s.usn or "-",
                s.department,
                s.graduation_year or "-",
                s.cgpa if s.cgpa is not None else "-",
                "Yes" if s.eligible else "No",
                s.placement_status,
                s.offers_count,
                s.highest_package_lpa if s.highest_package_lpa is not None else "Not Disclosed",
                ", ".join(s.companies_offered) if s.companies_offered else "-",
            ])
    elif rtype == "company":
        columns = ["Company Name", "Industry", "Status", "Visits", "Registered", "Shortlisted", "Interviewed", "Selected", "Total Offers", "Avg Pkg (LPA)", "Highest (LPA)"]
        for c in comp["company_rows"]:
            rows.append([
                c.company_name,
                c.industry,
                c.collaboration_status,
                c.recruitment_visits,
                c.students_registered,
                c.students_shortlisted,
                c.students_interviewed,
                c.students_selected,
                c.total_offers,
                c.average_package_lpa if c.average_package_lpa is not None else "Not Disclosed",
                c.highest_package_lpa if c.highest_package_lpa is not None else "Not Disclosed",
            ])
    elif rtype == "salary":
        sal = await get_salary_statistics(db, college_id, college_name, filters)
        columns = ["Company", "Total Offers", "Min Package (LPA)", "Average Package (LPA)", "Highest Package (LPA)"]
        for cs in sal.company_comparison:
            rows.append([
                cs.company_name,
                cs.offers_count,
                cs.minimum_package_lpa if cs.minimum_package_lpa is not None else "Not Disclosed",
                cs.average_package_lpa if cs.average_package_lpa is not None else "Not Disclosed",
                cs.highest_package_lpa if cs.highest_package_lpa is not None else "Not Disclosed",
            ])
    elif rtype == "year_comparison":
        yc = await get_year_comparison(db, college_id, college_name, filters, year_a=year_a, year_b=year_b)
        ac_label = f"{yc.year_b} vs {yc.year_a}"
        columns = ["Metric", yc.year_b, yc.year_a, "Delta / Growth"]
        rows = [
            ["Total Students", yc.metrics_b.total_students, yc.metrics_a.total_students, yc.metrics_a.total_students - yc.metrics_b.total_students],
            ["Eligible Students", yc.metrics_b.eligible_students, yc.metrics_a.eligible_students, yc.metrics_a.eligible_students - yc.metrics_b.eligible_students],
            ["Placed Students", yc.metrics_b.placed_students, yc.metrics_a.placed_students, yc.placed_students_delta],
            ["Placement %", f"{yc.metrics_b.placement_percentage}%", f"{yc.metrics_a.placement_percentage}%", f"{yc.placement_percentage_growth:+}%"],
            ["Total Offers", yc.metrics_b.total_offers, yc.metrics_a.total_offers, yc.total_offers_delta],
            ["Companies Visited", yc.metrics_b.companies_visited, yc.metrics_a.companies_visited, yc.companies_visited_delta],
            [
                "Average Package (LPA)",
                yc.metrics_b.average_package_lpa if yc.metrics_b.average_package_lpa is not None else "N/A",
                yc.metrics_a.average_package_lpa if yc.metrics_a.average_package_lpa is not None else "N/A",
                f"{yc.average_package_delta:+}" if yc.average_package_delta is not None else "N/A",
            ],
        ]

    return AnalyticsReportPreviewResponse(
        report_type=rtype,
        report_title=REPORT_TITLES[rtype],
        college_name=college_name,
        academic_year_label=ac_label,
        generated_at=comp["generated_at"],
        summary_metrics=summary_metrics,
        columns=columns,
        rows=rows,
        total_rows=len(rows),
    )


def render_report_download_bytes(
    preview: AnalyticsReportPreviewResponse,
    fmt: str = "csv",
) -> Tuple[bytes, str, str]:
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", preview.report_title).strip("_")
    fmt_clean = (fmt or "csv").strip().lower()
    gen_date = preview.generated_at[:19].replace("T", " ") + " UTC"

    if fmt_clean == "xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "Placement Report"[:31]
        ws.append([preview.report_title])
        ws.append(["College", preview.college_name])
        ws.append(["Academic Year", preview.academic_year_label])
        ws.append(["Generated At", gen_date])
        ws.append([])
        ws.append(["Summary Metric", "Value"])
        for mk, mv in preview.summary_metrics.items():
            ws.append([mk, mv])
        ws.append([])
        ws.append(preview.columns)
        header_row_idx = ws.max_row
        fill = PatternFill(start_color="EA580C", end_color="EA580C", fill_type="solid")
        bold_white = Font(bold=True, color="FFFFFF")
        for col_idx in range(1, max(1, len(preview.columns)) + 1):
            cell = ws.cell(row=header_row_idx, column=col_idx)
            cell.fill = fill
            cell.font = bold_white
        for r in preview.rows:
            ws.append(r)
        out = io.BytesIO()
        wb.save(out)
        return (
            out.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{safe_slug}.xlsx",
        )

    if fmt_clean == "pdf":
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=landscape(A4),
            leftMargin=12 * mm,
            rightMargin=12 * mm,
            topMargin=12 * mm,
            bottomMargin=12 * mm,
        )
        styles = getSampleStyleSheet()
        story: List[Any] = [
            Paragraph(f"<b>{preview.report_title}</b>", styles["Title"]),
            Paragraph(
                f"<b>College:</b> {preview.college_name} &nbsp;&nbsp;|&nbsp;&nbsp; "
                f"<b>Academic Year:</b> {preview.academic_year_label} &nbsp;&nbsp;|&nbsp;&nbsp; "
                f"<b>Generated:</b> {gen_date}",
                styles["Normal"],
            ),
            Spacer(1, 5 * mm),
        ]

        # Summary key-value strip
        sum_items = list(preview.summary_metrics.items())
        sum_rows = [[k, str(v)] for k, v in sum_items]
        if sum_rows:
            stbl = Table([["Report Summary Metric", "Value"]] + sum_rows, repeatRows=1)
            stbl.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ])
            )
            story.append(stbl)
            story.append(Spacer(1, 6 * mm))

        if preview.columns:
            tbl_data = [[Paragraph(f"<b>{c}</b>", styles["Normal"]) for c in preview.columns]]
            if preview.rows:
                for r in preview.rows:
                    tbl_data.append([Paragraph(str(val if val is not None else "-"), styles["Normal"]) for val in r])
            else:
                tbl_data.append([Paragraph("No records matching selected filters.", styles["Normal"])] + [""] * (len(preview.columns) - 1))

            data_tbl = Table(tbl_data, repeatRows=1)
            data_tbl.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EA580C")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ])
            )
            story.append(data_tbl)

        doc.build(story)
        return (buf.getvalue(), "application/pdf", f"{safe_slug}.pdf")

    # Default CSV
    sbuf = io.StringIO()
    writer = csv.writer(sbuf)
    writer.writerow([preview.report_title])
    writer.writerow(["College", preview.college_name])
    writer.writerow(["Academic Year", preview.academic_year_label])
    writer.writerow(["Generated At", gen_date])
    writer.writerow([])
    writer.writerow(["Report Summary"])
    for mk, mv in preview.summary_metrics.items():
        writer.writerow([mk, mv])
    writer.writerow([])
    writer.writerow(preview.columns)
    for r in preview.rows:
        writer.writerow(r)
    return (sbuf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", f"{safe_slug}.csv")
