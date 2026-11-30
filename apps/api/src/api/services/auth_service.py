import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.errors import BadRequestError, ConflictError, UnauthorizedError
from api.core.security import create_access_token, hash_password, verify_password
from api.repositories import user_repository
from api.schemas.auth import LoginRequest, RegisterRequest, UserOut

_INVALID_CREDENTIALS_MSG = "Incorrect email or password"


def validate_eui_email(email: str) -> str:
    normalized = email.strip().lower()
    if "@" not in normalized:
        raise BadRequestError("Enter a valid email address.")
    local, domain = normalized.rsplit("@", 1)
    expected_domain = settings.eui_email_domain.strip().lower()
    is_valid_domain = domain == expected_domain or (
        domain.endswith(f".{expected_domain}") and not domain.startswith(".")
    )
    if not local or not is_valid_domain:
        raise BadRequestError(
            f"Email must belong to @{expected_domain} or a subdomain (e.g. @students.{expected_domain})."
        )
    return normalized


def validate_password_strength(password: str, password_confirm: str) -> None:
    if len(password) < 8:
        raise BadRequestError("Password must be at least 8 characters long.")
    if not any(ch.isupper() for ch in password):
        raise BadRequestError("Password must include at least one uppercase letter.")
    if not any(ch.islower() for ch in password):
        raise BadRequestError("Password must include at least one lowercase letter.")
    if not any(ch.isdigit() for ch in password):
        raise BadRequestError("Password must include at least one digit.")
    if password != password_confirm:
        raise BadRequestError("Password confirmation does not match.")


async def register(db: AsyncSession, payload: RegisterRequest) -> tuple[UserOut, str]:
    full_name = payload.full_name.strip()
    if not full_name:
        raise BadRequestError("Full name cannot be empty.")

    email = validate_eui_email(str(payload.email))
    validate_password_strength(payload.password, payload.password_confirm)

    existing = await user_repository.get_by_email(db, email)
    if existing is not None:
        raise ConflictError("An account with this email already exists.")

    password_hash = hash_password(payload.password)
    try:
        user = await user_repository.create(
            db,
            full_name=full_name,
            email=email,
            password_hash=password_hash,
        )
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("An account with this email already exists.") from exc

    token = create_access_token(user.id)
    return UserOut.model_validate(user), token


async def login(db: AsyncSession, payload: LoginRequest) -> tuple[UserOut, str]:
    email = payload.email.strip().lower()
    if not email or not payload.password:
        raise BadRequestError("Email and password are required.")

    user = await user_repository.get_by_email(db, email)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedError(_INVALID_CREDENTIALS_MSG)

    token = create_access_token(user.id)
    return UserOut.model_validate(user), token


async def get_user_by_id(db: AsyncSession, user_id: uuid.UUID) -> UserOut | None:
    user = await user_repository.get_by_id(db, user_id)
    if user is None:
        return None
    return UserOut.model_validate(user)
