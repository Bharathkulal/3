"""
app/db/indexes.py
-----------------
Creates all required MongoDB indexes for the bimba_ai database.
Called once at startup AFTER the Atlas connection is established.

Safe to call repeatedly — MongoDB ignores existing identical indexes.
"""
import logging
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING, TEXT
from pymongo.errors import OperationFailure

logger = logging.getLogger(__name__)


async def _safe_create_index(collection, keys, **kwargs):
    try:
        await collection.create_index(keys, **kwargs)
    except OperationFailure as exc:
        if exc.code in (85, 86):
            logger.info("Index already exists on %s with another name/options (%s); preserving existing index.", collection.name, kwargs.get("name"))
        else:
            raise


async def _drop_legacy_non_sparse_id_index(collection) -> None:
    """
    Drop legacy non-sparse unique `id_1` indexes from Bimba 1.0 collections
    that collide on `{ id: null }` when Bimba 2.0 inserts ObjectId-keyed documents.
    """
    if not hasattr(collection, "index_information"):
        return
    try:
        info = await collection.index_information()
    except Exception as exc:
        logger.debug("Could not inspect indexes on %s: %s", collection.name, exc)
        return

    id_idx = info.get("id_1")
    if (
        isinstance(id_idx, dict)
        and id_idx.get("unique")
        and id_idx.get("key") == [("id", 1)]
        and not id_idx.get("sparse")
        and not id_idx.get("partialFilterExpression")
    ):
        logger.warning(
            "Dropping legacy non-sparse unique index 'id_1' on %s to prevent {id: null} DuplicateKeyError.",
            collection.name,
        )
        await collection.drop_index("id_1")


