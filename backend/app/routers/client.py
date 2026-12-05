from datetime import datetime, timezone, timedelta
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text, update
from app.core.database import get_db
from app.core.deps import require_roles
from app.core.security import verify_password, hash_password
from app.models.models import (
    User, Customer, Account, AccountBalance, Transaction, SecurityEvent
)
from app.schemas.schemas import (
    TransferIn, CashOpIn, ProfileUpdate, PasswordChange, DuressUpdate
)

router = APIRouter(prefix="/client", tags=["client"])


async def _get_customer(db, user: dict) -> Customer:
    r = await db.execute(select(Customer).where(Customer.user_id == UUID(user["id"])))
    c = r.scalar_one_or_none()
    if not c:
        raise HTTPException(404, "Profil client introuvable")
    return c


async def _balance(db, account_id: UUID) -> float:
    r = await db.execute(
        text("SELECT ledger_balance - hold_amount FROM bank.account_balances WHERE account_id = :id"),
        {"id": str(account_id)},
    )
    row = r.fetchone()
    return float(row[0]) if row else 0.0


async def _next_ref(prefix: str) -> str:
    return f"{prefix}{uuid4().hex[:10].upper()}"


@router.get("/dashboard")
async def dashboard(user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)):
    cust = await _get_customer(db, user)
    accs = (
        await db.execute(
            select(Account).where(Account.customer_id == cust.id, Account.status != "CLOSED")
        )
    ).scalars().all()

    accounts_out = []
    total_dzd = 0.0
    for a in accs:
        bal = await _balance(db, a.id)
        accounts_out.append(
            {
                "id": str(a.id),
                "account_number": a.account_number,
                "currency": a.currency,
                "account_type": a.account_type_code,
                "balance": bal,
                "status": a.status,
            }
        )
        if a.currency == "DZD":
            total_dzd += bal

    # recent tx
    acc_ids = [str(a.id) for a in accs]
    recent = []
    credit_30d = debit_30d = 0.0
    tx_count = 0
    if acc_ids:
        rows = await db.execute(
            text(
                """
                SELECT t.id, t.transaction_type, t.amount, t.currency, t.description,
                       t.created_at, t.source_account_id, t.dest_account_id
                FROM bank.transactions t
                WHERE t.status = 'COMPLETED'
                  AND (t.source_account_id::text = ANY(:ids) OR t.dest_account_id::text = ANY(:ids))
                ORDER BY t.created_at DESC LIMIT 15
                """
            ),
            {"ids": acc_ids},
        )
        for row in rows.fetchall():
            direction = "credit" if str(row.dest_account_id) in acc_ids and str(row.source_account_id) not in acc_ids else "debit"
            if str(row.source_account_id) in acc_ids and str(row.dest_account_id) in acc_ids:
                direction = "debit"  # internal transfer shown as debit on source side first
            recent.append(
                {
                    "id": str(row.id),
                    "transaction_type": row.transaction_type,
                    "amount": float(row.amount),
                    "currency": row.currency,
                    "description": row.description,
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                    "direction": direction,
                }
            )
        # 30d stats
        since = datetime.now(timezone.utc) - timedelta(days=30)
        stats = await db.execute(
            text(
                """
                SELECT
                  COALESCE(SUM(CASE WHEN dest_account_id::text = ANY(:ids) THEN amount ELSE 0 END),0) AS credit,
                  COALESCE(SUM(CASE WHEN source_account_id::text = ANY(:ids) THEN amount ELSE 0 END),0) AS debit,
                  COUNT(*) AS cnt
                FROM bank.transactions
                WHERE status='COMPLETED' AND created_at >= :since
                  AND (source_account_id::text = ANY(:ids) OR dest_account_id::text = ANY(:ids))
                """
            ),
            {"ids": acc_ids, "since": since},
        )
        s = stats.fetchone()
        credit_30d, debit_30d, tx_count = float(s[0]), float(s[1]), int(s[2])

    return {
        "total_dzd": total_dzd,
        "accounts_count": len(accounts_out),
        "tx_30d": tx_count,
        "accounts": accounts_out,
        "recent_tx": recent,
        "credit_30d": credit_30d,
        "debit_30d": debit_30d,
    }


@router.get("/accounts")
async def list_accounts(user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)):
    cust = await _get_customer(db, user)
    accs = (
        await db.execute(select(Account).where(Account.customer_id == cust.id))
    ).scalars().all()
    out = []
    for a in accs:
        bal = await _balance(db, a.id)
        out.append(
            {
                "id": str(a.id),
                "account_number": a.account_number,
                "currency": a.currency,
                "account_type": a.account_type_code,
                "balance": bal,
                "status": a.status,
            }
        )
    return out


