"""
app/services/placement_interviews_service.py
--------------------------------------------
Service layer for the Interview Management Module
(`/placement/interviews`, `/api/placement/interviews`).

Integrates with `db.placement_drives`, `db.placement_drive_registrations`,
`db.companies`, `db.users`, `db.user_profiles`, `db.resumes`, `db.notifications`,
and stores interview records in `db.placement_interviews`,
`db.placement_interview_participants`, and `db.placement_interview_evaluations`.
"""
from __future__ import annotations

import csv
import io
import re
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.placement_interviews import (
    INTERVIEW_STATUS_VALUES,
    InterviewActivityItem,
    InterviewAnalyticsOverviewResponse,
    InterviewAttendanceBulkPayload,
    InterviewAttendanceSinglePayload,
    InterviewCompleteDetailResponse,
    InterviewCreatePayload,
    InterviewDirectoryItem,
    InterviewEvaluationCreatePayload,
    InterviewEvaluationItem,
    InterviewEvaluationUpdatePayload,
    InterviewListResponse,
    InterviewPanelMemberItem,
    InterviewPanelMemberPayload,
    InterviewParticipantItem,
    InterviewParticipantsAddPayload,
    InterviewParticipantUpdatePayload,
    InterviewReschedulePayload,
    InterviewResultsBatchPayload,
    InterviewResultsPublishPayload,
    InterviewSingleResultPayload,
    InterviewStatusPayload,
    InterviewUpdatePayload,
)
from app.services.placement_companies_service import normalize_http_url, normalize_logo_src
from app.services.placement_drives_service import _load_enriched_college_students
from app.services.placement_students_service import belongs_to_college


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, date):
        return val.isoformat()
    return str(val or "")


def _resolve_oid(raw_id: str, label: str = "Interview") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label} ID format.",
        )


def _parse_time_minutes(raw: str) -> Optional[int]:
    s = str(raw or "").strip().upper()
    if not s:
        return None
    m12 = re.match(r"^(\d{1,2}):(\d{2})\s*(AM|PM)$", s)
    if m12:
        hh, mm, ap = int(m12.group(1)), int(m12.group(2)), m12.group(3)
        if ap == "PM" and hh != 12:
            hh += 12
        elif ap == "AM" and hh == 12:
            hh = 0
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return hh * 60 + mm
    m24 = re.match(r"^(\d{1,2}):(\d{2})$", s)
    if m24:
        hh, mm = int(m24.group(1)), int(m24.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return hh * 60 + mm
    return None


def _times_overlap(s1: str, e1: str, s2: str, e2: str) -> bool:
    a1 = _parse_time_minutes(s1)
    b1 = _parse_time_minutes(e1)
    a2 = _parse_time_minutes(s2)
    b2 = _parse_time_minutes(e2)
    if a1 is None or b1 is None or a2 is None or b2 is None:
        return str(s1).strip().lower() == str(s2).strip().lower()
    if b1 <= a1:
        b1 = a1 + 60
    if b2 <= a2:
        b2 = a2 + 60
    return a1 < b2 and a2 < b1


def _make_activity(action: str, actor: str, detail: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    return {
        "id": uuid.uuid4().hex[:10],
        "action": action,
        "actor": actor or "Placement Officer",
        "detail": detail,
        "timestamp": (now or datetime.now(timezone.utc)).isoformat(),
    }


def resolve_effective_interview_status(doc: Dict[str, Any]) -> str:
    raw = str(doc.get("status") or "Scheduled").strip()
    is_pub = bool(doc.get("is_published", raw != "Draft"))
    if not is_pub and raw == "Draft":
        return "Draft"
    if raw == "Cancelled":
        return "Cancelled"
    if bool(doc.get("results_published", False)):
        return "Completed"
    if bool(doc.get("manual_status_override", False)):
        return raw if raw in INTERVIEW_STATUS_VALUES else "Scheduled"

    iv_date = str(doc.get("interview_date") or "").strip()[:10]
    now = datetime.now(timezone.utc)
    today_str = now.date().isoformat()

    if iv_date:
        if iv_date < today_str:
            return "Completed"
        if iv_date == today_str:
            now_min = now.hour * 60 + now.minute
            st_min = _parse_time_minutes(str(doc.get("start_time") or ""))
            end_min = _parse_time_minutes(str(doc.get("end_time") or ""))
            if end_min is not None and now_min > end_min:
                return "Completed"
            if st_min is not None and end_min is not None and st_min <= now_min <= end_min:
                return "Ongoing"
    if raw == "Rescheduled":
        return "Rescheduled"
    return raw if raw in INTERVIEW_STATUS_VALUES else "Scheduled"


async def get_college_interview_doc(
    db: AsyncIOMotorDatabase,
    interview_id: str,
    college_id: str,
) -> Dict[str, Any]:
    oid = _resolve_oid(interview_id, "Interview")
    doc = await db.placement_interviews.find_one({"_id": oid, "college_id": college_id})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview not found.")
    return doc


async def _assert_no_scheduling_conflicts(
    db: AsyncIOMotorDatabase,
    college_id: str,
    interview_date: str,
    start_time: str,
    end_time: str,
    student_ids: List[str],
    panel_members: List[Dict[str, Any]],
    exclude_interview_id: Optional[str] = None,
) -> None:
    if not interview_date or not start_time or not end_time:
        return
    st_m = _parse_time_minutes(start_time)
    en_m = _parse_time_minutes(end_time)
    if st_m is not None and en_m is not None and en_m <= st_m:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Interview end time must be after start time.",
        )

    other_interviews = [
        iv
        async for iv in db.placement_interviews.find({
            "college_id": college_id,
            "interview_date": interview_date,
        })
    ]
    stu_set = {str(s) for s in student_ids if str(s).strip()}
    panel_emails = {
        str(p.get("email") or "").strip().lower()
        for p in panel_members
        if str(p.get("email") or "").strip()
    }
    panel_names = {
        str(p.get("name") or "").strip().lower()
        for p in panel_members
        if not str(p.get("email") or "").strip() and str(p.get("name") or "").strip()
    }

    for other in other_interviews:
        oid_str = str(other["_id"])
        if exclude_interview_id and oid_str == exclude_interview_id:
            continue
        eff_st = resolve_effective_interview_status(other)
        if eff_st in ("Draft", "Cancelled", "Completed"):
            continue
        if not _times_overlap(
            start_time,
            end_time,
            str(other.get("start_time") or ""),
            str(other.get("end_time") or ""),
        ):
            continue

        # Check interviewer overlap
        for op in other.get("panel_members") or []:
            o_email = str(op.get("email") or "").strip().lower()
            o_name = str(op.get("name") or "").strip().lower()
            if (o_email and o_email in panel_emails) or (not o_email and o_name and o_name in panel_names):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Scheduling conflict: Interviewer '{op.get('name')}' is already scheduled in '{other.get('interview_title')}' ({other.get('start_time')}-{other.get('end_time')}).",
                )

        # Check student overlap
        if stu_set:
            other_parts = [
                p
                async for p in db.placement_interview_participants.find({"interview_id": oid_str})
            ]
            for op in other_parts:
                if str(op.get("student_id")) in stu_set:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Scheduling conflict: Student '{op.get('full_name') or op.get('student_id')}' already has '{other.get('interview_title')}' on {interview_date} ({other.get('start_time')}-{other.get('end_time')}).",
                    )


async def _send_interview_notification_dedup(
    db: AsyncIOMotorDatabase,
    *,
    student_id: str,
    college_id: str,
    interview_id: str,
    drive_id: str,
    category: str,
    title: str,
    message: str,
    dedup_key: str,
) -> bool:
    existing = await db.notifications.find_one({
        "user_id": student_id,
        "interview_id": interview_id,
        "dedup_key": dedup_key,
    })
    if existing:
        return False
    await db.notifications.insert_one({
        "user_id": student_id,
        "student_id": student_id,
        "college_id": college_id,
        "interview_id": interview_id,
        "drive_id": drive_id or None,
        "dedup_key": dedup_key,
        "category": category,
        "title": title,
        "message": message,
        "is_read": False,
        "created_at": datetime.now(timezone.utc),
    })
    return True


