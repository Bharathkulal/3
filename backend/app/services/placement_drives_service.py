"""
app/services/placement_drives_service.py
----------------------------------------
Service layer for the Placement Drives Management System
(`/placement/drives`, `/api/placement/drives`).

Integrates seamlessly with existing collections:
  - `db.placement_drives` (canonical drive records used across Dashboard, Companies & Students)
  - `db.placement_drive_registrations` (per-student registration, round timeline, results & offers)
  - `db.placement_offers` (final campus placement offers synced on result publication)
  - `db.placement_activities` (audit & activity timeline)
  - `db.companies`, `db.users`, `db.user_profiles`, `db.resumes`, `db.notifications`
"""
from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.placement_drives import (
    DEFAULT_ROUND_BLUEPRINT,
    DRIVE_STATUS_VALUES,
    DriveActivityEntry,
    DriveAnalyticsOverviewResponse,
    DriveApplicantBulkPayload,
    DriveApplicantItem,
    DriveApplicantStatusPayload,
    DriveCompleteDetailResponse,
    DriveCreatePayload,
    DriveDirectoryItem,
    DriveEligibilityPreviewStudent,
    DriveListResponse,
    DrivePublishPayload,
    DriveRegisterStudentPayload,
    DriveResultsBatchPayload,
    DriveRoundCreatePayload,
    DriveRoundResultsPayload,
    DriveRoundUpdatePayload,
    DriveScheduleEvent,
    DriveSingleResultUpdatePayload,
    DriveStatusOverridePayload,
    DriveStudentRoundProgress,
    DriveUpdatePayload,
    EligibilityResultLiteral,
    RecruitmentRoundItem,
)
from app.services.placement_companies_service import normalize_http_url, normalize_logo_src
from app.services.placement_opportunities_service import load_college_students_with_resumes
from app.services.placement_students_service import belongs_to_college


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, date):
        return val.isoformat()
    return str(val or "")


def _parse_date(val: Any) -> Optional[date]:
    s = str(val or "").strip()[:10]
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _resolve_oid(raw_id: str, label: str = "Drive") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label} ID format.",
        )


def _norm_drive_status(raw: Any) -> str:
    s = str(raw or "").strip()
    if not s:
        return "Draft"
    low = s.lower()
    mapping = {
        "draft": "Draft",
        "upcoming": "Upcoming",
        "registration open": "Registration Open",
        "active": "Registration Open",
        "registration closed": "Registration Closed",
        "ongoing": "Ongoing",
        "completed": "Completed",
        "cancelled": "Cancelled",
        "canceled": "Cancelled",
    }
    if low in mapping:
        return mapping[low]
    for st in DRIVE_STATUS_VALUES:
        if st.lower() == low:
            return st
    return "Upcoming"


def resolve_effective_drive_status(doc: Dict[str, Any]) -> str:
    raw = _norm_drive_status(doc.get("status"))
    is_pub = bool(doc.get("is_published", raw != "Draft"))
    if not is_pub and raw == "Draft":
        return "Draft"
    if raw == "Cancelled":
        return "Cancelled"
    if bool(doc.get("results_published", False)):
        return "Completed"
    if bool(doc.get("manual_status_override", False)):
        return raw

    today = datetime.now(timezone.utc).date()
    reg_start = _parse_date(doc.get("registration_start_date"))
    reg_end = _parse_date(doc.get("registration_deadline"))
    final_dt = _parse_date(doc.get("final_result_date"))
    event_dates = [
        d
        for d in (
            _parse_date(doc.get("pre_placement_talk_date")),
            _parse_date(doc.get("aptitude_test_date")),
            _parse_date(doc.get("technical_interview_date")),
            _parse_date(doc.get("hr_interview_date")),
            _parse_date(doc.get("drive_date")),
        )
        if d is not None
    ]
    earliest_event = min(event_dates) if event_dates else None

    if final_dt and today > final_dt:
        return "Completed"
    if earliest_event and today >= earliest_event:
        return "Ongoing"
    if reg_end and today > reg_end:
        return "Registration Closed"
    if reg_start and today < reg_start:
        return "Upcoming"
    if is_pub and (reg_end or reg_start):
        return "Registration Open"
    return raw if raw != "Draft" else "Upcoming"


def _build_default_rounds(doc_or_payload: Dict[str, Any], now: datetime) -> List[Dict[str, Any]]:
    date_map = {
        "Aptitude Test": str(doc_or_payload.get("aptitude_test_date") or "").strip(),
        "Technical Interview": str(doc_or_payload.get("technical_interview_date") or "").strip(),
        "HR Interview": str(doc_or_payload.get("hr_interview_date") or "").strip(),
        "Final Selection": str(doc_or_payload.get("final_result_date") or "").strip(),
    }
    venue = str(doc_or_payload.get("drive_venue_or_link") or "").strip()
    rounds: List[Dict[str, Any]] = []
    for idx, (rname, opt) in enumerate(DEFAULT_ROUND_BLUEPRINT, start=1):
        rounds.append({
            "id": uuid.uuid4().hex[:10],
            "name": rname,
            "order": idx,
            "is_optional": opt,
            "round_date": date_map.get(rname, ""),
            "round_time": "",
            "venue_or_link": venue if idx >= 3 else "",
            "instructions": "",
            "status": "in_progress" if idx == 1 else "pending",
            "created_at": now.isoformat(),
        })
    return rounds


