"""
app/services/admin_analytics_service.py
---------------------------------------
Backend service for Stage 3 Module 7 – Reports & Analytics (`/admin/analytics`).

Provides real MongoDB cross-platform analytics, conversion funnels, department
metrics, structured report previews, and genuine CSV / Excel (.xlsx) exports.
Never exposes passwords, tokens, or API keys in previews or exports.
"""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import openpyxl
from openpyxl.styles import Font, PatternFill
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.admin_intelligence import (
    AdminAnalyticsOverviewResponse,
    AdminAnalyticsTrendsResponse,
    AdminDepartmentAnalyticsResponse,
    AdminFunnelResponse,
    AdminPlatformTrendPoint,
    AdminReportPreviewResponse,
    DepartmentMetricItem,
    FunnelStageMetric,
    ReportTypeLiteral,
)
from app.services.admin_dashboard_service import (
    _count_ai_conversation_assistant_messages,
    _day_buckets,
    _find_all,
    _iso_str,
    _month_buckets,
    _norm_app_status,
    _period_key,
    _range_to_months_or_days,
    _to_utc_dt,
    _utc_now,
)
from app.services.admin_users_service import _write_admin_audit


def _safe_pct(num: int, den: int) -> Optional[float]:
    if den <= 0:
        return None
    return round((num / den) * 100.0, 1)


async def get_admin_analytics_overview(db: AsyncIOMotorDatabase, range_str: str = "6m") -> AdminAnalyticsOverviewResponse:
    users = await _find_all(getattr(db, "users", None), {}, {"role": 1})
    resumes = await _find_all(getattr(db, "resumes", None), {}, {"processing_status": 1, "phase2_status": 1, "latest_ats_score": 1})
    apps = await _find_all(getattr(db, "applications", None), {}, {"status": 1})
    offers = await _find_all(getattr(db, "placement_offers", None), {}, {"_id": 1})
    ai_logs = await _find_all(getattr(db, "ai_request_logs", None), {}, {"status": 1})

    students_count = sum(1 for u in users if str(u.get("role") or "student").lower() == "student")
    completed_resumes = sum(
        1 for r in resumes
        if str(r.get("processing_status") or "").lower() in ("completed", "reviewed")
        or str(r.get("phase2_status") or "").lower() == "completed"
    )
    ats_scores = [float(r["latest_ats_score"]) for r in resumes if isinstance(r.get("latest_ats_score"), (int, float))]
    selected_apps = sum(1 for a in apps if _norm_app_status(a.get("status")) == "Selected")

    if ai_logs:
        ai_ok = sum(1 for l in ai_logs if str(l.get("status") or "").lower() == "success")
        ai_pct = _safe_pct(ai_ok, len(ai_logs))
    else:
        conv_total, _ = await _count_ai_conversation_assistant_messages(db)
        ai_pct = 100.0 if conv_total > 0 else None

    return AdminAnalyticsOverviewResponse(
        range=range_str,
        total_users=len(users),
        total_students=students_count,
        total_resumes=len(resumes),
        total_applications=len(apps),
        total_placement_offers=len(offers),
        placement_conversion_pct=_safe_pct(selected_apps, len(apps)),
        resume_completion_pct=_safe_pct(completed_resumes, len(resumes)),
        avg_ats_score=round(sum(ats_scores) / len(ats_scores), 1) if ats_scores else None,
        ai_success_rate_pct=ai_pct,
    )


