from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from uuid import UUID
from app.core.database import get_db
from app.core.security import verify_password, create_access_token, hash_password
from app.core.config import get_settings
from app.models.models import User, UserRole, Role, Customer, Employee, SecurityEvent, AccountRequest
from app.schemas.schemas import LoginRequest, TokenResponse, TokenUser, AccountRequestIn

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


async def _log_event(db: AsyncSession, user_id, event_type, severity="INFO", details=None, is_silent=False):
    ev = SecurityEvent(
        user_id=user_id,
        event_type=event_type,
        severity=severity,
        is_silent=is_silent,
        details=details or {},
    )
    db.add(ev)


@router.get("/demo-accounts")
async def demo_accounts():
    return [
        {
            "name": "Amine Benali",
            "email": "client1@bankservices.test",
            "password": "ChangeMe!2026",
            "space": "CLIENT",
            "avatar": "https://ui-avatars.com/api/?name=Amine+Benali&background=0f6136&color=fff",
        },
        {
            "name": "Sara Mansouri",
            "email": "client2@bankservices.test",
            "password": "ChangeMe!2026",
            "space": "CLIENT",
            "avatar": "https://ui-avatars.com/api/?name=Sara+Mansouri&background=0f6136&color=fff",
        },
        {
            "name": "Agent Guichet",
            "email": "agent1@bankservices.test",
            "password": "ChangeMe!2026",
            "space": "AGENT",
            "avatar": "https://ui-avatars.com/api/?name=Agent&background=c9a227&color=fff",
        },
        {
            "name": "Administrateur",
            "email": "admin@bankservices.test",
            "password": "ChangeMe!2026",
            "space": "ADMIN",
            "avatar": "https://ui-avatars.com/api/?name=Admin&background=c8102e&color=fff",
        },
    ]


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    space = body.space.upper()
    email = body.email.lower().strip()

    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="Identifiants incorrects")

    if user.status == "SUSPENDED" or user.status == "LOCKED":
        raise HTTPException(status_code=403, detail="Compte suspendu ou verrouillé")

    if not verify_password(body.password, user.password_hash):
        user.failed_login_count = (user.failed_login_count or 0) + 1
        await _log_event(db, user.id, "LOGIN_FAILED", "WARNING", {"email": email})
        await db.commit()
        raise HTTPException(status_code=401, detail="Identifiants incorrects")

    # Resolve role
    role_row = await db.execute(
        text(
            """
            SELECT r.code FROM bank.user_roles ur
            JOIN bank.roles r ON r.id = ur.role_id
            WHERE ur.user_id = :uid
            """
        ),
        {"uid": str(user.id)},
    )
    roles = [r[0] for r in role_row.fetchall()]

    if space == "CLIENT":
        if "CLIENT" not in roles:
            raise HTTPException(status_code=403, detail="Ce compte n'est pas un espace client")
        # optional duress PIN
        if body.pin and user.duress_pin_hash and verify_password(body.pin, user.duress_pin_hash):
            await _log_event(
                db, user.id, "DURESS_PIN_USED", "CRITICAL", {"email": email}, is_silent=True
            )
            await db.commit()
            # still allow login (silent alert)
        role = "CLIENT"
        cust = (await db.execute(select(Customer).where(Customer.user_id == user.id))).scalar_one_or_none()
        full_name = f"{cust.first_name} {cust.last_name}" if cust else email
        first_name = cust.first_name if cust else None
        last_name = cust.last_name if cust else None
        customer_number = cust.customer_number if cust else None
        address = cust.address if cust else None
    elif space == "AGENT":
        if "AGENT" not in roles:
            raise HTTPException(status_code=403, detail="Ce compte n'est pas un agent")
        if not body.agent_code or body.agent_code != settings.AGENT_CODE:
            # also check system_parameters if present
            row = await db.execute(
                text("SELECT value FROM bank.system_parameters WHERE key = 'agent_code'")
            )
            stored = row.scalar_one_or_none()
            expected = stored or settings.AGENT_CODE
            if body.agent_code != expected:
                await _log_event(db, user.id, "LOGIN_FAILED", "HIGH", {"reason": "bad_agent_code"})
                await db.commit()
                raise HTTPException(status_code=401, detail="Code secret agent incorrect")
        role = "AGENT"
        full_name = "Agent de guichet"
        first_name = last_name = customer_number = address = None
    elif space == "ADMIN":
        if "ADMIN" not in roles:
            raise HTTPException(status_code=403, detail="Ce compte n'est pas administrateur")
        row = await db.execute(
            text("SELECT value FROM bank.system_parameters WHERE key = 'admin_code'")
        )
        stored = row.scalar_one_or_none()
        expected = stored or settings.ADMIN_CODE
        if not body.admin_code or body.admin_code != expected:
            await _log_event(db, user.id, "LOGIN_FAILED", "HIGH", {"reason": "bad_admin_code"})
            await db.commit()
            raise HTTPException(status_code=401, detail="Code secret administrateur incorrect")
        role = "ADMIN"
        full_name = "Administrateur"
        first_name = last_name = customer_number = address = None
    else:
        raise HTTPException(status_code=400, detail="Espace inconnu")

    user.failed_login_count = 0
    user.last_login_at = datetime.now(timezone.utc)
    await _log_event(db, user.id, "LOGIN_SUCCESS", "INFO", {"space": space})
    await db.commit()

    token = create_access_token({"sub": str(user.id), "role": role, "email": user.email})
    return TokenResponse(
        access_token=token,
        user=TokenUser(
            id=str(user.id),
            email=user.email,
            role=role,
            full_name=full_name,
            first_name=first_name,
            last_name=last_name,
            phone=user.phone,
            address=address,
            preferred_language=user.preferred_language,
            customer_number=customer_number,
            last_login_at=user.last_login_at.isoformat() if user.last_login_at else None,
        ),
    )


@router.post("/logout")
async def logout():
    return {"ok": True}


@router.post("/account-request")
async def account_request(body: AccountRequestIn, db: AsyncSession = Depends(get_db)):
    # check email not already used as active user
    existing = await db.execute(select(User).where(User.email == body.email.lower()))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Un compte existe déjà avec cet e-mail")

    req = AccountRequest(
        first_name=body.first_name,
        last_name=body.last_name,
        email=body.email.lower(),
        phone=body.phone,
        role=body.role.upper(),
        password_hash=hash_password(body.password),
        pin_hash=hash_password(body.pin) if body.pin else None,
        national_id=body.national_id,
        account_type=body.account_type,
        currency=body.currency,
        secret_code_hash=hash_password(body.secret_code) if body.secret_code else None,
        message=body.message,
        status="PENDING",
    )
    db.add(req)
    await db.commit()
    return {"ok": True, "message": "Demande enregistrée"}
