from datetime import datetime, timedelta, timezone
import secrets
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import auth_rate_limiter
from app.core.security import (
    get_password_hash,
    verify_password,
    create_access_token,
    create_refresh_token_raw,
    hash_token,
)
from app.db.session import get_db
from app.dependencies import get_current_active_user
from app.models.audit_log import AuditLog
from app.models.auth_tokens import OAuthStateToken, RefreshToken, PasswordResetToken
from app.models.user import User, UserRole, ADMIN_PORTAL_ROLES, TECHNICAL_PORTAL_ROLES
from app.schemas.auth import (
    Token,
    RefreshTokenRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    GoogleStatusResponse,
    GoogleAuthStartResponse,
    GoogleCallbackRequest,
    MFASetupResponse,
    MFACodeRequest,
    MFADisableRequest,
    MFAVerifyChallengeRequest,
)
from app.schemas.user import UserCreate, UserResponse, FarmerProfileUpdate, _validate_strong_password
from app.services.totp_service import (
    build_otpauth_uri,
    create_mfa_challenge_token,
    generate_totp_secret,
    verify_mfa_challenge_token,
    verify_totp_code,
)
from app.services.google_oauth_service import (
    build_authorization_url,
    exchange_code_for_tokens,
    generate_pkce_pair,
    is_google_oauth_configured,
    portal_redirect_for_role,
    validate_redirect_uri,
    verify_google_id_token,
)

router = APIRouter()

MAX_FAILED_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7


def _record_auth_audit(db: Session, user_id: int | None, action: str, details: str, ip: str | None = None) -> None:
    try:
        db.add(
            AuditLog(
                user_id=user_id,
                action=action,
                target_type="AUTH",
                target_id=str(user_id) if user_id else None,
                details=details,
                ip_address=ip,
            )
        )
        db.commit()
    except Exception:
        db.rollback()


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(auth_rate_limiter.check)],
)
def register_user(
    user_in: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    existing_user = db.query(User).filter(User.email == user_in.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )

    if user_in.mobile_number:
        existing_mobile = db.query(User).filter(User.mobile_number == user_in.mobile_number).first()
        if existing_mobile:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this mobile number already exists.",
            )

    hashed_pwd = get_password_hash(user_in.password)
    user = User(
        name=user_in.name,
        email=user_in.email,
        mobile_number=user_in.mobile_number,
        password_hash=hashed_pwd,
        preferred_language=user_in.preferred_language or "en",
        role=UserRole.FARMER,
        is_active=True,
        is_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    _record_auth_audit(
        db,
        user.id,
        "USER_REGISTERED",
        f"Farmer registered ({user.preferred_language})",
        request.client.host if request.client else None,
    )
    return user


@router.post(
    "/login",
    response_model=Token,
    dependencies=[Depends(auth_rate_limiter.check)],
)
async def login(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    email = None
    password = None
    totp_code = None

    content_type = request.headers.get("content-type", "")
    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        email = form.get("username") or form.get("email")
        password = form.get("password")
        totp_code = form.get("totp_code")
    else:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Malformed JSON request body.",
            )
        if not isinstance(body, dict):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid JSON payload; expected a JSON object.",
            )
        email = body.get("email") or body.get("username")
        password = body.get("password")
        totp_code = body.get("totp_code")

    if not email or not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email and password are required.",
        )

    user = db.query(User).filter(User.email == email).first()
    now = datetime.now(timezone.utc)
    client_ip = request.client.host if request.client else None

    if user and user.locked_until:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account temporarily locked due to repeated failed login attempts. Try again later.",
            )

    if not user or not verify_password(password, user.password_hash):
        if user:
            user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
            if user.failed_login_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
            db.add(user)
            db.commit()
            _record_auth_audit(db, user.id, "LOGIN_FAILED", "Invalid password attempt", client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account",
        )

    privileged_roles = ADMIN_PORTAL_ROLES | TECHNICAL_PORTAL_ROLES
    if user.mfa_enabled and user.mfa_secret:
        if not totp_code:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="MFA verification required. Provide your 6-digit authenticator code.",
            )
        if not verify_totp_code(user.mfa_secret, str(totp_code)):
            _record_auth_audit(db, user.id, "LOGIN_MFA_FAILED", "Invalid TOTP code", client_ip)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid MFA verification code.",
            )
    elif user.role in privileged_roles and (settings.PRIVILEGED_MFA_REQUIRED or user.mfa_enabled):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Privileged accounts require MFA enrollment before portal access.",
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.add(user)

    raw_refresh, refresh_digest = create_refresh_token_raw()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=refresh_digest,
            expires_at=now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
            revoked=False,
        )
    )
    db.commit()

    _record_auth_audit(db, user.id, "LOGIN_SUCCESS", f"Role={user.role.value}", client_ip)
    _set_refresh_cookie(response, raw_refresh)

    access_token = create_access_token(subject=user.id)
    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "role": user.role.value,
        "portal_redirect": portal_redirect_for_role(user.role),
    }


