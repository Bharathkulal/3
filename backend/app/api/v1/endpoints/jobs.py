"""
app/api/v1/endpoints/jobs.py
----------------------------
Phase 6: AI-Powered Job & Internship Matching API backed by MongoDB
(`db.jobs`, `db.saved_jobs`, `db.applications`, `db.user_profiles`, `db.resumes`)
and real verified job providers (Remotive, Arbeitnow, The Muse, JSearch, Adzuna).

Strict No-Fabrication Policy:
  - Never creates fake job postings, fake companies, invented salaries, or unverified links.
  - Compares each real listing against verified approved/edited resume data using the
    transparent 5-category matching engine (35 Skills / 15 Education / 20 Projects & Experience /
    15 Career Preferences / 15 Experience Level).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.endpoints.auth import get_current_user
from app.db.mongodb import get_database
from app.schemas.jobs import (
    AIJobDeepAnalysisResponse,
    ApplyRequest,
    CAREER_ROLE_SUGGESTIONS,
    CareerPreferencesPayload,
    CareerPreferencesResponse,
    JobOut,
    JobProviderStatus,
    JobSyncResponse,
    LOCATION_SUGGESTIONS,
    ResumeIntelligenceOut,
    UpdateApplicationRequest,
)
from app.services.job_matching_engine import (
    canonical_skill,
    extract_resume_intelligence,
    load_active_user_resume_doc,
    run_ai_deep_job_analysis,
    score_and_explain_job,
)
from app.services.job_sources import (
    build_normalized_job,
    deduplicate_job_listings,
    fetch_live_jobs_from_providers,
    get_provider_configurations,
    sanitize_external_url,
)
from app.services.placement_students_service import belongs_to_college

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/jobs", tags=["Jobs & Internships"])


def _resolve_oid(val: str) -> ObjectId:
    try:
        return ObjectId(val)
    except (InvalidId, Exception):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid job ID.")


def _profile_to_preferences(profile: Optional[dict]) -> CareerPreferencesPayload:
    p = profile or {}
    return CareerPreferencesPayload(
        career_interests=[str(s).strip() for s in (p.get("career_interests") or []) if str(s).strip()],
        preferred_locations=[str(s).strip() for s in (p.get("preferred_locations") or []) if str(s).strip()],
        employment_types=[str(s).strip() for s in (p.get("employment_types") or []) if str(s).strip()],
        work_modes=[str(s).strip() for s in (p.get("work_modes") or []) if str(s).strip()],
        preferred_work_mode=str(p.get("preferred_work_mode") or "Any"),
        experience_level=str(p.get("experience_level") or ""),
        expected_salary_or_stipend=str(p.get("expected_salary_or_stipend") or ""),
        preferred_industries=[str(s).strip() for s in (p.get("preferred_industries") or []) if str(s).strip()],
        company_size=str(p.get("company_size") or ""),
        willing_to_relocate=p.get("willing_to_relocate"),
        preferred_technologies=[str(s).strip() for s in (p.get("preferred_technologies") or []) if str(s).strip()],
        career_goals=str(p.get("career_goals") or ""),
    )


async def _fetch_live_jobs_from_apis(
    career_interests: Optional[List[str]] = None,
    preferred_locations: Optional[List[str]] = None,
) -> tuple[List[dict], List[str], List[str]]:
    """Backward-compatible wrapper returning (jobs, succeeded, failed)."""
    jobs, succeeded, failed, _statuses, _dups = await fetch_live_jobs_from_providers(
        career_interests=career_interests,
        preferred_locations=preferred_locations,
    )
    return jobs, succeeded, failed


def _ensure_normalized_shape(raw_job: dict) -> dict:
    """Normalize any minimal dict (e.g. legacy DB docs or mocked test rows) without altering set fields."""
    if "experience_requirements" in raw_job and "salary_display" in raw_job and "sources" in raw_job:
        return raw_job
    normalized = build_normalized_job(
        external_id=str(raw_job.get("external_id") or raw_job.get("_id") or ""),
        title=str(raw_job.get("title") or ""),
        company_name=str(raw_job.get("company_name") or raw_job.get("company") or ""),
        location=str(raw_job.get("location") or ""),
        description=str(raw_job.get("description") or ""),
        external_url=str(raw_job.get("external_url") or ""),
        source=str(raw_job.get("source") or "mongodb"),
        raw_job_type=str(raw_job.get("job_type") or ""),
        raw_work_mode=str(raw_job.get("work_mode") or ""),
        explicit_tags=raw_job.get("skills_required") or [],
        raw_salary=str(raw_job.get("salary") or ""),
        company_logo=raw_job.get("company_logo"),
        posted_at=raw_job.get("posted_at"),
    )
    merged = {**normalized, **raw_job}
    if raw_job.get("skills_required"):
        merged["skills_required"] = list(raw_job["skills_required"])
    if raw_job.get("job_type"):
        merged["job_type"] = raw_job["job_type"]
    if raw_job.get("work_mode"):
        merged["work_mode"] = raw_job["work_mode"]
    if not merged.get("salary_display"):
        merged["salary_display"] = merged.get("salary") or "Not disclosed"
    if not merged.get("sources"):
        merged["sources"] = [merged.get("source") or "mongodb"]
    return merged


def _build_job_out(
    doc: dict,
    *,
    intel: ResumeIntelligenceOut,
    resume_data: Any,
    cand_skills: Set[str],
    cand_corpus: str,
    preferences: CareerPreferencesPayload,
    saved_ids: Set[str],
    app_map: Dict[str, dict],
) -> JobOut:
    norm = _ensure_normalized_shape(doc)
    jid = str(doc["_id"])
    posted_at = norm.get("posted_at")
    verified_at = norm.get("last_verified_at") or posted_at
    app_rec = app_map.get(jid)

    score, matched, missing, breakdown, explanation = score_and_explain_job(
        job_doc=norm,
        intel=intel,
        resume_data=resume_data,
        candidate_canon_skills=cand_skills,
        candidate_corpus=cand_corpus,
        preferences=preferences,
    )

    return JobOut(
        id=jid,
        title=str(norm.get("title") or ""),
        company_name=str(norm.get("company_name") or ""),
        company_logo=norm.get("company_logo"),
        location=str(norm.get("location") or "Not disclosed"),
        job_type=str(norm.get("job_type") or "Full-Time"),
        work_mode=str(norm.get("work_mode") or "On-site"),
        salary=str(norm.get("salary") or ""),
        salary_display=str(norm.get("salary_display") or norm.get("salary") or "Not disclosed"),
        currency=norm.get("currency"),
        min_salary_numeric=norm.get("min_salary_numeric"),
        max_salary_numeric=norm.get("max_salary_numeric"),
        description=str(norm.get("description") or ""),
        skills_required=[str(s).strip() for s in (norm.get("skills_required") or []) if str(s).strip()],
        preferred_skills=[str(s).strip() for s in (norm.get("preferred_skills") or []) if str(s).strip()],
        experience_requirements=str(norm.get("experience_requirements") or "Not disclosed"),
        experience_level=str(norm.get("experience_level") or "Not disclosed"),
        fresher_friendly=bool(norm.get("fresher_friendly", False)),
        education_requirements=str(norm.get("education_requirements") or "Not disclosed"),
        external_url=sanitize_external_url(norm.get("external_url")),
        original_listing_url=sanitize_external_url(norm.get("original_listing_url") or norm.get("external_url")),
        source=str(norm.get("source") or "mongodb"),
        sources=[str(s) for s in (norm.get("sources") or [norm.get("source") or "mongodb"])],
        posted_at=posted_at.isoformat() if hasattr(posted_at, "isoformat") else str(posted_at or ""),
        expiry_date=norm.get("expiry_date"),
        last_verified_at=verified_at.isoformat() if hasattr(verified_at, "isoformat") else str(verified_at or ""),
        listing_status=str(norm.get("listing_status") or "active"),
        match_percentage=score,
        matched_skills=matched,
        missing_skills=missing,
        score_breakdown=breakdown,
        match_explanation=explanation,
        is_saved=jid in saved_ids,
        is_applied=app_rec is not None,
        application_status=str(app_rec.get("status") or "Applied") if app_rec else None,
        application_notes=str(app_rec.get("notes") or "") if app_rec else None,
    )


# ── Literal Routes First ──────────────────────────────────────────────────────

@router.get("/sources", response_model=List[JobProviderStatus])
async def get_job_sources_status(
    current_user: dict = Depends(get_current_user),
):
    """Inspect real job & internship provider availability and credential configuration."""
    return get_provider_configurations()


@router.get("/preferences", response_model=CareerPreferencesResponse)
async def get_career_preferences(
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    user_id = str(current_user["_id"])
    profile = await db.user_profiles.find_one({"user_id": user_id}) or {}
    prefs = _profile_to_preferences(profile)
    ts = profile.get("updated_at")
    return CareerPreferencesResponse(
        user_id=user_id,
        **prefs.model_dump(),
        updated_at=ts.isoformat() if hasattr(ts, "isoformat") else str(ts or ""),
    )


@router.put("/preferences", response_model=CareerPreferencesResponse)
async def update_career_preferences(
    payload: CareerPreferencesPayload,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    user_id = str(current_user["_id"])
    now = datetime.now(timezone.utc)
    cleaned = {
        "user_id": user_id,
        "career_interests": [s.strip() for s in payload.career_interests if s.strip()],
        "preferred_locations": [s.strip() for s in payload.preferred_locations if s.strip()],
        "employment_types": [s.strip() for s in payload.employment_types if s.strip()],
        "work_modes": [s.strip() for s in payload.work_modes if s.strip()],
        "preferred_work_mode": payload.preferred_work_mode.strip() or (payload.work_modes[0] if len(payload.work_modes) == 1 else "Any"),
        "experience_level": payload.experience_level.strip(),
        "expected_salary_or_stipend": payload.expected_salary_or_stipend.strip(),
        "preferred_industries": [s.strip() for s in payload.preferred_industries if s.strip()],
        "company_size": payload.company_size.strip(),
        "willing_to_relocate": payload.willing_to_relocate,
        "preferred_technologies": [s.strip() for s in payload.preferred_technologies if s.strip()],
        "career_goals": payload.career_goals.strip(),
        "updated_at": now,
    }
    await db.user_profiles.update_one(
        {"user_id": user_id},
        {"$set": cleaned, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )
    return CareerPreferencesResponse(
        user_id=user_id,
        **CareerPreferencesPayload.model_validate(cleaned).model_dump(),
        updated_at=now.isoformat(),
    )


@router.get("/preferences/options")
async def get_preference_options(current_user: dict = Depends(get_current_user)):
    return {
        "career_roles": CAREER_ROLE_SUGGESTIONS,
        "locations": LOCATION_SUGGESTIONS,
        "employment_types": ["Internship", "Full-Time", "Part-Time", "Contract"],
        "work_modes": ["Remote", "Hybrid", "On-site"],
        "experience_levels": ["Student / Fresher", "Entry-level", "Mid-level", "Senior"],
        "company_sizes": ["Any", "Startup", "Mid-size", "Enterprise"],
    }


@router.get("/intelligence", response_model=ResumeIntelligenceOut)
async def get_resume_intelligence(
    resume_id: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Extract verified skills, education, projects, experience & signals from the user's approved resume."""
    user_id = str(current_user["_id"])
    profile = await db.user_profiles.find_one({"user_id": user_id}) or {}
    prefs = _profile_to_preferences(profile)
    resume_doc = await load_active_user_resume_doc(db, user_id, resume_id=resume_id)
    intel, _rd, _skills, _corpus = extract_resume_intelligence(resume_doc, profile=profile, preferences=prefs)
    return intel