def _make_activity(action: str, actor: str, detail: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    ts = (now or datetime.now(timezone.utc)).isoformat()
    return {
        "id": uuid.uuid4().hex[:10],
        "action": action,
        "actor": actor or "Placement Officer",
        "detail": detail,
        "timestamp": ts,
    }


def evaluate_drive_eligibility_for_student(
    drive_doc: Dict[str, Any],
    stu: Dict[str, Any],
) -> Tuple[EligibilityResultLiteral, List[str]]:
    reasons: List[str] = []
    hard_fail = False
    pending = False

    eligible_depts = [
        str(d).strip().lower()
        for d in (drive_doc.get("eligible_departments") or drive_doc.get("branches_eligible") or [])
        if str(d).strip()
    ]
    stu_dept = str(stu.get("department") or "").strip()
    if eligible_depts:
        if not stu_dept:
            pending = True
            reasons.append("Department missing in student profile (Needs Verification)")
        elif not any(d == stu_dept.lower() or d in stu_dept.lower() or stu_dept.lower() in d for d in eligible_depts):
            hard_fail = True
            reasons.append(f"Department '{stu_dept}' not in eligible departments")

    eligible_courses = [
        str(c).strip().lower() for c in (drive_doc.get("eligible_courses") or []) if str(c).strip()
    ]
    stu_course = str(stu.get("course") or stu_dept or "").strip()
    if eligible_courses:
        if not stu_course:
            pending = True
            reasons.append("Course missing in student profile")
        elif not any(c == stu_course.lower() or c in stu_course.lower() for c in eligible_courses):
            hard_fail = True
            reasons.append(f"Course '{stu_course}' does not match eligible courses")

    min_cgpa = drive_doc.get("min_cgpa")
    stu_cgpa = stu.get("cgpa")
    if min_cgpa is not None:
        if stu_cgpa is None:
            pending = True
            reasons.append("CGPA not recorded yet (Pending Verification)")
        elif float(stu_cgpa) < float(min_cgpa):
            hard_fail = True
            reasons.append(f"CGPA {stu_cgpa} is below minimum {min_cgpa}")

    min_10 = drive_doc.get("min_10th_percentage")
    stu_10 = stu.get("tenth_percentage")
    if min_10 is not None:
        if stu_10 is None:
            pending = True
            reasons.append(f"10th percentage missing (requires >= {min_10}%)")
        elif float(stu_10) < float(min_10):
            hard_fail = True
            reasons.append(f"10th marks {stu_10}% below minimum {min_10}%")

    min_12 = drive_doc.get("min_12th_percentage")
    stu_12 = stu.get("twelve_percentage")
    if min_12 is not None:
        if stu_12 is None:
            pending = True
            reasons.append(f"12th percentage missing (requires >= {min_12}%)")
        elif float(stu_12) < float(min_12):
            hard_fail = True
            reasons.append(f"12th marks {stu_12}% below minimum {min_12}%")

    max_bl = drive_doc.get("max_backlogs")
    stu_bl = stu.get("backlogs")
    if max_bl is not None:
        if stu_bl is None:
            pending = True
            reasons.append("Active backlogs count not recorded (Pending Verification)")
        elif int(stu_bl) > int(max_bl):
            hard_fail = True
            reasons.append(f"Backlogs ({stu_bl}) exceed maximum allowed ({max_bl})")

    req_grad = str(drive_doc.get("graduation_year") or "").strip()
    stu_grad = str(stu.get("graduation_year") or "").strip()
    if req_grad:
        if not stu_grad:
            pending = True
            reasons.append(f"Graduation year missing (requires {req_grad})")
        elif stu_grad != req_grad:
            hard_fail = True
            reasons.append(f"Graduation year '{stu_grad}' does not match '{req_grad}'")

    req_skills = [str(s).strip() for s in (drive_doc.get("required_technical_skills") or []) if str(s).strip()]
    raw_stu_skills = [*(stu.get("raw_skills_display") or []), *(stu.get("skills") or [])]
    stu_skills_low = {str(s).strip().lower() for s in raw_stu_skills if str(s).strip()}
    if req_skills and not stu_skills_low:
        pending = True
        reasons.append("Verified technical skills not yet extracted from resume/profile")
    elif req_skills:
        missing_sk = [sk for sk in req_skills if sk.lower() not in stu_skills_low]
        if missing_sk:
            reasons.append(f"Missing technical skills: {', '.join(missing_sk[:5])}")

    if hard_fail:
        return "Not Eligible", reasons
    if pending:
        return "Pending Verification", reasons
    if not reasons:
        reasons.append("Meets all configured drive eligibility criteria")
    return "Eligible", reasons


async def _load_enriched_college_students(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
) -> List[Dict[str, Any]]:
    base_students = await load_college_students_with_resumes(db, college_id, college_name)
    if not base_students:
        return []
    enriched: List[Dict[str, Any]] = []
    for s in base_students:
        p = s.get("profile_doc") or {}
        raw_10 = p.get("tenth_percentage") or p.get("marks_10th") or p.get("sslc_percentage")
        raw_12 = p.get("twelve_percentage") or p.get("marks_12th") or p.get("puc_percentage")
        merged_skills = list(dict.fromkeys([*(s.get("raw_skills_display") or []), *(s.get("skills") or []), *(p.get("skills") or [])]))
        enriched.append({
            **s,
            "skills": merged_skills,
            "phone": str(p.get("phone") or p.get("mobile") or ""),
            "course": str(p.get("course") or p.get("program") or s.get("department") or ""),
            "semester": str(p.get("semester") or ""),
            "tenth_percentage": float(raw_10) if raw_10 is not None else None,
            "twelve_percentage": float(raw_12) if raw_12 is not None else None,
        })
    return enriched


async def _notify_students_for_drive(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    *,
    category: str,
    title: str,
    message_builder,
    student_ids_override: Optional[List[str]] = None,
) -> int:
    students = await _load_enriched_college_students(db, college_id, college_name)
    now = datetime.now(timezone.utc)
    drive_id = str(drive_doc["_id"])
    notified = 0
    allowed_set = set(student_ids_override) if student_ids_override is not None else None

    for stu in students:
        sid = stu["student_id"]
        if allowed_set is not None and sid not in allowed_set:
            continue
        elig_status, _ = evaluate_drive_eligibility_for_student(drive_doc, stu)
        if allowed_set is None and elig_status == "Not Eligible":
            continue
        msg = message_builder(stu, elig_status)
        await db.notifications.insert_one({
            "user_id": sid,
            "student_id": sid,
            "college_id": college_id,
            "drive_id": drive_id,
            "category": category,
            "title": title,
            "message": msg,
            "is_read": False,
            "created_at": now,
        })
        notified += 1
    return notified


async def _sync_drive_summary_counts_and_company(
    db: AsyncIOMotorDatabase,
    drive_oid: ObjectId,
) -> None:
    drive_id = str(drive_oid)
    regs = [r async for r in db.placement_drive_registrations.find({"drive_id": drive_id})]
    reg_ids = [str(r["student_id"]) for r in regs]
    shortlisted_ids = [
        str(r["student_id"])
        for r in regs
        if r.get("application_status") in ("Shortlisted", "In Progress", "Selected")
    ]
    selected_ids = [
        str(r["student_id"])
        for r in regs
        if r.get("result_category") in ("Selected", "Offer Accepted") or r.get("application_status") == "Selected"
    ]
    await db.placement_drives.update_one(
        {"_id": drive_oid},
        {
            "$set": {
                "registered_student_ids": reg_ids,
                "shortlisted_student_ids": shortlisted_ids,
                "selected_student_ids": selected_ids,
                "registered_count": len(reg_ids),
            }
        },
    )


def _doc_to_drive_item(
    doc: Dict[str, Any],
    regs: List[Dict[str, Any]],
    eligible_count: int = 0,
    offers_count: int = 0,
    companies_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
) -> DriveDirectoryItem:
    did = str(doc["_id"])
    cid = str(doc.get("company_id") or "")
    comp = (companies_by_id or {}).get(cid, {})
    eff_status = resolve_effective_drive_status(doc)

    reg_count = len(regs) if regs is not None else int(doc.get("registered_count") or len(doc.get("registered_student_ids") or []))
    short_count = (
        sum(1 for r in regs if r.get("application_status") in ("Shortlisted", "In Progress", "Selected"))
        if regs
        else len(doc.get("shortlisted_student_ids") or [])
    )
    sel_count = (
        sum(1 for r in regs if r.get("result_category") in ("Selected", "Offer Accepted") or r.get("application_status") == "Selected")
        if regs
        else len(doc.get("selected_student_ids") or [])
    )

    rounds = doc.get("rounds") or []
    custom_dates = [
        DriveScheduleEvent(**cd)
        for cd in (doc.get("custom_dates") or [])
        if isinstance(cd, dict)
    ]

    main_drive_date = str(
        doc.get("drive_date")
        or doc.get("pre_placement_talk_date")
        or doc.get("aptitude_test_date")
        or doc.get("technical_interview_date")
        or doc.get("registration_deadline")
        or ""
    )

    return DriveDirectoryItem(
        id=did,
        college_id=str(doc.get("college_id") or ""),
        academic_year=str(doc.get("academic_year") or ""),
        company_id=cid,
        company_name=str(doc.get("company_name") or comp.get("name") or "Company"),
        company_logo=normalize_logo_src(str(doc.get("company_logo") or comp.get("logo_url") or "")),
        company_website=str(doc.get("company_website") or comp.get("website") or ""),
        hr_name=str(doc.get("hr_name") or comp.get("hr_name") or ""),
        hr_email=str(doc.get("hr_email") or comp.get("hr_email") or ""),
        hr_phone=str(doc.get("hr_phone") or comp.get("hr_phone") or ""),
        drive_title=str(doc.get("drive_title") or doc.get("title") or f"{doc.get('company_name') or 'Campus'} Drive"),
        job_role=str(doc.get("job_role") or "Role"),
        job_description=str(doc.get("job_description") or ""),
        job_type=str(doc.get("job_type") or "Full-Time"),
        employment_type=str(doc.get("employment_type") or doc.get("job_type") or "Full-Time"),
        work_location=str(doc.get("work_location") or comp.get("location") or ""),
        work_mode=str(doc.get("work_mode") or "On-site"),
        salary_package=str(doc.get("salary_package") or ""),
        min_salary=float(doc["min_salary"]) if doc.get("min_salary") is not None else None,
        max_salary=float(doc["max_salary"]) if doc.get("max_salary") is not None else None,
        vacancies=int(doc.get("vacancies") or 1),
        bond_details=str(doc.get("bond_details") or ""),
        eligible_departments=[str(d) for d in (doc.get("eligible_departments") or doc.get("branches_eligible") or [])],
        eligible_courses=[str(c) for c in (doc.get("eligible_courses") or [])],
        min_cgpa=float(doc["min_cgpa"]) if doc.get("min_cgpa") is not None else None,
        min_10th_percentage=float(doc["min_10th_percentage"]) if doc.get("min_10th_percentage") is not None else None,
        min_12th_percentage=float(doc["min_12th_percentage"]) if doc.get("min_12th_percentage") is not None else None,
        max_backlogs=int(doc["max_backlogs"]) if doc.get("max_backlogs") is not None else None,
        backlog_policy=str(doc.get("backlog_policy") or ""),
        graduation_year=str(doc.get("graduation_year") or ""),
        required_technical_skills=[str(s) for s in (doc.get("required_technical_skills") or [])],
        required_soft_skills=[str(s) for s in (doc.get("required_soft_skills") or [])],
        additional_eligibility_requirements=str(doc.get("additional_eligibility_requirements") or ""),
        registration_start_date=_iso_str(doc.get("registration_start_date"))[:10],
        registration_deadline=_iso_str(doc.get("registration_deadline"))[:10],
        pre_placement_talk_date=_iso_str(doc.get("pre_placement_talk_date"))[:10],
        aptitude_test_date=_iso_str(doc.get("aptitude_test_date"))[:10],
        technical_interview_date=_iso_str(doc.get("technical_interview_date"))[:10],
        hr_interview_date=_iso_str(doc.get("hr_interview_date"))[:10],
        final_result_date=_iso_str(doc.get("final_result_date"))[:10],
        drive_date=_iso_str(main_drive_date)[:10],
        drive_venue_or_link=str(doc.get("drive_venue_or_link") or ""),
        custom_dates=custom_dates,
        status=eff_status,
        manual_status_override=bool(doc.get("manual_status_override", False)),
        is_published=bool(doc.get("is_published", eff_status != "Draft")),
        results_published=bool(doc.get("results_published", False)),
        results_published_at=_iso_str(doc.get("results_published_at")),
        registered_count=reg_count,
        eligible_students_count=eligible_count,
        shortlisted_count=short_count,
        selected_count=sel_count,
        offers_count=offers_count,
        rounds_count=len(rounds) if rounds else len(DEFAULT_ROUND_BLUEPRINT),
        created_at=_iso_str(doc.get("created_at")),
        updated_at=_iso_str(doc.get("updated_at")),
    )


async def get_college_drive_doc(
    db: AsyncIOMotorDatabase,
    drive_id: str,
    college_id: str,
) -> Dict[str, Any]:
    oid = _resolve_oid(drive_id, "Drive")
    doc = await db.placement_drives.find_one({"_id": oid, "college_id": college_id})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Placement drive not found.")
    return doc


async def load_college_drives_dataset(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    search: str = "",
    status_filter: str = "all",
    company_id: str = "all",
    department: str = "all",
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 12,
) -> DriveListResponse:
    companies_list: List[Dict[str, Any]] = []
    companies_by_id: Dict[str, Dict[str, Any]] = {}
    async for c in db.companies.find({"college_id": college_id}).sort("name", 1):
        cid = str(c["_id"])
        companies_by_id[cid] = c
        companies_list.append({
            "id": cid,
            "name": str(c.get("name") or "Company"),
            "logo_url": normalize_logo_src(str(c.get("logo_url") or "")),
            "website": str(c.get("website") or ""),
            "location": str(c.get("location") or ""),
            "hr_name": str(c.get("hr_name") or ""),
            "hr_email": str(c.get("hr_email") or ""),
            "hr_phone": str(c.get("hr_phone") or ""),
        })

    students = await _load_enriched_college_students(db, college_id, college_name)
    departments_set: Set[str] = {str(s["department"]) for s in students if s.get("department")}

    drive_docs = [d async for d in db.placement_drives.find({"college_id": college_id})]
    all_regs = [r async for r in db.placement_drive_registrations.find({"college_id": college_id})]
    regs_by_drive: Dict[str, List[Dict[str, Any]]] = {}
    for r in all_regs:
        regs_by_drive.setdefault(str(r.get("drive_id") or ""), []).append(r)

    offers_by_drive: Dict[str, int] = {}
    total_offers = 0
    async for off in db.placement_offers.find({"college_id": college_id}):
        total_offers += 1
        did = str(off.get("drive_id") or "")
        if did:
            offers_by_drive[did] = offers_by_drive.get(did, 0) + 1

    all_items: List[DriveDirectoryItem] = []
    status_counts: Dict[str, int] = {st: 0 for st in DRIVE_STATUS_VALUES}
    total_registered = 0
    total_selected = 0

    for ddoc in drive_docs:
        did = str(ddoc["_id"])
        regs = regs_by_drive.get(did, [])
        elig_count = sum(1 for s in students if evaluate_drive_eligibility_for_student(ddoc, s)[0] == "Eligible")
        for dp in ddoc.get("eligible_departments") or ddoc.get("branches_eligible") or []:
            if str(dp).strip():
                departments_set.add(str(dp).strip())
        item = _doc_to_drive_item(
            ddoc,
            regs=regs,
            eligible_count=elig_count,
            offers_count=offers_by_drive.get(did, 0),
            companies_by_id=companies_by_id,
        )
        all_items.append(item)
        status_counts[item.status] = status_counts.get(item.status, 0) + 1
        total_registered += item.registered_count
        total_selected += item.selected_count

    status_distribution = [
        {"status": st, "count": status_counts.get(st, 0)}
        for st in DRIVE_STATUS_VALUES
        if status_counts.get(st, 0) > 0
    ]
    registration_activity = [
        {
            "drive_title": it.drive_title[:28],
            "company_name": it.company_name,
            "registered": it.registered_count,
            "shortlisted": it.shortlisted_count,
            "selected": it.selected_count,
        }
        for it in sorted(all_items, key=lambda x: x.registered_count, reverse=True)[:8]
    ]

    upcoming_list = [
        it
        for it in all_items
        if it.status in ("Upcoming", "Registration Open", "Registration Closed", "Ongoing")
    ]
    upcoming_list.sort(key=lambda x: (x.drive_date or "9999-12-31", x.registration_deadline or "9999-12-31"))

    recent_completed = [it for it in all_items if it.status == "Completed"]
    recent_completed.sort(key=lambda x: x.updated_at, reverse=True)

    analytics = DriveAnalyticsOverviewResponse(
        total_drives=len(all_items),
        draft_drives=status_counts["Draft"],
        upcoming_drives=status_counts["Upcoming"],
        registration_open_drives=status_counts["Registration Open"],
        registration_closed_drives=status_counts["Registration Closed"],
        ongoing_drives=status_counts["Ongoing"],
        completed_drives=status_counts["Completed"],
        cancelled_drives=status_counts["Cancelled"],
        total_registered_students=total_registered,
        total_selected_students=total_selected,
        total_offers_generated=total_offers,
        status_distribution=status_distribution,
        registration_activity=registration_activity,
        upcoming_drives_list=upcoming_list[:5],
        recently_completed_drives=recent_completed[:5],
    )

    q = (search or "").strip().lower()
    st_flt = (status_filter or "all").strip()
    cid_flt = (company_id or "all").strip()
    dept_flt = (department or "all").strip().lower()

    filtered: List[DriveDirectoryItem] = []
    for it in all_items:
        if st_flt.lower() != "all" and it.status.lower() != st_flt.lower():
            continue
        if cid_flt.lower() != "all" and it.company_id != cid_flt:
            continue
        if dept_flt != "all":
            if it.eligible_departments and not any(d.lower() == dept_flt for d in it.eligible_departments):
                continue
        if q:
            hay = f"{it.drive_title} {it.company_name} {it.job_role} {it.work_location} {' '.join(it.required_technical_skills)}".lower()
            if q not in hay:
                continue
        filtered.append(it)

    reverse = (sort_order or "desc").lower() != "asc"
    if sort_by == "company":
        filtered.sort(key=lambda x: x.company_name.lower(), reverse=reverse)
    elif sort_by == "registered":
        filtered.sort(key=lambda x: x.registered_count, reverse=reverse)
    elif sort_by == "deadline":
        filtered.sort(key=lambda x: x.registration_deadline or "9999-12-31", reverse=reverse)
    elif sort_by == "title":
        filtered.sort(key=lambda x: x.drive_title.lower(), reverse=reverse)
    else:
        filtered.sort(key=lambda x: (x.created_at, x.updated_at), reverse=reverse)

    total = len(filtered)
    safe_ps = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_ps - 1) // safe_ps)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_ps

    return DriveListResponse(
        total=total,
        page=safe_page,
        page_size=safe_ps,
        total_pages=total_pages,
        items=filtered[start : start + safe_ps],
        analytics=analytics,
        companies=companies_list,
        departments=sorted(departments_set),
    )


