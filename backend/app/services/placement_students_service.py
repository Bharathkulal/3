"""
app/services/placement_students_service.py
------------------------------------------
Service layer for Placement Officer Student Management:
  - College-isolated student directory, analytics & eligibility evaluation
  - Complete student profile aggregation (user + profile + resumes + ATS + applications + offers)
  - CSV / Excel (.xlsx) import validation & duplicate prevention
  - CSV / Excel (.xlsx) filtered export
"""
from __future__ import annotations

import csv
import io
import re
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple, cast

import openpyxl
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.profile import compute_profile_completion
from app.core.security import hash_password
from app.schemas.placement import (
    PLACEMENT_STATUS_VALUES,
    PlacementStatusLiteral,
    CompanyDriveCriteriaOption,
    StudentAnalyticsSummary,
    StudentApplicationSummary,
    StudentATSSummary,
    StudentCompleteProfileResponse,
    StudentCreatePayload,
    StudentDirectoryItem,
    StudentOfferSummary,
    StudentResumeSummary,
)

CANONICAL_STATUS_MAP: Dict[str, str] = {s.lower(): s for s in PLACEMENT_STATUS_VALUES}
CANONICAL_STATUS_MAP.update({
    "unplaced": "Registered",
    "not_registered": "Not Registered",
    "interview": "Interview Scheduled",
    "interview_scheduled": "Interview Scheduled",
})

PLACED_RANK = {label: idx for idx, label in enumerate(PLACEMENT_STATUS_VALUES)}


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return val.isoformat()
    if val is not None and hasattr(val, "isoformat"):
        return str(val.isoformat())
    return str(val or "")


def normalize_college_slug(name_or_id: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name_or_id or "").strip().lower()).strip("-")


