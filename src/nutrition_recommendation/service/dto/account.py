from pydantic import BaseModel

from .response import ResponseDto


class AccountRequestDto(BaseModel):
    username: str
    password: str


class AccountSummaryDto(BaseModel):
    id: int
    username: str


class SignUpDataDto(BaseModel):
    user: AccountSummaryDto


class SignUpResponseDto(ResponseDto[SignUpDataDto]):
    data: SignUpDataDto


class AuthTokenDataDto(BaseModel):
    access_token: str
    token_type: str
    expires_at: str
    refresh_token: str
    refresh_expires_at: str


class AuthTokenResponseDto(ResponseDto[AuthTokenDataDto]):
    data: AuthTokenDataDto