def _build_applicant_item(
    reg: Dict[str, Any],
    stu: Dict[str, Any],
    drive_doc: Dict[str, Any],
    rounds: List[Dict[str, Any]],
) -> DriveApplicantItem:
    elig_status, elig_reasons = evaluate_drive_eligibility_for_student(drive_doc, stu)
    if reg.get("eligibility_status_override") in ("Eligible", "Not Eligible", "Pending Verification"):
        elig_status = reg["eligibility_status_override"]

    round_lookup = {str(r["id"]): str(r["name"]) for r in rounds}
    curr_rid = str(reg.get("current_round_id") or "") or (str(rounds[0]["id"]) if rounds else None)
    curr_rname = round_lookup.get(curr_rid or "", str(reg.get("current_round_name") or "Application Submitted"))

    timeline = [
        DriveStudentRoundProgress(**rt)
        for rt in (reg.get("round_timeline") or [])
        if isinstance(rt, dict)
    ]

    return DriveApplicantItem(
        id=str(reg["_id"]),
        drive_id=str(reg.get("drive_id") or drive_doc["_id"]),
        student_id=str(stu["student_id"]),
        full_name=str(stu.get("full_name") or reg.get("full_name") or "Student"),
        usn=str(stu.get("usn") or reg.get("usn") or ""),
        department=str(stu.get("department") or reg.get("department") or ""),
        course=str(stu.get("course") or ""),
        semester=str(stu.get("semester") or ""),
        graduation_year=str(stu.get("graduation_year") or ""),
        email=str(stu.get("email") or ""),
        phone=str(stu.get("phone") or ""),
        cgpa=stu.get("cgpa"),
        tenth_percentage=stu.get("tenth_percentage"),
        twelve_percentage=stu.get("twelve_percentage"),
        backlogs=stu.get("backlogs"),
        skills=list(stu.get("skills") or []),
        resume_id=stu.get("primary_resume_id") or stu.get("resume_id") or reg.get("resume_id"),
        resume_title=str(stu.get("resume_title") or ""),
        resume_url=str(stu.get("resume_url") or ""),
        eligibility_status=elig_status,
        eligibility_reasons=elig_reasons,
        application_status=reg.get("application_status") or "Submitted",
        current_round_id=curr_rid,
        current_round_name=curr_rname,
        result_category=reg.get("result_category") or "Pending Results",
        final_ctc=str(reg.get("final_ctc") or drive_doc.get("salary_package") or ""),
        offer_date=str(reg.get("offer_date") or ""),
        offer_status=str(reg.get("offer_status") or ""),
        officer_remarks=str(reg.get("officer_remarks") or ""),
        round_timeline=timeline,
        registered_at=_iso_str(reg.get("registered_at")),
        updated_at=_iso_str(reg.get("updated_at")),
    )


