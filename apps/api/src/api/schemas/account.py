from pydantic import AliasChoices, BaseModel, Field

from api.schemas.auth import UserOut
from api.schemas.canvas import CanvasStatusOut


class SettingsOut(BaseModel):
    user: UserOut
    canvas: CanvasStatusOut


class SettingsUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=1, max_length=128)
    new_password_confirm: str = Field(
        ...,
        min_length=1,
        max_length=128,
        validation_alias=AliasChoices("new_password_confirm", "new_password_confirmation"),
    )


class AccountDeleteRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)