@router.post("/refresh", response_model=Token)
def refresh_access_token(
    request: Request,
    response: Response,
    payload: Optional[RefreshTokenRequest] = None,
    db: Session = Depends(get_db),
):
    raw_token = (payload.refresh_token if payload and payload.refresh_token else None) or request.cookies.get(
        "pikvaidya_refresh_token"
    )
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token.",
        )
    digest = hash_token(raw_token)
    rt = db.query(RefreshToken).filter(RefreshToken.token_hash == digest).first()
    now = datetime.now(timezone.utc)

    if not rt or rt.revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked refresh token.",
        )

    expires_at = rt.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        rt.revoked = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired.",
        )

    user = db.query(User).filter(User.id == rt.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive or unavailable.",
        )

    rt.revoked = True
    new_raw, new_digest = create_refresh_token_raw()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=new_digest,
            expires_at=now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
            revoked=False,
        )
    )
    db.commit()
    _set_refresh_cookie(response, new_raw)

    return {
        "access_token": create_access_token(subject=user.id),
        "refresh_token": new_raw,
        "token_type": "bearer",
        "role": user.role.value,
        "portal_redirect": portal_redirect_for_role(user.role),
    }


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(
    response: Response,
    payload: RefreshTokenRequest | None = None,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if payload and payload.refresh_token:
        digest = hash_token(payload.refresh_token)
        rt = (
            db.query(RefreshToken)
            .filter(RefreshToken.token_hash == digest, RefreshToken.user_id == current_user.id)
            .first()
        )
        if rt:
            rt.revoked = True
    else:
        db.query(RefreshToken).filter(
            RefreshToken.user_id == current_user.id, RefreshToken.revoked == False
        ).update({"revoked": True})
    db.commit()
    response.delete_cookie("pikvaidya_refresh_token", path="/")
    return {"status": "logged_out"}


@router.post("/forgot-password", status_code=status.HTTP_200_OK, dependencies=[Depends(auth_rate_limiter.check)])
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == payload.email).first()
    response = {
        "message": "If an account with that email exists, a password reset instruction has been generated."
    }
    if not user:
        return response

    raw_token, digest = create_refresh_token_raw()
    now = datetime.now(timezone.utc)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=digest,
            expires_at=now + timedelta(minutes=30),
            used=False,
        )
    )
    db.commit()
    _record_auth_audit(db, user.id, "PASSWORD_RESET_REQUESTED", "Password reset token issued")

    if settings.ENVIRONMENT.lower() in ("testing", "development"):
        response["dev_reset_token"] = raw_token
    return response