async def build_complete_drive_detail(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
) -> DriveCompleteDetailResponse:
    did = str(drive_doc["_id"])
    now = datetime.now(timezone.utc)
    rounds = list(drive_doc.get("rounds") or [])
    if not rounds:
        rounds = _build_default_rounds(drive_doc, now)
        await db.placement_drives.update_one({"_id": drive_doc["_id"]}, {"$set": {"rounds": rounds}})
        drive_doc["rounds"] = rounds

    students = await _load_enriched_college_students(db, college_id, college_name)
    stu_by_id = {s["student_id"]: s for s in students}
    regs = [r async for r in db.placement_drive_registrations.find({"drive_id": did})]
    reg_student_ids = {str(r["student_id"]) for r in regs}

    applicants: List[DriveApplicantItem] = []
    for r in regs:
        sid = str(r.get("student_id") or "")
        stu = stu_by_id.get(sid) or {
            "student_id": sid,
            "full_name": r.get("full_name") or "Student",
            "usn": r.get("usn") or "",
            "department": r.get("department") or "",
            "email": r.get("email") or "",
            "skills": [],
        }
        applicants.append(_build_applicant_item(r, stu, drive_doc, rounds))

    applicants.sort(key=lambda a: a.registered_at, reverse=True)

    elig_preview: List[DriveEligibilityPreviewStudent] = []
    elig_count = 0
    for s in students:
        est, ereasons = evaluate_drive_eligibility_for_student(drive_doc, s)
        if est == "Eligible":
            elig_count += 1
        elig_preview.append(
            DriveEligibilityPreviewStudent(
                student_id=s["student_id"],
                full_name=s["full_name"],
                usn=s.get("usn") or "",
                department=s.get("department") or "",
                course=s.get("course") or "",
                cgpa=s.get("cgpa"),
                tenth_percentage=s.get("tenth_percentage"),
                twelve_percentage=s.get("twelve_percentage"),
                backlogs=s.get("backlogs"),
                graduation_year=s.get("graduation_year") or "",
                email=s.get("email") or "",
                has_resume=bool(s.get("has_resume", False)),
                is_registered=s["student_id"] in reg_student_ids,
                eligibility_status=est,
                eligibility_reasons=ereasons,
            )
        )

    # Round counts
    round_items: List[RecruitmentRoundItem] = []
    for rnd in sorted(rounds, key=lambda x: int(x.get("order") or 0)):
        rid = str(rnd["id"])
        passed = 0
        failed = 0
        pending = 0
        for ap in applicants:
            match_tl = next((t for t in ap.round_timeline if t.round_id == rid), None)
            if match_tl:
                if match_tl.outcome == "passed":
                    passed += 1
                elif match_tl.outcome == "failed":
                    failed += 1
                elif match_tl.outcome == "pending":
                    pending += 1
            elif ap.current_round_id == rid and ap.application_status != "Rejected":
                pending += 1
        round_items.append(
            RecruitmentRoundItem(
                id=rid,
                name=str(rnd.get("name") or "Round"),
                order=int(rnd.get("order") or 1),
                is_optional=bool(rnd.get("is_optional", False)),
                round_date=str(rnd.get("round_date") or ""),
                round_time=str(rnd.get("round_time") or ""),
                venue_or_link=str(rnd.get("venue_or_link") or ""),
                instructions=str(rnd.get("instructions") or ""),
                status=rnd.get("status") or "pending",
                passed_count=passed,
                rejected_count=failed,
                pending_count=pending,
                created_at=_iso_str(rnd.get("created_at")),
            )
        )

    offers_count = await db.placement_offers.count_documents({"college_id": college_id, "drive_id": did})
    base_item = _doc_to_drive_item(
        drive_doc,
        regs=regs,
        eligible_count=elig_count,
        offers_count=offers_count,
    )

    results_summary = {
        "Selected": sum(1 for a in applicants if a.result_category == "Selected"),
        "Rejected": sum(1 for a in applicants if a.result_category == "Rejected"),
        "Waitlisted": sum(1 for a in applicants if a.result_category == "Waitlisted"),
        "Offer Accepted": sum(1 for a in applicants if a.result_category == "Offer Accepted"),
        "Offer Declined": sum(1 for a in applicants if a.result_category == "Offer Declined"),
        "Pending Results": sum(1 for a in applicants if a.result_category == "Pending Results"),
    }

    history = [
        DriveActivityEntry(**a)
        for a in reversed(drive_doc.get("activity_history") or [])
        if isinstance(a, dict)
    ]

    return DriveCompleteDetailResponse(
        **base_item.model_dump(),
        rounds=round_items,
        applicants=applicants,
        eligibility_students=elig_preview,
        activity_history=history,
        results_summary=results_summary,
    )


async def create_placement_drive(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    default_year: str,
    actor_name: str,
    payload: DriveCreatePayload,
) -> DriveCompleteDetailResponse:
    now = datetime.now(timezone.utc)
    cid = (payload.company_id or "").strip()
    comp_doc: Optional[Dict[str, Any]] = None
    if cid:
        comp_doc = await db.companies.find_one({"_id": _resolve_oid(cid, "Company"), "college_id": college_id})
        if not comp_doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected company not found.")

    cname = (payload.company_name or (comp_doc.get("name") if comp_doc else "") or "").strip()
    ac_year = (payload.academic_year or default_year).strip()

    is_pub = bool(payload.publish_now) or (payload.status is not None and payload.status != "Draft")
    initial_status = payload.status or ("Registration Open" if is_pub else "Draft")

    payload_dict = payload.model_dump()
    rounds = _build_default_rounds(payload_dict, now)
    main_date = (
        payload.pre_placement_talk_date
        or payload.aptitude_test_date
        or payload.technical_interview_date
        or payload.registration_deadline
        or now.date().isoformat()
    ).strip()

    act_action = "Drive Published" if is_pub else "Drive Created as Draft"
    drive_doc: Dict[str, Any] = {
        "college_id": college_id,
        "college_name": college_name,
        "academic_year": ac_year,
        "company_id": cid,
        "company_name": cname,
        "company_logo": normalize_logo_src(payload.company_logo or (str(comp_doc.get("logo_url") or "") if comp_doc else "")),
        "company_website": normalize_http_url(payload.company_website or (str(comp_doc.get("website") or "") if comp_doc else "")),
        "hr_name": (payload.hr_name or (str(comp_doc.get("hr_name") or "") if comp_doc else "")).strip(),
        "hr_email": (payload.hr_email or (str(comp_doc.get("hr_email") or "") if comp_doc else "")).strip(),
        "hr_phone": (payload.hr_phone or (str(comp_doc.get("hr_phone") or "") if comp_doc else "")).strip(),
        "title": payload.drive_title.strip(),
        "drive_title": payload.drive_title.strip(),
        "job_role": payload.job_role.strip(),
        "job_description": payload.job_description.strip(),
        "job_type": payload.job_type.strip(),
        "employment_type": payload.employment_type.strip(),
        "work_location": payload.work_location.strip(),
        "work_mode": payload.work_mode.strip(),
        "salary_package": payload.salary_package.strip(),
        "min_salary": payload.min_salary,
        "max_salary": payload.max_salary,
        "vacancies": payload.vacancies,
        "bond_details": payload.bond_details.strip(),
        "branches_eligible": [d.strip() for d in payload.eligible_departments if d.strip()],
        "eligible_departments": [d.strip() for d in payload.eligible_departments if d.strip()],
        "eligible_courses": [c.strip() for c in payload.eligible_courses if c.strip()],
        "min_cgpa": payload.min_cgpa,
        "min_10th_percentage": payload.min_10th_percentage,
        "min_12th_percentage": payload.min_12th_percentage,
        "max_backlogs": payload.max_backlogs,
        "backlog_policy": payload.backlog_policy.strip(),
        "graduation_year": payload.graduation_year.strip(),
        "required_technical_skills": [s.strip() for s in payload.required_technical_skills if s.strip()],
        "required_soft_skills": [s.strip() for s in payload.required_soft_skills if s.strip()],
        "additional_eligibility_requirements": payload.additional_eligibility_requirements.strip(),
        "registration_start_date": payload.registration_start_date.strip(),
        "registration_deadline": payload.registration_deadline.strip(),
        "pre_placement_talk_date": payload.pre_placement_talk_date.strip(),
        "aptitude_test_date": payload.aptitude_test_date.strip(),
        "technical_interview_date": payload.technical_interview_date.strip(),
        "hr_interview_date": payload.hr_interview_date.strip(),
        "final_result_date": payload.final_result_date.strip(),
        "drive_date": main_date,
        "drive_venue_or_link": payload.drive_venue_or_link.strip(),
        "custom_dates": [
            {**cd.model_dump(), "id": cd.id or uuid.uuid4().hex[:8]} for cd in payload.custom_dates
        ],
        "rounds": rounds,
        "status": initial_status,
        "manual_status_override": False,
        "is_published": is_pub,
        "results_published": False,
        "registered_student_ids": [],
        "shortlisted_student_ids": [],
        "selected_student_ids": [],
        "registered_count": 0,
        "activity_history": [_make_activity(act_action, actor_name, f"{cname} — {payload.drive_title.strip()}", now)],
        "created_at": now,
        "updated_at": now,
    }
    res = await db.placement_drives.insert_one(drive_doc)
    drive_doc["_id"] = res.inserted_id

    if is_pub and comp_doc and comp_doc.get("collaboration_status") in ("Prospect", "Contacted", "Interested"):
        await db.companies.update_one(
            {"_id": comp_doc["_id"]},
            {"$set": {"collaboration_status": "Recruitment Ongoing", "is_archived": False, "updated_at": now}},
        )

    await db.placement_activities.insert_one({
        "college_id": college_id,
        "company_id": cid,
        "drive_id": str(res.inserted_id),
        "academic_year": ac_year,
        "activity_type": "drive_created",
        "title": f"{act_action}: {cname} — {payload.job_role.strip()}",
        "description": f"Package: {payload.salary_package or 'TBD'} • Vacancies: {payload.vacancies}",
        "created_at": now,
    })

    if is_pub:
        await _notify_students_for_drive(
            db,
            drive_doc,
            college_id,
            college_name,
            category="placement_drive_published",
            title=f"New Campus Drive: {cname} — {payload.job_role.strip()}",
            message_builder=lambda _s, est: (
                f"{payload.drive_title.strip()} ({est}). "
                + (
                    f"Register before {payload.registration_deadline.strip()}."
                    if payload.registration_deadline.strip()
                    else "Open for registration now."
                )
            ),
        )

    return await build_complete_drive_detail(db, drive_doc, college_id, college_name)


