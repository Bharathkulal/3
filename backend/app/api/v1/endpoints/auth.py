"""
app/api/v1/endpoints/auth.py
----------------------------
Authentication endpoints:
  POST /api/v1/auth/register  — create a new user account
  POST /api/v1/auth/login     — login and receive a JWT
  GET  /api/v1/auth/me        — get the current authenticated user
"""
import logging
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import settings
from app.core.security import hash_password, verify_password, create_access_token, decode_access_token
from app.db.mongodb import get_database
from app.schemas.auth import RegisterRequest, LoginRequest, TokenResponse, UserResponse
from app.services.activity_logger import log_activity
from app.services.admin_settings_service import load_effective_settings_dict, validate_password_against_policy

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])
bearer_scheme = HTTPBearer()

TEST_ACCOUNT_USERNAME = "bca25008"
TEST_ACCOUNT_EMAIL = "bca25008@bimba.test"
TEST_ACCOUNT_PASSWORD = "29-05-2007"
TEST_ACCOUNT_FULL_NAME = "BCA25008 Test Student"

TEST_OFFICER_USERNAME = "tpo_bbhegde"
TEST_OFFICER_EMAIL = "tpo@bbhegde.edu"
TEST_OFFICER_PASSWORD = "Tpo@2026"
TEST_OFFICER_FULL_NAME = "Placement Officer"
TEST_OFFICER_COLLEGE_ID = "bbhegde-kundapura"
TEST_OFFICER_COLLEGE_NAME = "Dr. B. B. Hegde First Grade College, Kundapura"


async def ensure_test_user_account(db: AsyncIOMotorDatabase) -> None:
    """
    Idempotently ensure the configured testing login account (`bca25008`)
    exists in MongoDB without resetting or modifying existing user data.
    """
    existing = await db.users.find_one({"username": TEST_ACCOUNT_USERNAME})
    if not existing:
        existing = await db.users.find_one({"email": TEST_ACCOUNT_EMAIL})
    if existing:
        return

    now = datetime.now(timezone.utc)
    user_doc = {
        "full_name": TEST_ACCOUNT_FULL_NAME,
        "username": TEST_ACCOUNT_USERNAME,
        "email": TEST_ACCOUNT_EMAIL,
        "hashed_password": hash_password(TEST_ACCOUNT_PASSWORD),
        "role": "student",
        "is_active": True,
        "is_test_account": True,
        "created_at": now,
        "updated_at": now,
    }
    res = await db.users.insert_one(user_doc)
    user_id = str(res.inserted_id)

    if not await db.user_profiles.find_one({"user_id": user_id}):
        await db.user_profiles.insert_one({
            "user_id": user_id,
            "headline": "BCA Student",
            "college": "Dr. B. B. Hegde First Grade College, Kundapura",
            "program": "BCA",
            "bio": "",
            "skills": [],
            "education": [],
            "experience": [],
            "created_at": now,
            "updated_at": now,
        })
    logger.info("✅ Seeded testing login account: username='%s'", TEST_ACCOUNT_USERNAME)


async def ensure_test_placement_officer_account(db: AsyncIOMotorDatabase) -> None:
    """
    Idempotently ensure an authorized testing Placement Officer account exists
    for `Dr. B. B. Hegde First Grade College, Kundapura`, scoped cleanly to `bbhegde-kundapura`.
    """
    existing = await db.users.find_one({"username": TEST_OFFICER_USERNAME})
    if not existing:
        existing = await db.users.find_one({"email": TEST_OFFICER_EMAIL})
    if existing:
        return

    now = datetime.now(timezone.utc)
    officer_doc = {
        "full_name": TEST_OFFICER_FULL_NAME,
        "username": TEST_OFFICER_USERNAME,
        "email": TEST_OFFICER_EMAIL,
        "hashed_password": hash_password(TEST_OFFICER_PASSWORD),
        "role": "placement_officer",
        "college_id": TEST_OFFICER_COLLEGE_ID,
        "college_name": TEST_OFFICER_COLLEGE_NAME,
        "is_active": True,
        "is_test_account": True,
        "created_at": now,
        "updated_at": now,
    }
    res = await db.users.insert_one(officer_doc)
    officer_id = str(res.inserted_id)

    if not await db.user_profiles.find_one({"user_id": officer_id}):
        await db.user_profiles.insert_one({
            "user_id": officer_id,
            "designation": "Training & Placement Officer",
            "college": TEST_OFFICER_COLLEGE_NAME,
            "college_id": TEST_OFFICER_COLLEGE_ID,
            "bio": "",
            "skills": [],
            "education": [],
            "experience": [],
            "created_at": now,
            "updated_at": now,
        })
    logger.info("✅ Seeded testing placement officer account: username='%s'", TEST_OFFICER_USERNAME)

