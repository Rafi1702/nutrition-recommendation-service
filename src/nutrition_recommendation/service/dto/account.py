from pydantic import BaseModel


class AccountRequestDto(BaseModel):
    username: str
    password: str


class AccountSummaryDto(BaseModel):
    id: int
    username: str


class SignUpResponseDto(BaseModel):
    message: str
    user: AccountSummaryDto


class AuthTokenResponseDto(BaseModel):
    access_token: str
    token_type: str
    expires_at: str
    refresh_token: str
    refresh_expires_at: str