async def update_placement_drive(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: DriveUpdatePayload,
) -> DriveCompleteDetailResponse:
    now = datetime.now(timezone.utc)
    updates: Dict[str, Any] = {"updated_at": now}
    raw = payload.model_dump(exclude_unset=True)

    for key, val in raw.items():
        if val is None:
            continue
        if key == "drive_title":
            updates["drive_title"] = str(val).strip()
            updates["title"] = str(val).strip()
        elif key == "eligible_departments":
            clean = [str(d).strip() for d in val if str(d).strip()]
            updates["eligible_departments"] = clean
            updates["branches_eligible"] = clean
        elif key == "company_website":
            updates["company_website"] = normalize_http_url(str(val))
        elif key == "company_logo":
            updates["company_logo"] = normalize_logo_src(str(val))
        elif key == "custom_dates":
            updates["custom_dates"] = [
                {**cd, "id": cd.get("id") or uuid.uuid4().hex[:8]} for cd in val if isinstance(cd, dict)
            ]
        elif isinstance(val, str):
            updates[key] = val.strip()
        else:
            updates[key] = val

    schedule_keys = {
        "registration_deadline",
        "pre_placement_talk_date",
        "aptitude_test_date",
        "technical_interview_date",
        "hr_interview_date",
    }
    schedule_changed = bool(schedule_keys & set(updates.keys()))

    history = list(drive_doc.get("activity_history") or [])
    history.append(_make_activity("Drive Updated", actor_name, f"Updated {', '.join(sorted(raw.keys())[:6])}", now))
    updates["activity_history"] = history

    await db.placement_drives.update_one({"_id": drive_doc["_id"]}, {"$set": updates})
    fresh_doc = await get_college_drive_doc(db, str(drive_doc["_id"]), college_id)

    if schedule_changed and bool(fresh_doc.get("is_published", False)):
        reg_ids = [str(r["student_id"]) async for r in db.placement_drive_registrations.find({"drive_id": str(drive_doc["_id"])})]
        if reg_ids:
            await _notify_students_for_drive(
                db,
                fresh_doc,
                college_id,
                college_name,
                category="drive_schedule_updated",
                title=f"Schedule Updated: {fresh_doc.get('company_name')} — {fresh_doc.get('job_role')}",
                message_builder=lambda _s, _e: "Interview / drive dates were updated. Check the latest schedule in Bimba AI.",
                student_ids_override=reg_ids,
            )

    return await build_complete_drive_detail(db, fresh_doc, college_id, college_name)


async def publish_placement_drive(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: DrivePublishPayload,
) -> DriveCompleteDetailResponse:
    now = datetime.now(timezone.utc)
    history = list(drive_doc.get("activity_history") or [])
    if payload.publish:
        next_status = resolve_effective_drive_status({**drive_doc, "is_published": True, "status": "Registration Open"})
        if next_status == "Draft":
            next_status = "Registration Open"
        history.append(_make_activity("Drive Published", actor_name, "Drive opened to eligible students", now))
        await db.placement_drives.update_one(
            {"_id": drive_doc["_id"]},
            {
                "$set": {
                    "is_published": True,
                    "status": next_status,
                    "manual_status_override": False,
                    "activity_history": history,
                    "updated_at": now,
                }
            },
        )
        fresh = await get_college_drive_doc(db, str(drive_doc["_id"]), college_id)
        if payload.notify_eligible_students:
            await _notify_students_for_drive(
                db,
                fresh,
                college_id,
                college_name,
                category="placement_drive_published",
                title=f"Campus Drive Open: {fresh.get('company_name')} — {fresh.get('job_role')}",
                message_builder=lambda _s, est: (
                    f"{fresh.get('drive_title')} ({est}). "
                    + (
                        f"Deadline: {fresh.get('registration_deadline')}."
                        if fresh.get("registration_deadline")
                        else "Register now."
                    )
                ),
            )
    else:
        history.append(_make_activity("Drive Unpublished", actor_name, "Returned drive to Draft", now))
        await db.placement_drives.update_one(
            {"_id": drive_doc["_id"]},
            {
                "$set": {
                    "is_published": False,
                    "status": "Draft",
                    "manual_status_override": False,
                    "activity_history": history,
                    "updated_at": now,
                }
            },
        )
    fresh = await get_college_drive_doc(db, str(drive_doc["_id"]), college_id)
    return await build_complete_drive_detail(db, fresh, college_id, college_name)


async def override_placement_drive_status(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: DriveStatusOverridePayload,
) -> DriveCompleteDetailResponse:
    now = datetime.now(timezone.utc)
    history = list(drive_doc.get("activity_history") or [])
    history.append(
        _make_activity(
            "Status Updated",
            actor_name,
            f"Status changed to '{payload.status}'" + (f" ({payload.reason.strip()})" if payload.reason.strip() else ""),
            now,
        )
    )
    is_pub = payload.status != "Draft"
    await db.placement_drives.update_one(
        {"_id": drive_doc["_id"]},
        {
            "$set": {
                "status": payload.status,
                "is_published": is_pub,
                "manual_status_override": payload.manual_override,
                "activity_history": history,
                "updated_at": now,
            }
        },
    )
    fresh = await get_college_drive_doc(db, str(drive_doc["_id"]), college_id)
    return await build_complete_drive_detail(db, fresh, college_id, college_name)


async def duplicate_placement_drive(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
) -> DriveCompleteDetailResponse:
    now = datetime.now(timezone.utc)
    copy_doc = {k: v for k, v in drive_doc.items() if k != "_id"}
    copy_doc["title"] = f"{drive_doc.get('drive_title') or drive_doc.get('title')} (Copy)"
    copy_doc["drive_title"] = copy_doc["title"]
    copy_doc["status"] = "Draft"
    copy_doc["is_published"] = False
    copy_doc["manual_status_override"] = False
    copy_doc["results_published"] = False
    copy_doc["results_published_at"] = ""
    copy_doc["registered_student_ids"] = []
    copy_doc["shortlisted_student_ids"] = []
    copy_doc["selected_student_ids"] = []
    copy_doc["registered_count"] = 0
    copy_doc["rounds"] = _build_default_rounds(copy_doc, now)
    copy_doc["activity_history"] = [_make_activity("Drive Duplicated", actor_name, f"Copied from drive {drive_doc['_id']}", now)]
    copy_doc["created_at"] = now
    copy_doc["updated_at"] = now

    res = await db.placement_drives.insert_one(copy_doc)
    copy_doc["_id"] = res.inserted_id
    return await build_complete_drive_detail(db, copy_doc, college_id, college_name)


async def delete_placement_drive(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
) -> dict:
    did = str(drive_doc["_id"])
    await db.placement_drive_registrations.delete_many({"drive_id": did, "college_id": college_id})
    await db.placement_drives.delete_one({"_id": drive_doc["_id"], "college_id": college_id})
    return {"deleted": True, "id": did}


async def register_student_in_drive(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    student_id: str,
    payload: DriveRegisterStudentPayload,
    actor_name: str = "Student",
    bypass_open_check: bool = False,
) -> DriveApplicantItem:
    did = str(drive_doc["_id"])
    eff_status = resolve_effective_drive_status(drive_doc)
    if not bypass_open_check:
        if not bool(drive_doc.get("is_published", False)) or eff_status not in ("Registration Open", "Upcoming"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Registrations are not open for this drive (status: {eff_status}).",
            )

    existing = await db.placement_drive_registrations.find_one({"drive_id": did, "student_id": student_id})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student is already registered for this placement drive.",
        )

    students = await _load_enriched_college_students(db, college_id, college_name)
    stu = next((s for s in students if s["student_id"] == student_id), None)
    if not stu:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student record not found in this college.",
        )

    now = datetime.now(timezone.utc)
    rounds = list(drive_doc.get("rounds") or []) or _build_default_rounds(drive_doc, now)
    first_round = sorted(rounds, key=lambda x: int(x.get("order") or 0))[0]
    elig_status, elig_reasons = evaluate_drive_eligibility_for_student(drive_doc, stu)

    timeline = [{
        "round_id": str(first_round["id"]),
        "round_name": str(first_round["name"]),
        "order": int(first_round.get("order") or 1),
        "outcome": "passed",
        "remarks": payload.notes.strip() or "Registered for campus drive",
        "updated_at": now.isoformat(),
        "updated_by": actor_name,
    }]

    reg_doc: Dict[str, Any] = {
        "college_id": college_id,
        "drive_id": did,
        "student_id": student_id,
        "full_name": stu["full_name"],
        "usn": stu.get("usn") or "",
        "department": stu.get("department") or "",
        "email": stu.get("email") or "",
        "resume_id": payload.resume_id or stu.get("primary_resume_id") or stu.get("resume_id"),
        "eligibility_status": elig_status,
        "eligibility_reasons": elig_reasons,
        "application_status": "Submitted",
        "current_round_id": str(first_round["id"]),
        "current_round_name": str(first_round["name"]),
        "result_category": "Pending Results",
        "final_ctc": str(drive_doc.get("salary_package") or ""),
        "offer_date": "",
        "offer_status": "",
        "officer_remarks": payload.notes.strip(),
        "round_timeline": timeline,
        "registered_at": now,
        "updated_at": now,
    }
    res = await db.placement_drive_registrations.insert_one(reg_doc)
    reg_doc["_id"] = res.inserted_id
    await _sync_drive_summary_counts_and_company(db, drive_doc["_id"])

    await db.placement_activities.insert_one({
        "college_id": college_id,
        "company_id": str(drive_doc.get("company_id") or ""),
        "drive_id": did,
        "academic_year": str(drive_doc.get("academic_year") or ""),
        "activity_type": "drive_registration",
        "title": f"Registration: {stu['full_name']} ({stu.get('usn') or 'Student'})",
        "description": f"{drive_doc.get('company_name')} — {drive_doc.get('job_role')} ({elig_status})",
        "created_at": now,
    })

    return _build_applicant_item(reg_doc, stu, drive_doc, rounds)


