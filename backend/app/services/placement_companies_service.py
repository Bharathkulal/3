"""
app/services/placement_companies_service.py
-------------------------------------------
Service layer for Placement Officer Company Management (`/api/placement/companies*`):
  - College-isolated company directory & CRM analytics
  - Real linkage with `db.jobs`, `db.placement_drives`, `db.placement_offers`, and `db.applications`
  - Complete company profile dossier (drives, openings, applicants, shortlisted, selected, hires, CRM logs)
  - Company logo validation (magic bytes + 5 MB cap) & CSV/Excel export
"""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

import openpyxl
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.placement import (
    COMPANY_COLLABORATION_STATUSES,
    CompanyAnalyticsSummary,
    CompanyCommunicationLog,
    CompanyCompleteProfileResponse,
    CompanyDirectoryItem,
    CompanyDriveRecord,
    CompanyJobListingSummary,
    CompanyStudentPipelineItem,
    PlacementActivityItem,
)
from app.services.placement_students_service import (
    belongs_to_college,
    extract_student_department,
    extract_student_usn,
)

MAX_LOGO_BYTES = 5 * 1024 * 1024
ALLOWED_LOGO_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return val.isoformat()
    if val is not None and hasattr(val, "isoformat"):
        return str(val.isoformat())
    return str(val or "")


def normalize_http_url(raw_url: str) -> str:
    val = (raw_url or "").strip()
    if not val:
        return ""
    lower = val.lower()
    if lower.startswith(("javascript:", "data:", "vbscript:", "file:")):
        raise ValueError("Invalid URL scheme. Only http:// and https:// URLs are allowed.")
    if not lower.startswith(("http://", "https://")):
        val = f"https://{val}"
    parsed = urlparse(val)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid website or profile URL: '{raw_url}'.")
    return val


def normalize_logo_src(raw_url: str) -> str:
    val = (raw_url or "").strip()
    if not val:
        return ""
    if val.startswith("/api/placement/companies/logos/"):
        return val
    return normalize_http_url(val)


def validate_company_logo_image(filename: str, file_bytes: bytes) -> str:
    if not file_bytes:
        raise ValueError("Uploaded logo image is empty.")
    if len(file_bytes) > MAX_LOGO_BYTES:
        raise ValueError("Company logo exceeds the 5 MB limit.")
    ext = (filename or "").rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    if ext not in ALLOWED_LOGO_EXTENSIONS:
        raise ValueError("Unsupported logo format. Allowed: PNG, JPG, JPEG, WEBP.")

    is_png = file_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_jpeg = file_bytes.startswith(b"\xff\xd8\xff")
    is_webp = file_bytes[:4] == b"RIFF" and file_bytes[8:12] == b"WEBP"
    if ext == "png" and not is_png:
        raise ValueError("File signature does not match PNG image.")
    if ext in ("jpg", "jpeg") and not is_jpeg:
        raise ValueError("File signature does not match JPEG image.")
    if ext == "webp" and not is_webp:
        raise ValueError("File signature does not match WEBP image.")
    return "image/png" if is_png else ("image/jpeg" if is_jpeg else "image/webp")