async def get_admin_analytics_trends(db: AsyncIOMotorDatabase, range_str: str = "6m") -> AdminAnalyticsTrendsResponse:
    norm_range, count, is_daily = _range_to_months_or_days(range_str)
    buckets = _day_buckets(count) if is_daily else _month_buckets(count)
    bset = {k for k, _ in buckets}

    tmap: Dict[str, Dict[str, int]] = defaultdict(lambda: {"users": 0, "resumes": 0, "applications": 0, "drives": 0, "ai_requests": 0})

    for u in await _find_all(getattr(db, "users", None), {}, {"created_at": 1}):
        dt = _to_utc_dt(u.get("created_at"))
        if dt and (pk := _period_key(dt, is_daily)) in bset:
            tmap[pk]["users"] += 1

    for r in await _find_all(getattr(db, "resumes", None), {}, {"created_at": 1}):
        dt = _to_utc_dt(r.get("created_at"))
        if dt and (pk := _period_key(dt, is_daily)) in bset:
            tmap[pk]["resumes"] += 1

    for a in await _find_all(getattr(db, "applications", None), {}, {"applied_at": 1, "created_at": 1}):
        dt = _to_utc_dt(a.get("applied_at") or a.get("created_at"))
        if dt and (pk := _period_key(dt, is_daily)) in bset:
            tmap[pk]["applications"] += 1

    for d in await _find_all(getattr(db, "placement_drives", None), {}, {"created_at": 1}):
        dt = _to_utc_dt(d.get("created_at"))
        if dt and (pk := _period_key(dt, is_daily)) in bset:
            tmap[pk]["drives"] += 1

    ai_logs = await _find_all(getattr(db, "ai_request_logs", None), {}, {"created_at": 1})
    if ai_logs:
        for l in ai_logs:
            dt = _to_utc_dt(l.get("created_at"))
            if dt and (pk := _period_key(dt, is_daily)) in bset:
                tmap[pk]["ai_requests"] += 1
    else:
        for c in await _find_all(getattr(db, "ai_conversations", None), {}, {"messages": 1, "updated_at": 1}):
            for m in c.get("messages") or []:
                if m.get("role") != "assistant":
                    continue
                dt = _to_utc_dt(m.get("created_at") or c.get("updated_at"))
                if dt and (pk := _period_key(dt, is_daily)) in bset:
                    tmap[pk]["ai_requests"] += 1

    return AdminAnalyticsTrendsResponse(
        range=norm_range,
        series=[
            AdminPlatformTrendPoint(
                period=k,
                label=lbl,
                users=tmap[k]["users"],
                resumes=tmap[k]["resumes"],
                applications=tmap[k]["applications"],
                drives=tmap[k]["drives"],
                ai_requests=tmap[k]["ai_requests"],
            )
            for k, lbl in buckets
        ],
    )


async def get_admin_department_analytics(db: AsyncIOMotorDatabase) -> AdminDepartmentAnalyticsResponse:
    users = await _find_all(getattr(db, "users", None), {"role": "student"}, {"_id": 1, "department": 1})
    profiles = await _find_all(getattr(db, "user_profiles", None), {}, {"user_id": 1, "department": 1, "program": 1})
    prof_map = {str(p.get("user_id") or ""): p for p in profiles}

    user_dept: Dict[str, str] = {}
    depts: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"students": 0, "resumes": 0, "applications": 0, "offers": 0, "ats": []})

    for u in users:
        uid = str(u.get("_id") or "")
        prof = prof_map.get(uid) or {}
        dname = str(prof.get("department") or prof.get("program") or u.get("department") or "Unspecified").strip() or "Unspecified"
        user_dept[uid] = dname
        depts[dname]["students"] += 1

    for r in await _find_all(getattr(db, "resumes", None), {}, {"user_id": 1, "latest_ats_score": 1}):
        dname = user_dept.get(str(r.get("user_id") or ""))
        if not dname:
            continue
        depts[dname]["resumes"] += 1
        if isinstance(r.get("latest_ats_score"), (int, float)):
            depts[dname]["ats"].append(float(r["latest_ats_score"]))

    for a in await _find_all(getattr(db, "applications", None), {}, {"user_id": 1}):
        dname = user_dept.get(str(a.get("user_id") or ""))
        if dname:
            depts[dname]["applications"] += 1

    for o in await _find_all(getattr(db, "placement_offers", None), {}, {"student_id": 1}):
        dname = user_dept.get(str(o.get("student_id") or ""))
        if dname:
            depts[dname]["offers"] += 1

    items = [
        DepartmentMetricItem(
            department=dname,
            students=v["students"],
            resumes=v["resumes"],
            applications=v["applications"],
            offers=v["offers"],
            avg_ats_score=round(sum(v["ats"]) / len(v["ats"]), 1) if v["ats"] else None,
        )
        for dname, v in sorted(depts.items(), key=lambda x: -x[1]["students"])
    ]
    return AdminDepartmentAnalyticsResponse(items=items)