@router.post("/reset-password", status_code=status.HTTP_200_OK)
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    _validate_strong_password(payload.new_password)
    digest = hash_token(payload.token)
    prt = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == digest).first()
    now = datetime.now(timezone.utc)

    if not prt or prt.used:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or used reset token.")

    expires_at = prt.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired.")

    user = db.query(User).filter(User.id == prt.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.password_hash = get_password_hash(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    prt.used = True
    db.query(RefreshToken).filter(RefreshToken.user_id == user.id).update({"revoked": True})
    db.commit()
    _record_auth_audit(db, user.id, "PASSWORD_RESET_COMPLETED", "Password updated and sessions revoked")
    return {"status": "password_updated"}


@router.get("/me", response_model=UserResponse)
def read_user_me(
    current_user: User = Depends(get_current_active_user),
):
    return current_user


@router.put("/me", response_model=UserResponse)
def update_user_me(
    profile_in: FarmerProfileUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    import re
    if profile_in.name is not None:
        cleaned_name = profile_in.name.strip()
        if len(cleaned_name) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Name must be at least 2 characters.",
            )
        current_user.name = cleaned_name
    if profile_in.preferred_language is not None:
        if profile_in.preferred_language not in ("en", "mr", "hi"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Preferred language must be en, mr, or hi.",
            )
        current_user.preferred_language = profile_in.preferred_language
    if profile_in.mobile_number is not None:
        mob = profile_in.mobile_number.strip()
        if mob == "":
            current_user.mobile_number = None
        else:
            if not re.match(r"^(?:\+91|91|0)?[6-9]\d{9}$", re.sub(r"[\s\-]", "", mob)):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Please enter a valid 10-digit Indian mobile number.",
                )
            existing = (
                db.query(User)
                .filter(User.mobile_number == mob, User.id != current_user.id)
                .first()
            )
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This mobile number is already linked to another account.",
                )
            current_user.mobile_number = mob
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/me/export", summary="Export authenticated farmer personal data (GDPR/DPDP safe export)")
def export_my_data(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Exports the authenticated user's profile, farms, crops, diagnoses, and memory without secrets."""
    from app.models.conversation import FarmerMemory
    from app.models.crop_cycle import CropCycle
    from app.models.diagnosis import Diagnosis
    from app.models.farm import Farm
    from app.models.notification import Notification

    farms = db.query(Farm).filter(Farm.user_id == current_user.id).all()
    farm_ids = [f.id for f in farms]
    crops = db.query(CropCycle).filter(CropCycle.farm_id.in_(farm_ids)).all() if farm_ids else []
    diagnoses = db.query(Diagnosis).filter(Diagnosis.user_id == current_user.id).all()
    memories = db.query(FarmerMemory).filter(FarmerMemory.user_id == current_user.id).all()
    notifications = db.query(Notification).filter(Notification.user_id == current_user.id).all()

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "profile": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "mobile_number": current_user.mobile_number,
            "preferred_language": current_user.preferred_language,
            "role": current_user.role.value,
            "auth_provider": current_user.auth_provider,
            "is_verified": current_user.is_verified,
        },
        "farms": [
            {
                "id": f.id,
                "name": f.name,
                "area": f.area,
                "soil_type": f.soil_type,
                "irrigation": f.irrigation,
                "latitude": f.latitude,
                "longitude": f.longitude,
            }
            for f in farms
        ],
        "crop_cycles": [
            {
                "id": c.id,
                "farm_id": c.farm_id,
                "crop": c.crop,
                "variety": c.variety,
                "sowing_date": c.sowing_date.isoformat() if c.sowing_date else None,
                "expected_harvest_date": c.expected_harvest_date.isoformat() if c.expected_harvest_date else None,
                "growth_stage": c.growth_stage,
                "status": c.status,
            }
            for c in crops
        ],
        "diagnoses": [
            {
                "id": d.id,
                "crop_name": d.crop_name,
                "disease_name_en": d.disease_name_en,
                "confidence": d.confidence,
                "health_trend": d.health_trend,
                "treatment_applied": d.treatment_applied,
                "follow_up_notes": d.follow_up_notes,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in diagnoses
        ],
        "farmer_memories": [
            {
                "district": m.district,
                "active_crop": m.active_crop,
                "consent_granted": m.consent_granted,
            }
            for m in memories
        ],
        "notifications_count": len(notifications),
    }