_AUTH_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def _enforce_auth_rate_limit(request: Request) -> None:
    """Sliding-window 60s rate limit per client IP on login/register to resist brute force."""
    limit = max(5, int(getattr(settings, "AUTH_RATE_LIMIT_PER_MIN", 60) or 60))
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _AUTH_RATE_BUCKETS[client_ip]
    while bucket and (now - bucket[0]) > 60.0:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please wait a minute and try again.",
        )
    bucket.append(now)


# ── Dependency: get current authenticated user ─────────────────────────────────

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict:
    """Validate the Bearer JWT and return the user document."""
    token = credentials.credentials
    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token payload invalid.")

    try:
        oid = ObjectId(user_id)
    except (InvalidId, Exception):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await db.users.find_one({"_id": oid})
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    if not user.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    jti = payload.get("jti")
    sess_col = getattr(db, "user_sessions", None)
    if jti and sess_col is not None:
        sess = await sess_col.find_one({"jti": str(jti)})
        if sess and sess.get("revoked", False):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has been revoked. Please sign in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )
    user["_active_jti"] = str(jti) if jti else None
    return user


async def _create_tracked_session(
    db: AsyncIOMotorDatabase,
    *,
    user: dict,
    request: Request,
    expire_minutes: int,
) -> tuple[str, int]:
    jti = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=expire_minutes)
    sess_col = getattr(db, "user_sessions", None)
    if sess_col is not None:
        try:
            await sess_col.insert_one({
                "jti": jti,
                "user_id": str(user["_id"]),
                "user_name": str(user.get("full_name") or user.get("email") or ""),
                "user_email": str(user.get("email") or ""),
                "user_role": str(user.get("role") or "student"),
                "ip_address": request.client.host if request.client else "",
                "user_agent": (request.headers.get("user-agent") or "")[:200],
                "created_at": now,
                "expires_at": expires_at,
                "revoked": False,
            })
        except Exception as exc:
            logger.debug("Session record insert skipped (non-fatal): %s", exc)
    token = create_access_token(
        data={"sub": str(user["_id"]), "jti": jti},
        expires_delta=timedelta(minutes=expire_minutes),
    )
    return token, expire_minutes * 60


async def get_current_placement_officer(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Authorize ONLY users with `placement_officer` role and a bound college."""
    if current_user.get("role") != "placement_officer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Placement Officer role required.",
        )
    college_id = str(current_user.get("college_id") or "").strip()
    college_name = str(current_user.get("college_name") or "").strip()
    if not college_id and not college_name:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Placement Officer account is not linked to an authorized college.",
        )
    return current_user


async def get_current_admin(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Authorize ONLY platform administrators (`role == 'admin'`) or placement officers
    explicitly granted platform admin access (`is_platform_admin == True`).
    """
    role = str(current_user.get("role") or "").strip().lower()
    is_platform_admin = bool(current_user.get("is_platform_admin", False))
    if role == "admin" or (role == "placement_officer" and is_platform_admin):
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied. Administrator authorization required.",
    )


# ── POST /register ─────────────────────────────────────────────────────────────

