from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rate_limit import (
    check_login_allowed,
    register_login_failure,
    reset_login_failures,
)
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse, UserResponse


router = APIRouter(tags=["Autenticação"])

# Usado quando o e-mail não existe, para o tempo de resposta não revelar contas.
_DUMMY_HASH = hash_password("dummy-password")


@router.post("/auth/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    email = payload.email.strip().lower()
    ip = request.client.host if request.client else "unknown"
    check_login_allowed(ip, email)
    user = db.scalar(select(User).where(User.email == email))

    stored_hash = user.password_hash if user else _DUMMY_HASH
    if not verify_password(payload.password, stored_hash) or user is None:
        register_login_failure(ip, email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha inválidos. Não foi possível realizar o login.",
        )

    reset_login_failures(ip, email)
    token = create_access_token(subject=str(user.id), role=user.role.value)
    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )


@router.get("/auth/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