@router.post("/sync", response_model=JobSyncResponse)
async def sync_live_jobs(
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """
    Fetch genuine postings from verified public & configured job APIs, normalize,
    deduplicate across sources, and upsert into MongoDB `db.jobs`.
    """
    user_id = str(current_user["_id"])
    profile = await db.user_profiles.find_one({"user_id": user_id}) or {}
    prefs = _profile_to_preferences(profile)

    raw_jobs, succeeded, failed = await _fetch_live_jobs_from_apis(
        career_interests=prefs.career_interests or None,
        preferred_locations=prefs.preferred_locations or None,
    )
    provider_statuses = get_provider_configurations()
    for st in provider_statuses:
        if st.provider in succeeded:
            st.status = "available"
            st.fetched_count = sum(1 for j in raw_jobs if st.provider in (j.get("sources") or [j.get("source")]))
        elif any(f.startswith(st.provider) for f in failed):
            st.status = "error"

    if not raw_jobs and failed:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to fetch live job feeds: {'; '.join(failed)}",
        )

    normalized_jobs = [_ensure_normalized_shape(j) for j in raw_jobs]
    deduped, dup_merges = deduplicate_job_listings(normalized_jobs)

    upserted = 0
    for j in deduped:
        ext_id = j.get("external_id") or ""
        existing = await db.jobs.find_one({"external_id": ext_id}) if ext_id else None
        if existing:
            merged_sources = list(dict.fromkeys([*(existing.get("sources") or []), *(j.get("sources") or [])]))
            j["sources"] = merged_sources
            await db.jobs.update_one({"_id": existing["_id"]}, {"$set": j})
        else:
            await db.jobs.insert_one(j)
            upserted += 1

    return JobSyncResponse(
        fetched_count=len(deduped),
        deduped_count=dup_merges,
        upserted_count=upserted,
        sources_succeeded=succeeded,
        sources_failed=failed,
        sources_status=provider_statuses,
    )


