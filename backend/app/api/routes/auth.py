from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Request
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
from app.models.auth_tokens import RefreshToken, PasswordResetToken
from app.models.user import User, UserRole
from app.schemas.auth import (
    Token,
    RefreshTokenRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
)
from app.schemas.user import UserCreate, UserResponse, FarmerProfileUpdate, _validate_strong_password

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
    db: Session = Depends(get_db),
):
    email = None
    password = None

    content_type = request.headers.get("content-type", "")
    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        email = form.get("username") or form.get("email")
        password = form.get("password")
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

    access_token = create_access_token(subject=user.id)
    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "role": user.role.value,
    }


@router.post("/refresh", response_model=Token)
def refresh_access_token(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    digest = hash_token(payload.refresh_token)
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

    return {
        "access_token": create_access_token(subject=user.id),
        "refresh_token": new_raw,
        "token_type": "bearer",
        "role": user.role.value,
    }


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(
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
    if profile_in.name is not None:
        current_user.name = profile_in.name
    if profile_in.preferred_language is not None:
        current_user.preferred_language = profile_in.preferred_language
    if profile_in.mobile_number is not None:
        current_user.mobile_number = profile_in.mobile_number
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return current_user