@router.get("/accounts/{account_id}")
async def account_detail(
    account_id: UUID, user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)
):
    cust = await _get_customer(db, user)
    a = (
        await db.execute(
            select(Account).where(Account.id == account_id, Account.customer_id == cust.id)
        )
    ).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Compte introuvable")
    bal = await _balance(db, a.id)
    rows = await db.execute(
        text(
            """
            SELECT transaction_type, amount, currency, description, created_at,
                   source_account_id, dest_account_id
            FROM bank.transactions
            WHERE status='COMPLETED'
              AND (source_account_id = :aid OR dest_account_id = :aid)
            ORDER BY created_at DESC LIMIT 50
            """
        ),
        {"aid": str(account_id)},
    )
    txs = []
    for r in rows.fetchall():
        direction = "credit" if str(r.dest_account_id) == str(account_id) else "debit"
        txs.append(
            {
                "transaction_type": r.transaction_type,
                "amount": float(r.amount),
                "currency": r.currency,
                "description": r.description,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "direction": direction,
            }
        )
    return {
        "id": str(a.id),
        "account_number": a.account_number,
        "currency": a.currency,
        "account_type": a.account_type_code,
        "balance": bal,
        "status": a.status,
        "transactions": txs,
    }


@router.post("/transfer")
async def transfer(
    body: TransferIn, user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)
):
    cust = await _get_customer(db, user)
    src = (
        await db.execute(
            select(Account).where(Account.id == body.from_account_id, Account.customer_id == cust.id)
        )
    ).scalar_one_or_none()
    dst = (await db.execute(select(Account).where(Account.id == body.to_account_id))).scalar_one_or_none()
    if not src or not dst:
        raise HTTPException(404, "Compte introuvable")
    if src.currency != dst.currency:
        raise HTTPException(400, "Devises différentes — utilisez le change")
    if src.status != "ACTIVE" or dst.status != "ACTIVE":
        raise HTTPException(400, "Compte non actif")
    bal = await _balance(db, src.id)
    if bal < body.amount:
        raise HTTPException(400, "Solde insuffisant")

    # simple balance update (demo — production uses journal)
    await db.execute(
        text(
            "UPDATE bank.account_balances SET ledger_balance = ledger_balance - :amt, updated_at = now() WHERE account_id = :id"
        ),
        {"amt": body.amount, "id": str(src.id)},
    )
    await db.execute(
        text(
            "UPDATE bank.account_balances SET ledger_balance = ledger_balance + :amt, updated_at = now() WHERE account_id = :id"
        ),
        {"amt": body.amount, "id": str(dst.id)},
    )
    tx = Transaction(
        id=uuid4(),
        reference=await _next_ref("TRF"),
        transaction_type="TRANSFER",
        status="COMPLETED",
        source_account_id=src.id,
        dest_account_id=dst.id,
        amount=body.amount,
        currency=src.currency,
        dest_currency=dst.currency,
        dest_amount=body.amount,
        description=body.description or "Virement",
        initiated_by=UUID(user["id"]),
        completed_at=datetime.now(timezone.utc),
    )
    db.add(tx)
    await db.commit()
    return {"ok": True, "reference": tx.reference}


@router.post("/deposit")
async def deposit(
    body: CashOpIn, user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)
):
    cust = await _get_customer(db, user)
    acc = (
        await db.execute(
            select(Account).where(Account.id == body.account_id, Account.customer_id == cust.id)
        )
    ).scalar_one_or_none()
    if not acc or acc.status != "ACTIVE":
        raise HTTPException(400, "Compte invalide")
    await db.execute(
        text(
            "UPDATE bank.account_balances SET ledger_balance = ledger_balance + :amt, updated_at = now() WHERE account_id = :id"
        ),
        {"amt": body.amount, "id": str(acc.id)},
    )
    tx = Transaction(
        id=uuid4(),
        reference=await _next_ref("DEP"),
        transaction_type="DEPOSIT",
        status="COMPLETED",
        dest_account_id=acc.id,
        amount=body.amount,
        currency=acc.currency,
        description=body.description or "Dépôt espèces",
        initiated_by=UUID(user["id"]),
        completed_at=datetime.now(timezone.utc),
    )
    db.add(tx)
    await db.commit()
    return {"ok": True, "reference": tx.reference}


@router.post("/withdraw")
async def withdraw(
    body: CashOpIn, user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)
):
    cust = await _get_customer(db, user)
    acc = (
        await db.execute(
            select(Account).where(Account.id == body.account_id, Account.customer_id == cust.id)
        )
    ).scalar_one_or_none()
    if not acc or acc.status != "ACTIVE":
        raise HTTPException(400, "Compte invalide")
    bal = await _balance(db, acc.id)
    if bal < body.amount:
        raise HTTPException(400, "Solde insuffisant")
    await db.execute(
        text(
            "UPDATE bank.account_balances SET ledger_balance = ledger_balance - :amt, updated_at = now() WHERE account_id = :id"
        ),
        {"amt": body.amount, "id": str(acc.id)},
    )
    tx = Transaction(
        id=uuid4(),
        reference=await _next_ref("WDR"),
        transaction_type="WITHDRAWAL",
        status="COMPLETED",
        source_account_id=acc.id,
        amount=body.amount,
        currency=acc.currency,
        description=body.description or "Retrait espèces",
        initiated_by=UUID(user["id"]),
        completed_at=datetime.now(timezone.utc),
    )
    db.add(tx)
    await db.commit()
    return {"ok": True, "reference": tx.reference}