async def _query_matched_jobs(
    *,
    current_user: dict,
    db: AsyncIOMotorDatabase,
    q: Optional[str] = None,
    job_type: Optional[str] = None,
    work_mode: Optional[str] = None,
    location: Optional[str] = None,
    experience_level: Optional[str] = None,
    min_match: Optional[int] = None,
    skill: Optional[str] = None,
    salary_only: bool = False,
    published_within_days: Optional[int] = None,
    fresher_only: bool = False,
    saved_only: bool = False,
    applied_only: bool = False,
    sort_by: str = "match",
    resume_id: Optional[str] = None,
    auto_sync: bool = False,
) -> List[JobOut]:
    user_id = str(current_user["_id"])

    if auto_sync:
        count = await db.jobs.count_documents({"is_active": True})
        if count == 0:
            try:
                profile_pre = await db.user_profiles.find_one({"user_id": user_id}) or {}
                prefs_pre = _profile_to_preferences(profile_pre)
                jobs_list, _, _ = await _fetch_live_jobs_from_apis(
                    career_interests=prefs_pre.career_interests or None,
                    preferred_locations=prefs_pre.preferred_locations or None,
                )
                deduped_init, _ = deduplicate_job_listings([_ensure_normalized_shape(j) for j in jobs_list])
                for j in deduped_init:
                    if not await db.jobs.find_one({"external_id": j["external_id"]}):
                        await db.jobs.insert_one(j)
            except Exception as exc:
                logger.warning("Auto job sync skipped: %s", exc)

    profile = await db.user_profiles.find_one({"user_id": user_id}) or {}
    preferences = _profile_to_preferences(profile)
    resume_doc = await load_active_user_resume_doc(db, user_id, resume_id=resume_id)
    intel, resume_data, cand_skills, cand_corpus = extract_resume_intelligence(
        resume_doc, profile=profile, preferences=preferences
    )

    saved_ids: Set[str] = set()
    async for s in db.saved_jobs.find({"user_id": user_id}):
        saved_ids.add(str(s.get("job_id")))

    app_map: Dict[str, dict] = {}
    async for a in db.applications.find({"user_id": user_id}):
        app_map[str(a.get("job_id"))] = a

    q_lower = (q or "").strip().lower()
    loc_lower = (location or "").strip().lower()
    skill_lower = canonical_skill(skill or "") if skill else ""
    cutoff_dt = (
        datetime.now(timezone.utc) - timedelta(days=published_within_days)
        if published_within_days and published_within_days > 0
        else None
    )

    results: List[JobOut] = []
    cursor = db.jobs.find({"is_active": True}).sort("posted_at", -1).limit(160)

    stu_college_id = str(current_user.get("college_id") or profile.get("college_id") or "").strip().lower()
    stu_college_name = str(current_user.get("college_name") or profile.get("college") or "").strip().lower()

    async for doc in cursor:
        doc_college_id = str(doc.get("college_id") or "").strip()
        if doc_college_id:
            if not belongs_to_college(stu_college_id, stu_college_name, doc_college_id, str(doc.get("college_name") or "")):
                continue
        if doc.get("opportunity_status") in ("Draft", "Applications Paused", "Deadline Passed", "Closed", "Archived"):
            continue
        item = _build_job_out(
            doc,
            intel=intel,
            resume_data=resume_data,
            cand_skills=cand_skills,
            cand_corpus=cand_corpus,
            preferences=preferences,
            saved_ids=saved_ids,
            app_map=app_map,
        )

        if saved_only and not item.is_saved:
            continue
        if applied_only and not item.is_applied:
            continue
        if job_type and job_type.lower() != "all" and item.job_type.lower() != job_type.lower():
            continue
        if work_mode and work_mode.lower() != "all" and item.work_mode.lower() != work_mode.lower():
            continue
        if experience_level and experience_level.lower() != "all":
            el_l = experience_level.lower()
            item_el = item.experience_level.lower()
            if el_l == "fresher" and not (item.fresher_friendly or "fresher" in item_el or "student" in item_el):
                continue
            elif el_l != "fresher" and el_l not in item_el:
                continue
        if fresher_only and not (item.fresher_friendly or item.job_type == "Internship" or "fresher" in item.experience_level.lower()):
            continue
        if salary_only and not item.salary:
            continue
        if loc_lower and loc_lower not in item.location.lower():
            continue
        if skill_lower:
            all_job_sk = {canonical_skill(s) for s in (item.skills_required + item.preferred_skills)}
            if skill_lower not in all_job_sk and skill_lower not in item.description.lower():
                continue
        if min_match is not None and (item.match_percentage or 0) < min_match:
            continue
        if cutoff_dt is not None and item.posted_at:
            try:
                pdt = datetime.fromisoformat(item.posted_at.replace("Z", "+00:00"))
                if pdt.tzinfo is None:
                    pdt = pdt.replace(tzinfo=timezone.utc)
                if pdt < cutoff_dt:
                    continue
            except Exception:
                pass
        if q_lower:
            haystack = (
                f"{item.title} {item.company_name} {item.location} "
                f"{' '.join(item.skills_required)} {' '.join(item.preferred_skills)} {item.description}"
            ).lower()
            if q_lower not in haystack:
                continue

        results.append(item)

    s_mode = (sort_by or "match").lower()
    if s_mode == "newest":
        results.sort(key=lambda it: it.posted_at, reverse=True)
    elif s_mode == "salary":
        results.sort(key=lambda it: (-(it.max_salary_numeric or it.min_salary_numeric or -1), -(it.match_percentage or 0)))
    elif s_mode == "relevance":
        results.sort(key=lambda it: (-(it.match_percentage or 0), -len(it.matched_skills), it.posted_at))
    else:  # "match" default
        results.sort(key=lambda it: (-(it.match_percentage if it.match_percentage is not None else -1), it.title))

    return results


