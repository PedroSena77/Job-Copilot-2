from pydantic import EmailStr, Field

from app.models.enums import OAuthProvider
from app.schemas.common import Schema
from app.schemas.identity import UserOut

PASSWORD = Field(min_length=10, max_length=128)


class LoginIn(Schema):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EmailIn(Schema):
    email: EmailStr


class TokenIn(Schema):
    token: str = Field(min_length=10, max_length=200)


class ResetPasswordIn(Schema):
    token: str = Field(min_length=10, max_length=200)
    password: str = PASSWORD


class MessageOut(Schema):
    message: str


class SessionOut(Schema):
    user: UserOut


class OAuthProvidersOut(Schema):
    providers: list[OAuthProvider]