@router.delete("/me", status_code=status.HTTP_200_OK, summary="Delete authenticated user account and personal data")
def delete_my_account(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Deletes the authenticated user account, uploaded diagnosis images, threads, and cascaded records."""
    import os
    from app.models.diagnosis import Diagnosis
    from app.models.notification import Notification, NotificationPreference
    from app.models.conversation import ConversationThread, FarmerMemory
    uid = current_user.id
    user_diags = db.query(Diagnosis).filter(Diagnosis.user_id == uid).all()
    for d in user_diags:
        if d.image_path and os.path.isfile(d.image_path):
            try:
                os.remove(d.image_path)
            except OSError:
                pass
    user_threads = db.query(ConversationThread).filter(ConversationThread.user_id == uid).all()
    for th in user_threads:
        db.delete(th)
    db.query(RefreshToken).filter(RefreshToken.user_id == uid).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.user_id == uid).delete(synchronize_session=False)
    db.query(NotificationPreference).filter(NotificationPreference.user_id == uid).delete(synchronize_session=False)
    db.query(FarmerMemory).filter(FarmerMemory.user_id == uid).delete(synchronize_session=False)
    _record_auth_audit(
        db,
        uid,
        "USER_ACCOUNT_DELETED",
        f"Self-service deletion for role={current_user.role.value}",
        request.client.host if request.client else None,
    )
    db.delete(current_user)
    db.commit()
    response.delete_cookie("pikvaidya_refresh_token", path="/")
    return {"deleted": True, "user_id": uid}


def _set_refresh_cookie(response: Response, raw_refresh: str) -> None:
    is_secure = settings.ENVIRONMENT.lower() in ("production", "staging")
    response.set_cookie(
        key="pikvaidya_refresh_token",
        value=raw_refresh,
        httponly=True,
        secure=is_secure,
        samesite="lax",
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path="/",
    )


def _create_oauth_state(
    db: Session,
    redirect_uri: Optional[str],
    flow_type: str = "login",
    user_id: Optional[int] = None,
) -> GoogleAuthStartResponse:
    validated_redirect = validate_redirect_uri(redirect_uri)
    raw_state = secrets.token_urlsafe(32)
    code_verifier, code_challenge = generate_pkce_pair()
    auth_url = build_authorization_url(
        state=raw_state,
        code_challenge=code_challenge,
        redirect_uri=validated_redirect,
    )
    now = datetime.now(timezone.utc)
    db.add(
        OAuthStateToken(
            state_hash=hash_token(raw_state),
            code_verifier=code_verifier,
            redirect_uri=validated_redirect,
            flow_type=flow_type,
            user_id=user_id,
            expires_at=now + timedelta(minutes=10),
            used=False,
        )
    )
    db.commit()
    return GoogleAuthStartResponse(
        authorization_url=auth_url,
        state=raw_state,
        expires_in=600,
    )


@router.get("/google/status", response_model=GoogleStatusResponse)
def google_oauth_status():
    """Reports whether Google Sign-In is configured on the backend without exposing secrets."""
    return GoogleStatusResponse(
        enabled=is_google_oauth_configured(),
        redirect_uri=settings.GOOGLE_REDIRECT_URI,
    )


@router.get(
    "/google/login",
    response_model=GoogleAuthStartResponse,
    dependencies=[Depends(auth_rate_limiter.check)],
)
def google_login_start(
    redirect_uri: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    """Starts Google OAuth 2.0 / OIDC Authorization Code flow with PKCE and CSRF state."""
    return _create_oauth_state(db=db, redirect_uri=redirect_uri, flow_type="login")


@router.post(
    "/google/link/start",
    response_model=GoogleAuthStartResponse,
    dependencies=[Depends(auth_rate_limiter.check)],
)
def google_link_start(
    redirect_uri: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Starts Google account linking flow for an already-authenticated user."""
    if current_user.google_sub:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A Google account is already linked to this user.",
        )
    return _create_oauth_state(
        db=db,
        redirect_uri=redirect_uri,
        flow_type="link",
        user_id=current_user.id,
    )