async def update_drive_applicant_status(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    student_id: str,
    actor_name: str,
    payload: DriveApplicantStatusPayload,
) -> DriveApplicantItem:
    did = str(drive_doc["_id"])
    reg = await db.placement_drive_registrations.find_one({"drive_id": did, "student_id": student_id})
    if not reg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Applicant registration not found.")

    now = datetime.now(timezone.utc)
    rounds = list(drive_doc.get("rounds") or []) or _build_default_rounds(drive_doc, now)
    updates: Dict[str, Any] = {
        "application_status": payload.application_status,
        "officer_remarks": payload.remarks.strip(),
        "updated_at": now,
    }
    if payload.application_status == "Rejected":
        updates["result_category"] = "Rejected"
    elif payload.application_status == "Selected":
        updates["result_category"] = "Selected"

    timeline = list(reg.get("round_timeline") or [])
    if payload.application_status == "Shortlisted" and len(rounds) >= 2:
        r2 = sorted(rounds, key=lambda x: int(x.get("order") or 0))[1]
        updates["current_round_id"] = str(r2["id"])
        updates["current_round_name"] = str(r2["name"])
        timeline.append({
            "round_id": str(r2["id"]),
            "round_name": str(r2["name"]),
            "order": int(r2.get("order") or 2),
            "outcome": "passed",
            "remarks": payload.remarks.strip() or "Application shortlisted",
            "updated_at": now.isoformat(),
            "updated_by": actor_name,
        })
        updates["round_timeline"] = timeline

    await db.placement_drive_registrations.update_one({"_id": reg["_id"]}, {"$set": updates})
    await _sync_drive_summary_counts_and_company(db, drive_doc["_id"])

    if payload.application_status in ("Approved", "Shortlisted", "Rejected", "Selected"):
        cat_map = {
            "Approved": "drive_application_approved",
            "Shortlisted": "drive_shortlisted",
            "Rejected": "drive_application_rejected",
            "Selected": "drive_selected",
        }
        await _notify_students_for_drive(
            db,
            drive_doc,
            college_id,
            college_name,
            category=cat_map[payload.application_status],
            title=f"Drive Update: {drive_doc.get('company_name')} — {payload.application_status}",
            message_builder=lambda _s, _e: (
                f"Your application for {drive_doc.get('job_role')} is now '{payload.application_status}'."
                + (f" Remarks: {payload.remarks.strip()}" if payload.remarks.strip() else "")
            ),
            student_ids_override=[student_id],
        )

    students = await _load_enriched_college_students(db, college_id, college_name)
    stu = next((s for s in students if s["student_id"] == student_id), {"student_id": student_id, "full_name": reg.get("full_name") or "Student", "skills": []})
    fresh_reg = await db.placement_drive_registrations.find_one({"_id": reg["_id"]}) or reg
    return _build_applicant_item(fresh_reg, stu, drive_doc, rounds)


async def bulk_update_drive_applicants(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: DriveApplicantBulkPayload,
) -> dict:
    updated_count = 0
    for sid in payload.student_ids:
        try:
            await update_drive_applicant_status(
                db,
                drive_doc,
                college_id,
                college_name,
                sid,
                actor_name,
                DriveApplicantStatusPayload(application_status=payload.application_status, remarks=payload.remarks),
            )
            updated_count += 1
        except HTTPException:
            continue
    return {"updated_count": updated_count, "application_status": payload.application_status}


async def manage_drive_round_create(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: DriveRoundCreatePayload,
) -> DriveCompleteDetailResponse:
    now = datetime.now(timezone.utc)
    rounds = list(drive_doc.get("rounds") or []) or _build_default_rounds(drive_doc, now)
    max_order = max((int(r.get("order") or 0) for r in rounds), default=0)
    new_order = payload.order if payload.order is not None else max_order + 1
    rounds.append({
        "id": uuid.uuid4().hex[:10],
        "name": payload.name.strip(),
        "order": new_order,
        "is_optional": payload.is_optional,
        "round_date": payload.round_date.strip(),
        "round_time": payload.round_time.strip(),
        "venue_or_link": payload.venue_or_link.strip(),
        "instructions": payload.instructions.strip(),
        "status": "pending",
        "created_at": now.isoformat(),
    })
    rounds.sort(key=lambda r: int(r.get("order") or 0))
    history = list(drive_doc.get("activity_history") or [])
    history.append(_make_activity("Round Added", actor_name, f"Added recruitment round '{payload.name.strip()}'", now))

    await db.placement_drives.update_one(
        {"_id": drive_doc["_id"]},
        {"$set": {"rounds": rounds, "activity_history": history, "updated_at": now}},
    )
    fresh = await get_college_drive_doc(db, str(drive_doc["_id"]), college_id)
    return await build_complete_drive_detail(db, fresh, college_id, college_name)


async def manage_drive_round_update(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    round_id: str,
    actor_name: str,
    payload: DriveRoundUpdatePayload,
) -> DriveCompleteDetailResponse:
    now = datetime.now(timezone.utc)
    rounds = list(drive_doc.get("rounds") or [])
    target = next((r for r in rounds if str(r.get("id")) == round_id), None)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recruitment round not found.")

    raw = payload.model_dump(exclude_unset=True)
    for k, v in raw.items():
        if v is not None:
            target[k] = v.strip() if isinstance(v, str) else v
    rounds.sort(key=lambda r: int(r.get("order") or 0))

    history = list(drive_doc.get("activity_history") or [])
    history.append(_make_activity("Round Updated", actor_name, f"Updated round '{target.get('name')}'", now))
    await db.placement_drives.update_one(
        {"_id": drive_doc["_id"]},
        {"$set": {"rounds": rounds, "activity_history": history, "updated_at": now}},
    )

    if any(k in raw for k in ("round_date", "round_time", "venue_or_link")) and bool(drive_doc.get("is_published", False)):
        reg_ids = [str(r["student_id"]) async for r in db.placement_drive_registrations.find({"drive_id": str(drive_doc["_id"])})]
        if reg_ids:
            await _notify_students_for_drive(
                db,
                drive_doc,
                college_id,
                college_name,
                category="drive_schedule_updated",
                title=f"Round Schedule: {target.get('name')} — {drive_doc.get('company_name')}",
                message_builder=lambda _s, _e: (
                    f"{target.get('round_date') or 'Date TBD'} {target.get('round_time') or ''}. "
                    + (f"Venue/Link: {target.get('venue_or_link')}" if target.get("venue_or_link") else "")
                ).strip(),
                student_ids_override=reg_ids,
            )

    fresh = await get_college_drive_doc(db, str(drive_doc["_id"]), college_id)
    return await build_complete_drive_detail(db, fresh, college_id, college_name)


async def manage_drive_round_delete(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    round_id: str,
    actor_name: str,
) -> DriveCompleteDetailResponse:
    now = datetime.now(timezone.utc)
    rounds = list(drive_doc.get("rounds") or [])
    kept = [r for r in rounds if str(r.get("id")) != round_id]
    if len(kept) == len(rounds):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recruitment round not found.")
    history = list(drive_doc.get("activity_history") or [])
    history.append(_make_activity("Round Removed", actor_name, f"Removed round {round_id}", now))

    await db.placement_drives.update_one(
        {"_id": drive_doc["_id"]},
        {"$set": {"rounds": kept, "activity_history": history, "updated_at": now}},
    )
    fresh = await get_college_drive_doc(db, str(drive_doc["_id"]), college_id)
    return await build_complete_drive_detail(db, fresh, college_id, college_name)