def _normalize_company_key(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def _is_internship_job(job_doc: dict) -> bool:
    jtype = str(job_doc.get("job_type") or "").strip().lower()
    title = str(job_doc.get("title") or "").strip().lower()
    return "intern" in jtype or "intern" in title


def _job_belongs_to_company(job_doc: dict, company_id: str, company_key: str, college_id: str) -> bool:
    job_cid = str(job_doc.get("company_id") or "").strip()
    if job_cid and job_cid == company_id:
        return True
    job_college = str(job_doc.get("college_id") or "").strip()
    if job_college and job_college != college_id:
        return False
    cname = _normalize_company_key(str(job_doc.get("company_name") or job_doc.get("company") or ""))
    return bool(cname and cname == company_key)


def _drive_belongs_to_company(drv_doc: dict, company_id: str, company_key: str) -> bool:
    dcid = str(drv_doc.get("company_id") or "").strip()
    if dcid and dcid == company_id:
        return True
    dname = _normalize_company_key(str(drv_doc.get("company_name") or ""))
    return bool(dname and dname == company_key)


def _offer_belongs_to_company(off_doc: dict, company_id: str, company_key: str) -> bool:
    ocid = str(off_doc.get("company_id") or "").strip()
    if ocid and ocid == company_id:
        return True
    oname = _normalize_company_key(str(off_doc.get("company_name") or ""))
    return bool(oname and oname == company_key)


def _application_belongs_to_company(
    app_doc: dict,
    company_id: str,
    company_key: str,
    company_job_ids: Set[str],
) -> bool:
    app_cid = str(app_doc.get("company_id") or "").strip()
    if app_cid and app_cid == company_id:
        return True
    app_jid = str(app_doc.get("job_id") or "").strip()
    if app_jid and app_jid in company_job_ids:
        return True
    aname = _normalize_company_key(str(app_doc.get("company") or app_doc.get("company_name") or ""))
    return bool(aname and aname == company_key)


async def _load_college_student_lookup(
    db: AsyncIOMotorDatabase, college_id: str, college_name: str
) -> Dict[str, Dict[str, str]]:
    profiles_by_uid: Dict[str, dict] = {}
    async for prof in db.user_profiles.find({}):
        uid = str(prof.get("user_id") or "")
        if uid:
            profiles_by_uid[uid] = prof

    students: Dict[str, Dict[str, str]] = {}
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
        students[uid] = {
            "student_id": uid,
            "full_name": str(u.get("full_name") or "Student"),
            "email": str(u.get("email") or ""),
            "usn": extract_student_usn(u, prof),
            "department": extract_student_department(u, prof),
        }
    return students


def _build_directory_item(
    doc: dict,
    *,
    college_id: str,
    all_jobs: List[dict],
    all_drives: List[dict],
    all_offers: List[dict],
    college_apps: List[dict],
) -> CompanyDirectoryItem:
    cid = str(doc["_id"])
    name = str(doc.get("name") or "").strip()
    ckey = _normalize_company_key(name)

    linked_jobs = [j for j in all_jobs if _job_belongs_to_company(j, cid, ckey, college_id)]
    linked_job_ids = {str(j["_id"]) for j in linked_jobs if j.get("_id")}
    linked_drives = [d for d in all_drives if _drive_belongs_to_company(d, cid, ckey)]
    linked_offers = [
        o
        for o in all_offers
        if _offer_belongs_to_company(o, cid, ckey)
        and str(o.get("status") or "offered").strip().lower() not in ("rejected", "declined", "withdrawn")
    ]

    internships_count = sum(1 for j in linked_jobs if _is_internship_job(j))
    jobs_count = len(linked_jobs) - internships_count

    hired_student_ids: Set[str] = {
        str(o.get("student_id")) for o in linked_offers if o.get("student_id")
    }
    for d in linked_drives:
        for sid in d.get("selected_student_ids") or []:
            if sid:
                hired_student_ids.add(str(sid))

    applicant_ids: Set[str] = set()
    for a in college_apps:
        if _application_belongs_to_company(a, cid, ckey, linked_job_ids):
            if a.get("user_id"):
                applicant_ids.add(str(a["user_id"]))
    for d in linked_drives:
        for sid in d.get("registered_student_ids") or []:
            if sid:
                applicant_ids.add(str(sid))

    is_archived = bool(doc.get("is_archived", False))
    collab_status = str(doc.get("collaboration_status") or ("Inactive" if is_archived else "Prospect")).strip()
    if collab_status not in COMPANY_COLLABORATION_STATUSES:
        collab_status = "Partnership Active" if not is_archived else "Inactive"

    ca = doc.get("created_at")
    ua = doc.get("updated_at")
    return CompanyDirectoryItem(
        id=cid,
        college_id=college_id,
        name=name,
        logo_url=str(doc.get("logo_url") or ""),
        industry=str(doc.get("industry") or doc.get("domain") or ""),
        website=str(doc.get("website") or doc.get("external_url") or ""),
        description=str(doc.get("description") or doc.get("overview") or ""),
        location=str(doc.get("location") or doc.get("headquarters") or ""),
        company_size=str(doc.get("company_size") or ""),
        hr_name=str(doc.get("hr_name") or ""),
        hr_email=str(doc.get("hr_email") or ""),
        hr_phone=str(doc.get("hr_phone") or doc.get("contact_number") or ""),
        linkedin_url=str(doc.get("linkedin_url") or ""),
        collaboration_status=collab_status,
        is_archived=is_archived,
        follow_up_date=str(doc.get("follow_up_date") or ""),
        partnership_agreement=str(doc.get("partnership_agreement") or ""),
        notes=str(doc.get("notes") or ""),
        jobs_count=jobs_count,
        internships_count=internships_count,
        total_openings_count=len(linked_jobs),
        drives_count=len(linked_drives),
        students_hired=max(len(hired_student_ids), len(linked_offers)),
        applicants_count=len(applicant_ids),
        created_at=_iso_str(ca),
        updated_at=_iso_str(ua),
    )


async def load_college_companies_dataset(
    *,
    db: AsyncIOMotorDatabase,
    college_id: str,
    college_name: str,
) -> Dict[str, Any]:
    company_docs: List[dict] = []
    async for doc in db.companies.find({}):
        if str(doc.get("college_id") or "").strip().lower() == college_id.strip().lower():
            company_docs.append(doc)

    student_lookup = await _load_college_student_lookup(db, college_id, college_name)
    student_ids = set(student_lookup.keys())

    all_jobs: List[dict] = [j async for j in db.jobs.find({})]
    all_drives: List[dict] = [
        d async for d in db.placement_drives.find({"college_id": college_id})
    ]
    all_offers: List[dict] = [
        o async for o in db.placement_offers.find({"college_id": college_id})
    ]
    college_apps: List[dict] = []
    if student_ids:
        async for a in db.applications.find({}):
            if str(a.get("user_id") or "") in student_ids:
                college_apps.append(a)

    items: List[CompanyDirectoryItem] = []
    industries_set: Set[str] = set()
    locations_set: Set[str] = set()

    active_partners = 0
    contacted_count = 0
    offering_internships = 0
    offering_fulltime = 0
    archived_count = 0
    total_drives = 0
    total_hired_set: Set[str] = {
        str(o.get("student_id"))
        for o in all_offers
        if o.get("student_id")
        and str(o.get("status") or "offered").strip().lower() not in ("rejected", "declined", "withdrawn")
    }

    for doc in company_docs:
        item = _build_directory_item(
            doc,
            college_id=college_id,
            all_jobs=all_jobs,
            all_drives=all_drives,
            all_offers=all_offers,
            college_apps=college_apps,
        )
        items.append(item)
        if item.industry:
            industries_set.add(item.industry)
        if item.location:
            locations_set.add(item.location)
        if item.is_archived or item.collaboration_status == "Inactive":
            archived_count += 1
        if item.collaboration_status in ("Partnership Active", "Recruitment Ongoing") and not item.is_archived:
            active_partners += 1
        if item.collaboration_status in ("Contacted", "Interested", "Partnership Active", "Recruitment Ongoing"):
            contacted_count += 1
        if item.internships_count > 0:
            offering_internships += 1
        if item.jobs_count > 0:
            offering_fulltime += 1
        total_drives += item.drives_count

    top_recruiting = [
        {
            "id": c.id,
            "name": c.name,
            "industry": c.industry,
            "students_hired": c.students_hired,
            "drives_count": c.drives_count,
            "total_openings_count": c.total_openings_count,
        }
        for c in sorted(
            items,
            key=lambda x: (-x.students_hired, -x.drives_count, -x.total_openings_count, x.name.lower()),
        )[:5]
        if (c.students_hired > 0 or c.drives_count > 0 or c.total_openings_count > 0)
    ]

    analytics = CompanyAnalyticsSummary(
        total_companies=len(items),
        active_partner_companies=active_partners,
        companies_contacted=contacted_count,
        companies_offering_internships=offering_internships,
        companies_offering_fulltime=offering_fulltime,
        total_recruitment_drives=max(total_drives, len(all_drives)),
        total_students_hired=max(len(total_hired_set), sum(c.students_hired for c in items)),
        archived_companies=archived_count,
        top_recruiting_companies=top_recruiting,
    )

    return {
        "items": items,
        "analytics": analytics,
        "industries": sorted(industries_set),
        "locations": sorted(locations_set),
    }


async def build_complete_company_profile(
    *,
    db: AsyncIOMotorDatabase,
    company_doc: dict,
    college_id: str,
    college_name: str,
    default_academic_year: str,
) -> CompanyCompleteProfileResponse:
    cid = str(company_doc["_id"])
    name = str(company_doc.get("name") or "").strip()
    ckey = _normalize_company_key(name)

    student_lookup = await _load_college_student_lookup(db, college_id, college_name)
    student_ids = set(student_lookup.keys())

    all_jobs: List[dict] = [j async for j in db.jobs.find({})]
    all_drives: List[dict] = [
        d async for d in db.placement_drives.find({"college_id": college_id})
    ]
    all_offers: List[dict] = [
        o async for o in db.placement_offers.find({"college_id": college_id})
    ]
    college_apps: List[dict] = []
    if student_ids:
        async for a in db.applications.find({}):
            if str(a.get("user_id") or "") in student_ids:
                college_apps.append(a)

    base = _build_directory_item(
        company_doc,
        college_id=college_id,
        all_jobs=all_jobs,
        all_drives=all_drives,
        all_offers=all_offers,
        college_apps=college_apps,
    )

    linked_jobs = [j for j in all_jobs if _job_belongs_to_company(j, cid, ckey, college_id)]
    linked_job_ids = {str(j["_id"]) for j in linked_jobs if j.get("_id")}
    linked_drives = [d for d in all_drives if _drive_belongs_to_company(d, cid, ckey)]
    linked_offers = [o for o in all_offers if _offer_belongs_to_company(o, cid, ckey)]
    linked_apps = [
        a for a in college_apps if _application_belongs_to_company(a, cid, ckey, linked_job_ids)
    ]

    # Jobs & Internships summaries
    job_summaries: List[CompanyJobListingSummary] = []
    for j in sorted(linked_jobs, key=lambda x: str(x.get("posted_at") or ""), reverse=True):
        jid = str(j.get("_id") or "")
        app_cnt = sum(1 for a in linked_apps if str(a.get("job_id") or "") == jid)
        pa = j.get("posted_at")
        job_summaries.append(
            CompanyJobListingSummary(
                id=jid,
                title=str(j.get("title") or "Opening"),
                job_type=str(j.get("job_type") or ("Internship" if _is_internship_job(j) else "Full-Time")),
                work_mode=str(j.get("work_mode") or "On-site"),
                location=str(j.get("location") or base.location or ""),
                salary=str(j.get("salary") or ""),
                skills_required=[str(s) for s in (j.get("skills_required") or []) if str(s).strip()],
                vacancies=int(j["vacancies"]) if j.get("vacancies") is not None else None,
                applicants_count=app_cnt,
                is_active=bool(j.get("is_active", True)),
                posted_at=_iso_str(pa),
            )
        )

    # Drives summaries
    drive_records: List[CompanyDriveRecord] = []
    for d in sorted(linked_drives, key=lambda x: str(x.get("drive_date") or ""), reverse=True):
        reg_ids = [str(s) for s in (d.get("registered_student_ids") or []) if str(s)]
        short_ids = [str(s) for s in (d.get("shortlisted_student_ids") or []) if str(s)]
        sel_ids = [str(s) for s in (d.get("selected_student_ids") or []) if str(s)]
        reg_count = int(d["registered_count"]) if d.get("registered_count") is not None else len(reg_ids)
        role_lower = str(d.get("job_role") or "").strip().lower()
        offer_matches = [
            o
            for o in linked_offers
            if str(o.get("status") or "offered").strip().lower() not in ("rejected", "declined", "withdrawn")
            and (not role_lower or str(o.get("job_role") or "").strip().lower() == role_lower or str(o.get("drive_id") or "") == str(d.get("_id")))
        ]
        dt_val = d.get("drive_date")
        dl_val = d.get("registration_deadline")
        drive_records.append(
            CompanyDriveRecord(
                id=str(d.get("_id")),
                company_id=cid,
                company_name=str(d.get("company_name") or name),
                job_role=str(d.get("job_role") or d.get("title") or "Campus Role"),
                title=str(d.get("title") or ""),
                drive_date=_iso_str(dt_val),
                registration_deadline=_iso_str(dl_val),
                vacancies=int(d.get("vacancies") or 0),
                applicants_count=reg_count,
                shortlisted_count=len(short_ids),
                selected_count=len(sel_ids),
                hired_count=max(len(sel_ids), len(offer_matches)),
                salary_package=str(d.get("salary_package") or ""),
                min_cgpa=float(d["min_cgpa"]) if d.get("min_cgpa") is not None else None,
                max_backlogs=int(d["max_backlogs"]) if d.get("max_backlogs") is not None else None,
                branches_eligible=[str(b) for b in (d.get("branches_eligible") or []) if str(b).strip()],
                status=str(d.get("status") or "upcoming"),
                academic_year=str(d.get("academic_year") or default_academic_year),
            )
        )

    # Student pipeline lists (Applicants, Shortlisted, Selected, Historical Hiring)
    applicants: List[CompanyStudentPipelineItem] = []
    shortlisted: List[CompanyStudentPipelineItem] = []
    selected: List[CompanyStudentPipelineItem] = []
    hiring_history: List[CompanyStudentPipelineItem] = []

    seen_app_uids: Set[str] = set()
    seen_short_uids: Set[str] = set()
    seen_sel_uids: Set[str] = set()
    seen_hire_uids: Set[str] = set()

    for a in linked_apps:
        uid = str(a.get("user_id") or "")
        if uid not in student_lookup:
            continue
        meta = student_lookup[uid]
        st = str(a.get("status") or "applied").strip().lower()
        adt = a.get("applied_at") or a.get("created_at")
        dt_str = _iso_str(adt)
        role_str = str(a.get("job_title") or "Role")
        row = CompanyStudentPipelineItem(
            **meta,
            role=role_str,
            stage="Shortlisted" if st == "shortlisted" else ("Selected" if st in ("selected", "offered", "placed") else "Applied"),
            record_date=dt_str,
        )
        if uid not in seen_app_uids:
            seen_app_uids.add(uid)
            applicants.append(row)
        if st == "shortlisted" and uid not in seen_short_uids:
            seen_short_uids.add(uid)
            shortlisted.append(row)
        if st in ("selected", "offered", "placed") and uid not in seen_sel_uids:
            seen_sel_uids.add(uid)
            selected.append(row)

    for d in linked_drives:
        dt_raw = d.get("drive_date")
        dt_str = _iso_str(dt_raw)
        role_str = str(d.get("job_role") or "Campus Drive")
        for uid_raw in d.get("registered_student_ids") or []:
            uid = str(uid_raw)
            if uid in student_lookup and uid not in seen_app_uids:
                seen_app_uids.add(uid)
                applicants.append(CompanyStudentPipelineItem(**student_lookup[uid], role=role_str, stage="Applied", record_date=dt_str))
        for uid_raw in d.get("shortlisted_student_ids") or []:
            uid = str(uid_raw)
            if uid in student_lookup and uid not in seen_short_uids:
                seen_short_uids.add(uid)
                shortlisted.append(CompanyStudentPipelineItem(**student_lookup[uid], role=role_str, stage="Shortlisted", record_date=dt_str))
        for uid_raw in d.get("selected_student_ids") or []:
            uid = str(uid_raw)
            if uid in student_lookup and uid not in seen_sel_uids:
                seen_sel_uids.add(uid)
                selected.append(CompanyStudentPipelineItem(**student_lookup[uid], role=role_str, stage="Selected", record_date=dt_str))

    for off in linked_offers:
        uid = str(off.get("student_id") or "")
        if uid not in student_lookup:
            continue
        st_raw = str(off.get("status") or "offered").strip().lower()
        if st_raw in ("rejected", "declined", "withdrawn"):
            continue
        odt = off.get("offer_date") or off.get("created_at")
        dt_str = _iso_str(odt)
        item = CompanyStudentPipelineItem(
            **student_lookup[uid],
            role=str(off.get("job_role") or "Placed Role"),
            stage="Hired",
            package_lpa=str(off.get("package_lpa")) if off.get("package_lpa") is not None else None,
            record_date=dt_str,
        )
        if uid not in seen_hire_uids:
            seen_hire_uids.add(uid)
            hiring_history.append(item)
        if uid not in seen_sel_uids:
            seen_sel_uids.add(uid)
            selected.append(item)

    # Communication logs stored on company doc
    comm_logs = [
        CompanyCommunicationLog.model_validate(entry)
        for entry in reversed(company_doc.get("communication_logs") or [])
        if isinstance(entry, dict)
    ]

    # Related placement activities
    activities: List[PlacementActivityItem] = []
    async for act in db.placement_activities.find({"college_id": college_id}).sort("created_at", -1):
        act_cid = str(act.get("company_id") or "").strip()
        title = str(act.get("title") or "")
        desc = str(act.get("description") or "")
        if act_cid == cid or (name and (name.lower() in title.lower() or name.lower() in desc.lower())):
            ca = act.get("created_at")
            activities.append(
                PlacementActivityItem(
                    id=str(act.get("_id")),
                    activity_type=str(act.get("activity_type") or "activity"),
                    title=title,
                    description=desc,
                    created_at=_iso_str(ca),
                )
            )
        if len(activities) >= 20:
            break

    return CompanyCompleteProfileResponse(
        **base.model_dump(),
        communication_logs=comm_logs,
        recruitment_drives=drive_records,
        jobs_and_internships=job_summaries,
        placement_activities=activities,
        applicants=applicants,
        shortlisted_students=shortlisted,
        selected_students=selected,
        hiring_history=hiring_history,
    )


def export_companies_bytes(items: List[CompanyDirectoryItem], fmt: str) -> Tuple[bytes, str, str]:
    headers = [
        "Company Name",
        "Industry",
        "Location",
        "Collaboration Status",
        "Archived",
        "Website",
        "Company Size",
        "HR Contact Name",
        "HR Email",
        "HR Phone",
        "LinkedIn",
        "Jobs Offered",
        "Internships Offered",
        "Recruitment Drives",
        "Students Hired",
        "Follow-Up Date",
    ]
    rows = [
        [
            c.name,
            c.industry,
            c.location,
            c.collaboration_status,
            "Yes" if c.is_archived else "No",
            c.website,
            c.company_size,
            c.hr_name,
            c.hr_email,
            c.hr_phone,
            c.linkedin_url,
            c.jobs_count,
            c.internships_count,
            c.drives_count,
            c.students_hired,
            c.follow_up_date,
        ]
        for c in items
    ]

    if fmt == "xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "College Companies"
        ws.append(headers)
        for row in rows:
            ws.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "bimba_college_companies.xlsx",
        )

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return csv_buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "bimba_college_companies.csv"
