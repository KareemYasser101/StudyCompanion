import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from api.core.errors import BadRequestError, NotFoundError
from api.core.security import hash_password, verify_password
from api.integrations.storage import storage
from api.models.user import User
from api.repositories import user_repository
from api.schemas.account import (
    AccountDeleteRequest,
    PasswordChangeRequest,
    SettingsOut,
    SettingsUpdateRequest,
)
from api.schemas.auth import UserOut
from api.services import auth_service, canvas_service

logger = logging.getLogger(__name__)

_WRONG_PASSWORD_MSG = "Current password is incorrect."


async def _get_user(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await user_repository.get_by_id(db, user_id)
    if user is None:
        raise NotFoundError("Account not found.")
    return user


async def get_settings(db: AsyncSession, user_id: uuid.UUID) -> SettingsOut:
    user = await _get_user(db, user_id)
    canvas = await canvas_service.get_status(db, user_id)
    return SettingsOut(user=UserOut.model_validate(user), canvas=canvas)


async def update_profile(
    db: AsyncSession, user_id: uuid.UUID, payload: SettingsUpdateRequest
) -> UserOut:
    full_name = payload.full_name.strip()
    if not full_name:
        raise BadRequestError("Full name cannot be empty.")
    user = await _get_user(db, user_id)
    user.full_name = full_name
    await user_repository.save(db, user)
    return UserOut.model_validate(user)


async def change_password(
    db: AsyncSession, user_id: uuid.UUID, payload: PasswordChangeRequest
) -> None:
    user = await _get_user(db, user_id)
    if not verify_password(payload.current_password, user.password_hash):
        raise BadRequestError(_WRONG_PASSWORD_MSG)
    auth_service.validate_password_strength(payload.new_password, payload.new_password_confirm)
    if verify_password(payload.new_password, user.password_hash):
        raise BadRequestError("New password must be different from the current password.")
    user.password_hash = hash_password(payload.new_password)
    await user_repository.save(db, user)


async def delete_account(
    db: AsyncSession, user_id: uuid.UUID, payload: AccountDeleteRequest
) -> None:
    """Delete the user (DB rows cascade via ON DELETE CASCADE) and every stored file."""
    user = await _get_user(db, user_id)
    if not verify_password(payload.password, user.password_hash):
        raise BadRequestError("Password is incorrect. Your account was not deleted.")

    await user_repository.delete(db, user)
    try:
        await run_in_threadpool(storage.delete_prefix, f"{user_id}/")
    except Exception:  # storage cleanup must not resurrect a deleted account
        logger.warning("Failed to delete stored files for deleted user %s.", user_id)
