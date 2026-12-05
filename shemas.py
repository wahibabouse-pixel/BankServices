from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List, Any
from uuid import UUID
from datetime import datetime


class LoginRequest(BaseModel):
    email:str
    password: str
    space: str = "CLIENT"  # CLIENT | AGENT | ADMIN
    pin: Optional[str] = None
    agent_code: Optional[str] = None
    admin_code: Optional[str] = None


class TokenUser(BaseModel):
    id: str
    email: str
    role: str
    full_name: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    preferred_language: Optional[str] = "fr"
    customer_number: Optional[str] = None
    national_id_masked: Optional[str] = None
    last_login_at: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: TokenUser


class AccountRequestIn(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    phone: Optional[str] = None
    role: str = "CLIENT"
    password: str
    pin: Optional[str] = None
    national_id: Optional[str] = None
    account_type: Optional[str] = None
    currency: Optional[str] = None
    secret_code: Optional[str] = None
    message: Optional[str] = None


class TransferIn(BaseModel):
    from_account_id: UUID
    to_account_id: UUID
    amount: float = Field(gt=0)
    description: Optional[str] = "Virement"


class CashOpIn(BaseModel):
    account_id: UUID
    amount: float = Field(gt=0)
    description: Optional[str] = None


class ProfileUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    preferred_language: Optional[str] = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6)


class DuressUpdate(BaseModel):
    pin: str = Field(min_length=4, max_length=12)


class AdminOpIn(BaseModel):
    type: str
    account_id: UUID
    amount: float = Field(gt=0)
    description: Optional[str] = None
    target_account_number: Optional[str] = None
    cheque_number: Optional[str] = None


class OpenAccountIn(BaseModel):
    customer_id: UUID
    account_type: str = "COURANT"
    currency: str = "DZD"
    initial_balance: float = 0


class RequestDecision(BaseModel):
    decision: str  # APPROVE | REJECT


class StatusUpdate(BaseModel):
    status: str


class CodeUpdate(BaseModel):
    code: str = Field(min_length=6)