def _eval_doc_to_item(ev: Dict[str, Any]) -> InterviewEvaluationItem:
    return InterviewEvaluationItem(
        id=str(ev["_id"]),
        interview_id=str(ev.get("interview_id") or ""),
        student_id=str(ev.get("student_id") or ""),
        student_name=str(ev.get("student_name") or ""),
        interviewer_id=str(ev.get("interviewer_id") or ""),
        interviewer_name=str(ev.get("interviewer_name") or "Interviewer"),
        interviewer_email=str(ev.get("interviewer_email") or ""),
        technical_knowledge=int(ev.get("technical_knowledge") or 3),
        communication_skills=int(ev.get("communication_skills") or 3),
        problem_solving_skills=int(ev.get("problem_solving_skills") or 3),
        programming_skills=int(ev.get("programming_skills") or 3),
        confidence=int(ev.get("confidence") or 3),
        subject_knowledge=int(ev.get("subject_knowledge") or 3),
        overall_performance=int(ev.get("overall_performance") or 3),
        average_score=float(ev.get("average_score") or 3.0),
        strengths=str(ev.get("strengths") or ""),
        weaknesses=str(ev.get("weaknesses") or ""),
        improvement_suggestions=str(ev.get("improvement_suggestions") or ""),
        interviewer_comments=str(ev.get("interviewer_comments") or ""),
        additional_remarks=str(ev.get("additional_remarks") or ""),
        final_recommendation=str(ev.get("final_recommendation") or "Recommended"),
        created_at=_iso_str(ev.get("created_at")),
        updated_at=_iso_str(ev.get("updated_at")),
    )


def _build_participant_item(
    part: Dict[str, Any],
    stu: Dict[str, Any],
    evals_for_student: List[Dict[str, Any]],
) -> InterviewParticipantItem:
    eval_count = len(evals_for_student)
    avg_score: Optional[float] = None
    rec = ""
    if eval_count > 0:
        avg_score = round(sum(float(e.get("average_score") or 0.0) for e in evals_for_student) / eval_count, 2)
        rec = str(evals_for_student[-1].get("final_recommendation") or "")

    return InterviewParticipantItem(
        id=str(part["_id"]),
        interview_id=str(part.get("interview_id") or ""),
        student_id=str(part.get("student_id") or ""),
        full_name=str(stu.get("full_name") or part.get("full_name") or "Student"),
        usn=str(stu.get("usn") or part.get("usn") or ""),
        department=str(stu.get("department") or part.get("department") or ""),
        email=str(stu.get("email") or part.get("email") or ""),
        phone=str(stu.get("phone") or part.get("phone") or ""),
        cgpa=stu.get("cgpa"),
        eligibility_status=str(part.get("eligibility_status") or ""),
        resume_id=stu.get("primary_resume_id") or part.get("resume_id"),
        resume_title=str(stu.get("resume_title") or ""),
        resume_url=str(stu.get("resume_url") or ""),
        attendance_status=str(part.get("attendance_status") or "Pending"),
        attendance_remarks=str(part.get("attendance_remarks") or ""),
        attendance_updated_at=_iso_str(part.get("attendance_updated_at")),
        evaluations_count=eval_count,
        average_score=avg_score,
        final_recommendation=rec,
        result_status=str(part.get("result_status") or "Pending Evaluation"),
        result_remarks=str(part.get("result_remarks") or ""),
        assigned_at=_iso_str(part.get("assigned_at") or part.get("created_at")),
        updated_at=_iso_str(part.get("updated_at")),
    )


def _doc_to_interview_item(
    doc: Dict[str, Any],
    parts: List[Dict[str, Any]],
    evals: List[Dict[str, Any]],
    companies_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
) -> InterviewDirectoryItem:
    cid = str(doc.get("company_id") or "")
    comp = (companies_by_id or {}).get(cid, {})
    eff_status = resolve_effective_interview_status(doc)

    total_parts = len(parts)
    present_cnt = sum(1 for p in parts if p.get("attendance_status") in ("Present", "Late"))
    att_pct = round((present_cnt / total_parts) * 100.0, 1) if total_parts > 0 else 0.0

    eval_sids = {str(e.get("student_id") or "") for e in evals}
    evaluated_cnt = sum(1 for p in parts if str(p.get("student_id") or "") in eval_sids)
    pending_eval_cnt = max(0, total_parts - evaluated_cnt)

    selected_cnt = sum(1 for p in parts if p.get("result_status") == "Selected")
    next_rnd_cnt = sum(1 for p in parts if p.get("result_status") == "Next Round")

    return InterviewDirectoryItem(
        id=str(doc["_id"]),
        college_id=str(doc.get("college_id") or ""),
        academic_year=str(doc.get("academic_year") or ""),
        company_id=cid,
        company_name=str(doc.get("company_name") or comp.get("name") or "Company"),
        company_logo=normalize_logo_src(str(doc.get("company_logo") or comp.get("logo_url") or "")),
        drive_id=str(doc.get("drive_id") or ""),
        drive_title=str(doc.get("drive_title") or ""),
        round_id=str(doc.get("round_id") or ""),
        interview_title=str(doc.get("interview_title") or "Campus Interview"),
        interview_description=str(doc.get("interview_description") or ""),
        interview_type=str(doc.get("interview_type") or "Technical Interview"),
        interview_round=str(doc.get("interview_round") or "Technical Interview"),
        job_role=str(doc.get("job_role") or "Role"),
        interview_date=str(doc.get("interview_date") or "")[:10],
        start_time=str(doc.get("start_time") or ""),
        end_time=str(doc.get("end_time") or ""),
        interview_mode=str(doc.get("interview_mode") or "Online"),
        interview_venue=str(doc.get("interview_venue") or ""),
        meeting_link=str(doc.get("meeting_link") or ""),
        instructions=str(doc.get("instructions") or ""),
        status=eff_status,
        is_published=bool(doc.get("is_published", eff_status != "Draft")),
        results_published=bool(doc.get("results_published", False)),
        feedback_published_to_students=bool(doc.get("feedback_published_to_students", False)),
        students_count=total_parts,
        present_count=present_cnt,
        attendance_percentage=att_pct,
        evaluated_count=evaluated_cnt,
        pending_evaluations_count=pending_eval_cnt,
        selected_count=selected_cnt,
        next_round_count=next_rnd_cnt,
        panel_count=len(doc.get("panel_members") or []),
        created_at=_iso_str(doc.get("created_at")),
        updated_at=_iso_str(doc.get("updated_at")),
    )


