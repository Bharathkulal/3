"""
app/services/placement_opportunities_service.py
---------------------------------------------
Service layer for Placement Officer Job & Internship Management (`/placement/opportunities`):
  - College-scoped opportunities stored in canonical `db.jobs` (connected to `db.companies`)
  - Real eligibility evaluation against `db.users`, `db.user_profiles`, and `db.resumes`
    (never rejects for missing info -> assigns "Needs Verification")
  - Application tracking across all 7 canonical statuses + CSV/Excel export
  - Real AI student-to-opportunity matching using `ai_gateway` (Gemini -> Groq -> OpenRouter)
  - Real student notifications persisted in `db.notifications`
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import openpyxl
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.placement import (
    APPLICATION_STATUS_VALUES,
    OPPORTUNITY_STATUS_VALUES,
    AIMatchCandidateItem,
    AIMatchRunResult,
    OpportunityApplicationItem,
    OpportunityCompleteDetailResponse,
    OpportunityDirectoryItem,
    OpportunityEligibilityStudentItem,
    OpportunityOverviewAnalytics,
)
from app.services.ai_service import AIGatewayUnavailableError, ai_gateway
from app.services.job_matching_engine import (
    canonical_skill,
    extract_resume_intelligence,
)
from app.services.placement_students_service import (
    belongs_to_college,
    extract_student_department,
    extract_student_usn,
)

ACTIVE_OPPORTUNITY_STATUSES = {"Published", "Applications Open"}
EXPIRED_OR_CLOSED_STATUSES = {"Deadline Passed", "Closed", "Archived"}

APPLICATION_STATUS_TO_PLACEMENT = {
    "Applied": "Applied",
    "Under Review": "Applied",
    "Shortlisted": "Shortlisted",
    "Interview Scheduled": "Interview Scheduled",
    "Selected": "Selected",
    "Rejected": "Rejected",
}


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return val.isoformat()
    if val is not None and hasattr(val, "isoformat"):
        return str(val.isoformat())
    return str(val or "")


def is_deadline_passed(deadline_str: str) -> bool:
    raw = (deadline_str or "").strip()
    if not raw:
        return False
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            # Date-only string YYYY-MM-DD remains valid until end of that day UTC
            if len(raw) <= 10:
                dt = dt.replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
            else:
                dt = dt.replace(tzinfo=timezone.utc)
        return dt < datetime.now(timezone.utc)
    except Exception:
        return False


def resolve_effective_opportunity_status(doc: dict) -> str:
    raw_status = str(doc.get("opportunity_status") or "").strip()
    if raw_status not in OPPORTUNITY_STATUS_VALUES:
        raw_status = "Applications Open" if doc.get("is_active", True) else "Closed"
    if raw_status in ACTIVE_OPPORTUNITY_STATUSES and is_deadline_passed(
        str(doc.get("application_deadline") or "")
    ):
        return "Deadline Passed"
    return raw_status


def infer_opportunity_type(doc: dict) -> str:
    ot = str(doc.get("opportunity_type") or "").strip().lower()
    if ot in ("job", "internship"):
        return ot
    jt = str(doc.get("job_type") or "").strip().lower()
    return "internship" if "intern" in jt else "job"


async def load_college_students_with_resumes(
    db: AsyncIOMotorDatabase, college_id: str, college_name: str
) -> List[Dict[str, Any]]:
    profiles_by_uid: Dict[str, dict] = {}
    async for prof in db.user_profiles.find({}):
        uid = str(prof.get("user_id") or "")
        if uid:
            profiles_by_uid[uid] = prof

    college_users: List[Tuple[dict, dict]] = []
    student_ids: Set[str] = set()
    async for u in db.users.find({"role": "student"}):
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
        college_users.append((u, prof))
        student_ids.add(uid)

    resumes_by_uid: Dict[str, List[dict]] = {}
    if student_ids:
        async for r in db.resumes.find({}):
            ruid = str(r.get("user_id") or "")
            if ruid in student_ids:
                resumes_by_uid.setdefault(ruid, []).append(r)

    ats_by_uid: Dict[str, int] = {}
    if student_ids:
        async for ats in db.ats_analysis.find({}):
            auid = str(ats.get("user_id") or "")
            if auid in student_ids and ats.get("overall_score") is not None:
                ats_by_uid[auid] = int(ats["overall_score"])

    enriched: List[Dict[str, Any]] = []
    for u_doc, prof_doc in college_users:
        uid = str(u_doc["_id"])
        resumes = sorted(
            resumes_by_uid.get(uid, []),
            key=lambda r: (bool(r.get("is_default")), str(r.get("updated_at") or "")),
            reverse=True,
        )
        primary_resume = resumes[0] if resumes else None
        intel, resume_data, cand_skills, _corpus = extract_resume_intelligence(
            primary_resume, profile=prof_doc
        )

        # Collect degrees/qualifications strings
        qualifications: List[str] = []
        for ed in prof_doc.get("education") or []:
            if isinstance(ed, dict):
                qualifications.append(f"{ed.get('degree', '')} {ed.get('field_of_study', '')} {ed.get('specialization', '')}")
        if resume_data:
            for ed in resume_data.education or []:
                qualifications.append(f"{ed.degree} {ed.field_of_study}")
        if prof_doc.get("program"):
            qualifications.append(str(prof_doc.get("program")))
        if prof_doc.get("department"):
            qualifications.append(str(prof_doc.get("department")))

        # Collect experience/project snippets from actual resume & profile
        exp_snippets: List[str] = []
        if resume_data:
            for ex in resume_data.experience or []:
                if ex.role or ex.company:
                    exp_snippets.append(f"{ex.role} at {ex.company}".strip(" at"))
            for pr in resume_data.projects or []:
                if pr.name:
                    tech = f" ({', '.join(pr.tech_stack[:4])})" if pr.tech_stack else ""
                    exp_snippets.append(f"Project: {pr.name}{tech}")
        for ex in prof_doc.get("experience") or []:
            if isinstance(ex, dict) and (ex.get("role") or ex.get("company")):
                exp_snippets.append(f"{ex.get('role', '')} at {ex.get('company', '')}".strip(" at"))

        raw_cgpa = prof_doc.get("cgpa") if prof_doc.get("cgpa") is not None else u_doc.get("cgpa")
        cgpa_val: Optional[float] = None
        if raw_cgpa is not None and str(raw_cgpa).strip() != "":
            try:
                cgpa_val = round(float(raw_cgpa), 2)
            except (TypeError, ValueError):
                cgpa_val = None

        raw_bl = prof_doc.get("backlogs") if prof_doc.get("backlogs") is not None else u_doc.get("backlogs")
        bl_val: Optional[int] = None
        if raw_bl is not None and str(raw_bl).strip() != "":
            try:
                bl_val = max(0, int(raw_bl))
            except (TypeError, ValueError):
                bl_val = None

        latest_ats = None
        if primary_resume and primary_resume.get("latest_ats_score") is not None:
            latest_ats = int(primary_resume["latest_ats_score"])
        elif uid in ats_by_uid:
            latest_ats = ats_by_uid[uid]

        orig_meta = (primary_resume or {}).get("original_resume") or {}
        enriched.append({
            "student_id": uid,
            "user_doc": u_doc,
            "profile_doc": prof_doc,
            "full_name": str(u_doc.get("full_name") or "Student"),
            "email": str(u_doc.get("email") or ""),
            "usn": extract_student_usn(u_doc, prof_doc),
            "department": extract_student_department(u_doc, prof_doc),
            "graduation_year": str(prof_doc.get("graduation_year") or "").strip(),
            "is_active": bool(u_doc.get("is_active", True)),
            "cgpa": cgpa_val,
            "backlogs": bl_val,
            "has_resume": primary_resume is not None,
            "primary_resume_id": str(primary_resume["_id"]) if primary_resume else None,
            "resume_title": str((primary_resume or {}).get("title") or ""),
            "resume_url": str(orig_meta.get("cloudinary_url") or ""),
            "latest_ats_score": latest_ats,
            "skills": sorted(cand_skills),
            "raw_skills_display": list(
                dict.fromkeys(
                    [*(prof_doc.get("skills") or []), *(intel.skills.all_verified_skills if intel else [])]
                )
            ),
            "qualifications_text": " ".join(qualifications).strip().lower(),
            "experience_snippets": exp_snippets[:8],
            "resumes_map": {str(r["_id"]): r for r in resumes},
        })

    return enriched


def evaluate_opportunity_eligibility_for_student(
    opp_doc: dict, student: Dict[str, Any]
) -> Tuple[str, List[str], List[str], List[str]]:
    """
    Evaluate real eligibility against Student Management & Resume records.
    Returns (status, reasons, matched_skills, missing_skills).
    CRITICAL RULE: Never reject simply because information is missing -> return "Needs Verification".
    """
    if not student["is_active"]:
        return "Ineligible", ["Student account is deactivated"], [], []

    fail_reasons: List[str] = []
    verify_reasons: List[str] = []

    # 1. Department check
    elig_depts = [str(d).strip() for d in (opp_doc.get("eligible_departments") or []) if str(d).strip()]
    stu_dept = student["department"]
    if elig_depts:
        if not stu_dept:
            verify_reasons.append("Department not recorded in student profile")
        elif stu_dept.lower() not in {d.lower() for d in elig_depts}:
            fail_reasons.append(f"Department '{stu_dept}' not in allowed list ({', '.join(elig_depts)})")

    # 2. Minimum CGPA check
    raw_min_cgpa = opp_doc.get("min_cgpa")
    min_cgpa = float(raw_min_cgpa) if raw_min_cgpa is not None else None
    if min_cgpa is not None and min_cgpa > 0:
        if student["cgpa"] is None:
            verify_reasons.append(f"CGPA not recorded (min {min_cgpa:.2f} required)")
        elif float(student["cgpa"]) < min_cgpa:
            fail_reasons.append(f"CGPA {student['cgpa']:.2f} below minimum {min_cgpa:.2f}")

    # 3. Max backlogs check
    raw_max_bl = opp_doc.get("max_backlogs")
    max_bl = int(raw_max_bl) if raw_max_bl is not None else None
    if max_bl is not None:
        if student["backlogs"] is None:
            verify_reasons.append(f"Backlogs count not recorded (max {max_bl} allowed)")
        elif int(student["backlogs"]) > max_bl:
            fail_reasons.append(f"{student['backlogs']} active backlog(s) exceed maximum {max_bl}")

    # 4. Graduation year check
    req_grad = str(opp_doc.get("graduation_year") or "").strip()
    if req_grad:
        if not student["graduation_year"]:
            verify_reasons.append(f"Graduation year missing (target batch {req_grad})")
        elif student["graduation_year"] != req_grad:
            fail_reasons.append(f"Graduation batch {student['graduation_year']} does not match {req_grad}")

    # 5. Required academic qualifications check
    req_qual = str(opp_doc.get("required_qualifications") or "").strip().lower()
    if req_qual:
        if not student["qualifications_text"]:
            verify_reasons.append(f"Academic qualifications missing ('{opp_doc.get('required_qualifications')}')")
        else:
            tokens = [t.strip() for t in req_qual.replace("/", ",").replace("|", ",").split(",") if len(t.strip()) >= 2]
            if tokens and not any(tok in student["qualifications_text"] for tok in tokens):
                verify_reasons.append(f"Qualification '{opp_doc.get('required_qualifications')}' requires verification")

    # 6. Required technical + soft skills check
    req_skills_raw = [
        str(s).strip()
        for s in [*(opp_doc.get("skills_required") or []), *(opp_doc.get("soft_skills_required") or [])]
        if str(s).strip()
    ]
    stu_skills_canon = set(student["skills"])
    matched_skills: List[str] = []
    missing_skills: List[str] = []
    for sk in req_skills_raw:
        if canonical_skill(sk) in stu_skills_canon:
            matched_skills.append(sk)
        else:
            missing_skills.append(sk)

    if req_skills_raw and not stu_skills_canon and not student["has_resume"]:
        verify_reasons.append("No skills or resume uploaded yet for skill verification")

    if fail_reasons:
        return "Ineligible", fail_reasons, matched_skills, missing_skills
    if verify_reasons:
        return "Needs Verification", verify_reasons, matched_skills, missing_skills

    ok_reasons = ["Meets all configured opportunity criteria"]
    if req_skills_raw and missing_skills:
        ok_reasons.append(f"{len(matched_skills)}/{len(req_skills_raw)} listed skills matched")
    return "Eligible", ok_reasons, matched_skills, missing_skills


def _build_directory_item(
    doc: dict,
    *,
    college_id: str,
    company_logos: Dict[str, str],
    students: List[Dict[str, Any]],
    app_docs: List[dict],
) -> OpportunityDirectoryItem:
    oid = str(doc["_id"])
    comp_id = str(doc.get("company_id") or "")
    eff_status = resolve_effective_opportunity_status(doc)
    opp_type = infer_opportunity_type(doc)

    elig_cnt = 0
    verify_cnt = 0
    inelig_cnt = 0
    for stu in students:
        est, _rs, _ms, _mis = evaluate_opportunity_eligibility_for_student(doc, stu)
        if est == "Eligible":
            elig_cnt += 1
        elif est == "Needs Verification":
            verify_cnt += 1
        else:
            inelig_cnt += 1

    opp_apps = [a for a in app_docs if str(a.get("job_id") or "") == oid]
    short_cnt = sum(1 for a in opp_apps if str(a.get("status") or "").strip().lower() == "shortlisted")
    sel_cnt = sum(1 for a in opp_apps if str(a.get("status") or "").strip().lower() in ("selected", "placed"))

    is_active = eff_status in ACTIVE_OPPORTUNITY_STATUSES

    return OpportunityDirectoryItem(
        id=oid,
        college_id=college_id,
        opportunity_type="internship" if opp_type == "internship" else "job",
        title=str(doc.get("title") or "Untitled Opportunity"),
        company_id=comp_id,
        company_name=str(doc.get("company_name") or doc.get("company") or ""),
        company_logo_url=str(company_logos.get(comp_id) or doc.get("company_logo_url") or ""),
        description=str(doc.get("description") or ""),
        job_category=str(doc.get("job_category") or ""),
        skills_required=[str(s) for s in (doc.get("skills_required") or []) if str(s).strip()],
        soft_skills_required=[str(s) for s in (doc.get("soft_skills_required") or []) if str(s).strip()],
        required_qualifications=str(doc.get("required_qualifications") or ""),
        eligible_departments=[str(d) for d in (doc.get("eligible_departments") or []) if str(d).strip()],
        min_cgpa=float(doc["min_cgpa"]) if doc.get("min_cgpa") is not None else None,
        max_backlogs=int(doc["max_backlogs"]) if doc.get("max_backlogs") is not None else None,
        graduation_year=str(doc.get("graduation_year") or ""),
        location=str(doc.get("location") or ""),
        work_mode=str(doc.get("work_mode") or "On-site"),
        employment_type=str(doc.get("employment_type") or doc.get("job_type") or ("Internship" if opp_type == "internship" else "Full-Time")),
        salary=str(doc.get("salary") or doc.get("stipend") or ""),
        application_deadline=str(doc.get("application_deadline") or ""),
        vacancies=int(doc.get("vacancies") or 1),
        selection_process=str(doc.get("selection_process") or ""),
        additional_requirements=str(doc.get("additional_requirements") or ""),
        duration=str(doc.get("duration") or ""),
        stipend=str(doc.get("stipend") or (doc.get("salary") or "" if opp_type == "internship" else "")),
        start_date=str(doc.get("start_date") or ""),
        ppo_possible=bool(doc.get("ppo_possible", False)),
        opportunity_status=eff_status,
        is_active=is_active,
        eligible_count=elig_cnt,
        needs_verification_count=verify_cnt,
        ineligible_count=inelig_cnt,
        applications_count=len(opp_apps),
        shortlisted_count=short_cnt,
        selected_count=sel_cnt,
        posted_at=_iso_str(doc.get("posted_at")),
        created_at=_iso_str(doc.get("created_at") or doc.get("posted_at")),
        updated_at=_iso_str(doc.get("updated_at") or doc.get("posted_at")),
    )


async def load_college_opportunities_dataset(
    *,
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
) -> Dict[str, Any]:
    students = await load_college_students_with_resumes(db, college_id, college_name)
    students_by_uid = {s["student_id"]: s for s in students}

    company_logos: Dict[str, str] = {}
    company_options: List[Dict[str, str]] = []
    async for comp in db.companies.find({}):
        if str(comp.get("college_id") or "").strip().lower() == college_id.strip().lower():
            cid = str(comp["_id"])
            company_logos[cid] = str(comp.get("logo_url") or "")
            if not comp.get("is_archived", False):
                company_options.append({
                    "id": cid,
                    "name": str(comp.get("name") or ""),
                    "location": str(comp.get("location") or ""),
                    "industry": str(comp.get("industry") or ""),
                })
    company_options.sort(key=lambda c: c["name"].lower())

    opp_docs: List[dict] = []
    async for j in db.jobs.find({}):
        if str(j.get("college_id") or "").strip().lower() == college_id.strip().lower():
            opp_docs.append(j)

    opp_ids = {str(d["_id"]) for d in opp_docs}
    all_apps: List[dict] = []
    if opp_ids:
        async for a in db.applications.find({}):
            if str(a.get("job_id") or "") in opp_ids:
                all_apps.append(a)

    items: List[OpportunityDirectoryItem] = []
    active_jobs = 0
    active_internships = 0
    drafts = 0
    expired = 0
    jobs_total = 0
    internships_total = 0

    company_buckets: Dict[str, Dict[str, Any]] = {}
    apps_per_opp: List[Dict[str, Any]] = []

    for doc in opp_docs:
        item = _build_directory_item(
            doc,
            college_id=college_id,
            company_logos=company_logos,
            students=students,
            app_docs=all_apps,
        )
        items.append(item)

        if item.opportunity_type == "internship":
            internships_total += 1
            if item.is_active:
                active_internships += 1
        else:
            jobs_total += 1
            if item.is_active:
                active_jobs += 1

        if item.opportunity_status == "Draft":
            drafts += 1
        if item.opportunity_status in EXPIRED_OR_CLOSED_STATUSES:
            expired += 1

        apps_per_opp.append({
            "id": item.id,
            "title": item.title,
            "company_name": item.company_name,
            "opportunity_type": item.opportunity_type,
            "applications": item.applications_count,
            "shortlisted": item.shortlisted_count,
            "selected": item.selected_count,
            "eligible": item.eligible_count,
            "ineligible": item.ineligible_count,
        })

        ckey = item.company_name or "Company"
        cb = company_buckets.setdefault(
            ckey,
            {
                "company_name": ckey,
                "opportunities_count": 0,
                "applications_count": 0,
                "shortlisted_count": 0,
                "selected_count": 0,
            },
        )
        cb["opportunities_count"] += 1
        cb["applications_count"] += item.applications_count
        cb["shortlisted_count"] += item.shortlisted_count
        cb["selected_count"] += item.selected_count

    dept_buckets: Dict[str, int] = {}
    total_shortlisted = 0
    total_selected = 0
    for app_doc in all_apps:
        st = str(app_doc.get("status") or "Applied").strip().lower()
        if st == "shortlisted":
            total_shortlisted += 1
        if st in ("selected", "placed"):
            total_selected += 1
        stu = students_by_uid.get(str(app_doc.get("user_id") or ""))
        dept = (stu["department"] if stu else "") or "General"
        dept_buckets[dept] = dept_buckets.get(dept, 0) + 1

    dept_apps_list = [
        {"department": d, "applications": c}
        for d, c in sorted(dept_buckets.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    apps_per_opp.sort(key=lambda x: (-x["applications"], x["title"]))
    company_stats_list = sorted(
        company_buckets.values(),
        key=lambda x: (-x["applications_count"], -x["opportunities_count"], x["company_name"]),
    )

    depts_available = sorted({s["department"] for s in students if s["department"]})

    analytics = OpportunityOverviewAnalytics(
        total_opportunities=len(items),
        active_job_openings=active_jobs,
        active_internships=active_internships,
        draft_opportunities=drafts,
        expired_opportunities=expired,
        total_applications=len(all_apps),
        shortlisted_students=total_shortlisted,
        selected_students=total_selected,
        applications_per_opportunity=apps_per_opp,
        dept_applications=dept_apps_list,
        job_vs_internship={"jobs": jobs_total, "internships": internships_total},
        company_stats=company_stats_list,
    )

    return {
        "items": items,
        "analytics": analytics,
        "companies": company_options,
        "departments": depts_available,
        "students": students,
    }


async def build_complete_opportunity_detail(
    *,
    db: AsyncIOMotorDatabase,
    opp_doc: dict,
    college_id: str,
    college_name: str,
) -> OpportunityCompleteDetailResponse:
    oid = str(opp_doc["_id"])
    students = await load_college_students_with_resumes(db, college_id, college_name)
    students_by_uid = {s["student_id"]: s for s in students}

    company_logos: Dict[str, str] = {}
    comp_id = str(opp_doc.get("company_id") or "")
    if comp_id:
        async for comp in db.companies.find({"college_id": college_id}):
            company_logos[str(comp["_id"])] = str(comp.get("logo_url") or "")

    app_docs = [a async for a in db.applications.find({"job_id": oid})]
    base = _build_directory_item(
        opp_doc,
        college_id=college_id,
        company_logos=company_logos,
        students=students,
        app_docs=app_docs,
    )

    # AI Match lookup per student
    ai_raw = opp_doc.get("ai_match_result")
    ai_match_model = AIMatchRunResult.model_validate(ai_raw) if isinstance(ai_raw, dict) else None
    ai_pct_by_uid: Dict[str, int] = {}
    if ai_match_model:
        for cand in ai_match_model.candidates:
            ai_pct_by_uid[cand.student_id] = cand.match_percentage

    elig_items: List[OpportunityEligibilityStudentItem] = []
    elig_map: Dict[str, Tuple[str, List[str]]] = {}
    for stu in students:
        est, reasons, matched, missing = evaluate_opportunity_eligibility_for_student(opp_doc, stu)
        elig_map[stu["student_id"]] = (est, reasons)
        elig_items.append(
            OpportunityEligibilityStudentItem(
                student_id=stu["student_id"],
                full_name=stu["full_name"],
                usn=stu["usn"],
                department=stu["department"],
                email=stu["email"],
                graduation_year=stu["graduation_year"],
                cgpa=stu["cgpa"],
                backlogs=stu["backlogs"],
                has_resume=stu["has_resume"],
                latest_ats_score=stu["latest_ats_score"],
                eligibility_status=est,  # type: ignore[arg-type]
                reasons=reasons,
                matched_skills=matched,
                missing_skills=missing,
            )
        )

    rank_elig = {"Eligible": 0, "Needs Verification": 1, "Ineligible": 2}
    elig_items.sort(key=lambda x: (rank_elig.get(x.eligibility_status, 9), -(x.cgpa or -1), x.full_name.lower()))

    app_items: List[OpportunityApplicationItem] = []
    for a in sorted(app_docs, key=lambda x: str(x.get("applied_at") or ""), reverse=True):
        uid = str(a.get("user_id") or "")
        stu = students_by_uid.get(uid)
        est_pair = elig_map.get(uid, ("Needs Verification", ["Student profile not found in college directory"]))
        raw_status = str(a.get("status") or "Applied").strip()
        canon_app_status = next((s for s in APPLICATION_STATUS_VALUES if s.lower() == raw_status.lower()), "Applied")

        res_id = str(a.get("resume_id") or (stu["primary_resume_id"] if stu else "") or "") or None
        res_title = stu["resume_title"] if stu else ""
        res_url = stu["resume_url"] if stu else ""
        if stu and res_id and res_id in stu["resumes_map"]:
            r_doc = stu["resumes_map"][res_id]
            res_title = str(r_doc.get("title") or res_title)
            res_url = str((r_doc.get("original_resume") or {}).get("cloudinary_url") or res_url)

        app_items.append(
            OpportunityApplicationItem(
                id=str(a["_id"]),
                student_id=uid,
                full_name=stu["full_name"] if stu else "Student",
                usn=stu["usn"] if stu else "",
                department=stu["department"] if stu else "",
                email=stu["email"] if stu else "",
                cgpa=stu["cgpa"] if stu else None,
                resume_id=res_id,
                resume_title=res_title,
                resume_url=res_url,
                latest_ats_score=stu["latest_ats_score"] if stu else None,
                applied_at=_iso_str(a.get("applied_at") or a.get("created_at")),
                eligibility_status=est_pair[0],  # type: ignore[arg-type]
                eligibility_reasons=est_pair[1],
                application_status=canon_app_status,
                rejection_reason=str(a.get("rejection_reason") or ""),
                notes=str(a.get("notes") or ""),
                ai_match_percentage=ai_pct_by_uid.get(uid),
            )
        )

    return OpportunityCompleteDetailResponse(
        **base.model_dump(),
        eligibility_students=elig_items,
        applications=app_items,
        ai_match_result=ai_match_model,
    )


async def run_ai_student_matching_for_opportunity(
    *,
    db: AsyncIOMotorDatabase,
    opp_doc: dict,
    college_id: str,
    college_name: str,
) -> AIMatchRunResult:
    """
    Analyze opportunity description via `ai_gateway` (Gemini -> Groq -> OpenRouter),
    compare against verified college student resumes, and rank compatible students.
    Raises AIGatewayUnavailableError if all AI providers fail (never fabricates fake scores).
    """
    oid = str(opp_doc["_id"])
    students = await load_college_students_with_resumes(db, college_id, college_name)
    if not students:
        return AIMatchRunResult(
            opportunity_id=oid,
            provider_used="none",
            analyzed_skills=[],
            candidates=[],
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    candidate_briefs = []
    for s in students[:40]:
        candidate_briefs.append({
            "student_id": s["student_id"],
            "department": s["department"],
            "cgpa": s["cgpa"],
            "has_resume": s["has_resume"],
            "verified_skills": s["raw_skills_display"][:25],
            "experience_and_projects": s["experience_snippets"][:6],
        })

    system_prompt = (
        "You are an AI Recruitment Analyst for a college placement cell. "
        "Strict anti-fabrication rules:\n"
        "1. NEVER invent student skills, projects, or experience not present in `verified_skills` or `experience_and_projects`.\n"
        "2. Extract core technical and soft skills genuinely required by the opportunity.\n"
        "3. Score each candidate from 0 to 100 based strictly on skill overlap and relevant resume experience.\n"
        "Return strict JSON matching the requested schema."
    )
    user_prompt = json.dumps(
        {
            "opportunity": {
                "title": opp_doc.get("title", ""),
                "type": infer_opportunity_type(opp_doc),
                "company": opp_doc.get("company_name", ""),
                "description": str(opp_doc.get("description") or "")[:2500],
                "listed_technical_skills": opp_doc.get("skills_required") or [],
                "listed_soft_skills": opp_doc.get("soft_skills_required") or [],
                "qualifications": opp_doc.get("required_qualifications") or "",
            },
            "candidates": candidate_briefs,
            "required_json_schema": {
                "analyzed_skills": ["skill1", "skill2"],
                "rankings": [
                    {
                        "student_id": "...",
                        "match_percentage": 0,
                        "ai_summary": "1-2 factual sentences citing only verified resume items",
                    }
                ],
            },
        },
        ensure_ascii=False,
    )

    parsed_json, ai_res = await ai_gateway.generate_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
    )
    if not isinstance(parsed_json, dict):
        parsed_json = {}
    raw_analyzed = [
        str(s).strip()
        for s in (parsed_json.get("analyzed_skills") or opp_doc.get("skills_required") or [])
        if str(s).strip()
    ]
    # Merge explicitly listed skills + AI-extracted JD skills cleanly without duplicates
    seen_sk: Set[str] = set()
    all_req_skills: List[str] = []
    for sk in [*(opp_doc.get("skills_required") or []), *(opp_doc.get("soft_skills_required") or []), *raw_analyzed]:
        ck = canonical_skill(sk)
        if ck and ck not in seen_sk:
            seen_sk.add(ck)
            all_req_skills.append(sk)

    ai_by_uid: Dict[str, dict] = {}
    for row in parsed_json.get("rankings") or []:
        if isinstance(row, dict) and row.get("student_id"):
            ai_by_uid[str(row["student_id"])] = row

    candidates_out: List[AIMatchCandidateItem] = []
    for stu in students:
        uid = stu["student_id"]
        elig_status, _rs, _ms, _mis = evaluate_opportunity_eligibility_for_student(opp_doc, stu)

        stu_canon = set(stu["skills"])
        matching: List[str] = []
        missing: List[str] = []
        for sk in all_req_skills:
            if canonical_skill(sk) in stu_canon:
                matching.append(sk)
            else:
                missing.append(sk)

        # Deterministic verified skill match % blended honestly with AI assessment (only when resume/skills exist)
        det_pct = round((len(matching) / len(all_req_skills)) * 100) if all_req_skills else (
            50 if stu["has_resume"] else 0
        )
        ai_entry = ai_by_uid.get(uid) or {}
        try:
            raw_ai_score = int(float(ai_entry.get("match_percentage", det_pct)))
        except (TypeError, ValueError):
            raw_ai_score = det_pct
        raw_ai_score = max(0, min(100, raw_ai_score))

        # Anti-fabrication guard: student with zero verified skills & no resume cannot get inflated score
        if not stu["skills"] and not stu["has_resume"]:
            final_pct = 0
        elif all_req_skills:
            final_pct = max(0, min(100, round(0.65 * det_pct + 0.35 * raw_ai_score)))
        else:
            final_pct = raw_ai_score

        summary = str(ai_entry.get("ai_summary") or "").strip()
        if not summary:
            summary = (
                f"Matched {len(matching)} of {len(all_req_skills)} required skills from verified resume/profile."
                if all_req_skills
                else "Evaluated against verified student resume and academic profile."
            )

        candidates_out.append(
            AIMatchCandidateItem(
                student_id=uid,
                full_name=stu["full_name"],
                usn=stu["usn"],
                department=stu["department"],
                cgpa=stu["cgpa"],
                resume_title=stu["resume_title"],
                match_percentage=final_pct,
                matching_skills=matching,
                missing_skills=missing,
                relevant_experience=stu["experience_snippets"],
                eligibility_status=elig_status,
                ai_summary=summary,
            )
        )

    candidates_out.sort(key=lambda c: (-c.match_percentage, -(c.cgpa or -1), c.full_name.lower()))
    now_iso = datetime.now(timezone.utc).isoformat()
    result = AIMatchRunResult(
        opportunity_id=oid,
        provider_used=f"{ai_res.provider}:{ai_res.model}",
        analyzed_skills=all_req_skills,
        candidates=candidates_out,
        generated_at=now_iso,
    )

    await db.jobs.update_one(
        {"_id": opp_doc["_id"]},
        {"$set": {"ai_match_result": result.model_dump(), "updated_at": datetime.now(timezone.utc)}},
    )
    return result


async def notify_students_for_opportunity(
    *,
    db: AsyncIOMotorDatabase,
    opp_doc: dict,
    college_id: str,
    college_name: str,
    kind: str = "opportunity_published",
) -> int:
    """Create real MongoDB notifications for eligible & needs-verification students of the college."""
    students = await load_college_students_with_resumes(db, college_id, college_name)
    oid = str(opp_doc["_id"])
    title = str(opp_doc.get("title") or "Campus Opportunity")
    comp = str(opp_doc.get("company_name") or "Partner Company")
    deadline = str(opp_doc.get("application_deadline") or "").strip()
    now = datetime.now(timezone.utc)

    notified = 0
    for stu in students:
        if not stu["is_active"]:
            continue
        est, _rs, _ms, _mis = evaluate_opportunity_eligibility_for_student(opp_doc, stu)
        if est == "Ineligible":
            continue

        if kind == "deadline_reminder":
            n_title = f"Deadline Reminder: {title} at {comp}"
            n_msg = (
                f"Applications close on {deadline}. Review your eligibility ({est}) and apply from the Jobs page."
                if deadline
                else f"Applications are closing soon for {title} at {comp}."
            )
        else:
            n_title = f"New Campus {infer_opportunity_type(opp_doc).title()}: {title} @ {comp}"
            n_msg = (
                f"Eligibility: {est}. "
                + (f"Apply before {deadline}." if deadline else "Now open in your Student Jobs Portal.")
            )

        await db.notifications.insert_one({
            "user_id": stu["student_id"],
            "student_id": stu["student_id"],
            "college_id": college_id,
            "opportunity_id": oid,
            "category": kind,
            "title": n_title,
            "message": n_msg,
            "is_read": False,
            "created_at": now,
        })
        notified += 1

    return notified


async def notify_student_application_status(
    *,
    db: AsyncIOMotorDatabase,
    student_id: str,
    college_id: str,
    opportunity_id: str,
    title: str,
    company_name: str,
    new_status: str,
    reason: str = "",
) -> None:
    now = datetime.now(timezone.utc)
    msg = f"Your application status for {title} at {company_name} is now '{new_status}'."
    if reason.strip():
        msg += f" Note: {reason.strip()}"
    await db.notifications.insert_one({
        "user_id": student_id,
        "student_id": student_id,
        "college_id": college_id,
        "opportunity_id": opportunity_id,
        "category": "application_status_updated",
        "title": f"Application Update: {title} → {new_status}",
        "message": msg,
        "is_read": False,
        "created_at": now,
    })


def export_opportunity_applications_bytes(
    opp_title: str, items: List[OpportunityApplicationItem], fmt: str
) -> Tuple[bytes, str, str]:
    headers = [
        "Student Name",
        "USN",
        "Email",
        "Department",
        "CGPA",
        "Eligibility Status",
        "Application Status",
        "AI Match %",
        "Latest ATS Score",
        "Resume Title",
        "Applied At",
        "Rejection / Officer Note",
    ]
    rows = [
        [
            a.full_name,
            a.usn,
            a.email,
            a.department,
            a.cgpa if a.cgpa is not None else "",
            a.eligibility_status,
            a.application_status,
            a.ai_match_percentage if a.ai_match_percentage is not None else "",
            a.latest_ats_score if a.latest_ats_score is not None else "",
            a.resume_title,
            a.applied_at,
            a.rejection_reason or a.notes,
        ]
        for a in items
    ]

    if fmt == "xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "Applicants"
        ws.append(headers)
        for row in rows:
            ws.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "opportunity_applicants.xlsx",
        )

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return csv_buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "opportunity_applicants.csv"