@router.get("/", response_model=List[JobOut])
async def list_jobs(
    q: Optional[str] = Query(None),
    job_type: Optional[str] = Query(None),
    work_mode: Optional[str] = Query(None),
    location: Optional[str] = Query(None),
    experience_level: Optional[str] = Query(None),
    min_match: Optional[int] = Query(None, ge=0, le=100),
    skill: Optional[str] = Query(None),
    salary_only: bool = Query(False),
    published_within_days: Optional[int] = Query(None, ge=1, le=365),
    fresher_only: bool = Query(False),
    saved_only: bool = Query(False),
    applied_only: bool = Query(False),
    sort_by: str = Query("match"),
    resume_id: Optional[str] = Query(None),
    auto_sync: bool = Query(False),
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await _query_matched_jobs(
        current_user=current_user,
        db=db,
        q=q,
        job_type=job_type,
        work_mode=work_mode,
        location=location,
        experience_level=experience_level,
        min_match=min_match,
        skill=skill,
        salary_only=salary_only,
        published_within_days=published_within_days,
        fresher_only=fresher_only,
        saved_only=saved_only,
        applied_only=applied_only,
        sort_by=sort_by,
        resume_id=resume_id,
        auto_sync=auto_sync,
    )


# ── Student Campus Placement Drives (`/api/v1/jobs/campus-drives`) ─────────────

@router.get("/campus-drives")
async def get_student_campus_drives(
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    from app.services.placement_drives_service import list_published_drives_for_student
    return {"items": await list_published_drives_for_student(db, current_user)}


@router.get("/campus-interviews")
async def get_student_campus_interviews(
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    from app.services.placement_interviews_service import list_student_own_interviews
    return {"items": await list_student_own_interviews(db, current_user)}


@router.post("/campus-drives/{drive_id}/register", status_code=status.HTTP_201_CREATED)
async def student_register_campus_drive(
    drive_id: str,
    payload: Optional[ApplyRequest] = None,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    from app.schemas.placement_drives import DriveRegisterStudentPayload
    from app.services.placement_drives_service import register_student_in_drive

    user_id = str(current_user["_id"])
    prof = await db.user_profiles.find_one({"user_id": user_id}) or {}
    stu_cid = str(current_user.get("college_id") or prof.get("college_id") or "").strip()
    stu_cname = str(current_user.get("college_name") or prof.get("college") or "").strip()
    drive_doc = await db.placement_drives.find_one({"_id": _resolve_oid(drive_id)})
    if not drive_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Placement drive not found.")
    if not belongs_to_college(
        stu_cid,
        stu_cname,
        str(drive_doc.get("college_id") or ""),
        str(drive_doc.get("college_name") or ""),
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This placement drive belongs to another institution.",
        )

    reg_payload = DriveRegisterStudentPayload(
        student_id=user_id,
        resume_id=payload.resume_id if payload else None,
        notes=payload.notes if payload else "",
    )
    return await register_student_in_drive(
        db=db,
        drive_doc=drive_doc,
        college_id=str(drive_doc.get("college_id") or stu_cid),
        college_name=str(drive_doc.get("college_name") or stu_cname),
        student_id=user_id,
        payload=reg_payload,
        actor_name=str(current_user.get("full_name") or "Student"),
        bypass_open_check=False,
    )


# ── Item-Scoped Routes (`/{job_id}`) ─────────────────────────────────────────

@router.get("/{job_id}", response_model=JobOut)
async def get_job_detail(
    job_id: str,
    resume_id: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    user_id = str(current_user["_id"])
    doc = await db.jobs.find_one({"_id": _resolve_oid(job_id)})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    profile = await db.user_profiles.find_one({"user_id": user_id}) or {}
    preferences = _profile_to_preferences(profile)
    resume_doc = await load_active_user_resume_doc(db, user_id, resume_id=resume_id)
    intel, resume_data, cand_skills, cand_corpus = extract_resume_intelligence(
        resume_doc, profile=profile, preferences=preferences
    )
    saved_doc = await db.saved_jobs.find_one({"user_id": user_id, "job_id": job_id})
    app_doc = await db.applications.find_one({"user_id": user_id, "job_id": job_id})
    return _build_job_out(
        doc,
        intel=intel,
        resume_data=resume_data,
        cand_skills=cand_skills,
        cand_corpus=cand_corpus,
        preferences=preferences,
        saved_ids={job_id} if saved_doc else set(),
        app_map={job_id: app_doc} if app_doc else {},
    )


@router.post("/{job_id}/ai-analyze", response_model=AIJobDeepAnalysisResponse)
async def analyze_job_with_ai(
    job_id: str,
    resume_id: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Run on-demand AI semantic comparison against the user's verified resume."""
    user_id = str(current_user["_id"])
    doc = await db.jobs.find_one({"_id": _resolve_oid(job_id)})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    profile = await db.user_profiles.find_one({"user_id": user_id}) or {}
    preferences = _profile_to_preferences(profile)
    resume_doc = await load_active_user_resume_doc(db, user_id, resume_id=resume_id)
    intel, resume_data, _skills, _corpus = extract_resume_intelligence(
        resume_doc, profile=profile, preferences=preferences
    )
    return await run_ai_deep_job_analysis(doc, intel, resume_data)


@router.post("/{job_id}/save", status_code=status.HTTP_201_CREATED)
async def save_job(
    job_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    user_id = str(current_user["_id"])
    job = await db.jobs.find_one({"_id": _resolve_oid(job_id)})
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    if job.get("college_id"):
        stu_profile = await db.user_profiles.find_one({"user_id": user_id}) or {}
        stu_cid = str(current_user.get("college_id") or stu_profile.get("college_id") or "").strip()
        stu_cname = str(current_user.get("college_name") or stu_profile.get("college") or "").strip()
        if not belongs_to_college(stu_cid, stu_cname, str(job.get("college_id") or ""), str(job.get("college_name") or "")):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This campus opportunity belongs to another institution.")
        if not job.get("is_active", True) or job.get("opportunity_status") in (
            "Draft",
            "Applications Paused",
            "Deadline Passed",
            "Closed",
            "Archived",
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Applications are not currently open (status: {job.get('opportunity_status') or 'Closed'}).",
            )

    await db.saved_jobs.update_one(
        {"user_id": user_id, "job_id": job_id},
        {"$set": {"user_id": user_id, "job_id": job_id, "saved_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
    return {"saved": True, "job_id": job_id}


@router.delete("/{job_id}/save", status_code=status.HTTP_200_OK)
async def unsave_job(
    job_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    user_id = str(current_user["_id"])
    await db.saved_jobs.delete_one({"user_id": user_id, "job_id": job_id})
    return {"saved": False, "job_id": job_id}


@router.post("/{job_id}/apply", status_code=status.HTTP_201_CREATED)
async def apply_to_job(
    job_id: str,
    payload: Optional[ApplyRequest] = None,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    user_id = str(current_user["_id"])
    job = await db.jobs.find_one({"_id": _resolve_oid(job_id)})
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    if job.get("college_id"):
        stu_profile = await db.user_profiles.find_one({"user_id": user_id}) or {}
        stu_cid = str(current_user.get("college_id") or stu_profile.get("college_id") or "").strip()
        stu_cname = str(current_user.get("college_name") or stu_profile.get("college") or "").strip()
        if not belongs_to_college(stu_cid, stu_cname, str(job.get("college_id") or ""), str(job.get("college_name") or "")):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This campus opportunity belongs to another institution.")
        if not job.get("is_active", True) or job.get("opportunity_status") in (
            "Draft",
            "Applications Paused",
            "Deadline Passed",
            "Closed",
            "Archived",
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Applications are not currently open (status: {job.get('opportunity_status') or 'Closed'}).",
            )

    now = datetime.now(timezone.utc)
    app_status = payload.status if payload else "Applied"
    notes_txt = payload.notes if payload else ""
    existing_app = await db.applications.find_one({"user_id": user_id, "job_id": job_id})
    history = list(existing_app.get("status_history") or []) if existing_app else []
    history.append({
        "id": str(ObjectId()),
        "status": app_status,
        "previous_status": existing_app.get("status") if existing_app else None,
        "note": notes_txt or f"Tracked from Jobs & Internships ({app_status})",
        "changed_by": "Student",
        "changed_at": now,
    })
    raw_type = str(job.get("opportunity_type") or job.get("job_type") or "").lower()
    app_type = "Internship" if "intern" in raw_type else "Job"

    await db.applications.update_one(
        {"user_id": user_id, "job_id": job_id},
        {
            "$set": {
                "user_id": user_id,
                "job_id": job_id,
                "job_title": job.get("title", ""),
                "company_name": job.get("company_name", ""),
                "job_description": job.get("description", ""),
                "application_type": app_type,
                "application_url": job.get("external_url", "") or job.get("original_listing_url", ""),
                "location": job.get("location", ""),
                "salary": job.get("stipend", "") or job.get("salary", ""),
                "applied_date": now.date().isoformat(),
                "resume_id": payload.resume_id if payload else None,
                "notes": notes_txt,
                "status": app_status,
                "source": "campus_placement" if job.get("college_id") else "bimba_jobs",
                "status_history": history,
                "applied_at": existing_app.get("applied_at", now) if existing_app else now,
                "created_at": existing_app.get("created_at", now) if existing_app else now,
                "updated_at": now,
            }
        },
        upsert=True,
    )
    return {"applied": True, "job_id": job_id, "status": app_status}


@router.patch("/{job_id}/application", status_code=status.HTTP_200_OK)
async def update_application_status(
    job_id: str,
    payload: UpdateApplicationRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    user_id = str(current_user["_id"])
    existing = await db.applications.find_one({"user_id": user_id, "job_id": job_id})
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
    now = datetime.now(timezone.utc)
    history = list(existing.get("status_history") or [])
    history.append({
        "id": str(ObjectId()),
        "status": payload.status,
        "previous_status": existing.get("status"),
        "note": payload.notes or f"Updated from Jobs & Internships ({payload.status})",
        "changed_by": "Student",
        "changed_at": now,
    })
    await db.applications.update_one(
        {"_id": existing["_id"]},
        {
            "$set": {
                "status": payload.status,
                "notes": payload.notes,
                "status_history": history,
                "updated_at": now,
            }
        },
    )
    return {"job_id": job_id, "status": payload.status, "notes": payload.notes}