@router.post(
    "/google/callback",
    response_model=Token,
    dependencies=[Depends(auth_rate_limiter.check)],
)
async def google_oauth_callback(
    payload: GoogleCallbackRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Validates OAuth state, exchanges code+PKCE, verifies Google ID token, and issues PikVaidya tokens."""
    client_ip = request.client.host if request.client else None

    if payload.error:
        _record_auth_audit(db, None, "GOOGLE_LOGIN_CANCELLED", f"error={payload.error}", client_ip)
        msg = (
            "Google Sign-In was cancelled or denied."
            if payload.error == "access_denied"
            else "Google Sign-In failed. Please try again."
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)

    if not payload.code or not payload.state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing OAuth authorization code or state.",
        )

    state_row = (
        db.query(OAuthStateToken)
        .filter(OAuthStateToken.state_hash == hash_token(payload.state))
        .first()
    )
    now = datetime.now(timezone.utc)
    if not state_row or state_row.used:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already-used OAuth state parameter.",
        )

    expires_at = state_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        state_row.used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth state has expired. Please restart Google Sign-In.",
        )

    if payload.redirect_uri:
        req_redirect = validate_redirect_uri(payload.redirect_uri)
        if req_redirect.rstrip("/") != state_row.redirect_uri.rstrip("/"):
            state_row.used = True
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OAuth redirect_uri mismatch.",
            )

    # Mark state as consumed before external network call to prevent replay
    state_row.used = True
    db.commit()

    token_resp = await exchange_code_for_tokens(
        code=payload.code,
        code_verifier=state_row.code_verifier,
        redirect_uri=state_row.redirect_uri,
    )
    claims = verify_google_id_token(token_resp["id_token"])

    if state_row.flow_type == "link":
        target_user = db.query(User).filter(User.id == state_row.user_id).first()
        if not target_user or not target_user.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive.")
        existing_sub_owner = db.query(User).filter(User.google_sub == claims["sub"]).first()
        if existing_sub_owner and existing_sub_owner.id != target_user.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This Google account is already linked to another PikVaidya user.",
            )
        if target_user.email.strip().lower() != claims["email"].lower():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Google account email must match your PikVaidya account email to link.",
            )
        target_user.google_sub = claims["sub"]
        target_user.is_verified = True
        target_user.google_linked_at = now
        target_user.auth_provider = "local+google" if target_user.password_hash else "google"
        user = target_user
        _record_auth_audit(db, user.id, "GOOGLE_ACCOUNT_LINKED", "User linked Google Sign-In", client_ip)
    else:
        user = db.query(User).filter(User.google_sub == claims["sub"]).first()
        if not user:
            user = db.query(User).filter(func.lower(User.email) == claims["email"].lower()).first()
            if user:
                if user.google_sub and user.google_sub != claims["sub"]:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Account is already linked to a different Google identity.",
                    )
                user.google_sub = claims["sub"]
                user.is_verified = True
                user.google_linked_at = now
                user.auth_provider = "local+google" if user.password_hash else "google"
                _record_auth_audit(
                    db,
                    user.id,
                    "GOOGLE_ACCOUNT_LINKED",
                    "Existing verified-email account linked to Google",
                    client_ip,
                )
            else:
                user = User(
                    name=claims["name"],
                    email=claims["email"],
                    password_hash=None,
                    google_sub=claims["sub"],
                    auth_provider="google",
                    google_linked_at=now,
                    preferred_language="en",
                    role=UserRole.FARMER,
                    is_active=True,
                    is_verified=True,
                )
                db.add(user)
                db.flush()
                _record_auth_audit(
                    db,
                    user.id,
                    "GOOGLE_USER_REGISTERED",
                    f"New farmer registered via Google (role={user.role.value})",
                    client_ip,
                )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user account")

    privileged_roles = ADMIN_PORTAL_ROLES | TECHNICAL_PORTAL_ROLES
    if user.mfa_enabled and user.mfa_secret:
        db.commit()
        _record_auth_audit(
            db,
            user.id,
            "GOOGLE_MFA_CHALLENGE_ISSUED",
            f"Role={user.role.value}",
            client_ip,
        )
        return {
            "access_token": "",
            "refresh_token": None,
            "token_type": "bearer",
            "role": user.role.value,
            "portal_redirect": portal_redirect_for_role(user.role),
            "mfa_required": True,
            "mfa_challenge_token": create_mfa_challenge_token(user.id),
        }
    if user.role in privileged_roles and (settings.PRIVILEGED_MFA_REQUIRED or user.mfa_enabled):
        _record_auth_audit(
            db,
            user.id,
            "GOOGLE_PRIVILEGED_MFA_BLOCKED",
            f"Role={user.role.value} requires MFA",
            client_ip,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Privileged accounts require MFA verification before portal access.",
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.add(user)

    raw_refresh, refresh_digest = create_refresh_token_raw()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=refresh_digest,
            expires_at=now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
            revoked=False,
        )
    )
    db.commit()

    _record_auth_audit(db, user.id, "GOOGLE_LOGIN_SUCCESS", f"Role={user.role.value}", client_ip)
    _set_refresh_cookie(response, raw_refresh)

    return {
        "access_token": create_access_token(subject=user.id),
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "role": user.role.value,
        "portal_redirect": portal_redirect_for_role(user.role),
        "mfa_required": False,
    }


@router.post("/google/unlink", response_model=UserResponse)
def google_unlink_account(
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Disconnects Google Sign-In when the user has a local password configured."""
    if not current_user.google_sub:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No Google account is currently linked.",
        )
    if not current_user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Set a local password before disconnecting Google Sign-In.",
        )

    current_user.google_sub = None
    current_user.google_linked_at = None
    current_user.auth_provider = "local"
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    _record_auth_audit(
        db,
        current_user.id,
        "GOOGLE_ACCOUNT_UNLINKED",
        "Google Sign-In disconnected",
        request.client.host if request.client else None,
    )
    return current_user