@router.get("/beneficiaries")
async def beneficiaries(user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)):
    # simplified: other accounts of same customer
    cust = await _get_customer(db, user)
    accs = (
        await db.execute(select(Account).where(Account.customer_id == cust.id, Account.status == "ACTIVE"))
    ).scalars().all()
    return [
        {"name": a.account_number, "account_number": a.account_number, "id": str(a.id)}
        for a in accs
    ]


@router.put("/profile")
async def update_profile(
    body: ProfileUpdate, user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)
):
    cust = await _get_customer(db, user)
    if body.first_name:
        cust.first_name = body.first_name
    if body.last_name:
        cust.last_name = body.last_name
    if body.phone is not None:
        u = (await db.execute(select(User).where(User.id == UUID(user["id"])))).scalar_one()
        u.phone = body.phone
    if body.address is not None:
        cust.address = body.address
    if body.preferred_language:
        u = (await db.execute(select(User).where(User.id == UUID(user["id"])))).scalar_one()
        u.preferred_language = body.preferred_language
    await db.commit()
    return {"ok": True}


@router.put("/duress-pin")
async def update_duress(
    body: DuressUpdate, user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)
):
    u = (await db.execute(select(User).where(User.id == UUID(user["id"])))).scalar_one()
    u.duress_pin_hash = hash_password(body.pin)
    u.duress_pin_set_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True}


@router.post("/change-password")
async def change_password(
    body: PasswordChange, user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)
):
    u = (await db.execute(select(User).where(User.id == UUID(user["id"])))).scalar_one()
    if not verify_password(body.current_password, u.password_hash):
        raise HTTPException(400, "Mot de passe actuel incorrect")
    u.password_hash = hash_password(body.new_password)
    await db.commit()
    return {"ok": True}


@router.get("/security-logs")
async def security_logs(user=Depends(require_roles("CLIENT")), db: AsyncSession = Depends(get_db)):
    rows = await db.execute(
        text(
            """
            SELECT event_type, severity, details, occurred_at
            FROM bank.security_events
            WHERE user_id = :uid AND is_silent = false
            ORDER BY occurred_at DESC LIMIT 10
            """
        ),
        {"uid": user["id"]},
    )
    return [
        {
            "event_type": r.event_type,
            "severity": r.severity,
            "details": r.details,
            "occurred_at": r.occurred_at.isoformat() if r.occurred_at else None,
        }
        for r in rows.fetchall()
    ]


@router.get("/statement")
async def statement(
    account_id: UUID,
    from_date: str = "",
    to_date: str = "",
    user=Depends(require_roles("CLIENT")),
    db: AsyncSession = Depends(get_db),
):
    cust = await _get_customer(db, user)
    a = (
        await db.execute(
            select(Account).where(Account.id == account_id, Account.customer_id == cust.id)
        )
    ).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Compte introuvable")

    params = {"aid": str(account_id)}
    clauses = ["(source_account_id = :aid OR dest_account_id = :aid)", "status = 'COMPLETED'"]
    if from_date:
        clauses.append("created_at >= :from_d")
        params["from_d"] = from_date
    if to_date:
        clauses.append("created_at < (:to_d::date + interval '1 day')")
        params["to_d"] = to_date

    rows = await db.execute(
        text(
            f"""
            SELECT created_at, description, transaction_type, amount, currency,
                   source_account_id, dest_account_id
            FROM bank.transactions
            WHERE {' AND '.join(clauses)}
            ORDER BY created_at ASC
            """
        ),
        params,
    )
    bal = 0.0  # running balance approximation from 0 for demo
    lines = []
    for r in rows.fetchall():
        is_credit = str(r.dest_account_id) == str(account_id)
        debit = 0.0 if is_credit else float(r.amount)
        credit = float(r.amount) if is_credit else 0.0
        bal += credit - debit
        lines.append(
            {
                "date": r.created_at.isoformat() if r.created_at else None,
                "label": r.description or r.transaction_type,
                "debit": debit or None,
                "credit": credit or None,
                "balance": bal,
            }
        )
    closing = await _balance(db, a.id)
    return {
        "account_number": a.account_number,
        "currency": a.currency,
        "customer_name": f"{cust.first_name} {cust.last_name}",
        "customer_number": cust.customer_number,
        "address": cust.address,
        "from_date": from_date or None,
        "to_date": to_date or None,
        "lines": lines,
        "closing_balance": closing,
    }