async def create_indexes(db: AsyncIOMotorDatabase) -> None:
    """Create all collection indexes. Called from FastAPI lifespan."""

    logger.info("📑 Creating database indexes...")

    for legacy_coll in (
        db.resumes,
        db.users,
        db.user_profiles,
        db.ats_analysis,
        db.skill_gaps,
        db.applications,
        db.saved_jobs,
        db.generated_documents,
    ):
        await _drop_legacy_non_sparse_id_index(legacy_coll)

    # ── users ────────────────────────────────────────────────────────
    await _safe_create_index(db.users, [("email", ASCENDING)], unique=True, name="idx_users_email_unique")
    await _safe_create_index(db.users, [("username", ASCENDING)], name="idx_users_username")
    await _safe_create_index(db.users, [("created_at", ASCENDING)], name="idx_users_created_at")

    # ── resumes ──────────────────────────────────────────────────────
    await _safe_create_index(db.resumes, [("user_id", ASCENDING)], name="idx_resumes_user_id")
    await _safe_create_index(
        db.resumes,
        [("user_id", ASCENDING), ("updated_at", DESCENDING)],
        name="idx_resumes_user_updated"
    )
    await _safe_create_index(
        db.resumes,
        [("user_id", ASCENDING), ("content_hash", ASCENDING)],
        name="idx_resumes_user_content_hash"
    )

    # ── jobs ─────────────────────────────────────────────────────────
    await _safe_create_index(
        db.jobs,
        [("title", TEXT), ("skills_required", TEXT), ("description", TEXT)],
        name="idx_jobs_text_search"
    )
    await _safe_create_index(
        db.jobs,
        [("is_active", ASCENDING), ("posted_at", DESCENDING)],
        name="idx_jobs_active_posted"
    )
    await _safe_create_index(db.jobs, [("external_id", ASCENDING)], name="idx_jobs_external_id")
    await _safe_create_index(
        db.jobs,
        [("is_active", ASCENDING), ("job_type", ASCENDING), ("work_mode", ASCENDING)],
        name="idx_jobs_work_mode_type",
    )
    await _safe_create_index(db.jobs, [("company_id", ASCENDING)], name="idx_jobs_company_id")

    # ── companies ────────────────────────────────────────────────────
    await _safe_create_index(db.companies, [("name", ASCENDING)], name="idx_companies_name")

    # ── applications ─────────────────────────────────────────────────
    await _safe_create_index(
        db.applications,
        [("user_id", ASCENDING), ("job_id", ASCENDING)],
        name="idx_applications_user_job"
    )
    await _safe_create_index(
        db.applications,
        [("user_id", ASCENDING), ("applied_at", DESCENDING)],
        name="idx_applications_user_applied_at",
    )
    await _safe_create_index(db.applications, [("status", ASCENDING)], name="idx_applications_status")
    await _safe_create_index(db.applications, [("applied_at", DESCENDING)], name="idx_applications_applied_at")

    # ── user_profiles ────────────────────────────────────────────────
    await _safe_create_index(
        db.user_profiles,
        [("user_id", ASCENDING)], unique=True, name="idx_profiles_user_id_unique"
    )

    # ── ats_analysis ─────────────────────────────────────────────────
    await _safe_create_index(db.ats_analysis, [("user_id", ASCENDING)], name="idx_ats_user_id")
    await _safe_create_index(
        db.ats_analysis,
        [("user_id", ASCENDING), ("resume_id", ASCENDING)],
        name="idx_ats_user_resume"
    )
    await _safe_create_index(db.ats_analysis, [("created_at", DESCENDING)], name="idx_ats_created_at")

    # ── skill_gaps ───────────────────────────────────────────────────
    await _safe_create_index(db.skill_gaps, [("user_id", ASCENDING)], name="idx_skillgaps_user_id")
    await _safe_create_index(db.skill_gaps, [("created_at", DESCENDING)], name="idx_skillgaps_created_at")

    # ── notifications ────────────────────────────────────────────────
    await _safe_create_index(
        db.notifications,
        [("user_id", ASCENDING), ("is_read", ASCENDING)],
        name="idx_notifications_user_read"
    )
    await _safe_create_index(db.notifications, [("created_at", DESCENDING)], name="idx_notifications_created_at")

    # ── ai_conversations & saved_jobs ────────────────────────────────
    await _safe_create_index(
        db.ai_conversations,
        [("user_id", ASCENDING), ("updated_at", DESCENDING)],
        name="idx_ai_conv_user_updated"
    )
    await _safe_create_index(
        db.saved_jobs,
        [("user_id", ASCENDING), ("job_id", ASCENDING)],
        unique=True,
        name="idx_saved_jobs_user_job"
    )

    # ── generated_documents (Phase 5) ────────────────────────────────
    await _safe_create_index(
        db.generated_documents,
        [("user_id", ASCENDING), ("resume_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_gendocs_user_resume_created"
    )

    # ── Placement Officer Portal Collections ──────────────────────────
    await _safe_create_index(db.users, [("role", ASCENDING), ("college_id", ASCENDING)], name="idx_users_role_college")
    await _safe_create_index(db.user_profiles, [("college_id", ASCENDING), ("program", ASCENDING)], name="idx_profiles_college_program")
    await _safe_create_index(
        db.placement_drives,
        [("college_id", ASCENDING), ("academic_year", ASCENDING), ("drive_date", ASCENDING)],
        name="idx_drives_college_year_date",
    )
    await _safe_create_index(
        db.placement_drive_registrations,
        [("drive_id", ASCENDING), ("student_id", ASCENDING)],
        unique=True,
        name="idx_drive_regs_drive_student_unique",
    )
    await _safe_create_index(
        db.placement_drive_registrations,
        [("college_id", ASCENDING), ("drive_id", ASCENDING)],
        name="idx_drive_regs_college_drive",
    )
    await _safe_create_index(
        db.placement_offers,
        [("college_id", ASCENDING), ("academic_year", ASCENDING), ("student_id", ASCENDING)],
        name="idx_offers_college_year_student",
    )
    await _safe_create_index(
        db.placement_activities,
        [("college_id", ASCENDING), ("academic_year", ASCENDING), ("created_at", DESCENDING)],
        name="idx_activities_college_year_created",
    )
    await _safe_create_index(
        db.placement_interviews,
        [("college_id", ASCENDING), ("interview_date", ASCENDING), ("start_time", ASCENDING)],
        name="idx_interviews_college_date_time",
    )
    await _safe_create_index(
        db.placement_interview_participants,
        [("interview_id", ASCENDING), ("student_id", ASCENDING)],
        unique=True,
        name="idx_interview_parts_unique",
    )
    await _safe_create_index(
        db.placement_interview_participants,
        [("college_id", ASCENDING), ("student_id", ASCENDING)],
        name="idx_interview_parts_college_student",
    )
    await _safe_create_index(
        db.placement_interview_evaluations,
        [("interview_id", ASCENDING), ("student_id", ASCENDING)],
        name="idx_interview_evals_interview_student",
    )
    await _safe_create_index(
        db.placement_announcements,
        [("college_id", ASCENDING), ("status", ASCENDING), ("is_pinned", DESCENDING)],
        name="idx_announcements_college_status_pin",
    )
    await _safe_create_index(
        db.announcement_engagements,
        [("announcement_id", ASCENDING), ("student_id", ASCENDING)],
        unique=True,
        name="idx_ann_engagements_unique",
    )
    await _safe_create_index(
        db.announcement_engagements,
        [("college_id", ASCENDING), ("announcement_id", ASCENDING)],
        name="idx_ann_engagements_college_ann",
    )
    await _safe_create_index(
        db.placement_roles,
        [("college_id", ASCENDING), ("role_key", ASCENDING)],
        unique=True,
        name="idx_roles_college_key",
    )
    await _safe_create_index(
        db.placement_departments,
        [("college_id", ASCENDING), ("code", ASCENDING)],
        unique=True,
        name="idx_depts_college_code",
    )
    await _safe_create_index(
        db.placement_academic_years,
        [("college_id", ASCENDING), ("year_label", ASCENDING)],
        unique=True,
        name="idx_ac_years_college_label",
    )
    await _safe_create_index(
        db.placement_audit_logs,
        [("college_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_audit_college_created",
    )
    await _safe_create_index(
        db.placement_login_activity,
        [("college_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_login_act_college_created",
    )

    # ── AI Gateway Telemetry Logs (Admin Portal) ──────────────────────
    await _safe_create_index(
        db.ai_request_logs,
        [("created_at", DESCENDING)],
        name="idx_ai_req_logs_created",
    )
    await _safe_create_index(
        db.ai_request_logs,
        [("provider", ASCENDING), ("status", ASCENDING)],
        name="idx_ai_req_logs_provider_status",
    )

    # ── Admin Management Collections ──────────────────────────────────
    await _safe_create_index(
        db.admin_audit_logs,
        [("target_type", ASCENDING), ("target_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_admin_audit_target_created",
    )
    await _safe_create_index(
        db.admin_colleges,
        [("college_id", ASCENDING)],
        unique=True,
        name="idx_admin_colleges_id_unique",
    )
    await _safe_create_index(
        db.admin_ai_config,
        [("key", ASCENDING)],
        unique=True,
        name="idx_admin_ai_config_key_unique",
    )

    # ── Stage 4 System Control Collections ────────────────────────────
    await _safe_create_index(
        db.admin_activity_logs,
        [("created_at", DESCENDING)],
        name="idx_admin_act_logs_created",
    )
    await _safe_create_index(
        db.admin_activity_logs,
        [("module", ASCENDING), ("user_role", ASCENDING), ("status", ASCENDING)],
        name="idx_admin_act_logs_filter",
    )
    await _safe_create_index(
        db.admin_settings,
        [("key", ASCENDING)],
        unique=True,
        name="idx_admin_settings_key_unique",
    )
    await _safe_create_index(
        db.admin_settings_history,
        [("created_at", DESCENDING)],
        name="idx_admin_settings_hist_created",
    )
    await _safe_create_index(
        db.user_sessions,
        [("jti", ASCENDING)],
        unique=True,
        name="idx_user_sessions_jti_unique",
    )
    await _safe_create_index(
        db.user_sessions,
        [("user_id", ASCENDING), ("revoked", ASCENDING)],
        name="idx_user_sessions_user_revoked",
    )

    logger.info("✅ All database indexes created successfully.")