async def update_round_student_results(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    round_id: str,
    actor_name: str,
    payload: DriveRoundResultsPayload,
) -> DriveCompleteDetailResponse:
    did = str(drive_doc["_id"])
    now = datetime.now(timezone.utc)
    rounds = sorted(list(drive_doc.get("rounds") or []), key=lambda r: int(r.get("order") or 0))
    idx_pos = next((i for i, r in enumerate(rounds) if str(r["id"]) == round_id), None)
    if idx_pos is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recruitment round not found.")

    curr_round = rounds[idx_pos]
    next_round = rounds[idx_pos + 1] if idx_pos + 1 < len(rounds) else None

    for entry in payload.entries:
        reg = await db.placement_drive_registrations.find_one({"drive_id": did, "student_id": entry.student_id})
        if not reg:
            continue
        tl = list(reg.get("round_timeline") or [])
        existing_tl = next((t for t in tl if str(t.get("round_id")) == round_id), None)
        tl_record = {
            "round_id": round_id,
            "round_name": str(curr_round["name"]),
            "order": int(curr_round.get("order") or 1),
            "outcome": entry.outcome,
            "remarks": entry.remarks.strip(),
            "updated_at": now.isoformat(),
            "updated_by": actor_name,
        }
        if existing_tl:
            existing_tl.update(tl_record)
        else:
            tl.append(tl_record)

        upd: Dict[str, Any] = {
            "round_timeline": tl,
            "officer_remarks": entry.remarks.strip() or reg.get("officer_remarks") or "",
            "updated_at": now,
        }

        if entry.outcome == "passed":
            if next_round and entry.advance_to_next:
                upd["current_round_id"] = str(next_round["id"])
                upd["current_round_name"] = str(next_round["name"])
                upd["application_status"] = "In Progress"
                await _notify_students_for_drive(
                    db,
                    drive_doc,
                    college_id,
                    college_name,
                    category="drive_round_advanced",
                    title=f"Advanced to {next_round['name']} — {drive_doc.get('company_name')}",
                    message_builder=lambda _s, _e: (
                        f"You cleared '{curr_round['name']}' for {drive_doc.get('job_role')} and moved to '{next_round['name']}'."
                    ),
                    student_ids_override=[entry.student_id],
                )
            else:
                upd["application_status"] = "Selected"
                upd["result_category"] = "Selected"
        elif entry.outcome == "failed":
            upd["application_status"] = "Rejected"
            upd["result_category"] = "Rejected"
        elif entry.outcome == "waitlisted":
            upd["result_category"] = "Waitlisted"

        await db.placement_drive_registrations.update_one({"_id": reg["_id"]}, {"$set": upd})

    curr_round["status"] = "completed"
    if next_round and next_round.get("status") == "pending":
        next_round["status"] = "in_progress"

    history = list(drive_doc.get("activity_history") or [])
    history.append(
        _make_activity(
            "Round Results Updated",
            actor_name,
            f"Updated {len(payload.entries)} candidate(s) in '{curr_round['name']}'",
            now,
        )
    )
    await db.placement_drives.update_one(
        {"_id": drive_doc["_id"]},
        {"$set": {"rounds": rounds, "activity_history": history, "updated_at": now}},
    )
    await _sync_drive_summary_counts_and_company(db, drive_doc["_id"])
    fresh = await get_college_drive_doc(db, did, college_id)
    return await build_complete_drive_detail(db, fresh, college_id, college_name)


async def record_drive_results_batch(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: DriveResultsBatchPayload,
) -> DriveCompleteDetailResponse:
    did = str(drive_doc["_id"])
    now = datetime.now(timezone.utc)
    for r in payload.results:
        reg = await db.placement_drive_registrations.find_one({"drive_id": did, "student_id": r.student_id})
        if not reg:
            continue
        upd: Dict[str, Any] = {
            "result_category": r.result_category,
            "final_ctc": r.final_ctc.strip() or str(drive_doc.get("salary_package") or ""),
            "offer_date": r.offer_date.strip() or now.date().isoformat(),
            "offer_status": r.offer_status.strip() or ("Accepted" if r.result_category == "Offer Accepted" else ("Declined" if r.result_category == "Offer Declined" else ("Pending Response" if r.result_category == "Selected" else ""))),
            "officer_remarks": r.remarks.strip() or reg.get("officer_remarks") or "",
            "updated_at": now,
        }
        if r.result_category in ("Selected", "Offer Accepted"):
            upd["application_status"] = "Selected"
        elif r.result_category == "Rejected":
            upd["application_status"] = "Rejected"
        elif r.result_category == "Waitlisted":
            upd["application_status"] = "Waitlisted"
        await db.placement_drive_registrations.update_one({"_id": reg["_id"]}, {"$set": upd})

    await _sync_drive_summary_counts_and_company(db, drive_doc["_id"])
    history = list(drive_doc.get("activity_history") or [])
    history.append(_make_activity("Results Recorded", actor_name, f"Saved outcomes for {len(payload.results)} student(s)", now))
    await db.placement_drives.update_one({"_id": drive_doc["_id"]}, {"$set": {"activity_history": history, "updated_at": now}})
    fresh = await get_college_drive_doc(db, did, college_id)
    return await build_complete_drive_detail(db, fresh, college_id, college_name)


async def update_single_drive_result(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    student_id: str,
    actor_name: str,
    payload: DriveSingleResultUpdatePayload,
) -> DriveCompleteDetailResponse:
    did = str(drive_doc["_id"])
    reg = await db.placement_drive_registrations.find_one({"drive_id": did, "student_id": student_id})
    if not reg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student registration not found.")
    now = datetime.now(timezone.utc)
    upd: Dict[str, Any] = {
        "result_category": payload.result_category,
        "updated_at": now,
    }
    if payload.final_ctc is not None:
        upd["final_ctc"] = payload.final_ctc.strip()
    if payload.offer_date is not None:
        upd["offer_date"] = payload.offer_date.strip()
    if payload.offer_status is not None:
        upd["offer_status"] = payload.offer_status.strip()
    if payload.remarks is not None:
        upd["officer_remarks"] = payload.remarks.strip()

    if payload.result_category in ("Selected", "Offer Accepted"):
        upd["application_status"] = "Selected"
    elif payload.result_category == "Rejected":
        upd["application_status"] = "Rejected"
    elif payload.result_category == "Waitlisted":
        upd["application_status"] = "Waitlisted"

    await db.placement_drive_registrations.update_one({"_id": reg["_id"]}, {"$set": upd})
    await _sync_drive_summary_counts_and_company(db, drive_doc["_id"])
    fresh = await get_college_drive_doc(db, did, college_id)
    return await build_complete_drive_detail(db, fresh, college_id, college_name)


async def publish_drive_final_results(
    db: AsyncIOMotorDatabase,
    drive_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
) -> DriveCompleteDetailResponse:
    did = str(drive_doc["_id"])
    now = datetime.now(timezone.utc)
    ac_year = str(drive_doc.get("academic_year") or "")
    cid = str(drive_doc.get("company_id") or "")
    cname = str(drive_doc.get("company_name") or "Company")
    role = str(drive_doc.get("job_role") or "Role")

    regs = [r async for r in db.placement_drive_registrations.find({"drive_id": did})]
    offers_upserted = 0
    reg_ids: List[str] = []

    for r in regs:
        sid = str(r.get("student_id") or "")
        reg_ids.append(sid)
        rcat = r.get("result_category") or "Pending Results"
        if rcat in ("Selected", "Offer Accepted", "Offer Declined"):
            ctc = str(r.get("final_ctc") or drive_doc.get("salary_package") or "")
            o_date = str(r.get("offer_date") or now.date().isoformat())
            o_status = (
                "Accepted"
                if rcat == "Offer Accepted"
                else ("Declined" if rcat == "Offer Declined" else (r.get("offer_status") or "Offered"))
            )
            await db.placement_offers.update_one(
                {"college_id": college_id, "drive_id": did, "student_id": sid},
                {
                    "$set": {
                        "college_id": college_id,
                        "drive_id": did,
                        "company_id": cid,
                        "company_name": cname,
                        "student_id": sid,
                        "student_name": r.get("full_name") or "",
                        "job_role": role,
                        "salary_package": ctc,
                        "offer_date": o_date,
                        "offer_status": o_status,
                        "academic_year": ac_year,
                        "updated_at": now,
                    },
                    "$setOnInsert": {"created_at": now},
                },
                upsert=True,
            )
            offers_upserted += 1
            if rcat in ("Selected", "Offer Accepted"):
                await db.user_profiles.update_one(
                    {"user_id": sid},
                    {"$set": {"placement_status": "Placed", "updated_at": now}},
                )

    history = list(drive_doc.get("activity_history") or [])
    history.append(
        _make_activity(
            "Final Results Published",
            actor_name,
            f"Published drive results and synced {offers_upserted} offer(s)",
            now,
        )
    )

    rounds = list(drive_doc.get("rounds") or [])
    for rnd in rounds:
        rnd["status"] = "completed"

    await db.placement_drives.update_one(
        {"_id": drive_doc["_id"]},
        {
            "$set": {
                "results_published": True,
                "results_published_at": now.isoformat(),
                "status": "Completed",
                "rounds": rounds,
                "activity_history": history,
                "updated_at": now,
            }
        },
    )

    await db.placement_activities.insert_one({
        "college_id": college_id,
        "company_id": cid,
        "drive_id": did,
        "academic_year": ac_year,
        "activity_type": "drive_results_published",
        "title": f"Final Results Published: {cname} — {role}",
        "description": f"{offers_upserted} placement offer(s) recorded",
        "created_at": now,
    })

    if reg_ids:
        regs_by_sid = {str(r["student_id"]): r for r in regs}
        await _notify_students_for_drive(
            db,
            drive_doc,
            college_id,
            college_name,
            category="drive_results_published",
            title=f"Final Results Published: {cname} — {role}",
            message_builder=lambda s, _e: (
                f"Your final drive result: {regs_by_sid.get(s['student_id'], {}).get('result_category') or 'Completed'}."
            ),
            student_ids_override=reg_ids,
        )

    await _sync_drive_summary_counts_and_company(db, drive_doc["_id"])
    fresh = await get_college_drive_doc(db, did, college_id)
    return await build_complete_drive_detail(db, fresh, college_id, college_name)