@router.post("/mfa/setup", response_model=MFASetupResponse)
def mfa_setup(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Generates a new TOTP secret for authenticator-app enrollment (not active until /mfa/enable)."""
    if current_user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="MFA is already enabled on this account.",
        )
    secret = generate_totp_secret()
    current_user.mfa_secret = secret
    db.add(current_user)
    db.commit()
    return MFASetupResponse(
        secret=secret,
        otpauth_uri=build_otpauth_uri(secret, current_user.email),
    )


@router.post("/mfa/enable", response_model=UserResponse)
def mfa_enable(
    payload: MFACodeRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Verifies the first 6-digit TOTP code and activates MFA on the account."""
    if not current_user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Run /auth/mfa/setup first to generate an authenticator secret.",
        )
    if not verify_totp_code(current_user.mfa_secret, payload.totp_code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid authenticator code. Please check your device clock and try again.",
        )
    current_user.mfa_enabled = True
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    _record_auth_audit(
        db,
        current_user.id,
        "MFA_ENABLED",
        f"TOTP MFA enabled for role={current_user.role.value}",
        request.client.host if request.client else None,
    )
    return current_user


@router.post("/mfa/disable", response_model=UserResponse)
def mfa_disable(
    payload: MFADisableRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Disables TOTP MFA after verifying TOTP code (and local password if set)."""
    if not current_user.mfa_enabled or not current_user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA is not currently enabled on this account.",
        )
    if current_user.password_hash and not verify_password(payload.password or "", current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is required to disable MFA.",
        )
    if not verify_totp_code(current_user.mfa_secret, payload.totp_code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authenticator code.",
        )
    current_user.mfa_enabled = False
    current_user.mfa_secret = None
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    _record_auth_audit(
        db,
        current_user.id,
        "MFA_DISABLED",
        "TOTP MFA disabled",
        request.client.host if request.client else None,
    )
    return current_user


@router.post(
    "/mfa/verify",
    response_model=Token,
    dependencies=[Depends(auth_rate_limiter.check)],
)
def mfa_verify_challenge(
    payload: MFAVerifyChallengeRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Completes a Google OAuth MFA challenge using a 6-digit TOTP code."""
    user_id = verify_mfa_challenge_token(payload.mfa_challenge_token)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired MFA challenge token.",
        )
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active or not user.mfa_enabled or not user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="MFA verification unavailable for this account.",
        )
    if not verify_totp_code(user.mfa_secret, payload.totp_code):
        _record_auth_audit(
            db,
            user.id,
            "MFA_CHALLENGE_FAILED",
            "Invalid TOTP code during OAuth MFA challenge",
            request.client.host if request.client else None,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid MFA verification code.",
        )

    now = datetime.now(timezone.utc)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.add(user)

    raw_refresh, refresh_digest = create_refresh_token_raw()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=refresh_digest,
            expires_at=now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
            revoked=False,
        )
    )
    db.commit()

    _record_auth_audit(
        db,
        user.id,
        "MFA_CHALLENGE_SUCCESS",
        f"Role={user.role.value}",
        request.client.host if request.client else None,
    )
    _set_refresh_cookie(response, raw_refresh)
    return {
        "access_token": create_access_token(subject=user.id),
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "role": user.role.value,
        "portal_redirect": portal_redirect_for_role(user.role),
        "mfa_required": False,
    }