def belongs_to_college(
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
        if normalize_college_slug(rcname) == normalize_college_slug(tcname):
            return True
    return False


def normalize_placement_status(raw: Any) -> Optional[PlacementStatusLiteral]:
    text = str(raw or "").strip().lower()
    if not text:
        return None
    return cast(Optional[PlacementStatusLiteral], CANONICAL_STATUS_MAP.get(text))


def extract_student_usn(user_doc: dict, profile_doc: dict) -> str:
    return str(
        profile_doc.get("usn")
        or profile_doc.get("roll_number")
        or user_doc.get("usn")
        or user_doc.get("roll_number")
        or user_doc.get("username")
        or ""
    ).strip()


def extract_student_department(user_doc: dict, profile_doc: dict) -> str:
    return str(
        profile_doc.get("department")
        or profile_doc.get("program")
        or user_doc.get("department")
        or ""
    ).strip()


def evaluate_student_eligibility(
    *,
    is_active: bool,
    cgpa: Optional[float],
    backlogs: int,
    department: str,
    has_resume: bool,
    explicit_override: Optional[bool],
    min_cgpa: float,
    max_backlogs: Optional[int],
    allowed_departments: Optional[List[str]] = None,
    require_resume: bool = False,
    custom_criteria_active: bool = False,
    legacy_eligible_flag: Optional[bool] = None,
) -> Tuple[bool, List[str]]:
    """
    Evaluate student placement eligibility transparently.
    Returns (eligible, reasons). When custom company criteria are active,
    strictly evaluate every numeric/department filter rather than trusting stored overrides.
    """
    reasons: List[str] = []

    if not is_active:
        return False, ["Student account is deactivated"]

    if not custom_criteria_active and explicit_override is not None:
        if explicit_override:
            return True, ["Marked eligible by Placement Officer"]
        return False, ["Marked ineligible by Placement Officer"]

    if cgpa is not None:
        if float(cgpa) < float(min_cgpa):
            reasons.append(f"CGPA {cgpa:.2f} below minimum {min_cgpa:.2f}")
    elif custom_criteria_active or min_cgpa > 0:
        if legacy_eligible_flag is True and not custom_criteria_active:
            pass
        elif legacy_eligible_flag is False and not custom_criteria_active:
            reasons.append("Marked ineligible in profile")
        else:
            reasons.append(f"CGPA not recorded (minimum {min_cgpa:.2f} required)")

    if max_backlogs is not None and int(backlogs) > int(max_backlogs):
        reasons.append(f"{backlogs} backlog(s) exceed limit of {max_backlogs}")

    if allowed_departments:
        norm_allowed = {d.strip().lower() for d in allowed_departments if d.strip()}
        if norm_allowed and department.strip().lower() not in norm_allowed:
            reasons.append(
                f"Department '{department or 'Unassigned'}' not in allowed criteria ({', '.join(allowed_departments)})"
            )

    if require_resume and not has_resume:
        reasons.append("No uploaded resume found")

    if not reasons:
        return True, ["Meets all active placement criteria"]
    return False, reasons


def resolve_student_placement_status(
    *,
    user_doc: dict,
    profile_doc: dict,
    offers: List[dict],
    applications: List[dict],
    eligible: bool,
    has_resume: bool,
    profile_completion: int,
) -> str:
    active_offers = [
        o
        for o in offers
        if str(o.get("status") or "offered").strip().lower() not in ("rejected", "declined", "withdrawn")
    ]
    if active_offers:
        return "Placed"

    explicit = normalize_placement_status(
        profile_doc.get("placement_status") or user_doc.get("placement_status")
    )
    if explicit:
        return explicit

    if applications:
        statuses = {str(a.get("status") or "").strip().lower() for a in applications}
        if "selected" in statuses or "offered" in statuses or "placed" in statuses:
            return "Selected"
        if "interview" in statuses or "interview_scheduled" in statuses:
            return "Interview Scheduled"
        if "shortlisted" in statuses:
            return "Shortlisted"
        if statuses == {"rejected"}:
            return "Rejected"
        return "Applied"

    if not user_doc.get("is_active", True):
        return "Not Registered"

    if eligible and (has_resume or profile_completion >= 50):
        return "Eligible"

    return "Registered"


async def load_college_students_dataset(
    *,
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    default_academic_year: str,
    min_cgpa: float,
    max_backlogs: Optional[int],
    allowed_departments: Optional[List[str]] = None,
    require_resume: bool = False,
    custom_criteria_active: bool = False,
) -> Dict[str, Any]:
    """Load and enrich all student records scoped strictly to the officer's college."""
    profiles_by_uid: Dict[str, dict] = {}
    async for prof in db.user_profiles.find({}):
        uid = str(prof.get("user_id") or "")
        if uid:
            profiles_by_uid[uid] = prof

    college_pairs: List[Tuple[dict, dict]] = []
    student_ids: Set[str] = set()
    async for u in db.users.find({"role": "student"}):
        uid = str(u.get("_id") or "")
        if not uid:
            continue
        prof = profiles_by_uid.get(uid) or {}
        u_cid = u.get("college_id") or prof.get("college_id")
        u_cname = u.get("college_name") or prof.get("college")
        if not belongs_to_college(u_cid, u_cname, college_id, college_name):
            continue
        college_pairs.append((u, prof))
        student_ids.add(uid)

    # Resumes grouped by user_id
    resumes_by_uid: Dict[str, List[dict]] = {}
    if student_ids:
        async for r in db.resumes.find({}):
            ruid = str(r.get("user_id") or "")
            if ruid in student_ids:
                resumes_by_uid.setdefault(ruid, []).append(r)

    # Latest ATS score fallback grouped by user_id
    ats_by_uid: Dict[str, dict] = {}
    if student_ids:
        async for ats in db.ats_analysis.find({}):
            auid = str(ats.get("user_id") or "")
            if auid not in student_ids:
                continue
            prev = ats_by_uid.get(auid)
            if not prev or str(ats.get("created_at") or "") > str(prev.get("created_at") or ""):
                ats_by_uid[auid] = ats

    # Applications grouped by user_id
    apps_by_uid: Dict[str, List[dict]] = {}
    if student_ids:
        async for app_doc in db.applications.find({}):
            auid = str(app_doc.get("user_id") or "")
            if auid in student_ids:
                apps_by_uid.setdefault(auid, []).append(app_doc)

    # College offers grouped by student_id
    offers_by_uid: Dict[str, List[dict]] = {}
    async for off in db.placement_offers.find({"college_id": college_id}):
        sid = str(off.get("student_id") or "")
        if sid and sid in student_ids:
            offers_by_uid.setdefault(sid, []).append(off)

    # Company drives available for this college (for eligibility filter presets)
    company_drives: List[CompanyDriveCriteriaOption] = []
    async for drv in db.placement_drives.find({"college_id": college_id}):
        raw_cgpa = drv.get("min_cgpa")
        raw_backlogs = drv.get("max_backlogs")
        branches = drv.get("branches_eligible") or drv.get("allowed_departments") or []
        company_drives.append(
            CompanyDriveCriteriaOption(
                id=str(drv.get("_id")),
                company_name=str(drv.get("company_name") or "Company"),
                job_role=str(drv.get("job_role") or "Role"),
                min_cgpa=float(raw_cgpa) if raw_cgpa is not None else None,
                max_backlogs=int(raw_backlogs) if raw_backlogs is not None else None,
                allowed_departments=[str(b) for b in branches if str(b).strip()],
            )
        )

    items: List[StudentDirectoryItem] = []
    dept_buckets: Dict[str, Dict[str, Any]] = {}
    departments_set: Set[str] = set()
    semesters_set: Set[str] = set()

    total_eligible = 0
    total_ineligible = 0
    completed_profiles = 0
    without_resumes = 0
    placed_count = 0
    active_count = 0
    inactive_count = 0

    for u_doc, prof_doc in college_pairs:
        uid = str(u_doc["_id"])
        usn = extract_student_usn(u_doc, prof_doc)
        dept = extract_student_department(u_doc, prof_doc)
        program = str(prof_doc.get("program") or "").strip()
        semester = str(prof_doc.get("semester") or u_doc.get("semester") or "").strip()

        raw_cgpa = prof_doc.get("cgpa") if prof_doc.get("cgpa") is not None else u_doc.get("cgpa")
        cgpa_val: Optional[float] = None
        if raw_cgpa is not None and str(raw_cgpa).strip() != "":
            try:
                cgpa_val = round(float(raw_cgpa), 2)
            except (TypeError, ValueError):
                cgpa_val = None

        raw_backlogs = prof_doc.get("backlogs") if prof_doc.get("backlogs") is not None else u_doc.get("backlogs")
        try:
            backlogs_val = max(0, int(raw_backlogs)) if raw_backlogs is not None and str(raw_backlogs).strip() != "" else 0
        except (TypeError, ValueError):
            backlogs_val = 0

        is_active = bool(u_doc.get("is_active", True))
        if is_active:
            active_count += 1
        else:
            inactive_count += 1

        user_resumes = resumes_by_uid.get(uid, [])
        user_resumes_sorted = sorted(
            user_resumes,
            key=lambda r: (bool(r.get("is_default")), str(r.get("updated_at") or "")),
            reverse=True,
        )
        has_resume = len(user_resumes_sorted) > 0
        if not has_resume:
            without_resumes += 1

        latest_ats_score: Optional[int] = None
        for r in user_resumes_sorted:
            if r.get("latest_ats_score") is not None:
                latest_ats_score = int(r["latest_ats_score"])
                break
        if latest_ats_score is None and uid in ats_by_uid:
            if ats_by_uid[uid].get("overall_score") is not None:
                latest_ats_score = int(ats_by_uid[uid]["overall_score"])

        prof_completion = compute_profile_completion(u_doc, prof_doc)
        if prof_completion >= 70 or (
            bool((u_doc.get("full_name") or "").strip())
            and bool(dept)
            and cgpa_val is not None
            and (has_resume or len(prof_doc.get("skills") or []) > 0)
        ):
            completed_profiles += 1

        explicit_override = prof_doc.get("eligible_override")
        if explicit_override is None and prof_doc.get("eligible") is not None and cgpa_val is None:
            legacy_flag = bool(prof_doc.get("eligible"))
        else:
            legacy_flag = u_doc.get("eligible")

        eligible, eligibility_reasons = evaluate_student_eligibility(
            is_active=is_active,
            cgpa=cgpa_val,
            backlogs=backlogs_val,
            department=dept,
            has_resume=has_resume,
            explicit_override=explicit_override,
            min_cgpa=min_cgpa,
            max_backlogs=max_backlogs,
            allowed_departments=allowed_departments,
            require_resume=require_resume,
            custom_criteria_active=custom_criteria_active,
            legacy_eligible_flag=legacy_flag,
        )

        if eligible:
            total_eligible += 1
        else:
            total_ineligible += 1

        user_offers = offers_by_uid.get(uid, [])
        user_apps = apps_by_uid.get(uid, [])

        p_status = resolve_student_placement_status(
            user_doc=u_doc,
            profile_doc=prof_doc,
            offers=user_offers,
            applications=user_apps,
            eligible=eligible,
            has_resume=has_resume,
            profile_completion=prof_completion,
        )
        if p_status == "Placed":
            placed_count += 1

        if dept:
            departments_set.add(dept)
        if semester:
            semesters_set.add(semester)

        dept_key = dept or "Unassigned"
        bucket = dept_buckets.setdefault(
            dept_key,
            {"department": dept_key, "count": 0, "eligible_count": 0, "placed_count": 0},
        )
        bucket["count"] += 1
        if eligible:
            bucket["eligible_count"] += 1
        if p_status == "Placed":
            bucket["placed_count"] += 1

        created_raw = u_doc.get("created_at")
        items.append(
            StudentDirectoryItem(
                id=uid,
                user_id=uid,
                full_name=str(u_doc.get("full_name") or ""),
                email=str(u_doc.get("email") or ""),
                username=u_doc.get("username"),
                usn=usn,
                avatar_url=str(prof_doc.get("avatar_url") or ""),
                department=dept,
                program=program,
                semester=semester,
                cgpa=cgpa_val,
                backlogs=backlogs_val,
                placement_status=p_status,
                is_active=is_active,
                eligible=eligible,
                eligibility_reasons=eligibility_reasons,
                has_resume=has_resume,
                resume_count=len(user_resumes_sorted),
                latest_ats_score=latest_ats_score,
                profile_completion=prof_completion,
                applications_count=len(user_apps),
                offers_count=len(user_offers),
                phone=str(prof_doc.get("phone") or u_doc.get("phone") or ""),
                graduation_year=str(prof_doc.get("graduation_year") or ""),
                academic_year=str(prof_doc.get("academic_year") or default_academic_year),
                created_at=_iso_str(created_raw),
            )
        )

    total_students = len(items)
    analytics = StudentAnalyticsSummary(
        total_students=total_students,
        department_counts=sorted(dept_buckets.values(), key=lambda x: (-x["count"], x["department"])),
        eligible_students=total_eligible,
        ineligible_students=total_ineligible,
        completed_profiles=completed_profiles,
        without_resumes=without_resumes,
        placed_students=placed_count,
        not_yet_placed=max(0, total_students - placed_count),
        active_students=active_count,
        inactive_students=inactive_count,
    )

    return {
        "items": items,
        "analytics": analytics,
        "departments": sorted(departments_set),
        "semesters": sorted(semesters_set, key=lambda s: (int(s) if s.isdigit() else 999, s)),
        "company_drives": company_drives,
    }


def _dedupe_dicts(items: List[Dict[str, Any]], key_fields: Tuple[str, ...]) -> List[Dict[str, Any]]:
    seen: Set[str] = set()
    out: List[Dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        sig = "|".join(str(item.get(k) or "").strip().lower() for k in key_fields)
        if not sig.strip("|"):
            continue
        if sig in seen:
            continue
        seen.add(sig)
        out.append(item)
    return out


async def build_complete_student_profile(
    *,
    db: AsyncIOMotorDatabase,
    user_doc: dict,
    profile_doc: dict,
    college_id: str,
    college_name: str,
    default_academic_year: str,
    min_cgpa: float,
    max_backlogs: Optional[int],
) -> StudentCompleteProfileResponse:
    uid = str(user_doc["_id"])
    usn = extract_student_usn(user_doc, profile_doc)
    dept = extract_student_department(user_doc, profile_doc)
    program = str(profile_doc.get("program") or "").strip()
    semester = str(profile_doc.get("semester") or user_doc.get("semester") or "").strip()

    raw_cgpa = profile_doc.get("cgpa") if profile_doc.get("cgpa") is not None else user_doc.get("cgpa")
    cgpa_val: Optional[float] = None
    if raw_cgpa is not None and str(raw_cgpa).strip() != "":
        try:
            cgpa_val = round(float(raw_cgpa), 2)
        except (TypeError, ValueError):
            cgpa_val = None

    raw_backlogs = profile_doc.get("backlogs") if profile_doc.get("backlogs") is not None else user_doc.get("backlogs")
    try:
        backlogs_val = max(0, int(raw_backlogs)) if raw_backlogs is not None and str(raw_backlogs).strip() != "" else 0
    except (TypeError, ValueError):
        backlogs_val = 0

    is_active = bool(user_doc.get("is_active", True))

    raw_resumes = [r async for r in db.resumes.find({"user_id": uid})]
    raw_resumes.sort(
        key=lambda r: (bool(r.get("is_default")), str(r.get("updated_at") or "")),
        reverse=True,
    )
    has_resume = len(raw_resumes) > 0

    resume_summaries: List[StudentResumeSummary] = []
    for r in raw_resumes:
        orig = r.get("original_resume") or {}
        upd = r.get("updated_at") or r.get("created_at")
        resume_summaries.append(
            StudentResumeSummary(
                id=str(r["_id"]),
                title=str(r.get("title") or "Resume"),
                source_type=str(r.get("source_type") or "uploaded"),
                filename=orig.get("filename"),
                cloudinary_url=orig.get("cloudinary_url"),
                page_count=int(r.get("page_count") or 1),
                total_words=int(r.get("total_words") or 0),
                is_default=bool(r.get("is_default", False)),
                phase2_approved=bool(r.get("phase2_approved", False)),
                latest_ats_score=int(r["latest_ats_score"]) if r.get("latest_ats_score") is not None else None,
                updated_at=upd.isoformat() if hasattr(upd, "isoformat") else str(upd or ""),
            )
        )

    latest_ats_doc = None
    ats_docs = [a async for a in db.ats_analysis.find({"user_id": uid})]
    if ats_docs:
        ats_docs.sort(key=lambda a: str(a.get("created_at") or ""), reverse=True)
        latest_ats_doc = ats_docs[0]

    latest_ats_summary: Optional[StudentATSSummary] = None
    latest_ats_score: Optional[int] = None
    if latest_ats_doc:
        ca = latest_ats_doc.get("created_at")
        latest_ats_score = int(latest_ats_doc.get("overall_score") or 0)
        latest_ats_summary = StudentATSSummary(
            id=str(latest_ats_doc["_id"]),
            resume_id=str(latest_ats_doc.get("resume_id") or ""),
            overall_score=latest_ats_score,
            breakdown=dict(latest_ats_doc.get("breakdown") or {}),
            target_role_used=str(latest_ats_doc.get("target_role_used") or ""),
            created_at=ca.isoformat() if hasattr(ca, "isoformat") else str(ca or ""),
        )
    elif resume_summaries:
        for rs in resume_summaries:
            if rs.latest_ats_score is not None:
                latest_ats_score = rs.latest_ats_score
                break

    app_docs = [a async for a in db.applications.find({"user_id": uid})]
    applied_jobs: List[StudentApplicationSummary] = []
    for a in sorted(app_docs, key=lambda x: str(x.get("applied_at") or ""), reverse=True):
        ap_dt = a.get("applied_at") or a.get("created_at")
        applied_jobs.append(
            StudentApplicationSummary(
                id=str(a.get("_id")),
                job_id=str(a.get("job_id") or ""),
                job_title=str(a.get("job_title") or a.get("title") or "Job Role"),
                company=str(a.get("company") or a.get("company_name") or "Company"),
                job_type=str(a.get("job_type") or ""),
                status=str(a.get("status") or "applied"),
                match_score=int(a["match_score"]) if a.get("match_score") is not None else None,
                applied_at=ap_dt.isoformat() if hasattr(ap_dt, "isoformat") else str(ap_dt or ""),
            )
        )

    offer_docs = [
        o async for o in db.placement_offers.find({"college_id": college_id, "student_id": uid})
    ]
    placement_offers: List[StudentOfferSummary] = []
    for o in offer_docs:
        odt = o.get("offer_date") or o.get("created_at")
        placement_offers.append(
            StudentOfferSummary(
                id=str(o.get("_id")),
                company_name=str(o.get("company_name") or "Company"),
                job_role=str(o.get("job_role") or ""),
                package_lpa=str(o.get("package_lpa")) if o.get("package_lpa") is not None else None,
                status=str(o.get("status") or "offered"),
                offer_date=odt.isoformat() if hasattr(odt, "isoformat") else str(odt or ""),
                academic_year=str(o.get("academic_year") or default_academic_year),
            )
        )

    # Aggregate real academic history, skills, certifications, projects, and experience/internships
    primary_resume = raw_resumes[0] if raw_resumes else {}
    edited = primary_resume.get("edited_resume") or {}
    phase2 = primary_resume.get("phase2_parsed_data") or {}

    tech_skills: List[str] = []
    soft_skills: List[str] = []
    seen_tech: Set[str] = set()
    seen_soft: Set[str] = set()

    def _add_tech(val: Any):
        s = str(val or "").strip()
        if s and s.lower() not in seen_tech:
            seen_tech.add(s.lower())
            tech_skills.append(s)

    def _add_soft(val: Any):
        s = str(val or "").strip()
        if s and s.lower() not in seen_soft:
            seen_soft.add(s.lower())
            soft_skills.append(s)

    for sk in profile_doc.get("skills") or []:
        _add_tech(sk)
    res_ts = edited.get("technical_skills") or {}
    for bucket_key in ("all_skills", "languages", "frameworks", "databases", "tools"):
        for sk in res_ts.get(bucket_key) or []:
            _add_tech(sk)
    for sk in res_ts.get("soft_skills") or []:
        _add_soft(sk)

    p2_ts = phase2.get("technical_skills") or {}
    if isinstance(p2_ts, dict):
        for vals in p2_ts.values():
            if isinstance(vals, list):
                for item in vals:
                    _add_tech(item.get("name") if isinstance(item, dict) else item)
    for item in phase2.get("soft_skills") or []:
        _add_soft(item.get("name") if isinstance(item, dict) else item)

    education_items: List[Dict[str, Any]] = list(profile_doc.get("education") or [])
    for ed in edited.get("education") or []:
        if isinstance(ed, dict):
            education_items.append(ed)
    academic_history = _dedupe_dicts(education_items, ("institution", "degree", "field_of_study"))

    exp_items: List[Dict[str, Any]] = list(profile_doc.get("experience") or [])
    for ex in edited.get("experience") or []:
        if isinstance(ex, dict):
            exp_items.append(ex)
    for intern in phase2.get("internships") or []:
        if isinstance(intern, dict):
            exp_items.append({
                "company": intern.get("organization") or "",
                "role": f"{intern.get('internship_title') or 'Intern'} (Internship)",
                "duration": intern.get("duration") or "",
                "description": intern.get("description") or "",
                "type": "internship",
            })
    internships_and_experience = _dedupe_dicts(exp_items, ("company", "role", "title"))

    certifications = _dedupe_dicts(list(edited.get("certifications") or []), ("name", "issuer"))
    projects = _dedupe_dicts(list(edited.get("projects") or []), ("name", "title"))

    prof_completion = compute_profile_completion(user_doc, profile_doc)
    explicit_override = profile_doc.get("eligible_override")
    legacy_flag = profile_doc.get("eligible") if cgpa_val is None else None
    eligible, eligibility_reasons = evaluate_student_eligibility(
        is_active=is_active,
        cgpa=cgpa_val,
        backlogs=backlogs_val,
        department=dept,
        has_resume=has_resume,
        explicit_override=explicit_override,
        min_cgpa=min_cgpa,
        max_backlogs=max_backlogs,
        legacy_eligible_flag=legacy_flag,
    )
    p_status = resolve_student_placement_status(
        user_doc=user_doc,
        profile_doc=profile_doc,
        offers=offer_docs,
        applications=app_docs,
        eligible=eligible,
        has_resume=has_resume,
        profile_completion=prof_completion,
    )

    created_raw = user_doc.get("created_at")
    return StudentCompleteProfileResponse(
        id=uid,
        user_id=uid,
        full_name=str(user_doc.get("full_name") or ""),
        email=str(user_doc.get("email") or ""),
        username=user_doc.get("username"),
        usn=usn,
        avatar_url=str(profile_doc.get("avatar_url") or ""),
        department=dept,
        program=program,
        semester=semester,
        cgpa=cgpa_val,
        backlogs=backlogs_val,
        placement_status=p_status,
        is_active=is_active,
        eligible=eligible,
        eligibility_reasons=eligibility_reasons,
        has_resume=has_resume,
        resume_count=len(resume_summaries),
        latest_ats_score=latest_ats_score,
        profile_completion=prof_completion,
        applications_count=len(applied_jobs),
        offers_count=len(placement_offers),
        phone=str(profile_doc.get("phone") or user_doc.get("phone") or ""),
        graduation_year=str(profile_doc.get("graduation_year") or ""),
        academic_year=str(profile_doc.get("academic_year") or default_academic_year),
        created_at=_iso_str(created_raw),
        headline=str(profile_doc.get("headline") or ""),
        bio=str(profile_doc.get("bio") or ""),
        location=str(profile_doc.get("location") or ""),
        college_id=college_id,
        college_name=str(profile_doc.get("college") or user_doc.get("college_name") or college_name),
        linkedin=str(profile_doc.get("linkedin") or ""),
        github=str(profile_doc.get("github") or ""),
        portfolio=str(profile_doc.get("portfolio") or ""),
        eligible_override=explicit_override,
        technical_skills=tech_skills,
        soft_skills=soft_skills,
        academic_history=academic_history,
        certifications=certifications,
        projects=projects,
        internships_and_experience=internships_and_experience,
        resumes=resume_summaries,
        latest_ats_analysis=latest_ats_summary,
        applied_jobs=applied_jobs,
        placement_offers=placement_offers,
    )


async def create_college_student_record(
    *,
    db: AsyncIOMotorDatabase,
    payload: StudentCreatePayload,
    college_id: str,
    college_name: str,
    default_academic_year: str,
    min_cgpa: float,
) -> Tuple[dict, dict]:
    """Create a college-bound student account (`db.users` + `db.user_profiles`) without duplicates."""
    clean_email = payload.email.strip().lower()
    clean_usn = payload.usn.strip().upper()
    clean_username = clean_usn.lower() if clean_usn else ""

    if await db.users.find_one({"email": clean_email}):
        raise ValueError(f"A user account with email '{clean_email}' already exists.")

    if clean_username:
        if await db.users.find_one({"username": clean_username}):
            raise ValueError(f"A student with USN / username '{clean_usn}' already exists.")
        existing_usn = await db.user_profiles.find_one({"usn": clean_usn, "college_id": college_id})
        if existing_usn:
            raise ValueError(f"A student with USN '{clean_usn}' already exists in this college.")

    raw_pwd = payload.initial_password or secrets.token_urlsafe(12)
    now = datetime.now(timezone.utc)
    dept = (payload.department or payload.program or "").strip()
    prog = (payload.program or payload.department or "").strip()
    ac_year = (payload.academic_year or default_academic_year).strip()

    user_doc: Dict[str, Any] = {
        "full_name": payload.full_name.strip(),
        "email": clean_email,
        "hashed_password": hash_password(raw_pwd),
        "role": "student",
        "college_id": college_id,
        "college_name": college_name,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }
    if clean_username:
        user_doc["username"] = clean_username

    res = await db.users.insert_one(user_doc)
    user_id = str(res.inserted_id)
    user_doc["_id"] = res.inserted_id

    if payload.eligible_override is not None:
        is_eligible_flag = bool(payload.eligible_override)
    elif payload.cgpa is not None:
        is_eligible_flag = float(payload.cgpa) >= float(min_cgpa) and int(payload.backlogs) == 0
    else:
        is_eligible_flag = False

    profile_doc: Dict[str, Any] = {
        "user_id": user_id,
        "usn": clean_usn,
        "college": college_name,
        "college_id": college_id,
        "department": dept,
        "program": prog,
        "semester": payload.semester.strip(),
        "cgpa": payload.cgpa,
        "backlogs": payload.backlogs,
        "phone": payload.phone.strip(),
        "location": payload.location.strip(),
        "graduation_year": payload.graduation_year.strip(),
        "academic_year": ac_year,
        "placement_status": payload.placement_status or ("Eligible" if is_eligible_flag else "Registered"),
        "eligible": is_eligible_flag,
        "eligible_override": payload.eligible_override,
        "headline": f"{dept} Student".strip() if dept else "",
        "bio": "",
        "avatar_url": "",
        "skills": [s.strip() for s in payload.skills if s.strip()],
        "education": [],
        "experience": [],
        "created_at": now,
        "updated_at": now,
    }
    await db.user_profiles.insert_one(profile_doc)
    return user_doc, profile_doc


def parse_tabular_student_upload(filename: str, file_bytes: bytes) -> List[Dict[str, Any]]:
    """Parse `.csv` or `.xlsx` student records into normalized row dictionaries."""
    lower = (filename or "").lower()
    raw_rows: List[Tuple[int, Dict[str, Any]]] = []

    if lower.endswith(".csv"):
        try:
            text = file_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = file_bytes.decode("latin-1", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row.")
        for idx, row in enumerate(reader, start=2):
            raw_rows.append((idx, row))
    elif lower.endswith(".xlsx"):
        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        except Exception as exc:
            raise ValueError(f"Invalid or corrupted Excel (.xlsx) workbook: {exc}") from exc
        ws = wb.active
        if ws is None:
            raise ValueError("Excel workbook contains no active worksheet.")
        rows_iter = ws.iter_rows(values_only=True)
        headers = next(rows_iter, None)
        if not headers:
            raise ValueError("Excel worksheet has no header row.")
        clean_headers = [str(h or "").strip() for h in headers]
        for idx, values in enumerate(rows_iter, start=2):
            if not any(v is not None and str(v).strip() != "" for v in values):
                continue
            row_dict = {clean_headers[c]: values[c] if c < len(values) else "" for c in range(len(clean_headers)) if clean_headers[c]}
            raw_rows.append((idx, row_dict))
        wb.close()
    else:
        raise ValueError("Unsupported file format. Please upload a .csv or .xlsx file.")

    normalized_rows: List[Dict[str, Any]] = []
    for row_num, raw in raw_rows:
        norm_map = {re.sub(r"[^a-z0-9]+", "_", str(k or "").strip().lower()).strip("_"): v for k, v in raw.items()}
        normalized_rows.append({"row_number": row_num, "data": norm_map})
    return normalized_rows


def export_students_bytes(items: List[StudentDirectoryItem], fmt: str) -> Tuple[bytes, str, str]:
    """Serialize StudentDirectoryItem records to downloadable CSV or Excel (.xlsx)."""
    headers = [
        "USN",
        "Full Name",
        "Email",
        "Department",
        "Semester",
        "CGPA",
        "Backlogs",
        "Placement Status",
        "Eligible",
        "Account Active",
        "Resumes",
        "Latest ATS Score",
        "Profile Completion %",
        "Phone",
        "Academic Year",
    ]
    rows = [
        [
            s.usn,
            s.full_name,
            s.email,
            s.department,
            s.semester,
            s.cgpa if s.cgpa is not None else "",
            s.backlogs,
            s.placement_status,
            "Yes" if s.eligible else "No",
            "Active" if s.is_active else "Inactive",
            s.resume_count,
            s.latest_ats_score if s.latest_ats_score is not None else "",
            s.profile_completion,
            s.phone,
            s.academic_year,
        ]
        for s in items
    ]

    if fmt == "xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "College Students"
        ws.append(headers)
        for row in rows:
            ws.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "bimba_college_students.xlsx",
        )

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return csv_buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "bimba_college_students.csv"


def export_import_template_bytes(fmt: str) -> Tuple[bytes, str, str]:
    headers = ["full_name", "email", "usn", "department", "semester", "cgpa", "backlogs", "phone", "graduation_year", "academic_year", "placement_status"]
    sample_row = ["Asha Shetty", "asha.shetty@bbhegde.edu", "4BB23BCA01", "BCA", "6", "8.45", "0", "+91-9876543210", "2026", "2026-27", "Eligible"]
    if fmt == "xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "Import Template"
        ws.append(headers)
        ws.append(sample_row)
        buf = io.BytesIO()
        wb.save(buf)
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "student_import_template.xlsx",
        )
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(headers)
    writer.writerow(sample_row)
    return csv_buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "student_import_template.csv"