def export_drive_applicants_csv_bytes(drive_title: str, applicants: List[DriveApplicantItem]) -> Tuple[bytes, str]:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Student Name",
        "USN",
        "Department",
        "Course",
        "Graduation Year",
        "CGPA",
        "10th %",
        "12th %",
        "Backlogs",
        "Email",
        "Phone",
        "Eligibility Status",
        "Application Status",
        "Current Round",
        "Final Result",
        "Officer Remarks",
    ])
    for a in applicants:
        writer.writerow([
            a.full_name,
            a.usn,
            a.department,
            a.course,
            a.graduation_year,
            a.cgpa if a.cgpa is not None else "",
            a.tenth_percentage if a.tenth_percentage is not None else "",
            a.twelve_percentage if a.twelve_percentage is not None else "",
            a.backlogs if a.backlogs is not None else "",
            a.email,
            a.phone,
            a.eligibility_status,
            a.application_status,
            a.current_round_name,
            a.result_category,
            a.officer_remarks,
        ])
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in (drive_title or "Drive"))[:40]
    return buf.getvalue().encode("utf-8-sig"), f"{safe_name}_Applicants.csv"


def export_drive_results_bytes(
    drive_doc: Dict[str, Any],
    applicants: List[DriveApplicantItem],
    fmt: str,
) -> Tuple[bytes, str, str]:
    headers = [
        "Student Name",
        "USN",
        "Department",
        "Email",
        "Company Name",
        "Job Role",
        "Result Category",
        "Final CTC",
        "Offer Date",
        "Offer Status",
        "Remarks",
    ]
    cname = str(drive_doc.get("company_name") or "Company")
    role = str(drive_doc.get("job_role") or "Role")
    rows = [
        [
            a.full_name,
            a.usn,
            a.department,
            a.email,
            cname,
            role,
            a.result_category,
            a.final_ctc,
            a.offer_date,
            a.offer_status,
            a.officer_remarks,
        ]
        for a in applicants
    ]
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in f"{cname}_{role}")[:45]

    if fmt.lower() == "xlsx":
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "Drive Results"
        ws.append(headers)
        for row in rows:
            ws.append(row)
        out_io = io.BytesIO()
        wb.save(out_io)
        return (
            out_io.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{safe_name}_Results.xlsx",
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", f"{safe_name}_Results.csv"


async def compute_company_wise_drive_stats(db: AsyncIOMotorDatabase, college_id: str) -> List[Dict[str, Any]]:
    drives = [d async for d in db.placement_drives.find({"college_id": college_id})]
    regs = [r async for r in db.placement_drive_registrations.find({"college_id": college_id})]
    offers = [o async for o in db.placement_offers.find({"college_id": college_id})]

    regs_by_drive: Dict[str, List[Dict[str, Any]]] = {}
    for r in regs:
        regs_by_drive.setdefault(str(r.get("drive_id") or ""), []).append(r)

    buckets: Dict[str, Dict[str, Any]] = {}
    for d in drives:
        cname = str(d.get("company_name") or "Company")
        b = buckets.setdefault(
            cname,
            {
                "company_name": cname,
                "drives_count": 0,
                "vacancies_total": 0,
                "registered_count": 0,
                "shortlisted_count": 0,
                "selected_count": 0,
                "offers_count": 0,
            },
        )
        b["drives_count"] += 1
        b["vacancies_total"] += int(d.get("vacancies") or 1)
        dregs = regs_by_drive.get(str(d["_id"]), [])
        b["registered_count"] += len(dregs)
        b["shortlisted_count"] += sum(1 for r in dregs if r.get("application_status") in ("Shortlisted", "In Progress", "Selected"))
        b["selected_count"] += sum(1 for r in dregs if r.get("result_category") in ("Selected", "Offer Accepted") or r.get("application_status") == "Selected")

    for o in offers:
        cname = str(o.get("company_name") or "Company")
        b = buckets.setdefault(
            cname,
            {
                "company_name": cname,
                "drives_count": 0,
                "vacancies_total": 0,
                "registered_count": 0,
                "shortlisted_count": 0,
                "selected_count": 0,
                "offers_count": 0,
            },
        )
        b["offers_count"] += 1

    return sorted(buckets.values(), key=lambda x: (-x["selected_count"], -x["drives_count"], x["company_name"]))


async def compute_drive_selection_statistics(db: AsyncIOMotorDatabase, college_id: str) -> Dict[str, Any]:
    regs = [r async for r in db.placement_drive_registrations.find({"college_id": college_id})]
    by_cat: Dict[str, int] = {
        "Selected": 0,
        "Rejected": 0,
        "Waitlisted": 0,
        "Offer Accepted": 0,
        "Offer Declined": 0,
        "Pending Results": 0,
    }
    by_dept: Dict[str, Dict[str, Any]] = {}
    for r in regs:
        cat = str(r.get("result_category") or "Pending Results")
        if cat in by_cat:
            by_cat[cat] += 1
        dept = str(r.get("department") or "General")
        dbkt = by_dept.setdefault(dept, {"department": dept, "registered": 0, "selected": 0})
        dbkt["registered"] += 1
        if cat in ("Selected", "Offer Accepted") or r.get("application_status") == "Selected":
            dbkt["selected"] += 1

    total = len(regs)
    selected_total = by_cat["Selected"] + by_cat["Offer Accepted"]
    return {
        "total_registrations": total,
        "selection_rate_percentage": round((selected_total / total) * 100.0, 1) if total > 0 else 0.0,
        "by_category": by_cat,
        "department_breakdown": sorted(by_dept.values(), key=lambda x: (-x["selected"], -x["registered"])),
    }


async def list_published_drives_for_student(
    db: AsyncIOMotorDatabase,
    current_user: Dict[str, Any],
) -> List[Dict[str, Any]]:
    user_id = str(current_user["_id"])
    prof = await db.user_profiles.find_one({"user_id": user_id}) or {}
    stu_cid = str(current_user.get("college_id") or prof.get("college_id") or "").strip()
    stu_cname = str(current_user.get("college_name") or prof.get("college") or "").strip()
    if not stu_cid and not stu_cname:
        return []

    resume_doc = await db.resumes.find_one({"user_id": user_id}, sort=[("phase2_approved", -1), ("updated_at", -1)])
    from app.services.job_matching_engine import extract_resume_intelligence

    intel, _, _, _ = extract_resume_intelligence(resume_doc, profile=prof)
    stu_ctx = {
        "student_id": user_id,
        "full_name": str(current_user.get("full_name") or "Student"),
        "department": str(prof.get("department") or prof.get("program") or current_user.get("department") or ""),
        "course": str(prof.get("course") or prof.get("program") or ""),
        "cgpa": prof.get("cgpa"),
        "tenth_percentage": prof.get("tenth_percentage") or prof.get("marks_10th"),
        "twelve_percentage": prof.get("twelve_percentage") or prof.get("marks_12th"),
        "backlogs": prof.get("backlogs"),
        "graduation_year": str(prof.get("graduation_year") or ""),
        "skills": list(intel.skills.all_verified_skills or []),
    }

    my_regs: Dict[str, Dict[str, Any]] = {}
    async for r in db.placement_drive_registrations.find({"student_id": user_id}):
        my_regs[str(r.get("drive_id"))] = r

    results: List[Dict[str, Any]] = []
    async for ddoc in db.placement_drives.find({}):
        if not belongs_to_college(stu_cid, stu_cname, str(ddoc.get("college_id") or ""), str(ddoc.get("college_name") or "")):
            continue
        eff = resolve_effective_drive_status(ddoc)
        if not bool(ddoc.get("is_published", False)) or eff in ("Draft", "Cancelled"):
            continue
        elig_status, elig_reasons = evaluate_drive_eligibility_for_student(ddoc, stu_ctx)
        did = str(ddoc["_id"])
        my_reg = my_regs.get(did)
        results.append({
            "id": did,
            "drive_title": str(ddoc.get("drive_title") or ddoc.get("title") or "Campus Drive"),
            "company_name": str(ddoc.get("company_name") or "Company"),
            "company_logo": normalize_logo_src(str(ddoc.get("company_logo") or "")),
            "job_role": str(ddoc.get("job_role") or "Role"),
            "job_type": str(ddoc.get("job_type") or "Full-Time"),
            "work_location": str(ddoc.get("work_location") or ""),
            "work_mode": str(ddoc.get("work_mode") or "On-site"),
            "salary_package": str(ddoc.get("salary_package") or ""),
            "registration_deadline": _iso_str(ddoc.get("registration_deadline"))[:10],
            "drive_date": _iso_str(ddoc.get("drive_date"))[:10],
            "status": eff,
            "eligibility_status": elig_status,
            "eligibility_reasons": elig_reasons,
            "is_registered": my_reg is not None,
            "application_status": my_reg.get("application_status") if my_reg else None,
            "current_round_name": my_reg.get("current_round_name") if my_reg else None,
            "result_category": my_reg.get("result_category") if my_reg and ddoc.get("results_published") else None,
        })
    return results