async def get_admin_funnel(db: AsyncIOMotorDatabase) -> AdminFunnelResponse:
    students = await _find_all(getattr(db, "users", None), {"role": "student"}, {"_id": 1})
    total_students = len(students)
    student_ids = {str(s.get("_id") or "") for s in students}

    resumes = await _find_all(getattr(db, "resumes", None), {}, {"user_id": 1})
    with_resume = {str(r.get("user_id") or "") for r in resumes} & student_ids

    apps = await _find_all(getattr(db, "applications", None), {}, {"user_id": 1, "status": 1})
    applied_u: Set[str] = set()
    shortlisted_u: Set[str] = set()
    interview_u: Set[str] = set()
    selected_u: Set[str] = set()
    for a in apps:
        uid = str(a.get("user_id") or "")
        st = _norm_app_status(a.get("status"))
        if uid in student_ids:
            applied_u.add(uid)
            if st in ("Shortlisted", "Interview Scheduled", "Selected"):
                shortlisted_u.add(uid)
            if st in ("Interview Scheduled", "Selected"):
                interview_u.add(uid)
            if st == "Selected":
                selected_u.add(uid)

    for o in await _find_all(getattr(db, "placement_offers", None), {}, {"student_id": 1}):
        uid = str(o.get("student_id") or "")
        if uid in student_ids:
            selected_u.add(uid)

    raw_stages = [
        ("Registered Students", total_students),
        ("With Resume", len(with_resume)),
        ("Applied to Roles", len(applied_u)),
        ("Shortlisted", len(shortlisted_u)),
        ("Interview Stage", len(interview_u)),
        ("Selected / Offered", len(selected_u)),
    ]
    return AdminFunnelResponse(
        stages=[
            FunnelStageMetric(stage=label, count=cnt, pct_of_students=_safe_pct(cnt, total_students))
            for label, cnt in raw_stages
        ]
    )


