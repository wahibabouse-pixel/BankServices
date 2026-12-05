from datetime import datetime, timezone
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from app.core.database import get_db
from app.core.deps import require_roles
from app.core.security import verify_password, hash_password
from app.core.config import get_settings
from app.models.models import (
    User, Customer, Account, AccountBalance, Transaction, SecurityEvent,
    AccountRequest, Employee, SystemParameter
)
from app.schemas.schemas import (
    AdminOpIn, OpenAccountIn, RequestDecision, StatusUpdate, PasswordChange, CodeUpdate
)

router = APIRouter(prefix="/admin", tags=["admin"])
settings = get_settings()


async def _balance(db, account_id: UUID) -> float:
    r = await db.execute(
        text("SELECT ledger_balance - hold_amount FROM bank.account_balances WHERE account_id = :id"),
        {"id": str(account_id)},
    )
    row = r.fetchone()
    return float(row[0]) if row else 0.0


@router.get("/dashboard")
async def dashboard(user=Depends(require_roles("AGENT", "ADMIN")), db: AsyncSession = Depends(get_db)):
    clients = (await db.execute(text("SELECT count(*) FROM bank.customers"))).scalar()
    accounts = (await db.execute(text("SELECT count(*) FROM bank.accounts WHERE status <> 'CLOSED'"))).scalar()
    total = (
        await db.execute(
            text(
                """
                SELECT COALESCE(SUM(ab.ledger_balance),0)
                FROM bank.account_balances ab
                JOIN bank.accounts a ON a.id = ab.account_id
                WHERE a.currency = 'DZD' AND a.status = 'ACTIVE'
                """
            )
        )
    ).scalar()
    alerts = (
        await db.execute(
            text(
                "SELECT count(*) FROM bank.security_events WHERE severity IN ('HIGH','CRITICAL') AND occurred_at > now() - interval '7 days'"
            )
        )
    ).scalar()
    duress = (
        await db.execute(
            text(
                "SELECT count(*) FROM bank.security_events WHERE event_type = 'DURESS_PIN_USED' AND occurred_at > now() - interval '30 days'"
            )
        )
    ).scalar()
    pending = (
        await db.execute(text("SELECT count(*) FROM bank.account_requests WHERE status = 'PENDING'"))
    ).scalar()

    cats = await db.execute(
        text(
            """
            SELECT transaction_type, count(*) FROM bank.transactions
            WHERE status='COMPLETED' AND created_at > now() - interval '30 days'
            GROUP BY transaction_type ORDER BY 2 DESC LIMIT 6
            """
        )
    )
    by_category = {r[0]: r[1] for r in cats.fetchall()}

    logs = await db.execute(
        text(
            """
            SELECT occurred_at, severity, event_type, details
            FROM bank.security_events ORDER BY occurred_at DESC LIMIT 8
            """
        )
    )
    recent_logs = [
        {
            "occurred_at": r.occurred_at.isoformat() if r.occurred_at else None,
            "severity": r.severity,
            "event_type": r.event_type,
            "message": (r.details or {}).get("message") or r.event_type,
        }
        for r in logs.fetchall()
    ]

    ops = await db.execute(
        text(
            """
            SELECT t.created_at, t.transaction_type, t.amount, t.currency, t.description,
                   COALESCE(c.first_name || ' ' || c.last_name, '—') AS client_name
            FROM bank.transactions t
            LEFT JOIN bank.accounts a ON a.id = COALESCE(t.source_account_id, t.dest_account_id)
            LEFT JOIN bank.customers c ON c.id = a.customer_id
            WHERE t.status = 'COMPLETED'
            ORDER BY t.created_at DESC LIMIT 10
            """
        )
    )
    recent_ops = [
        {
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "transaction_type": r.transaction_type,
            "amount": float(r.amount),
            "currency": r.currency,
            "description": r.description,
            "client_name": r.client_name,
        }
        for r in ops.fetchall()
    ]

    return {
        "clients_count": clients,
        "accounts_count": accounts,
        "total_deposits_dzd": float(total or 0),
        "alerts_count": alerts,
        "duress_count": duress,
        "pending_requests": pending,
        "by_category": by_category,
        "recent_logs": recent_logs,
        "recent_ops": recent_ops,
    }


