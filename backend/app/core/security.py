"""Stateless HS256 JWT authentication and Role-Based Access Control (RBAC)."""

import base64
import hashlib
import hmac
import json
import time
from collections.abc import Callable
from enum import Enum

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.config import settings


class UserRole(str, Enum):
    DISPATCHER = "DISPATCHER"
    HOSPITAL_STAFF = "HOSPITAL_STAFF"
    AMBULANCE_CREW = "AMBULANCE_CREW"
    ADMIN = "ADMIN"


class AuthenticatedUser(BaseModel):
    subject: str
    role: UserRole
    hospital_id: str | None = None
    case_id: str | None = None


_bearer_scheme = HTTPBearer(auto_error=False)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def create_access_token(
    subject: str,
    role: UserRole,
    *,
    hospital_id: str | None = None,
    case_id: str | None = None,
    expires_minutes: int | None = None,
    secret_key: str | None = None,
) -> str:
    """Sign an HS256 JWT token for the given subject, role, and optional scope claims."""
    ttl = (
        expires_minutes
        if expires_minutes is not None
        else settings.auth_token_expire_minutes
    )
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload: dict[str, object] = {
        "sub": subject,
        "role": role.value,
        "iat": now,
        "exp": now + (ttl * 60),
    }
    if hospital_id is not None:
        payload["hospital_id"] = str(hospital_id)
    if case_id is not None:
        payload["case_id"] = str(case_id)
    signing_input = (
        f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))}"
    )
    key = (secret_key or settings.auth_secret_key).encode("utf-8")
    sig = hmac.new(key, signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(sig)}"


def decode_access_token(token: str, *, secret_key: str | None = None) -> AuthenticatedUser:
    """Verify HS256 signature and expiration, returning AuthenticatedUser."""
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token format.",
        )
    signing_input = f"{parts[0]}.{parts[1]}"
    key = (secret_key or settings.auth_secret_key).encode("utf-8")
    expected_sig = hmac.new(key, signing_input.encode("ascii"), hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(parts[2])
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Signature mismatch")
        payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or tampered authentication token.",
        ) from exc

    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(time.time()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired.",
        )

    sub = payload.get("sub")
    role_raw = payload.get("role")
    try:
        role = UserRole(role_raw)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid role in authentication token.",
        ) from exc

    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing subject in authentication token.",
        )
    return AuthenticatedUser(
        subject=str(sub),
        role=role,
        hospital_id=str(payload["hospital_id"]) if payload.get("hospital_id") else None,
        case_id=str(payload["case_id"]) if payload.get("case_id") else None,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return decode_access_token(credentials.credentials)


def require_roles(*allowed_roles: UserRole) -> Callable[[AuthenticatedUser], AuthenticatedUser]:
    """FastAPI dependency enforcing RBAC on endpoints."""
    allowed = set(allowed_roles)

    def _checker(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role.value}' is not authorized for this operation.",
            )
        return user

    return _checker
