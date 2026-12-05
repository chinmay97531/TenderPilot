from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, SecretStr, StringConstraints, field_validator

AccountType = Literal["individual", "owner", "representative"]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+$",
    ),
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Login(Input):
    email: Email
    password: SecretStr

    @field_validator("password")
    @classmethod
    def bounded_password(cls, password: SecretStr) -> SecretStr:
        if not 1 <= len(password.get_secret_value().encode()) <= 512:
            raise ValueError("Invalid password length")
        return password


class Register(Login):
    full_name: Name
    account_type: AccountType = "individual"

    @field_validator("password")
    @classmethod
    def new_password(cls, password: SecretStr) -> SecretStr:
        if len(password.get_secret_value()) < 12:
            raise ValueError("Use at least 12 characters")
        return password


class AccountEdit(Input):
    full_name: Name | None = None
    account_type: AccountType | None = None


class AccountView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    account_type: AccountType
    role: Literal["user", "admin"]
    google_linked: bool = False
    verified_at: datetime | None
    created_at: datetime


class EmailRequest(Input):
    email: Email


class TokenRequest(Input):
    token: SecretStr


class PasswordReset(TokenRequest):
    password: SecretStr

    @field_validator("password")
    @classmethod
    def reset_password(cls, password: SecretStr) -> SecretStr:
        return Register.new_password(Login.bounded_password(password))


class Confirmation(Input):
    current_password: SecretStr

    @field_validator("current_password")
    @classmethod
    def check_password(cls, password: SecretStr) -> SecretStr:
        return Login.bounded_password(password)


class PasswordChange(Confirmation):
    password: SecretStr

    @field_validator("password")
    @classmethod
    def change_password(cls, password: SecretStr) -> SecretStr:
        return PasswordReset.reset_password(password)


class Acknowledgment(BaseModel):
    accepted: bool = True


class SessionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    expires_at: datetime
    last_seen_at: datetime
