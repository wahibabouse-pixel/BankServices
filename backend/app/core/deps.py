from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from uuid import UUID
from app.core.database import get_db
from app.core.security import decode_token
from app.models.models import User, UserRole, Role, Customer, Employee

security = HTTPBearer(auto_error=False)


async def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not creds:
        raise HTTPException(status_code=401, detail="Non authentifié")
    payload = decode_token(creds.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=401, detail="Jeton invalide ou expiré")
    user_id = payload["sub"]
    role = payload.get("role")

    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user or user.status not in ("ACTIVE",):
        raise HTTPException(status_code=401, detail="Compte inactif ou introuvable")

    info = {
        "id": str(user.id),
        "email": user.email,
        "role": role,
        "preferred_language": user.preferred_language,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "phone": user.phone,
    }

    if role == "CLIENT":
        cust = (
            await db.execute(select(Customer).where(Customer.user_id == user.id))
        ).scalar_one_or_none()
        if cust:
            info.update(
                {
                    "customer_id": str(cust.id),
                    "customer_number": cust.customer_number,
                    "first_name": cust.first_name,
                    "last_name": cust.last_name,
                    "full_name": f"{cust.first_name} {cust.last_name}",
                    "address": cust.address,
                }
            )
    else:
        emp = (
            await db.execute(select(Employee).where(Employee.user_id == user.id))
        ).scalar_one_or_none()
        if emp:
            info.update(
                {
                    "employee_id": str(emp.id),
                    "employee_number": emp.employee_number,
                    "job_title": emp.job_title,
                    "full_name": user.email.split("@")[0].replace(".", " ").title(),
                }
            )
        else:
            info["full_name"] = user.email.split("@")[0]

    return info


def require_roles(*roles: str):
    async def checker(user: dict = Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Accès refusé pour ce rôle")
        return user

    return checker
