"""
Minimal SQLAlchemy models mapping the core tables of the bank schema.
Only the columns required by the demo API are declared.
"""
import uuid
from datetime import datetime, date
from typing import Optional
from sqlalchemy import (
    String, Text, Boolean, Integer, SmallInteger, Numeric, DateTime, Date,
    ForeignKey, UniqueConstraint, func, text
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, INET
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "bank"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    duress_pin_hash: Mapped[Optional[str]] = mapped_column(Text)
    duress_pin_set_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    discreet_mode_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(Text, default="ACTIVE")
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    preferred_language: Mapped[str] = mapped_column(Text, default="fr")
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = {"schema": "bank"}

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = {"schema": "bank"}

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bank.users.id"), primary_key=True)
    role_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("bank.roles.id"), primary_key=True)


class Branch(Base):
    __tablename__ = "branches"
    __table_args__ = {"schema": "bank"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    wilaya: Mapped[Optional[str]] = mapped_column(Text)
    address: Mapped[Optional[str]] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = {"schema": "bank"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bank.users.id"), unique=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bank.branches.id"))
    employee_number: Mapped[str] = mapped_column(Text, unique=True)
    job_title: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = {"schema": "bank"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bank.users.id"), unique=True)
    customer_number: Mapped[str] = mapped_column(Text, unique=True)
    customer_type: Mapped[str] = mapped_column(Text, default="INDIVIDUAL")
    first_name: Mapped[str] = mapped_column(Text)
    last_name: Mapped[str] = mapped_column(Text)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date)
    national_id_hash: Mapped[Optional[str]] = mapped_column(String(64))
    address: Mapped[Optional[str]] = mapped_column(Text)
    wilaya: Mapped[Optional[str]] = mapped_column(Text)
    home_branch_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    kyc_status: Mapped[str] = mapped_column(Text, default="APPROVED")
    monthly_income: Mapped[Optional[float]] = mapped_column(Numeric(19, 4))
    income_currency: Mapped[Optional[str]] = mapped_column(String(3))
    risk_rating: Mapped[str] = mapped_column(Text, default="LOW")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = {"schema": "bank"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_number: Mapped[str] = mapped_column(Text, unique=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bank.customers.id"))
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bank.branches.id"))
    account_type_code: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(3))
    ledger_account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(Text, default="ACTIVE")
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AccountBalance(Base):
    __tablename__ = "account_balances"
    __table_args__ = {"schema": "bank"}

    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    currency: Mapped[str] = mapped_column(String(3))
    ledger_balance: Mapped[float] = mapped_column(Numeric(19, 4), default=0)
    hold_amount: Mapped[float] = mapped_column(Numeric(19, 4), default=0)
    overdraft_limit: Mapped[float] = mapped_column(Numeric(19, 4), default=0)
    # available_balance is GENERATED in DB — we read it via raw SQL when needed
    version: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = {"schema": "bank"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(Text, unique=True)
    transaction_type: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="COMPLETED")
    source_account_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    dest_account_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    amount: Mapped[float] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    dest_currency: Mapped[Optional[str]] = mapped_column(String(3))
    dest_amount: Mapped[Optional[float]] = mapped_column(Numeric(19, 4))
    fee_amount: Mapped[float] = mapped_column(Numeric(19, 4), default=0)
    description: Mapped[Optional[str]] = mapped_column(Text)
    initiated_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class SecurityEvent(Base):
    __tablename__ = "security_events"
    __table_args__ = {"schema": "bank"}

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    event_type: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text, default="INFO")
    is_silent: Mapped[bool] = mapped_column(Boolean, default=False)
    ip_address: Mapped[Optional[str]] = mapped_column(INET)
    user_agent: Mapped[Optional[str]] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# Simple table for account-opening requests (not in original schema — added for the demo UI)
class AccountRequest(Base):
    __tablename__ = "account_requests"
    __table_args__ = {"schema": "bank"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    first_name: Mapped[str] = mapped_column(Text)
    last_name: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(Text)
    phone: Mapped[Optional[str]] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text, default="CLIENT")
    password_hash: Mapped[Optional[str]] = mapped_column(Text)
    pin_hash: Mapped[Optional[str]] = mapped_column(Text)
    national_id: Mapped[Optional[str]] = mapped_column(Text)
    account_type: Mapped[Optional[str]] = mapped_column(Text)
    currency: Mapped[Optional[str]] = mapped_column(String(3))
    secret_code_hash: Mapped[Optional[str]] = mapped_column(Text)
    message: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))


# Store professional codes in system parameters style (simple key-value)
class SystemParameter(Base):
    __tablename__ = "system_parameters"
    __table_args__ = {"schema": "bank"}

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