@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Register a new user. Returns a JWT on success."""
    _enforce_auth_rate_limit(request)

    eff_cfg = await load_effective_settings_dict(db)
    if not eff_cfg["platform"].get("student_registration_enabled", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="New student registrations are currently disabled by the administrator.",
        )
    pw_error = validate_password_against_policy(payload.password, eff_cfg["security"])
    if pw_error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=pw_error)

    # Check if email already exists
    existing = await db.users.find_one({"email": payload.email.lower()})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    now = datetime.now(timezone.utc)
    user_doc = {
        "full_name": payload.full_name.strip(),
        "email": payload.email.lower(),
        "hashed_password": hash_password(payload.password),
        "role": "student",
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }
    if payload.username and payload.username.strip():
        clean_uname = payload.username.strip().lower()
        if await db.users.find_one({"username": clean_uname}):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This username is already taken.",
            )
        user_doc["username"] = clean_uname

    result = await db.users.insert_one(user_doc)
    user_id = str(result.inserted_id)

    # Also create an empty user profile document
    await db.user_profiles.insert_one({
        "user_id": user_id,
        "bio": "",
        "skills": [],
        "experience_years": 0,
        "education": [],
        "avatar_url": "",
        "created_at": now,
        "updated_at": now,
    })

    user_doc["_id"] = result.inserted_id
    expire_mins = int(eff_cfg["security"].get("token_expire_minutes") or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token, expires_in = await _create_tracked_session(
        db, user=user_doc, request=request, expire_minutes=expire_mins
    )
    await log_activity(
        db,
        action="user_registered",
        module="auth",
        description=f"New student account registered: {payload.email.lower()}.",
        status="success",
        user=user_doc,
        ip_address=request.client.host if request.client else "",
    )
    logger.info("✅ New user registered: %s", payload.email)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
    )


# ── POST /login ────────────────────────────────────────────────────────────────

@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Login with email or username and password. Returns a JWT on success."""
    _enforce_auth_rate_limit(request)

    identifier = (payload.username or payload.email or "").strip().lower()
    if identifier in (TEST_ACCOUNT_USERNAME, TEST_ACCOUNT_EMAIL):
        await ensure_test_user_account(db)
    elif identifier in (TEST_OFFICER_USERNAME, TEST_OFFICER_EMAIL):
        await ensure_test_placement_officer_account(db)

    user = await db.users.find_one({"email": identifier})
    if not user:
        user = await db.users.find_one({"username": identifier})

    eff_cfg = await load_effective_settings_dict(db)
    sec_cfg = eff_cfg["security"]
    max_attempts = int(sec_cfg.get("max_failed_login_attempts") or 5)
    lockout_mins = int(sec_cfg.get("lockout_minutes") or 15)
    login_col = getattr(db, "placement_login_activity", None)
    if login_col is not None and max_attempts > 0 and lockout_mins > 0:
        since_lock = datetime.now(timezone.utc) - timedelta(minutes=lockout_mins)
        try:
            recent_fails = 0
            async for doc in login_col.find({"identifier": identifier, "status": "failed"}):
                cdt = doc.get("created_at")
                if isinstance(cdt, datetime):
                    cdt_utc = cdt.astimezone(timezone.utc) if cdt.tzinfo else cdt.replace(tzinfo=timezone.utc)
                    if cdt_utc >= since_lock:
                        recent_fails += 1
            if recent_fails >= max_attempts:
                await log_activity(
                    db,
                    action="account_locked",
                    module="security",
                    description=f"Login blocked due to {recent_fails} failed attempts in {lockout_mins}m for {identifier}.",
                    status="failed",
                    user=user,
                    user_email=identifier,
                    ip_address=request.client.host if request.client else "",
                )
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Account temporarily locked after repeated failed attempts. Try again in {lockout_mins} minute(s).",
                )
        except HTTPException:
            raise
        except Exception:
            pass

    if not user or not verify_password(payload.password, user["hashed_password"]):
        try:
            from app.services.placement_settings_service import record_login_activity

            client_ip = request.client.host if request.client else ""
            await record_login_activity(
                db,
                college_id=str((user or {}).get("college_id") or ""),
                identifier=identifier,
                user=user,
                status_str="failed",
                reason="Incorrect credentials",
                ip_address=client_ip,
            )
            await log_activity(
                db,
                action="login_failed",
                module="auth",
                description=f"Failed login attempt for {identifier}.",
                status="failed",
                user=user,
                user_email=identifier,
                ip_address=client_ip,
            )
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    expire_mins = int(sec_cfg.get("token_expire_minutes") or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token, expires_in = await _create_tracked_session(
        db, user=user, request=request, expire_minutes=expire_mins
    )
    try:
        from app.services.placement_settings_service import record_login_activity

        client_ip = request.client.host if request.client else ""
        await record_login_activity(
            db,
            college_id=str(user.get("college_id") or ""),
            identifier=identifier,
            user=user,
            status_str="success",
            reason="Authenticated",
            ip_address=client_ip,
        )
        await log_activity(
            db,
            action="login_success",
            module="auth",
            description="User signed in successfully.",
            status="success",
            user=user,
            ip_address=client_ip,
        )
    except Exception:
        pass
    logger.info("✅ User logged in: %s", identifier)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
    )


# ── POST /logout ───────────────────────────────────────────────────────────────

@router.post("/logout")
async def logout(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Revoke the current tracked JWT session (if present) and log the logout event."""
    jti = current_user.get("_active_jti")
    sess_col = getattr(db, "user_sessions", None)
    if jti and sess_col is not None:
        try:
            await sess_col.update_one(
                {"jti": str(jti)},
                {"$set": {"revoked": True, "revoked_at": datetime.now(timezone.utc)}},
            )
        except Exception:
            pass
    await log_activity(
        db,
        action="logout",
        module="auth",
        description="User signed out.",
        status="success",
        user=current_user,
        ip_address=request.client.host if request.client else "",
    )
    return {"logged_out": True}


# ── GET /me ────────────────────────────────────────────────────────────────────

@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    """Return the currently authenticated user's profile."""
    created_at = current_user.get("created_at")
    return UserResponse(
        id=str(current_user["_id"]),
        full_name=current_user["full_name"],
        email=current_user["email"],
        username=current_user.get("username"),
        role=current_user.get("role", "student"),
        is_platform_admin=bool(current_user.get("is_platform_admin", False)),
        college_id=current_user.get("college_id"),
        college_name=current_user.get("college_name"),
        is_active=current_user.get("is_active", True),
        created_at=created_at.isoformat() if hasattr(created_at, "isoformat") else str(created_at or ""),
    )
