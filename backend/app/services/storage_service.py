"""
app/services/storage_service.py
-------------------------------
Cloudinary file storage helper for BIMBA AI 2.0.
Safely initializes Cloudinary only when CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY,
and CLOUDINARY_API_SECRET are configured in backend/.env.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import cloudinary
import cloudinary.uploader

from app.core.config import settings

logger = logging.getLogger(__name__)


def is_cloudinary_configured() -> bool:
    cloud = (settings.CLOUDINARY_CLOUD_NAME or "").strip()
    key = (settings.CLOUDINARY_API_KEY or "").strip()
    secret = (settings.CLOUDINARY_API_SECRET or "").strip()
    if not cloud or not key or not secret:
        return False
    if any(v.lower().startswith("your-") for v in (cloud, key, secret)):
        return False
    return True


def configure_cloudinary() -> bool:
    if not is_cloudinary_configured():
        return False
    cloudinary.config(
        cloud_name=settings.CLOUDINARY_CLOUD_NAME.strip(),
        api_key=settings.CLOUDINARY_API_KEY.strip(),
        api_secret=settings.CLOUDINARY_API_SECRET.strip(),
        secure=True,
    )
    return True


def upload_resume_asset(
    file_bytes: bytes,
    filename: str,
    user_id: str,
    folder: str = "bimba_ai/resumes",
) -> Optional[Dict[str, Any]]:
    """
    Upload original resume file bytes to Cloudinary under a user-scoped folder.
    Returns metadata dict (`url`, `public_id`, `bytes`) or None if unconfigured/failed.
    """
    if not configure_cloudinary():
        return None
    try:
        res = cloudinary.uploader.upload(
            file_bytes,
            resource_type="raw",
            folder=f"{folder}/{user_id}",
            use_filename=True,
            unique_filename=True,
            filename_override=filename,
        )
        return {
            "url": res.get("secure_url") or res.get("url"),
            "public_id": res.get("public_id"),
            "bytes": res.get("bytes"),
        }
    except Exception as exc:
        logger.warning("Cloudinary upload failed (non-fatal): %s", exc)
        return None


def upload_company_logo_asset(
    file_bytes: bytes,
    filename: str,
    college_id: str,
) -> Optional[Dict[str, Any]]:
    """
    Upload validated company logo image bytes to Cloudinary under a college-scoped folder.
    Returns metadata dict (`url`, `public_id`, `bytes`) or None if unconfigured/failed.
    """
    if not configure_cloudinary():
        return None
    try:
        res = cloudinary.uploader.upload(
            file_bytes,
            resource_type="image",
            folder=f"bimba_ai/company_logos/{college_id}",
            use_filename=True,
            unique_filename=True,
            filename_override=filename,
        )
        return {
            "url": res.get("secure_url") or res.get("url"),
            "public_id": res.get("public_id"),
            "bytes": res.get("bytes"),
        }
    except Exception as exc:
        logger.warning("Cloudinary company logo upload failed (non-fatal): %s", exc)
        return None


def upload_announcement_attachment(
    file_bytes: bytes,
    filename: str,
    college_id: str,
    is_image: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Upload validated announcement attachment (PDF/DOCX/JPG/PNG) to Cloudinary
    under a college-scoped folder. Returns metadata dict or None when unavailable.
    """
    if not configure_cloudinary():
        return None
    try:
        res = cloudinary.uploader.upload(
            file_bytes,
            resource_type="image" if is_image else "raw",
            folder=f"bimba_ai/announcements/{college_id}",
            use_filename=True,
            unique_filename=True,
            filename_override=filename,
        )
        return {
            "url": res.get("secure_url") or res.get("url"),
            "public_id": res.get("public_id"),
            "bytes": res.get("bytes"),
        }
    except Exception as exc:
        logger.warning("Cloudinary announcement attachment upload failed (non-fatal): %s", exc)
        return None