async def load_college_interviews_dataset(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    search: str = "",
    status_filter: str = "all",
    company_id: str = "all",
    interview_type: str = "all",
    date_filter: str = "",
    sort_by: str = "interview_date",
    sort_order: str = "asc",
    page: int = 1,
    page_size: int = 12,
) -> InterviewListResponse:
    companies_list: List[Dict[str, Any]] = []
    companies_by_id: Dict[str, Dict[str, Any]] = {}
    async for c in db.companies.find({"college_id": college_id}).sort("name", 1):
        cid = str(c["_id"])
        companies_by_id[cid] = c
        companies_list.append({
            "id": cid,
            "name": str(c.get("name") or "Company"),
            "logo_url": normalize_logo_src(str(c.get("logo_url") or "")),
            "hr_name": str(c.get("hr_name") or ""),
            "hr_email": str(c.get("hr_email") or ""),
            "hr_phone": str(c.get("hr_phone") or ""),
        })

    drives_list: List[Dict[str, Any]] = []
    async for d in db.placement_drives.find({"college_id": college_id}).sort("created_at", -1):
        drives_list.append({
            "id": str(d["_id"]),
            "drive_title": str(d.get("drive_title") or d.get("title") or "Drive"),
            "company_id": str(d.get("company_id") or ""),
            "company_name": str(d.get("company_name") or "Company"),
            "job_role": str(d.get("job_role") or "Role"),
            "rounds": d.get("rounds") or [],
        })

    iv_docs = [iv async for iv in db.placement_interviews.find({"college_id": college_id})]
    all_parts = [p async for p in db.placement_interview_participants.find({"college_id": college_id})]
    all_evals = [e async for e in db.placement_interview_evaluations.find({"college_id": college_id})]

    parts_by_iv: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in all_parts:
        parts_by_iv[str(p.get("interview_id") or "")].append(p)

    evals_by_iv: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for e in all_evals:
        evals_by_iv[str(e.get("interview_id") or "")].append(e)

    # Collect known panel interviewers for autocomplete / reuse
    interviewers_seen: Dict[str, InterviewPanelMemberItem] = {}
    all_items: List[InterviewDirectoryItem] = []
    status_counts: Dict[str, int] = {st: 0 for st in INTERVIEW_STATUS_VALUES}
    company_stats_map: Dict[str, Dict[str, Any]] = {}
    recent_acts: List[InterviewActivityItem] = []

    today_str = datetime.now(timezone.utc).date().isoformat()
    todays_list: List[InterviewDirectoryItem] = []
    upcoming_list: List[InterviewDirectoryItem] = []
    completed_list: List[InterviewDirectoryItem] = []
    total_pending_evals = 0
    total_selected = 0

    for doc in iv_docs:
        iid = str(doc["_id"])
        parts = parts_by_iv.get(iid, [])
        evals = evals_by_iv.get(iid, [])
        item = _doc_to_interview_item(doc, parts, evals, companies_by_id=companies_by_id)
        all_items.append(item)

        for pm in doc.get("panel_members") or []:
            key = str(pm.get("email") or pm.get("name") or "").strip().lower()
            if key and key not in interviewers_seen:
                interviewers_seen[key] = InterviewPanelMemberItem(
                    id=str(pm.get("id") or uuid.uuid4().hex[:8]),
                    name=str(pm.get("name") or "Interviewer"),
                    designation=str(pm.get("designation") or ""),
                    company=str(pm.get("company") or item.company_name),
                    email=str(pm.get("email") or ""),
                    phone=str(pm.get("phone") or ""),
                    added_at=str(pm.get("added_at") or ""),
                )

        status_counts[item.status] = status_counts.get(item.status, 0) + 1
        total_pending_evals += item.pending_evaluations_count
        total_selected += item.selected_count

        if item.interview_date == today_str and item.status not in ("Draft", "Cancelled"):
            todays_list.append(item)
        if item.interview_date >= today_str and item.status in ("Scheduled", "Rescheduled", "Ongoing"):
            upcoming_list.append(item)
        if item.status == "Completed":
            completed_list.append(item)

        cs = company_stats_map.setdefault(
            item.company_name,
            {
                "company_name": item.company_name,
                "interviews_count": 0,
                "candidates_count": 0,
                "selected_count": 0,
                "next_round_count": 0,
                "present_count": 0,
            },
        )
        cs["interviews_count"] += 1
        cs["candidates_count"] += item.students_count
        cs["selected_count"] += item.selected_count
        cs["next_round_count"] += item.next_round_count
        cs["present_count"] += item.present_count

        for act in doc.get("activity_history") or []:
            if isinstance(act, dict):
                recent_acts.append(InterviewActivityItem(**act))

    todays_list.sort(key=lambda x: x.start_time)
    upcoming_list.sort(key=lambda x: (x.interview_date, x.start_time))
    completed_list.sort(key=lambda x: x.updated_at, reverse=True)
    recent_acts.sort(key=lambda x: x.timestamp, reverse=True)

    status_dist = [
        {"status": st, "count": status_counts.get(st, 0)}
        for st in INTERVIEW_STATUS_VALUES
        if status_counts.get(st, 0) > 0
    ]
    cw_stats = sorted(
        [
            {
                **v,
                "attendance_percentage": round((v["present_count"] / v["candidates_count"]) * 100.0, 1)
                if v["candidates_count"] > 0
                else 0.0,
            }
            for v in company_stats_map.values()
        ],
        key=lambda x: (-x["interviews_count"], x["company_name"]),
    )

    analytics = InterviewAnalyticsOverviewResponse(
        total_interviews=len(all_items),
        todays_interviews=len(todays_list),
        upcoming_interviews=len(upcoming_list),
        ongoing_interviews=status_counts["Ongoing"],
        completed_interviews=status_counts["Completed"],
        rescheduled_interviews=status_counts["Rescheduled"],
        cancelled_interviews=status_counts["Cancelled"],
        draft_interviews=status_counts["Draft"],
        pending_evaluations=total_pending_evals,
        selected_students=total_selected,
        todays_schedule=todays_list[:8],
        upcoming_schedule=upcoming_list[:8],
        recently_completed=completed_list[:6],
        status_distribution=status_dist,
        company_wise_stats=cw_stats,
        recent_activities=recent_acts[:12],
    )

    q = (search or "").strip().lower()
    st_flt = (status_filter or "all").strip().lower()
    cid_flt = (company_id or "all").strip()
    type_flt = (interview_type or "all").strip().lower()
    dt_flt = (date_filter or "").strip()[:10]

    filtered: List[InterviewDirectoryItem] = []
    for it in all_items:
        if st_flt != "all" and it.status.lower() != st_flt:
            continue
        if cid_flt != "all" and it.company_id != cid_flt:
            continue
        if type_flt != "all" and it.interview_type.lower() != type_flt:
            continue
        if dt_flt and it.interview_date != dt_flt:
            continue
        if q:
            hay = f"{it.interview_title} {it.company_name} {it.job_role} {it.interview_round} {it.interview_venue}".lower()
            if q not in hay:
                continue
        filtered.append(it)

    reverse = (sort_order or "asc").lower() == "desc"
    if sort_by == "company":
        filtered.sort(key=lambda x: x.company_name.lower(), reverse=reverse)
    elif sort_by == "students":
        filtered.sort(key=lambda x: x.students_count, reverse=reverse)
    elif sort_by == "created_at":
        filtered.sort(key=lambda x: x.created_at, reverse=reverse)
    else:
        filtered.sort(key=lambda x: (x.interview_date, x.start_time), reverse=reverse)

    total = len(filtered)
    safe_ps = max(1, min(page_size, 100))
    total_pages = max(1, (total + safe_ps - 1) // safe_ps)
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * safe_ps

    return InterviewListResponse(
        total=total,
        page=safe_page,
        page_size=safe_ps,
        total_pages=total_pages,
        items=filtered[start : start + safe_ps],
        analytics=analytics,
        companies=companies_list,
        drives=drives_list,
        existing_interviewers=list(interviewers_seen.values()),
    )


async def build_complete_interview_detail(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    parts = [p async for p in db.placement_interview_participants.find({"interview_id": iid})]
    evals = [e async for e in db.placement_interview_evaluations.find({"interview_id": iid})]
    evals_by_sid: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for e in evals:
        evals_by_sid[str(e.get("student_id") or "")].append(e)

    students = await _load_enriched_college_students(db, college_id, college_name)
    stu_by_id = {s["student_id"]: s for s in students}

    part_items: List[InterviewParticipantItem] = []
    assigned_sids: Set[str] = set()
    for p in parts:
        sid = str(p.get("student_id") or "")
        assigned_sids.add(sid)
        stu = stu_by_id.get(sid) or {
            "student_id": sid,
            "full_name": p.get("full_name") or "Student",
            "usn": p.get("usn") or "",
            "department": p.get("department") or "",
            "email": p.get("email") or "",
        }
        part_items.append(_build_participant_item(p, stu, evals_by_sid.get(sid, [])))

    part_items.sort(key=lambda x: x.full_name.lower())

    # Build candidate pool (prioritize drive shortlisted/registered students if drive_id linked)
    drive_id = str(iv_doc.get("drive_id") or "").strip()
    drive_regs_by_sid: Dict[str, Dict[str, Any]] = {}
    if drive_id:
        async for dr in db.placement_drive_registrations.find({"drive_id": drive_id}):
            drive_regs_by_sid[str(dr.get("student_id") or "")] = dr

    candidate_pool: List[Dict[str, Any]] = []
    for s in students:
        sid = s["student_id"]
        dr = drive_regs_by_sid.get(sid)
        candidate_pool.append({
            "student_id": sid,
            "full_name": s["full_name"],
            "usn": s.get("usn") or "",
            "department": s.get("department") or "",
            "cgpa": s.get("cgpa"),
            "email": s.get("email") or "",
            "has_resume": bool(s.get("has_resume", False)),
            "resume_url": s.get("resume_url") or "",
            "drive_status": dr.get("application_status") if dr else None,
            "drive_eligibility": dr.get("eligibility_status") if dr else None,
            "is_shortlisted": bool(dr and dr.get("application_status") in ("Shortlisted", "Approved", "In Progress", "Next Round")),
            "already_assigned": sid in assigned_sids,
        })
    candidate_pool.sort(key=lambda c: (not c["is_shortlisted"], c["full_name"].lower()))

    base_item = _doc_to_interview_item(iv_doc, parts, evals)
    panel_items = [
        InterviewPanelMemberItem(**pm)
        for pm in (iv_doc.get("panel_members") or [])
        if isinstance(pm, dict)
    ]
    eval_items = [_eval_doc_to_item(e) for e in evals]
    eval_items.sort(key=lambda x: x.created_at, reverse=True)
    history = [
        InterviewActivityItem(**a)
        for a in reversed(iv_doc.get("activity_history") or [])
        if isinstance(a, dict)
    ]
    att_history = list(reversed(iv_doc.get("attendance_history") or []))

    return InterviewCompleteDetailResponse(
        **base_item.model_dump(),
        panel_members=panel_items,
        participants=part_items,
        evaluations=eval_items,
        attendance_history=att_history,
        activity_history=history,
        candidate_pool=candidate_pool,
    )


async def _assign_students_to_interview(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    student_ids: List[str],
    notify_students: bool,
    actor_name: str,
) -> int:
    iid = str(iv_doc["_id"])
    drive_id = str(iv_doc.get("drive_id") or "")
    now = datetime.now(timezone.utc)
    students = await _load_enriched_college_students(db, college_id, college_name)
    stu_by_id = {s["student_id"]: s for s in students}

    drive_regs: Dict[str, Dict[str, Any]] = {}
    if drive_id:
        async for dr in db.placement_drive_registrations.find({"drive_id": drive_id}):
            drive_regs[str(dr.get("student_id") or "")] = dr

    added = 0
    for raw_sid in dict.fromkeys(student_ids):
        sid = str(raw_sid).strip()
        if not sid or sid not in stu_by_id:
            continue
        existing = await db.placement_interview_participants.find_one({"interview_id": iid, "student_id": sid})
        if existing:
            continue
        stu = stu_by_id[sid]
        dr = drive_regs.get(sid, {})
        await db.placement_interview_participants.insert_one({
            "college_id": college_id,
            "interview_id": iid,
            "drive_id": drive_id,
            "student_id": sid,
            "full_name": stu["full_name"],
            "usn": stu.get("usn") or "",
            "department": stu.get("department") or "",
            "email": stu.get("email") or "",
            "phone": stu.get("phone") or "",
            "resume_id": stu.get("primary_resume_id"),
            "eligibility_status": str(dr.get("eligibility_status") or "Eligible"),
            "attendance_status": "Pending",
            "attendance_remarks": "",
            "result_status": "Pending Evaluation",
            "result_remarks": "",
            "assigned_by": actor_name,
            "assigned_at": now,
            "created_at": now,
            "updated_at": now,
        })
        added += 1

        if notify_students and bool(iv_doc.get("is_published", True)):
            await _send_interview_notification_dedup(
                db,
                student_id=sid,
                college_id=college_id,
                interview_id=iid,
                drive_id=drive_id,
                category="interview_scheduled",
                title=f"Interview Scheduled: {iv_doc.get('company_name')} — {iv_doc.get('interview_round')}",
                message=(
                    f"{iv_doc.get('interview_title')} on {iv_doc.get('interview_date')} "
                    f"({iv_doc.get('start_time')}-{iv_doc.get('end_time')}, {iv_doc.get('interview_mode')}). "
                    + (
                        f"Link/Venue: {iv_doc.get('meeting_link') or iv_doc.get('interview_venue')}"
                        if (iv_doc.get("meeting_link") or iv_doc.get("interview_venue"))
                        else ""
                    )
                ).strip(),
                dedup_key=f"scheduled:{iid}:{iv_doc.get('interview_date')}:{iv_doc.get('start_time')}",
            )

    return added


async def create_placement_interview(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    default_year: str,
    actor_name: str,
    payload: InterviewCreatePayload,
) -> InterviewCompleteDetailResponse:
    now = datetime.now(timezone.utc)
    cid = (payload.company_id or "").strip()
    comp_doc: Optional[Dict[str, Any]] = None
    if cid:
        comp_doc = await db.companies.find_one({"_id": _resolve_oid(cid, "Company"), "college_id": college_id})
        if not comp_doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected company not found.")

    did = (payload.drive_id or "").strip()
    drive_doc: Optional[Dict[str, Any]] = None
    if did:
        drive_doc = await db.placement_drives.find_one({"_id": _resolve_oid(did, "Drive"), "college_id": college_id})
        if not drive_doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected placement drive not found.")

    cname = (payload.company_name or (comp_doc.get("name") if comp_doc else "") or (drive_doc.get("company_name") if drive_doc else "") or "").strip()
    dtitle = (payload.drive_title or (drive_doc.get("drive_title") if drive_doc else "") or "").strip()
    ac_year = (payload.academic_year or default_year).strip()

    panel_docs = [
        {
            "id": (pm.id or uuid.uuid4().hex[:10]),
            "name": pm.name.strip(),
            "designation": pm.designation.strip(),
            "company": (pm.company or cname).strip(),
            "email": pm.email.strip().lower(),
            "phone": pm.phone.strip(),
            "added_at": now.isoformat(),
        }
        for pm in payload.panel_members
    ]

    if not payload.save_as_draft:
        await _assert_no_scheduling_conflicts(
            db=db,
            college_id=college_id,
            interview_date=payload.interview_date.strip()[:10],
            start_time=payload.start_time.strip(),
            end_time=payload.end_time.strip(),
            student_ids=payload.student_ids,
            panel_members=panel_docs,
        )

    is_pub = not payload.save_as_draft
    initial_status = "Draft" if payload.save_as_draft else "Scheduled"
    act_label = "Interview Saved as Draft" if payload.save_as_draft else "Interview Scheduled"

    iv_doc: Dict[str, Any] = {
        "college_id": college_id,
        "college_name": college_name,
        "academic_year": ac_year,
        "company_id": cid,
        "company_name": cname,
        "company_logo": normalize_logo_src(str(comp_doc.get("logo_url") or "") if comp_doc else ""),
        "drive_id": did,
        "drive_title": dtitle,
        "round_id": (payload.round_id or "").strip(),
        "interview_title": payload.interview_title.strip(),
        "interview_description": payload.interview_description.strip(),
        "interview_type": payload.interview_type.strip(),
        "interview_round": payload.interview_round.strip(),
        "job_role": payload.job_role.strip(),
        "interview_date": payload.interview_date.strip()[:10],
        "start_time": payload.start_time.strip(),
        "end_time": payload.end_time.strip(),
        "interview_mode": payload.interview_mode,
        "interview_venue": payload.interview_venue.strip(),
        "meeting_link": normalize_http_url(payload.meeting_link) if payload.meeting_link.strip() else "",
        "instructions": payload.instructions.strip(),
        "panel_members": panel_docs,
        "status": initial_status,
        "manual_status_override": False,
        "is_published": is_pub,
        "results_published": False,
        "feedback_published_to_students": False,
        "attendance_history": [],
        "activity_history": [
            _make_activity(
                act_label,
                actor_name,
                f"{cname} — {payload.interview_title.strip()} ({payload.interview_date.strip()[:10]} {payload.start_time.strip()})",
                now,
            )
        ],
        "created_at": now,
        "updated_at": now,
    }
    res = await db.placement_interviews.insert_one(iv_doc)
    iv_doc["_id"] = res.inserted_id

    if payload.student_ids:
        await _assign_students_to_interview(
            db,
            iv_doc,
            college_id,
            college_name,
            payload.student_ids,
            notify_students=bool(payload.send_notifications and is_pub),
            actor_name=actor_name,
        )

    await db.placement_activities.insert_one({
        "college_id": college_id,
        "company_id": cid,
        "drive_id": did or None,
        "interview_id": str(res.inserted_id),
        "academic_year": ac_year,
        "activity_type": "interview_scheduled",
        "title": f"{act_label}: {cname} — {payload.interview_round.strip()}",
        "description": f"{payload.interview_date.strip()[:10]} • {payload.start_time.strip()}-{payload.end_time.strip()} ({len(payload.student_ids)} candidate(s))",
        "created_at": now,
    })

    return await build_complete_interview_detail(db, iv_doc, college_id, college_name)


async def update_placement_interview(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: InterviewUpdatePayload,
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    now = datetime.now(timezone.utc)
    raw = payload.model_dump(exclude_unset=True)
    notify_students = bool(raw.pop("notify_students", True))

    new_date = str(raw.get("interview_date") or iv_doc.get("interview_date") or "")[:10]
    new_start = str(raw.get("start_time") or iv_doc.get("start_time") or "")
    new_end = str(raw.get("end_time") or iv_doc.get("end_time") or "")

    if bool(iv_doc.get("is_published", True)) and iv_doc.get("status") not in ("Cancelled", "Completed"):
        if any(k in raw for k in ("interview_date", "start_time", "end_time")):
            part_sids = [
                str(p["student_id"])
                async for p in db.placement_interview_participants.find({"interview_id": iid})
            ]
            await _assert_no_scheduling_conflicts(
                db=db,
                college_id=college_id,
                interview_date=new_date,
                start_time=new_start,
                end_time=new_end,
                student_ids=part_sids,
                panel_members=iv_doc.get("panel_members") or [],
                exclude_interview_id=iid,
            )

    updates: Dict[str, Any] = {"updated_at": now}
    for k, v in raw.items():
        if v is None:
            continue
        if k == "meeting_link":
            updates[k] = normalize_http_url(str(v)) if str(v).strip() else ""
        elif k == "interview_date":
            updates[k] = str(v).strip()[:10]
        elif isinstance(v, str):
            updates[k] = v.strip()
        else:
            updates[k] = v

    history = list(iv_doc.get("activity_history") or [])
    history.append(_make_activity("Interview Updated", actor_name, f"Updated {', '.join(sorted(raw.keys())[:6])}", now))
    updates["activity_history"] = history

    await db.placement_interviews.update_one({"_id": iv_doc["_id"]}, {"$set": updates})
    fresh = await get_college_interview_doc(db, iid, college_id)

    change_keys = set(raw.keys())
    if notify_students and bool(fresh.get("is_published", True)) and change_keys & {
        "interview_date",
        "start_time",
        "end_time",
        "interview_venue",
        "meeting_link",
        "instructions",
    }:
        cat = "interview_updated"
        msg_parts: List[str] = []
        if "interview_date" in change_keys:
            msg_parts.append(f"New date: {fresh['interview_date']}")
        if "start_time" in change_keys or "end_time" in change_keys:
            msg_parts.append(f"New time: {fresh['start_time']}-{fresh['end_time']}")
        if "interview_venue" in change_keys or "meeting_link" in change_keys:
            msg_parts.append(f"Venue/Link: {fresh.get('meeting_link') or fresh.get('interview_venue') or 'Updated'}")
        if "instructions" in change_keys:
            msg_parts.append("Instructions updated")
        part_sids = [
            str(p["student_id"])
            async for p in db.placement_interview_participants.find({"interview_id": iid})
        ]
        for sid in part_sids:
            await _send_interview_notification_dedup(
                db,
                student_id=sid,
                college_id=college_id,
                interview_id=iid,
                drive_id=str(fresh.get("drive_id") or ""),
                category=cat,
                title=f"Interview Updated: {fresh.get('company_name')} — {fresh.get('interview_round')}",
                message=". ".join(msg_parts) or "Interview details were updated.",
                dedup_key=f"upd:{iid}:{now.strftime('%Y%m%d%H%M%S')}:{','.join(sorted(change_keys))}",
            )

    return await build_complete_interview_detail(db, fresh, college_id, college_name)


async def reschedule_placement_interview(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: InterviewReschedulePayload,
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    part_sids = [
        str(p["student_id"])
        async for p in db.placement_interview_participants.find({"interview_id": iid})
    ]
    await _assert_no_scheduling_conflicts(
        db=db,
        college_id=college_id,
        interview_date=payload.interview_date.strip()[:10],
        start_time=payload.start_time.strip(),
        end_time=payload.end_time.strip(),
        student_ids=part_sids,
        panel_members=iv_doc.get("panel_members") or [],
        exclude_interview_id=iid,
    )

    now = datetime.now(timezone.utc)
    history = list(iv_doc.get("activity_history") or [])
    history.append(
        _make_activity(
            "Interview Rescheduled",
            actor_name,
            f"Moved to {payload.interview_date[:10]} {payload.start_time}-{payload.end_time}"
            + (f" ({payload.reason.strip()})" if payload.reason.strip() else ""),
            now,
        )
    )
    upd: Dict[str, Any] = {
        "interview_date": payload.interview_date.strip()[:10],
        "start_time": payload.start_time.strip(),
        "end_time": payload.end_time.strip(),
        "status": "Rescheduled",
        "is_published": True,
        "manual_status_override": False,
        "activity_history": history,
        "updated_at": now,
    }
    if payload.interview_venue is not None:
        upd["interview_venue"] = payload.interview_venue.strip()
    if payload.meeting_link is not None:
        upd["meeting_link"] = normalize_http_url(payload.meeting_link) if payload.meeting_link.strip() else ""

    await db.placement_interviews.update_one({"_id": iv_doc["_id"]}, {"$set": upd})
    fresh = await get_college_interview_doc(db, iid, college_id)

    if payload.notify_students:
        for sid in part_sids:
            await _send_interview_notification_dedup(
                db,
                student_id=sid,
                college_id=college_id,
                interview_id=iid,
                drive_id=str(fresh.get("drive_id") or ""),
                category="interview_rescheduled",
                title=f"Interview Rescheduled: {fresh.get('company_name')} — {fresh.get('interview_round')}",
                message=f"New schedule: {fresh['interview_date']} ({fresh['start_time']}-{fresh['end_time']}). "
                + (f"Reason: {payload.reason.strip()}" if payload.reason.strip() else ""),
                dedup_key=f"resched:{iid}:{fresh['interview_date']}:{fresh['start_time']}:{fresh['end_time']}",
            )

    return await build_complete_interview_detail(db, fresh, college_id, college_name)


async def override_interview_status(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: InterviewStatusPayload,
) -> InterviewCompleteDetailResponse:
    now = datetime.now(timezone.utc)
    iid = str(iv_doc["_id"])
    history = list(iv_doc.get("activity_history") or [])
    history.append(
        _make_activity(
            f"Status -> {payload.status}",
            actor_name,
            payload.reason.strip() or f"Interview status updated to '{payload.status}'",
            now,
        )
    )
    await db.placement_interviews.update_one(
        {"_id": iv_doc["_id"]},
        {
            "$set": {
                "status": payload.status,
                "is_published": payload.status != "Draft",
                "manual_status_override": payload.manual_override,
                "activity_history": history,
                "updated_at": now,
            }
        },
    )
    fresh = await get_college_interview_doc(db, iid, college_id)
    if payload.status == "Scheduled":
        part_sids = [
            str(p["student_id"])
            async for p in db.placement_interview_participants.find({"interview_id": iid})
        ]
        for sid in part_sids:
            await _send_interview_notification_dedup(
                db,
                student_id=sid,
                college_id=college_id,
                interview_id=iid,
                drive_id=str(fresh.get("drive_id") or ""),
                category="interview_scheduled",
                title=f"Interview Scheduled: {fresh.get('company_name')} — {fresh.get('interview_round')}",
                message=f"{fresh.get('interview_title')} on {fresh.get('interview_date')} ({fresh.get('start_time')}-{fresh.get('end_time')}).",
                dedup_key=f"scheduled:{iid}:{fresh.get('interview_date')}:{fresh.get('start_time')}",
            )
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


async def delete_placement_interview(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
) -> dict:
    iid = str(iv_doc["_id"])
    await db.placement_interview_evaluations.delete_many({"interview_id": iid, "college_id": college_id})
    await db.placement_interview_participants.delete_many({"interview_id": iid, "college_id": college_id})
    await db.placement_interviews.delete_one({"_id": iv_doc["_id"], "college_id": college_id})
    return {"deleted": True, "id": iid}


async def add_interview_participants(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: InterviewParticipantsAddPayload,
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    if bool(iv_doc.get("is_published", True)) and iv_doc.get("status") not in ("Cancelled", "Completed"):
        await _assert_no_scheduling_conflicts(
            db=db,
            college_id=college_id,
            interview_date=str(iv_doc.get("interview_date") or ""),
            start_time=str(iv_doc.get("start_time") or ""),
            end_time=str(iv_doc.get("end_time") or ""),
            student_ids=payload.student_ids,
            panel_members=[],
            exclude_interview_id=iid,
        )
    added = await _assign_students_to_interview(
        db,
        iv_doc,
        college_id,
        college_name,
        payload.student_ids,
        notify_students=payload.notify_students,
        actor_name=actor_name,
    )
    now = datetime.now(timezone.utc)
    history = list(iv_doc.get("activity_history") or [])
    history.append(_make_activity("Participants Added", actor_name, f"Assigned {added} student(s) to interview", now))
    await db.placement_interviews.update_one(
        {"_id": iv_doc["_id"]},
        {"$set": {"activity_history": history, "updated_at": now}},
    )
    fresh = await get_college_interview_doc(db, iid, college_id)
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


async def add_panel_member(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: InterviewPanelMemberPayload,
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    now = datetime.now(timezone.utc)
    pm_doc = {
        "id": payload.id or uuid.uuid4().hex[:10],
        "name": payload.name.strip(),
        "designation": payload.designation.strip(),
        "company": (payload.company or iv_doc.get("company_name") or "").strip(),
        "email": payload.email.strip().lower(),
        "phone": payload.phone.strip(),
        "added_at": now.isoformat(),
    }
    if bool(iv_doc.get("is_published", True)) and iv_doc.get("status") not in ("Cancelled", "Completed"):
        await _assert_no_scheduling_conflicts(
            db=db,
            college_id=college_id,
            interview_date=str(iv_doc.get("interview_date") or ""),
            start_time=str(iv_doc.get("start_time") or ""),
            end_time=str(iv_doc.get("end_time") or ""),
            student_ids=[],
            panel_members=[pm_doc],
            exclude_interview_id=iid,
        )
    panel = list(iv_doc.get("panel_members") or [])
    if pm_doc["email"] and any(str(p.get("email") or "").lower() == pm_doc["email"] for p in panel):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This interviewer is already on the panel.")
    panel.append(pm_doc)
    history = list(iv_doc.get("activity_history") or [])
    history.append(_make_activity("Panel Member Added", actor_name, f"Added {pm_doc['name']} to interview panel", now))
    await db.placement_interviews.update_one(
        {"_id": iv_doc["_id"]},
        {"$set": {"panel_members": panel, "activity_history": history, "updated_at": now}},
    )
    fresh = await get_college_interview_doc(db, iid, college_id)
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


async def remove_panel_member(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    interviewer_id: str,
    actor_name: str,
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    now = datetime.now(timezone.utc)
    panel = list(iv_doc.get("panel_members") or [])
    kept = [p for p in panel if str(p.get("id")) != interviewer_id]
    if len(kept) == len(panel):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interviewer not found on panel.")
    history = list(iv_doc.get("activity_history") or [])
    history.append(_make_activity("Panel Member Removed", actor_name, f"Removed panel member {interviewer_id}", now))
    await db.placement_interviews.update_one(
        {"_id": iv_doc["_id"]},
        {"$set": {"panel_members": kept, "activity_history": history, "updated_at": now}},
    )
    fresh = await get_college_interview_doc(db, iid, college_id)
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


async def mark_attendance_single_or_bulk(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    student_ids: List[str],
    attendance_status: str,
    remarks: str = "",
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    now = datetime.now(timezone.utc)
    att_hist = list(iv_doc.get("attendance_history") or [])
    updated = 0

    for sid in student_ids:
        part = await db.placement_interview_participants.find_one({"interview_id": iid, "student_id": sid})
        if not part:
            continue
        await db.placement_interview_participants.update_one(
            {"_id": part["_id"]},
            {
                "$set": {
                    "attendance_status": attendance_status,
                    "attendance_remarks": remarks.strip(),
                    "attendance_updated_at": now,
                    "updated_at": now,
                }
            },
        )
        att_hist.append({
            "id": uuid.uuid4().hex[:8],
            "student_id": sid,
            "student_name": part.get("full_name") or "Student",
            "attendance_status": attendance_status,
            "remarks": remarks.strip(),
            "marked_by": actor_name,
            "timestamp": now.isoformat(),
        })
        updated += 1

    history = list(iv_doc.get("activity_history") or [])
    history.append(
        _make_activity("Attendance Marked", actor_name, f"Marked {updated} student(s) as {attendance_status}", now)
    )
    await db.placement_interviews.update_one(
        {"_id": iv_doc["_id"]},
        {"$set": {"attendance_history": att_hist[-100:], "activity_history": history, "updated_at": now}},
    )
    fresh = await get_college_interview_doc(db, iid, college_id)
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


def _calc_eval_average(payload_dict: Dict[str, Any]) -> float:
    keys = [
        "technical_knowledge",
        "communication_skills",
        "problem_solving_skills",
        "programming_skills",
        "confidence",
        "subject_knowledge",
        "overall_performance",
    ]
    vals = [int(payload_dict[k]) for k in keys]
    return round(sum(vals) / len(vals), 2)


async def submit_interview_evaluation(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: InterviewEvaluationCreatePayload,
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    part = await db.placement_interview_participants.find_one({"interview_id": iid, "student_id": payload.student_id})
    if not part:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student is not assigned to this interview.",
        )

    now = datetime.now(timezone.utc)
    pdict = payload.model_dump()
    avg_score = _calc_eval_average(pdict)
    ev_doc: Dict[str, Any] = {
        "college_id": college_id,
        "interview_id": iid,
        "student_id": payload.student_id,
        "student_name": str(part.get("full_name") or "Student"),
        "interviewer_id": (payload.interviewer_id or "").strip(),
        "interviewer_name": payload.interviewer_name.strip(),
        "interviewer_email": payload.interviewer_email.strip().lower(),
        "technical_knowledge": payload.technical_knowledge,
        "communication_skills": payload.communication_skills,
        "problem_solving_skills": payload.problem_solving_skills,
        "programming_skills": payload.programming_skills,
        "confidence": payload.confidence,
        "subject_knowledge": payload.subject_knowledge,
        "overall_performance": payload.overall_performance,
        "average_score": avg_score,
        "strengths": payload.strengths.strip(),
        "weaknesses": payload.weaknesses.strip(),
        "improvement_suggestions": payload.improvement_suggestions.strip(),
        "interviewer_comments": payload.interviewer_comments.strip(),
        "additional_remarks": payload.additional_remarks.strip(),
        "final_recommendation": payload.final_recommendation,
        "created_at": now,
        "updated_at": now,
    }
    await db.placement_interview_evaluations.insert_one(ev_doc)

    history = list(iv_doc.get("activity_history") or [])
    history.append(
        _make_activity(
            "Evaluation Submitted",
            payload.interviewer_name.strip() or actor_name,
            f"Evaluated {part.get('full_name')} (Avg {avg_score}/5, {payload.final_recommendation})",
            now,
        )
    )
    await db.placement_interviews.update_one(
        {"_id": iv_doc["_id"]},
        {"$set": {"activity_history": history, "updated_at": now}},
    )
    fresh = await get_college_interview_doc(db, iid, college_id)
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


async def update_interview_evaluation(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    evaluation_id: str,
    actor_name: str,
    payload: InterviewEvaluationUpdatePayload,
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    ev_oid = _resolve_oid(evaluation_id, "Evaluation")
    existing = await db.placement_interview_evaluations.find_one({"_id": ev_oid, "interview_id": iid, "college_id": college_id})
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation record not found.")

    raw = payload.model_dump(exclude_unset=True)
    merged = {**existing, **{k: v for k, v in raw.items() if v is not None}}
    avg_score = _calc_eval_average(merged)
    now = datetime.now(timezone.utc)
    upd = {
        **{k: (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if v is not None},
        "average_score": avg_score,
        "updated_at": now,
    }
    await db.placement_interview_evaluations.update_one({"_id": ev_oid}, {"$set": upd})

    history = list(iv_doc.get("activity_history") or [])
    history.append(_make_activity("Evaluation Updated", actor_name, f"Updated evaluation {evaluation_id} (Avg {avg_score}/5)", now))
    await db.placement_interviews.update_one({"_id": iv_doc["_id"]}, {"$set": {"activity_history": history, "updated_at": now}})
    fresh = await get_college_interview_doc(db, iid, college_id)
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


async def _sync_interview_result_to_drive(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    student_id: str,
    result_status: str,
    remarks: str,
    actor_name: str,
) -> None:
    """
    Sync interview round outcome cleanly into the linked Placement Drive registration
    without falsely marking the student as finally 'Placed' on intermediate rounds.
    """
    drive_id = str(iv_doc.get("drive_id") or "").strip()
    if not drive_id:
        return
    reg = await db.placement_drive_registrations.find_one({"drive_id": drive_id, "student_id": student_id})
    if not reg:
        return

    now = datetime.now(timezone.utc)
    drive_doc = await db.placement_drives.find_one({"_id": _resolve_oid(drive_id, "Drive")})
    rounds = sorted(list((drive_doc or {}).get("rounds") or []), key=lambda r: int(r.get("order") or 0))
    tl = list(reg.get("round_timeline") or [])

    round_id = str(iv_doc.get("round_id") or "").strip()
    round_name = str(iv_doc.get("interview_round") or iv_doc.get("interview_type") or "Interview")
    if not round_id and rounds:
        matched_r = next((r for r in rounds if str(r.get("name") or "").lower() == round_name.lower()), None)
        if matched_r:
            round_id = str(matched_r["id"])

    outcome_map = {
        "Selected": "passed",
        "Next Round": "passed",
        "Rejected": "failed",
        "On Hold": "waitlisted",
        "Pending Evaluation": "pending",
    }
    outcome = outcome_map.get(result_status, "pending")
    tl.append({
        "round_id": round_id or str(iv_doc["_id"]),
        "round_name": round_name,
        "order": int(next((r.get("order") for r in rounds if str(r.get("id")) == round_id), 99) or 99),
        "outcome": outcome,
        "remarks": remarks.strip() or f"Interview result: {result_status}",
        "updated_at": now.isoformat(),
        "updated_by": actor_name,
    })

    upd: Dict[str, Any] = {"round_timeline": tl, "updated_at": now}
    if result_status == "Next Round":
        upd["application_status"] = "In Progress"
        if round_id and rounds:
            idx = next((i for i, r in enumerate(rounds) if str(r.get("id")) == round_id), None)
            if idx is not None and idx + 1 < len(rounds):
                upd["current_round_id"] = str(rounds[idx + 1]["id"])
                upd["current_round_name"] = str(rounds[idx + 1]["name"])
    elif result_status == "Rejected":
        upd["application_status"] = "Rejected"
        upd["result_category"] = "Rejected"
    elif result_status == "On Hold":
        upd["result_category"] = "Waitlisted"
    elif result_status == "Selected":
        # Move to Selected in drive only if Final Interview / Final Selection; otherwise advance to Shortlisted / Next Round!
        iv_type = str(iv_doc.get("interview_type") or "")
        if iv_type == "Final Interview":
            upd["application_status"] = "Selected"
            upd["result_category"] = "Selected"
        else:
            upd["application_status"] = "Shortlisted"

    await db.placement_drive_registrations.update_one({"_id": reg["_id"]}, {"$set": upd})


async def save_interview_results_batch(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: InterviewResultsBatchPayload,
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    now = datetime.now(timezone.utc)
    updated_cnt = 0

    for entry in payload.entries:
        part = await db.placement_interview_participants.find_one({"interview_id": iid, "student_id": entry.student_id})
        if not part:
            continue
        await db.placement_interview_participants.update_one(
            {"_id": part["_id"]},
            {
                "$set": {
                    "result_status": entry.result_status,
                    "result_remarks": entry.remarks.strip(),
                    "updated_at": now,
                }
            },
        )
        await _sync_interview_result_to_drive(db, iv_doc, entry.student_id, entry.result_status, entry.remarks, actor_name)
        updated_cnt += 1

    history = list(iv_doc.get("activity_history") or [])
    history.append(_make_activity("Results Saved", actor_name, f"Saved results for {updated_cnt} candidate(s)", now))
    await db.placement_interviews.update_one(
        {"_id": iv_doc["_id"]},
        {"$set": {"activity_history": history, "updated_at": now}},
    )
    fresh = await get_college_interview_doc(db, iid, college_id)
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


async def update_single_interview_result(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    student_id: str,
    actor_name: str,
    payload: InterviewSingleResultPayload,
) -> InterviewCompleteDetailResponse:
    return await save_interview_results_batch(
        db,
        iv_doc,
        college_id,
        college_name,
        actor_name,
        InterviewResultsBatchPayload(
            entries=[{"student_id": student_id, "result_status": payload.result_status, "remarks": payload.remarks}]  # type: ignore[list-item]
        ),
    )


async def publish_interview_results(
    db: AsyncIOMotorDatabase,
    iv_doc: Dict[str, Any],
    college_id: str,
    college_name: str,
    actor_name: str,
    payload: InterviewResultsPublishPayload,
) -> InterviewCompleteDetailResponse:
    iid = str(iv_doc["_id"])
    now = datetime.now(timezone.utc)
    parts = [p async for p in db.placement_interview_participants.find({"interview_id": iid})]

    history = list(iv_doc.get("activity_history") or [])
    history.append(
        _make_activity(
            "Interview Results Published",
            actor_name,
            f"Published results to {len(parts)} participant(s) (feedback_public={payload.publish_feedback_to_students})",
            now,
        )
    )
    await db.placement_interviews.update_one(
        {"_id": iv_doc["_id"]},
        {
            "$set": {
                "results_published": True,
                "results_published_at": now.isoformat(),
                "feedback_published_to_students": payload.publish_feedback_to_students,
                "status": "Completed",
                "activity_history": history,
                "updated_at": now,
            }
        },
    )

    if payload.notify_students:
        for p in parts:
            sid = str(p.get("student_id") or "")
            res_st = str(p.get("result_status") or "Pending Evaluation")
            cat = "interview_qualified" if res_st in ("Next Round", "Selected") else "interview_results_published"
            title = (
                f"Qualified for Next Round: {iv_doc.get('company_name')}"
                if res_st == "Next Round"
                else f"Interview Result Published: {iv_doc.get('company_name')} — {iv_doc.get('interview_round')}"
            )
            await _send_interview_notification_dedup(
                db,
                student_id=sid,
                college_id=college_id,
                interview_id=iid,
                drive_id=str(iv_doc.get("drive_id") or ""),
                category=cat,
                title=title,
                message=f"{iv_doc.get('interview_title')}: Outcome is '{res_st}'."
                + (f" Remarks: {p.get('result_remarks')}" if p.get("result_remarks") else ""),
                dedup_key=f"pubres:{iid}:{res_st}:{now.strftime('%Y%m%d')}",
            )

    fresh = await get_college_interview_doc(db, iid, college_id)
    return await build_complete_interview_detail(db, fresh, college_id, college_name)


async def list_all_student_interview_records(
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
    search: str = "",
) -> List[Dict[str, Any]]:
    iv_by_id = {str(iv["_id"]): iv async for iv in db.placement_interviews.find({"college_id": college_id})}
    evals_by_pair: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    async for e in db.placement_interview_evaluations.find({"college_id": college_id}):
        evals_by_pair[(str(e.get("interview_id") or ""), str(e.get("student_id") or ""))].append(e)

    students = await _load_enriched_college_students(db, college_id, college_name)
    stu_by_id = {s["student_id"]: s for s in students}
    q = search.strip().lower()
    rows: List[Dict[str, Any]] = []

    async for p in db.placement_interview_participants.find({"college_id": college_id}):
        iid = str(p.get("interview_id") or "")
        iv = iv_by_id.get(iid)
        if not iv:
            continue
        sid = str(p.get("student_id") or "")
        stu = stu_by_id.get(sid, {})
        evs = evals_by_pair.get((iid, sid), [])
        avg = round(sum(float(x.get("average_score") or 0) for x in evs) / len(evs), 2) if evs else None
        row = {
            "participant_id": str(p["_id"]),
            "interview_id": iid,
            "student_id": sid,
            "full_name": str(stu.get("full_name") or p.get("full_name") or "Student"),
            "usn": str(stu.get("usn") or p.get("usn") or ""),
            "department": str(stu.get("department") or p.get("department") or ""),
            "email": str(stu.get("email") or p.get("email") or ""),
            "resume_url": str(stu.get("resume_url") or ""),
            "company_name": str(iv.get("company_name") or ""),
            "job_role": str(iv.get("job_role") or ""),
            "interview_title": str(iv.get("interview_title") or ""),
            "interview_round": str(iv.get("interview_round") or ""),
            "interview_date": str(iv.get("interview_date") or "")[:10],
            "interview_time": f"{iv.get('start_time') or ''} - {iv.get('end_time') or ''}".strip(" -"),
            "attendance_status": str(p.get("attendance_status") or "Pending"),
            "evaluation_status": f"Evaluated ({avg}/5)" if avg is not None else "Pending",
            "average_score": avg,
            "evaluations_count": len(evs),
            "result_status": str(p.get("result_status") or "Pending Evaluation"),
        }
        if q:
            hay = f"{row['full_name']} {row['usn']} {row['department']} {row['company_name']} {row['job_role']}".lower()
            if q not in hay:
                continue
        rows.append(row)

    rows.sort(key=lambda r: (r["interview_date"], r["full_name"].lower()), reverse=True)
    return rows


async def compute_interview_reports(db: AsyncIOMotorDatabase, college_id: str) -> Dict[str, Any]:
    ivs = [iv async for iv in db.placement_interviews.find({"college_id": college_id})]
    parts = [p async for p in db.placement_interview_participants.find({"college_id": college_id})]
    evals = [e async for e in db.placement_interview_evaluations.find({"college_id": college_id})]
    iv_by_id = {str(iv["_id"]): iv for iv in ivs}

    dept_buckets: Dict[str, Dict[str, int]] = {}
    round_buckets: Dict[str, Dict[str, int]] = {}
    month_buckets: Dict[str, int] = defaultdict(int)
    att_counts: Dict[str, int] = {"Present": 0, "Absent": 0, "Late": 0, "Excused": 0, "Rescheduled": 0, "Pending": 0}
    interviewer_buckets: Dict[str, Dict[str, Any]] = {}

    for iv in ivs:
        ym = str(iv.get("interview_date") or "")[:7]
        if len(ym) == 7:
            month_buckets[ym] += 1

    selected_or_next = 0
    for p in parts:
        att = str(p.get("attendance_status") or "Pending")
        att_counts[att] = att_counts.get(att, 0) + 1
        dept = str(p.get("department") or "General")
        dbkt = dept_buckets.setdefault(dept, {"total": 0, "present": 0, "selected": 0, "next_round": 0})
        dbkt["total"] += 1
        if att in ("Present", "Late"):
            dbkt["present"] += 1

        res_st = str(p.get("result_status") or "Pending Evaluation")
        if res_st == "Selected":
            dbkt["selected"] += 1
            selected_or_next += 1
        elif res_st == "Next Round":
            dbkt["next_round"] += 1
            selected_or_next += 1

        iv = iv_by_id.get(str(p.get("interview_id") or ""), {})
        rname = str(iv.get("interview_round") or iv.get("interview_type") or "Interview")
        rbkt = round_buckets.setdefault(rname, {"total": 0, "selected": 0, "next_round": 0, "rejected": 0})
        rbkt["total"] += 1
        if res_st == "Selected":
            rbkt["selected"] += 1
        elif res_st == "Next Round":
            rbkt["next_round"] += 1
        elif res_st == "Rejected":
            rbkt["rejected"] += 1

    for e in evals:
        iname = str(e.get("interviewer_name") or "Interviewer")
        ib = interviewer_buckets.setdefault(iname, {"interviewer_name": iname, "evaluations_count": 0, "score_sum": 0.0})
        ib["evaluations_count"] += 1
        ib["score_sum"] += float(e.get("average_score") or 0.0)

    total_parts = len(parts)
    present_total = att_counts["Present"] + att_counts["Late"]
    att_pct = round((present_total / total_parts) * 100.0, 1) if total_parts > 0 else 0.0
    sel_pct = round((selected_or_next / total_parts) * 100.0, 1) if total_parts > 0 else 0.0

    return {
        "total_participants": total_parts,
        "attendance_percentage": att_pct,
        "selection_percentage": sel_pct,
        "attendance_breakdown": att_counts,
        "department_participation": [
            {"department": k, **v} for k, v in sorted(dept_buckets.items(), key=lambda x: -x[1]["total"])
        ],
        "round_selection_stats": [
            {"round_name": k, **v} for k, v in sorted(round_buckets.items(), key=lambda x: -x[1]["total"])
        ],
        "monthly_statistics": [{"month": k, "count": month_buckets[k]} for k in sorted(month_buckets.keys())],
        "interviewer_reports": [
            {
                "interviewer_name": v["interviewer_name"],
                "evaluations_count": v["evaluations_count"],
                "average_rating": round(v["score_sum"] / v["evaluations_count"], 2) if v["evaluations_count"] > 0 else 0.0,
            }
            for v in sorted(interviewer_buckets.values(), key=lambda x: -x["evaluations_count"])
        ],
    }


def export_interview_table_bytes(
    title: str,
    headers: List[str],
    rows: List[List[Any]],
    fmt: str = "csv",
) -> Tuple[bytes, str, str]:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in (title or "Interview_Report"))[:45]
    if fmt.lower() == "xlsx":
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "Interview Report"
        ws.append(headers)
        for r in rows:
            ws.append(r)
        out = io.BytesIO()
        wb.save(out)
        return (
            out.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{safe}.xlsx",
        )

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", f"{safe}.csv"


async def list_student_own_interviews(
    db: AsyncIOMotorDatabase,
    current_user: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Return ONLY non-Draft interviews assigned to this student; hide private feedback unless published."""
    user_id = str(current_user["_id"])
    prof = await db.user_profiles.find_one({"user_id": user_id}) or {}
    stu_cid = str(current_user.get("college_id") or prof.get("college_id") or "").strip()
    stu_cname = str(current_user.get("college_name") or prof.get("college") or "").strip()

    my_parts = [p async for p in db.placement_interview_participants.find({"student_id": user_id})]
    if not my_parts:
        return []

    out: List[Dict[str, Any]] = []
    for part in my_parts:
        iid = str(part.get("interview_id") or "")
        if not iid:
            continue
        iv = await db.placement_interviews.find_one({"_id": _resolve_oid(iid, "Interview")})
        if not iv:
            continue
        if not belongs_to_college(stu_cid, stu_cname, str(iv.get("college_id") or ""), str(iv.get("college_name") or "")):
            continue
        eff_st = resolve_effective_interview_status(iv)
        if not bool(iv.get("is_published", False)) or eff_st == "Draft":
            continue

        res_published = bool(iv.get("results_published", False))
        fb_published = bool(iv.get("feedback_published_to_students", False))
        published_evals: List[Dict[str, Any]] = []
        if fb_published:
            async for ev in db.placement_interview_evaluations.find({"interview_id": iid, "student_id": user_id}):
                published_evals.append({
                    "interviewer_name": ev.get("interviewer_name"),
                    "average_score": ev.get("average_score"),
                    "strengths": ev.get("strengths"),
                    "improvement_suggestions": ev.get("improvement_suggestions"),
                    "final_recommendation": ev.get("final_recommendation"),
                })

        out.append({
            "id": iid,
            "interview_title": str(iv.get("interview_title") or ""),
            "company_name": str(iv.get("company_name") or ""),
            "job_role": str(iv.get("job_role") or ""),
            "interview_type": str(iv.get("interview_type") or ""),
            "interview_round": str(iv.get("interview_round") or ""),
            "interview_date": str(iv.get("interview_date") or "")[:10],
            "start_time": str(iv.get("start_time") or ""),
            "end_time": str(iv.get("end_time") or ""),
            "interview_mode": str(iv.get("interview_mode") or "Online"),
            "interview_venue": str(iv.get("interview_venue") or ""),
            "meeting_link": str(iv.get("meeting_link") or ""),
            "instructions": str(iv.get("instructions") or ""),
            "status": eff_st,
            "attendance_status": str(part.get("attendance_status") or "Pending"),
            "results_published": res_published,
            "result_status": str(part.get("result_status") or "Pending Evaluation") if res_published else "Pending Results",
            "result_remarks": str(part.get("result_remarks") or "") if res_published else "",
            "published_feedback": published_evals,
        })

    out.sort(key=lambda x: (x["interview_date"], x["start_time"]))
    return out