@router.get("/clients")
async def clients(
    q: str = "",
    user=Depends(require_roles("AGENT", "ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    sql = """
        SELECT c.id, c.customer_number, c.first_name, c.last_name, c.kyc_status,
               u.email, u.phone,
               (SELECT count(*) FROM bank.accounts a WHERE a.customer_id = c.id) AS accounts_count
        FROM bank.customers c
        JOIN bank.users u ON u.id = c.user_id
        WHERE 1=1
    """
    params = {}
    if q:
        sql += " AND (c.first_name ILIKE :q OR c.last_name ILIKE :q OR u.email ILIKE :q OR c.customer_number ILIKE :q)"
        params["q"] = f"%{q}%"
    sql += " ORDER BY c.last_name LIMIT 100"
    rows = await db.execute(text(sql), params)
    return [
        {
            "id": str(r.id),
            "customer_number": r.customer_number,
            "first_name": r.first_name,
            "last_name": r.last_name,
            "email": r.email,
            "phone": r.phone,
            "kyc_status": r.kyc_status,
            "accounts_count": r.accounts_count,
        }
        for r in rows.fetchall()
    ]


@router.get("/clients/{client_id}")
async def client_detail(
    client_id: UUID, user=Depends(require_roles("AGENT", "ADMIN")), db: AsyncSession = Depends(get_db)
):
    r = await db.execute(
        text(
            """
            SELECT c.*, u.email, u.phone
            FROM bank.customers c JOIN bank.users u ON u.id = c.user_id
            WHERE c.id = :id
            """
        ),
        {"id": str(client_id)},
    )
    c = r.mappings().first()
    if not c:
        raise HTTPException(404, "Client introuvable")
    accs = (
        await db.execute(select(Account).where(Account.customer_id == client_id))
    ).scalars().all()
    accounts = []
    for a in accs:
        bal = await _balance(db, a.id)
        accounts.append(
            {
                "account_number": a.account_number,
                "account_type": a.account_type_code,
                "currency": a.currency,
                "balance": bal,
                "status": a.status,
            }
        )
    return {
        "id": str(c["id"]),
        "customer_number": c["customer_number"],
        "first_name": c["first_name"],
        "last_name": c["last_name"],
        "email": c["email"],
        "phone": c["phone"],
        "kyc_status": c["kyc_status"],
        "risk_rating": c["risk_rating"],
        "accounts": accounts,
    }


@router.get("/accounts")
async def accounts(user=Depends(require_roles("AGENT", "ADMIN")), db: AsyncSession = Depends(get_db)):
    rows = await db.execute(
        text(
            """
            SELECT a.id, a.account_number, a.account_type_code, a.currency, a.status,
                   c.first_name || ' ' || c.last_name AS holder_name
            FROM bank.accounts a
            JOIN bank.customers c ON c.id = a.customer_id
            ORDER BY a.opened_at DESC LIMIT 200
            """
        )
    )
    out = []
    for r in rows.fetchall():
        bal = await _balance(db, r.id)
        out.append(
            {
                "id": str(r.id),
                "account_number": r.account_number,
                "holder_name": r.holder_name,
                "account_type": r.account_type_code,
                "currency": r.currency,
                "balance": bal,
                "status": r.status,
            }
        )
    return out


@router.put("/accounts/{account_id}/status")
async def set_account_status(
    account_id: UUID,
    body: StatusUpdate,
    user=Depends(require_roles("AGENT", "ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    if body.status not in ("ACTIVE", "FROZEN", "CLOSED"):
        raise HTTPException(400, "Statut invalide")
    await db.execute(
        text("UPDATE bank.accounts SET status = :s, updated_at = now() WHERE id = :id"),
        {"s": body.status, "id": str(account_id)},
    )
    await db.commit()
    return {"ok": True}


@router.get("/operations")
async def operations(
    category: str = "",
    user=Depends(require_roles("AGENT", "ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    sql = """
        SELECT t.created_at, t.transaction_type, t.amount, t.currency, t.description,
               a.account_number,
               COALESCE(c.first_name || ' ' || c.last_name, '—') AS client_name
        FROM bank.transactions t
        LEFT JOIN bank.accounts a ON a.id = COALESCE(t.source_account_id, t.dest_account_id)
        LEFT JOIN bank.customers c ON c.id = a.customer_id
        WHERE t.status = 'COMPLETED'
    """
    params = {}
    if category:
        sql += " AND t.transaction_type = :cat"
        params["cat"] = category
    sql += " ORDER BY t.created_at DESC LIMIT 100"
    rows = await db.execute(text(sql), params)
    return [
        {
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "transaction_type": r.transaction_type,
            "amount": float(r.amount),
            "currency": r.currency,
            "description": r.description,
            "account_number": r.account_number,
            "client_name": r.client_name,
        }
        for r in rows.fetchall()
    ]


@router.post("/operations")
async def create_operation(
    body: AdminOpIn, user=Depends(require_roles("AGENT", "ADMIN")), db: AsyncSession = Depends(get_db)
):
    acc = (await db.execute(select(Account).where(Account.id == body.account_id))).scalar_one_or_none()
    if not acc or acc.status != "ACTIVE":
        raise HTTPException(400, "Compte invalide")

    ttype = body.type
    amount = body.amount
    desc = body.description or ttype

    if ttype in ("RETRAIT", "RET_CHQ", "AGIOS", "CHQ_RETOUR"):
        bal = await _balance(db, acc.id)
        if bal < amount and ttype != "CHQ_RETOUR":
            raise HTTPException(400, "Solde insuffisant")
        await db.execute(
            text(
                "UPDATE bank.account_balances SET ledger_balance = ledger_balance - :amt WHERE account_id = :id"
            ),
            {"amt": amount, "id": str(acc.id)},
        )
        src, dst = acc.id, None
        map_type = {
            "RETRAIT": "WITHDRAWAL",
            "RET_CHQ": "WITHDRAWAL",
            "AGIOS": "FEE",
            "CHQ_RETOUR": "FEE",
        }[ttype]
    elif ttype == "VERSEMENT":
        await db.execute(
            text(
                "UPDATE bank.account_balances SET ledger_balance = ledger_balance + :amt WHERE account_id = :id"
            ),
            {"amt": amount, "id": str(acc.id)},
        )
        src, dst = None, acc.id
        map_type = "DEPOSIT"
    elif ttype == "VIREMENT":
        if not body.target_account_number:
            raise HTTPException(400, "Compte bénéficiaire requis")
        target = (
            await db.execute(
                select(Account).where(Account.account_number == body.target_account_number)
            )
        ).scalar_one_or_none()
        if not target:
            raise HTTPException(404, "Compte bénéficiaire introuvable")
        bal = await _balance(db, acc.id)
        if bal < amount:
            raise HTTPException(400, "Solde insuffisant")
        await db.execute(
            text(
                "UPDATE bank.account_balances SET ledger_balance = ledger_balance - :amt WHERE account_id = :id"
            ),
            {"amt": amount, "id": str(acc.id)},
        )
        await db.execute(
            text(
                "UPDATE bank.account_balances SET ledger_balance = ledger_balance + :amt WHERE account_id = :id"
            ),
            {"amt": amount, "id": str(target.id)},
        )
        src, dst = acc.id, target.id
        map_type = "TRANSFER"
    else:
        raise HTTPException(400, "Type d'opération inconnu")

    tx = Transaction(
        id=uuid4(),
        reference=f"AGT{uuid4().hex[:10].upper()}",
        transaction_type=map_type,
        status="COMPLETED",
        source_account_id=src,
        dest_account_id=dst,
        amount=amount,
        currency=acc.currency,
        description=desc,
        initiated_by=UUID(user["id"]),
        completed_at=datetime.now(timezone.utc),
    )
    db.add(tx)
    await db.commit()
    return {"ok": True, "reference": tx.reference}


@router.post("/accounts")
async def open_account(
    body: OpenAccountIn, user=Depends(require_roles("AGENT", "ADMIN")), db: AsyncSession = Depends(get_db)
):
    # Simplified: create account + balance without full ledger function
    cust = (await db.execute(select(Customer).where(Customer.id == body.customer_id))).scalar_one_or_none()
    if not cust:
        raise HTTPException(404, "Client introuvable")
    branch = (
        await db.execute(text("SELECT id FROM bank.branches WHERE code = 'ALG-001' LIMIT 1"))
    ).scalar()
    if not branch:
        raise HTTPException(500, "Agence introuvable")

    acc_num = f"BNA{uuid4().hex[:8].upper()}"
    ledger_id = uuid4()
    # create a minimal ledger account
    await db.execute(
        text(
            """
            INSERT INTO bank.ledger_accounts (id, code, name, account_class, normal_side, currency, is_system)
            VALUES (:id, :code, :name, 'LIABILITY', 'CREDIT', :ccy, false)
            ON CONFLICT DO NOTHING
            """
        ),
        {
            "id": str(ledger_id),
            "code": f"CUST-{acc_num}",
            "name": f"Client {acc_num}",
            "ccy": body.currency,
        },
    )
    type_code = {"COURANT": "CURRENT", "EPARGNE": "SAVINGS"}.get(body.account_type, "CURRENT")
    # ensure account type exists
    await db.execute(
        text(
            """
            INSERT INTO bank.account_types (code, name) VALUES (:c, :n)
            ON CONFLICT (code) DO NOTHING
            """
        ),
        {"c": type_code, "n": body.account_type},
    )
    acc_id = uuid4()
    await db.execute(
        text(
            """
            INSERT INTO bank.accounts
              (id, account_number, customer_id, branch_id, account_type_code, currency, ledger_account_id, status)
            VALUES (:id, :num, :cid, :bid, :atype, :ccy, :lid, 'ACTIVE')
            """
        ),
        {
            "id": str(acc_id),
            "num": acc_num,
            "cid": str(body.customer_id),
            "bid": str(branch),
            "atype": type_code,
            "ccy": body.currency,
            "lid": str(ledger_id),
        },
    )
    await db.execute(
        text(
            """
            INSERT INTO bank.account_balances (account_id, currency, ledger_balance)
            VALUES (:id, :ccy, :bal)
            """
        ),
        {"id": str(acc_id), "ccy": body.currency, "bal": body.initial_balance},
    )
    await db.commit()
    return {"ok": True, "account_number": acc_num, "id": str(acc_id)}


@router.get("/requests")
async def list_requests(user=Depends(require_roles("AGENT", "ADMIN")), db: AsyncSession = Depends(get_db)):
    rows = await db.execute(
        text("SELECT * FROM bank.account_requests ORDER BY created_at DESC LIMIT 100")
    )
    return [
        {
            "id": str(r.id),
            "first_name": r.first_name,
            "last_name": r.last_name,
            "email": r.email,
            "phone": r.phone,
            "role": r.role,
            "account_type": r.account_type,
            "currency": r.currency,
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows.fetchall()
    ]


@router.post("/requests")
async def create_request(
    body: dict, user=Depends(require_roles("AGENT", "ADMIN")), db: AsyncSession = Depends(get_db)
):
    req = AccountRequest(
        first_name=body.get("first_name"),
        last_name=body.get("last_name"),
        email=body.get("email", "").lower(),
        phone=body.get("phone"),
        role="CLIENT",
        account_type=body.get("account_type"),
        currency=body.get("currency"),
        national_id=body.get("national_id"),
        message=body.get("message"),
        status="PENDING",
    )
    db.add(req)
    await db.commit()
    return {"ok": True}


@router.put("/requests/{req_id}")
async def decide_request(
    req_id: UUID,
    body: RequestDecision,
    user=Depends(require_roles("ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    req = (
        await db.execute(select(AccountRequest).where(AccountRequest.id == req_id))
    ).scalar_one_or_none()
    if not req or req.status != "PENDING":
        raise HTTPException(400, "Demande invalide")
    decision = body.decision.upper()
    if decision not in ("APPROVE", "REJECT"):
        raise HTTPException(400, "Décision invalide")
    req.status = "APPROVED" if decision == "APPROVE" else "REJECTED"
    req.decided_at = datetime.now(timezone.utc)
    req.decided_by = UUID(user["id"])
    # Full user/account creation on approve would go here (omitted for brevity — use seed pattern)
    await db.commit()
    return {"ok": True, "status": req.status}


@router.get("/logs")
async def logs(
    filter: str = "",
    user=Depends(require_roles("AGENT", "ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    sql = """
        SELECT se.occurred_at, se.event_type, se.severity, se.details, se.is_silent, u.email
        FROM bank.security_events se
        LEFT JOIN bank.users u ON u.id = se.user_id
        WHERE 1=1
    """
    if filter == "alerts":
        sql += " AND se.severity IN ('HIGH','CRITICAL')"
    elif filter == "silent":
        sql += " AND se.is_silent = true"
    elif filter == "audit":
        sql += " AND se.event_type IN ('LOGIN_SUCCESS','LOGIN_FAILED','PASSWORD_CHANGED')"
    sql += " ORDER BY se.occurred_at DESC LIMIT 100"
    rows = await db.execute(text(sql))
    return [
        {
            "occurred_at": r.occurred_at.isoformat() if r.occurred_at else None,
            "event_type": r.event_type,
            "severity": r.severity,
            "email": r.email,
            "message": (r.details or {}).get("message") or r.event_type,
            "details": r.details,
        }
        for r in rows.fetchall()
    ]


@router.get("/analysis")
async def analysis(user=Depends(require_roles("AGENT", "ADMIN")), db: AsyncSession = Depends(get_db)):
    bars = await db.execute(
        text(
            """
            SELECT
              COALESCE(SUM(CASE WHEN transaction_type IN ('DEPOSIT','TRANSFER') AND dest_account_id IS NOT NULL THEN amount ELSE 0 END),0) AS credit,
              COALESCE(SUM(CASE WHEN transaction_type IN ('WITHDRAWAL','FEE') OR source_account_id IS NOT NULL THEN amount ELSE 0 END),0) AS debit
            FROM bank.transactions WHERE currency='DZD' AND status='COMPLETED'
            """
        )
    )
    b = bars.fetchone()
    bar_data = [
        {"label": "Crédits", "value": float(b[0] or 0)},
        {"label": "Débits", "value": float(b[1] or 0)},
    ]
    conc = await db.execute(
        text(
            """
            SELECT c.first_name || ' ' || c.last_name AS name, SUM(ab.ledger_balance) AS bal
            FROM bank.account_balances ab
            JOIN bank.accounts a ON a.id = ab.account_id
            JOIN bank.customers c ON c.id = a.customer_id
            WHERE a.currency = 'DZD'
            GROUP BY c.id, name ORDER BY bal DESC LIMIT 5
            """
        )
    )
    rows = conc.fetchall()
    total = sum(float(r.bal or 0) for r in rows) or 1
    concentration = [
        {"name": r.name, "balance": float(r.bal or 0), "pct": round(float(r.bal or 0) / total * 100)}
        for r in rows
    ]
    avg = (
        await db.execute(
            text("SELECT COALESCE(AVG(amount),0) FROM bank.transactions WHERE status='COMPLETED'")
        )
    ).scalar()
    top = (
        await db.execute(
            text(
                """
                SELECT a.account_number FROM bank.account_balances ab
                JOIN bank.accounts a ON a.id = ab.account_id
                WHERE a.currency='DZD' ORDER BY ab.ledger_balance DESC LIMIT 1
                """
            )
        )
    ).scalar()
    alert_rate = 0
    return {
        "bars": bar_data,
        "concentration": concentration,
        "avg_op": float(avg or 0),
        "top_account": top or "—",
        "alert_rate": alert_rate,
    }


@router.get("/staff")
async def staff(user=Depends(require_roles("ADMIN")), db: AsyncSession = Depends(get_db)):
    rows = await db.execute(
        text(
            """
            SELECT e.id, e.employee_number, e.job_title, e.is_active,
                   u.email, u.status,
                   r.code AS role
            FROM bank.employees e
            JOIN bank.users u ON u.id = e.user_id
            LEFT JOIN bank.user_roles ur ON ur.user_id = u.id
            LEFT JOIN bank.roles r ON r.id = ur.role_id
            ORDER BY e.employee_number
            """
        )
    )
    return [
        {
            "id": str(r.id),
            "employee_number": r.employee_number,
            "full_name": r.email.split("@")[0],
            "email": r.email,
            "job_title": r.job_title,
            "role": r.role,
            "status": "ACTIVE" if r.is_active and r.status == "ACTIVE" else "SUSPENDED",
        }
        for r in rows.fetchall()
    ]


@router.put("/staff/{staff_id}/status")
async def set_staff_status(
    staff_id: UUID,
    body: StatusUpdate,
    user=Depends(require_roles("ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    emp = (await db.execute(select(Employee).where(Employee.id == staff_id))).scalar_one_or_none()
    if not emp:
        raise HTTPException(404, "Employé introuvable")
    active = body.status == "ACTIVE"
    emp.is_active = active
    await db.execute(
        text("UPDATE bank.users SET status = :s WHERE id = :uid"),
        {"s": "ACTIVE" if active else "SUSPENDED", "uid": str(emp.user_id)},
    )
    await db.commit()
    return {"ok": True}


@router.post("/change-password")
async def change_password(
    body: PasswordChange, user=Depends(require_roles("AGENT", "ADMIN")), db: AsyncSession = Depends(get_db)
):
    u = (await db.execute(select(User).where(User.id == UUID(user["id"])))).scalar_one()
    if not verify_password(body.current_password, u.password_hash):
        raise HTTPException(400, "Mot de passe actuel incorrect")
    u.password_hash = hash_password(body.new_password)
    await db.commit()
    return {"ok": True}


@router.get("/codes")
async def get_codes(user=Depends(require_roles("ADMIN")), db: AsyncSession = Depends(get_db)):
    return {
        "agent_code_hint": settings.AGENT_CODE[:2] + "••••",
        "admin_code_hint": settings.ADMIN_CODE[:2] + "••••",
    }


@router.put("/codes/agent")
async def update_agent_code(
    body: CodeUpdate, user=Depends(require_roles("ADMIN")), db: AsyncSession = Depends(get_db)
):
    settings.AGENT_CODE = body.code  # runtime only; persist if needed
    await db.execute(
        text(
            """
            INSERT INTO bank.system_parameters (key, value, updated_at)
            VALUES ('agent_code', :v, now())
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
            """
        ),
        {"v": body.code},
    )
    await db.commit()
    return {"ok": True}


@router.put("/codes/admin")
async def update_admin_code(
    body: CodeUpdate, user=Depends(require_roles("ADMIN")), db: AsyncSession = Depends(get_db)
):
    settings.ADMIN_CODE = body.code
    await db.execute(
        text(
            """
            INSERT INTO bank.system_parameters (key, value, updated_at)
            VALUES ('admin_code', :v, now())
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
            """
        ),
        {"v": body.code},
    )
    await db.commit()
    return {"ok": True}


@router.get("/export")
async def export_db(user=Depends(require_roles("ADMIN")), db: AsyncSession = Depends(get_db)):
    # Lightweight export of key tables
    data = {}
    for table in ("customers", "accounts", "transactions", "account_requests", "security_events"):
        rows = await db.execute(text(f"SELECT * FROM bank.{table} LIMIT 500"))
        data[table] = [dict(r) for r in rows.mappings().all()]
    return data