async def _build_report_table(db: AsyncIOMotorDatabase, report_type: ReportTypeLiteral) -> Tuple[str, List[str], List[List[Any]]]:
    if report_type == "users":
        profiles = await _find_all(getattr(db, "user_profiles", None), {}, {"user_id": 1, "department": 1, "program": 1, "academic_year": 1})
        pmap = {str(p.get("user_id") or ""): p for p in profiles}
        users = await _find_all(getattr(db, "users", None), {}, {"hashed_password": 0})
        cols = ["Full Name", "Email", "Role", "Department", "College", "Status", "Verified", "Registered"]
        rows = []
        for u in users:
            p = pmap.get(str(u.get("_id") or "")) or {}
            rows.append([
                str(u.get("full_name") or ""),
                str(u.get("email") or ""),
                str(u.get("role") or "student"),
                str(p.get("department") or p.get("program") or ""),
                str(u.get("college_name") or ""),
                str(u.get("account_status") or ("active" if u.get("is_active", True) else "inactive")),
                "Yes" if u.get("is_verified") else "No",
                _iso_str(u.get("created_at"))[:10],
            ])
        return "Platform Users Report", cols, rows

    if report_type == "resumes":
        umap = {str(u.get("_id") or ""): str(u.get("full_name") or u.get("email") or "Student") for u in await _find_all(getattr(db, "users", None), {}, {"full_name": 1, "email": 1})}
        resumes = await _find_all(getattr(db, "resumes", None))
        cols = ["Student", "Title", "Source", "Status", "ATS Score", "Uploaded"]
        rows = [
            [
                umap.get(str(r.get("user_id") or ""), "Student"),
                str(r.get("title") or "Resume"),
                str(r.get("source_type") or ""),
                str(r.get("processing_status") or "pending"),
                r.get("latest_ats_score") if isinstance(r.get("latest_ats_score"), (int, float)) else "—",
                _iso_str(r.get("created_at"))[:10],
            ]
            for r in resumes
        ]
        return "Resume Processing Report", cols, rows

    if report_type == "applications":
        umap = {str(u.get("_id") or ""): str(u.get("full_name") or u.get("email") or "Student") for u in await _find_all(getattr(db, "users", None), {}, {"full_name": 1, "email": 1})}
        apps = await _find_all(getattr(db, "applications", None))
        cols = ["Student", "Company", "Role Title", "Status", "Applied Date"]
        rows = [
            [
                umap.get(str(a.get("user_id") or ""), "Student"),
                str(a.get("company_name") or ""),
                str(a.get("job_title") or ""),
                _norm_app_status(a.get("status")),
                _iso_str(a.get("applied_at") or a.get("created_at"))[:10],
            ]
            for a in apps
        ]
        return "Student Applications Report", cols, rows

    if report_type == "placements":
        drives = await _find_all(getattr(db, "placement_drives", None))
        cols = ["Drive Title", "Company", "College", "Academic Year", "Status", "Drive Date"]
        rows = [
            [
                str(d.get("title") or ""),
                str(d.get("company_name") or ""),
                str(d.get("college_name") or ""),
                str(d.get("academic_year") or ""),
                str(d.get("status") or ""),
                _iso_str(d.get("drive_date") or d.get("created_at"))[:10],
            ]
            for d in drives
        ]
        return "Placement Drives Report", cols, rows

    # ai_usage
    logs = await _find_all(getattr(db, "ai_request_logs", None))
    cols = ["Timestamp", "Provider", "Model", "Status", "Latency (ms)", "Fallback Used"]
    rows = [
        [
            _iso_str(l.get("created_at"))[:19].replace("T", " "),
            str(l.get("provider") or "none"),
            str(l.get("model") or "—"),
            str(l.get("status") or ""),
            l.get("latency_ms") if l.get("latency_ms") else "—",
            "Yes" if l.get("fallback_used") else "No",
        ]
        for l in logs
    ]
    return "AI Gateway Usage Report", cols, rows


async def get_admin_report_preview(db: AsyncIOMotorDatabase, report_type: ReportTypeLiteral) -> AdminReportPreviewResponse:
    title, cols, rows = await _build_report_table(db, report_type)
    return AdminReportPreviewResponse(
        report_type=report_type,
        title=title,
        columns=cols,
        rows=rows[:50],
        total_rows=len(rows),
        generated_at=_utc_now().isoformat(),
    )


async def export_admin_report_bytes(
    db: AsyncIOMotorDatabase,
    report_type: ReportTypeLiteral,
    export_format: str,
    actor: dict,
) -> Tuple[bytes, str, str]:
    title, cols, rows = await _build_report_table(db, report_type)
    stamp = _utc_now().strftime("%Y%m%d")

    await _write_admin_audit(
        db,
        actor=actor,
        action="report_exported",
        target_type="report",
        target_id=report_type,
        summary=f"Exported {title} as {export_format.upper()} ({len(rows)} rows).",
        metadata={"format": export_format, "rows": len(rows)},
    )

    if export_format.lower() == "xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = title[:31]
        header_fill = PatternFill(start_color="EA580C", end_color="EA580C", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        ws.append(cols)
        for col_idx in range(1, len(cols) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
        for row in rows:
            ws.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"bimba_{report_type}_report_{stamp}.xlsx",
        )

    buf_txt = io.StringIO()
    writer = csv.writer(buf_txt)
    writer.writerow(cols)
    for row in rows:
        writer.writerow(row)
    return (
        buf_txt.getvalue().encode("utf-8"),
        "text/csv; charset=utf-8",
        f"bimba_{report_type}_report_{stamp}.csv",
    )
