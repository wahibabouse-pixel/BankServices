-- =============================================================================
-- BankServices Enterprise — COMPLETE DATABASE IN ONE FILE (PostgreSQL 15+)
-- Contents, in dependency order: 01 schema | 02 indexes | 03 functions | 04 triggers
--                                05 views  | 06 security | 07 seed (demo) data
-- Plain SQL only (no psql meta-commands): runs in pgAdmin Query Tool or psql -f.
-- Run on an EMPTY database, as a role allowed to CREATE EXTENSION pgcrypto and CREATE ROLE.
-- Production-safe seed: no demo users, no demo balances, no simulated FX rates. (Dev data: BankServices_DevSeed.sql)
-- FIXED EDITION: appointment overlap constraint repaired; premature GRANTs removed; header/comments corrected.
-- =============================================================================

-- #############################################################################
-- ##  PART: 01_schema.sql
-- #############################################################################
-- =============================================================================
-- BankServices Enterprise — 01_schema.sql
-- Tables, constraints, sequences. PostgreSQL 15+. Schema: bank
-- Conventions:
--   * Money            : NUMERIC(19,4)     (never FLOAT/DOUBLE)
--   * FX rates         : NUMERIC(20,10)
--   * Timestamps       : TIMESTAMPTZ
--   * Enumerations     : TEXT + CHECK  (friendlier to SQLAlchemy 2.0 / Alembic than PG ENUM)
--   * Currency safety  : composite FKs (id, currency) so a row can never reference
--                        an account / ledger account of a different currency.
-- =============================================================================
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;   -- digest() for hashing
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public; -- exclusion constraints (appointments overlap)
CREATE SCHEMA IF NOT EXISTS bank;
SET search_path = bank, public;

-- ============================ MODULE 14a: CURRENCIES =========================
CREATE TABLE currencies (
    code         CHAR(3)     PRIMARY KEY CHECK (code ~ '^[A-Z]{3}$'),
    name         TEXT        NOT NULL,
    minor_units  SMALLINT    NOT NULL DEFAULT 2 CHECK (minor_units BETWEEN 0 AND 4),
    is_base      BOOLEAN     NOT NULL DEFAULT FALSE,
    is_active    BOOLEAN     NOT NULL DEFAULT TRUE
);
CREATE UNIQUE INDEX ux_currencies_single_base ON currencies (is_base) WHERE is_base;

-- ============================ MODULE 2: RBAC =================================
CREATE TABLE roles (
    id          SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE CHECK (code ~ '^[A-Z_]+$'),
    name        TEXT NOT NULL,
    description TEXT
);
CREATE TABLE permissions (
    id          SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE CHECK (code ~ '^[a-z_]+:[a-z_]+$'),
    description TEXT
);
CREATE TABLE role_permissions (
    role_id       SMALLINT NOT NULL REFERENCES roles(id)       ON DELETE CASCADE,
    permission_id SMALLINT NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

-- ============================ MODULE 1: USERS ================================
CREATE TABLE users (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email                 TEXT        NOT NULL CHECK (email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    phone                 TEXT,
    password_hash         TEXT        NOT NULL,                 -- Argon2id (computed by the application)
    -- Feature 8: secondary PIN for silent emergency (duress) alerts. Hashed with Argon2id too.
    duress_pin_hash       TEXT,
    duress_pin_set_at     TIMESTAMPTZ,
    discreet_mode_enabled BOOLEAN     NOT NULL DEFAULT FALSE,   -- hide balances in the UI
    status                TEXT        NOT NULL DEFAULT 'PENDING'
                          CHECK (status IN ('PENDING','ACTIVE','LOCKED','SUSPENDED','CLOSED')),
    failed_login_count    INTEGER     NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
    locked_until          TIMESTAMPTZ,
    mfa_enabled           BOOLEAN     NOT NULL DEFAULT FALSE,
    mfa_secret_encrypted  TEXT,
    preferred_language    TEXT        NOT NULL DEFAULT 'fr' CHECK (preferred_language IN ('ar','fr')),
    last_login_at         TIMESTAMPTZ,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_users_duress_differs CHECK (duress_pin_hash IS NULL OR duress_pin_hash <> password_hash),
    CONSTRAINT ck_users_duress_ts      CHECK ((duress_pin_hash IS NULL) = (duress_pin_set_at IS NULL))
);
CREATE UNIQUE INDEX ux_users_email_lower ON users (lower(email));
CREATE UNIQUE INDEX ux_users_phone ON users (phone) WHERE phone IS NOT NULL;

CREATE TABLE user_roles (
    user_id    UUID     NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role_id    SMALLINT NOT NULL REFERENCES roles(id),
    granted_by UUID REFERENCES users(id),
    granted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, role_id)
);

CREATE TABLE refresh_tokens (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash  CHAR(64)    NOT NULL UNIQUE,         -- SHA-256 of the token; the token itself is never stored
    family_id   UUID        NOT NULL,                -- rotation family: reuse of a revoked token revokes the family
    issued_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL,
    revoked_at  TIMESTAMPTZ,
    replaced_by UUID REFERENCES refresh_tokens(id),
    ip_address  INET,
    user_agent  TEXT,
    CHECK (expires_at > issued_at)
);

CREATE TABLE security_events (          -- append-only (see 04_triggers / 06_security)
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     UUID REFERENCES users(id),
    event_type  TEXT NOT NULL CHECK (event_type IN
                ('LOGIN_SUCCESS','LOGIN_FAILED','ACCOUNT_LOCKED','TOKEN_REUSE_DETECTED','MFA_FAILED',
                 'PASSWORD_CHANGED','PERMISSION_DENIED','DURESS_PIN_USED','SUSPICIOUS_ACTIVITY')),
    severity    TEXT NOT NULL DEFAULT 'INFO' CHECK (severity IN ('INFO','WARNING','HIGH','CRITICAL')),
    is_silent   BOOLEAN NOT NULL DEFAULT FALSE,      -- TRUE = never shown to the end user (duress)
    ip_address  INET,
    user_agent  TEXT,
    details     JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================ MODULE 4: BRANCHES & EMPLOYEES =================
CREATE TABLE branches (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code       TEXT NOT NULL UNIQUE CHECK (code ~ '^[A-Z0-9_-]+$'),
    name       TEXT NOT NULL,
    wilaya     TEXT,
    address    TEXT,
    phone      TEXT,
    is_active  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE employees (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL UNIQUE REFERENCES users(id),
    branch_id       UUID NOT NULL REFERENCES branches(id),
    employee_number TEXT NOT NULL UNIQUE,
    job_title       TEXT NOT NULL CHECK (job_title IN ('AGENT','BRANCH_MANAGER','COMPLIANCE_OFFICER','ADMIN_STAFF')),
    hired_on        DATE,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================ MODULE 3: CUSTOMERS ============================
CREATE TABLE customers (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL UNIQUE REFERENCES users(id),
    customer_number     TEXT NOT NULL UNIQUE,
    customer_type       TEXT NOT NULL DEFAULT 'INDIVIDUAL' CHECK (customer_type IN ('INDIVIDUAL','BUSINESS')),
    first_name          TEXT NOT NULL,
    last_name           TEXT NOT NULL,
    date_of_birth       DATE,
    national_id_hash    CHAR(64) UNIQUE,         -- SHA-256 of the national ID (lookup/uniqueness, no plaintext)
    national_id_encrypted TEXT,                  -- application-level encryption
    nationality         TEXT,
    address             TEXT,
    wilaya              TEXT,
    home_branch_id      UUID REFERENCES branches(id),
    kyc_status          TEXT NOT NULL DEFAULT 'NOT_STARTED'
                        CHECK (kyc_status IN ('NOT_STARTED','PENDING','APPROVED','REJECTED','EXPIRED')),
    kyc_reviewed_at     TIMESTAMPTZ,
    monthly_income      NUMERIC(19,4) CHECK (monthly_income IS NULL OR monthly_income >= 0),
    income_currency     CHAR(3) REFERENCES currencies(code),
    risk_rating         TEXT NOT NULL DEFAULT 'LOW' CHECK (risk_rating IN ('LOW','MEDIUM','HIGH')),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_customers_income_ccy CHECK ((monthly_income IS NULL) = (income_currency IS NULL))
);
CREATE TABLE customer_documents (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id   UUID NOT NULL REFERENCES customers(id),
    document_type TEXT NOT NULL CHECK (document_type IN
                  ('NATIONAL_ID','PASSPORT','PROOF_OF_ADDRESS','PAYSLIP','BANK_STATEMENT','OTHER')),
    file_reference TEXT NOT NULL,                  -- path / object-storage key, never the file itself
    file_sha256    CHAR(64),
    status        TEXT NOT NULL DEFAULT 'UPLOADED' CHECK (status IN ('UPLOADED','VERIFIED','REJECTED','EXPIRED')),
    uploaded_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_by   UUID REFERENCES users(id),
    reviewed_at   TIMESTAMPTZ,
    expires_on    DATE
);

-- ============================ MODULE 8a: CHART OF ACCOUNTS ===================
CREATE TABLE ledger_accounts (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code          TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    account_class TEXT NOT NULL CHECK (account_class IN ('ASSET','LIABILITY','EQUITY','REVENUE','EXPENSE','CLEARING')),
    normal_side   TEXT NOT NULL CHECK (normal_side IN ('DEBIT','CREDIT')),
    currency      CHAR(3) NOT NULL REFERENCES currencies(code),
    is_system     BOOLEAN NOT NULL DEFAULT FALSE,
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (id, currency),                     -- target of composite FKs
    CONSTRAINT ck_ledger_normal_side CHECK (
        account_class = 'CLEARING'
        OR (account_class IN ('ASSET','EXPENSE') AND normal_side = 'DEBIT')
        OR (account_class IN ('LIABILITY','EQUITY','REVENUE') AND normal_side = 'CREDIT'))
);

-- ============================ MODULE 5: ACCOUNTS =============================
CREATE TABLE account_types (
    code               TEXT PRIMARY KEY CHECK (code ~ '^[A-Z_]+$'),
    name               TEXT NOT NULL,
    allows_overdraft   BOOLEAN NOT NULL DEFAULT FALSE,
    min_balance        NUMERIC(19,4) NOT NULL DEFAULT 0 CHECK (min_balance >= 0),
    annual_interest_rate NUMERIC(7,4) NOT NULL DEFAULT 0 CHECK (annual_interest_rate >= 0),
    is_active          BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE SEQUENCE account_number_seq START 1000000001;

CREATE TABLE accounts (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_number    TEXT NOT NULL UNIQUE,   -- SIMULATED identifier (not an official IBAN/RIB)
    customer_id       UUID NOT NULL REFERENCES customers(id),
    branch_id         UUID NOT NULL REFERENCES branches(id),
    account_type_code TEXT NOT NULL REFERENCES account_types(code),
    currency          CHAR(3) NOT NULL REFERENCES currencies(code),
    ledger_account_id UUID NOT NULL UNIQUE,
    status            TEXT NOT NULL DEFAULT 'ACTIVE'
                      CHECK (status IN ('PENDING','ACTIVE','FROZEN','DORMANT','CLOSED')),
    opened_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at         TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (id, currency),
    FOREIGN KEY (ledger_account_id, currency) REFERENCES ledger_accounts (id, currency),
    CONSTRAINT ck_accounts_closed CHECK ((status = 'CLOSED') = (closed_at IS NOT NULL))
);

-- MODULE 6: cached balances. The LEDGER is the source of truth; this table is a performance cache
-- that is updated ONLY by the journal-posting trigger, inside the same transaction.
CREATE TABLE account_balances (
    account_id      UUID PRIMARY KEY,
    currency        CHAR(3) NOT NULL,
    ledger_balance  NUMERIC(19,4) NOT NULL DEFAULT 0,                     -- sum(credits - debits) on the customer ledger account
    hold_amount     NUMERIC(19,4) NOT NULL DEFAULT 0 CHECK (hold_amount >= 0), -- earmarked: cooling-off, vault allocations
    overdraft_limit NUMERIC(19,4) NOT NULL DEFAULT 0 CHECK (overdraft_limit >= 0),
    available_balance NUMERIC(19,4) GENERATED ALWAYS AS (ledger_balance - hold_amount) STORED,
    version         BIGINT NOT NULL DEFAULT 0,
    last_journal_entry_id UUID,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (account_id, currency) REFERENCES accounts (id, currency),
    CONSTRAINT ck_balance_no_overspend CHECK (ledger_balance + overdraft_limit >= 0),
    CONSTRAINT ck_balance_available_ok CHECK (ledger_balance - hold_amount + overdraft_limit >= 0)
);

CREATE TABLE account_status_history (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id UUID NOT NULL REFERENCES accounts(id),
    old_status TEXT,
    new_status TEXT NOT NULL,
    reason     TEXT,
    changed_by UUID REFERENCES users(id),
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================ MODULE 10a: BENEFICIARIES ======================
CREATE TABLE beneficiaries (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id            UUID NOT NULL REFERENCES customers(id),
    beneficiary_account_id UUID NOT NULL REFERENCES accounts(id),
    alias                  TEXT NOT NULL,
    status                 TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','REMOVED')),
    is_trusted             BOOLEAN NOT NULL DEFAULT FALSE,   -- manually trusted: skips cooling-off
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),   -- used for "new beneficiary" detection
    UNIQUE (customer_id, beneficiary_account_id)
);

-- ============================ MODULE 7 + 10b: TRANSACTIONS ===================
CREATE TABLE transactions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reference           TEXT NOT NULL UNIQUE,
    transaction_type    TEXT NOT NULL CHECK (transaction_type IN
                        ('DEPOSIT','WITHDRAWAL','TRANSFER','FX_EXCHANGE','FEE','LOAN_DISBURSEMENT',
                         'LOAN_REPAYMENT','CARD_PAYMENT','PAYMENT_LINK','ADJUSTMENT')),
    status              TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN
                        ('PENDING','PENDING_COOLING_OFF','PENDING_REVIEW','COMPLETED','FAILED','CANCELLED','REVERSED')),
    source_account_id   UUID,
    dest_account_id     UUID,
    amount              NUMERIC(19,4) NOT NULL CHECK (amount > 0),       -- in `currency` (source side)
    currency            CHAR(3) NOT NULL REFERENCES currencies(code),
    dest_currency       CHAR(3),
    dest_amount         NUMERIC(19,4) CHECK (dest_amount IS NULL OR dest_amount > 0),
    exchange_rate       NUMERIC(20,10) CHECK (exchange_rate IS NULL OR exchange_rate > 0), -- exact rate used, frozen forever
    fee_amount          NUMERIC(19,4) NOT NULL DEFAULT 0 CHECK (fee_amount >= 0),
    description         TEXT,
    initiated_by        UUID REFERENCES users(id),
    beneficiary_id      UUID REFERENCES beneficiaries(id),
    cooling_off_until   TIMESTAMPTZ,            -- Feature 7: scam protection for new beneficiaries
    failure_reason      TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at        TIMESTAMPTZ,
    FOREIGN KEY (source_account_id, currency)      REFERENCES accounts (id, currency),
    FOREIGN KEY (dest_account_id,   dest_currency) REFERENCES accounts (id, currency),
    CONSTRAINT ck_tx_dest_pair   CHECK ((dest_account_id IS NULL) = (dest_currency IS NULL)),
    CONSTRAINT ck_tx_has_account CHECK (source_account_id IS NOT NULL OR dest_account_id IS NOT NULL),
    CONSTRAINT ck_tx_deposit     CHECK (transaction_type <> 'DEPOSIT'
                                        OR (source_account_id IS NULL AND dest_account_id IS NOT NULL)),
    CONSTRAINT ck_tx_withdrawal  CHECK (transaction_type <> 'WITHDRAWAL'
                                        OR (source_account_id IS NOT NULL AND dest_account_id IS NULL)),
    CONSTRAINT ck_tx_transfer    CHECK (transaction_type <> 'TRANSFER'
                                        OR (source_account_id IS NOT NULL AND dest_account_id IS NOT NULL
                                            AND source_account_id <> dest_account_id AND currency = dest_currency)),
    CONSTRAINT ck_tx_fx          CHECK (transaction_type <> 'FX_EXCHANGE'
                                        OR (source_account_id IS NOT NULL AND dest_account_id IS NOT NULL
                                            AND currency <> dest_currency AND dest_amount IS NOT NULL
                                            AND exchange_rate IS NOT NULL)),
    CONSTRAINT ck_tx_cooling     CHECK (status <> 'PENDING_COOLING_OFF' OR cooling_off_until IS NOT NULL),
    CONSTRAINT ck_tx_completed   CHECK (status NOT IN ('COMPLETED','REVERSED') OR completed_at IS NOT NULL)
);
CREATE SEQUENCE transaction_reference_seq START 100000;

-- ============================ MODULE 19: IDEMPOTENCY =========================
CREATE TABLE idempotency_records (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id),
    idempotency_key UUID NOT NULL,
    endpoint        TEXT NOT NULL,
    request_hash    CHAR(64) NOT NULL,          -- SHA-256 of the canonical payload
    status          TEXT NOT NULL DEFAULT 'IN_PROGRESS' CHECK (status IN ('IN_PROGRESS','COMPLETED','FAILED')),
    transaction_id  UUID REFERENCES transactions(id),
    response_code   SMALLINT,
    response_body   JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ NOT NULL DEFAULT now() + interval '24 hours',
    CONSTRAINT ux_idempotency_user_key UNIQUE (user_id, idempotency_key)
);

-- ============================ MODULE 8/9: DOUBLE-ENTRY LEDGER ================
CREATE TABLE accounting_periods (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    period_start DATE NOT NULL UNIQUE,
    period_end   DATE NOT NULL,
    status       TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','CLOSED')),
    closed_at    TIMESTAMPTZ,
    closed_by    UUID REFERENCES users(id),
    CHECK (period_end >= period_start),
    EXCLUDE USING gist (daterange(period_start, period_end, '[]') WITH &&)   -- periods never overlap
);
CREATE TABLE journal_entries (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entry_number   BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE,
    transaction_id UUID REFERENCES transactions(id),
    period_id      UUID NOT NULL REFERENCES accounting_periods(id),
    entry_type     TEXT NOT NULL DEFAULT 'STANDARD' CHECK (entry_type IN ('STANDARD','REVERSAL','ADJUSTMENT','OPENING')),
    status         TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','POSTED')),
    description    TEXT,
    value_date     DATE NOT NULL DEFAULT current_date,
    created_by     UUID REFERENCES users(id),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    posted_at      TIMESTAMPTZ,
    CONSTRAINT ck_journal_posted_ts CHECK ((status = 'POSTED') = (posted_at IS NOT NULL))
);
CREATE TABLE journal_lines (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    journal_entry_id  UUID     NOT NULL REFERENCES journal_entries(id),
    line_number       SMALLINT NOT NULL CHECK (line_number > 0),
    ledger_account_id UUID     NOT NULL,
    currency          CHAR(3)  NOT NULL,
    debit             NUMERIC(19,4) NOT NULL DEFAULT 0 CHECK (debit  >= 0),
    credit            NUMERIC(19,4) NOT NULL DEFAULT 0 CHECK (credit >= 0),
    memo              TEXT,
    UNIQUE (journal_entry_id, line_number),
    FOREIGN KEY (ledger_account_id, currency) REFERENCES ledger_accounts (id, currency),
    CONSTRAINT ck_line_one_side CHECK ((debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0))
);
CREATE TABLE ledger_reversals (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    original_entry_id UUID NOT NULL UNIQUE REFERENCES journal_entries(id),   -- an entry can be reversed once
    reversal_entry_id UUID NOT NULL UNIQUE REFERENCES journal_entries(id),
    reason            TEXT NOT NULL,
    reversed_by       UUID REFERENCES users(id),
    reversed_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (original_entry_id <> reversal_entry_id)
);

-- ============================ MODULE 14b: FX =================================
CREATE TABLE exchange_rates (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    base_currency  CHAR(3) NOT NULL REFERENCES currencies(code),
    quote_currency CHAR(3) NOT NULL REFERENCES currencies(code),
    rate           NUMERIC(20,10) NOT NULL CHECK (rate > 0),   -- 1 base = rate quote
    source         TEXT NOT NULL DEFAULT 'SIMULATED' CHECK (source IN ('SIMULATED','MANUAL','PROVIDER')),
    valid_from     TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by     UUID REFERENCES users(id),
    CHECK (base_currency <> quote_currency),
    UNIQUE (base_currency, quote_currency, valid_from)
);
-- Feature 2: automatic exchange when the target rate is reached
CREATE TABLE fx_limit_orders (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id       UUID NOT NULL REFERENCES customers(id),
    source_account_id UUID NOT NULL,
    source_currency   CHAR(3) NOT NULL,
    dest_account_id   UUID NOT NULL,
    dest_currency     CHAR(3) NOT NULL,
    source_amount     NUMERIC(19,4) NOT NULL CHECK (source_amount > 0),
    target_rate       NUMERIC(20,10) NOT NULL CHECK (target_rate > 0),  -- execute when rate(source->dest) >= target
    status            TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','EXECUTED','CANCELLED','EXPIRED','FAILED')),
    expires_at        TIMESTAMPTZ NOT NULL,
    transaction_id    UUID REFERENCES transactions(id),
    failure_reason    TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    executed_at       TIMESTAMPTZ,
    FOREIGN KEY (source_account_id, source_currency) REFERENCES accounts (id, currency),
    FOREIGN KEY (dest_account_id,   dest_currency)   REFERENCES accounts (id, currency),
    CONSTRAINT ck_fxo_diff_ccy  CHECK (source_currency <> dest_currency),
    CONSTRAINT ck_fxo_executed  CHECK ((status = 'EXECUTED') = (transaction_id IS NOT NULL))
);
CREATE TABLE fx_execution_history (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id       UUID NOT NULL REFERENCES fx_limit_orders(id),
    attempted_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    rate_observed  NUMERIC(20,10),
    outcome        TEXT NOT NULL CHECK (outcome IN ('EXECUTED','SKIPPED_RATE_NOT_REACHED','EXPIRED','FAILED')),
    transaction_id UUID REFERENCES transactions(id),
    message        TEXT
);

-- ============================ MODULE 11: CARDS, SUBSCRIPTIONS, BLOCKS ========
CREATE TABLE merchants (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    normalized_name TEXT NOT NULL UNIQUE,
    category        TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE bank_cards (               -- SIMULATION: no real PAN, no CVV, ever.
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id      UUID NOT NULL REFERENCES customers(id),
    account_id       UUID NOT NULL REFERENCES accounts(id),
    card_token_hash  CHAR(64) NOT NULL UNIQUE,   -- hash of the simulated PAN
    last4            CHAR(4) NOT NULL CHECK (last4 ~ '^[0-9]{4}$'),
    card_kind        TEXT NOT NULL DEFAULT 'PHYSICAL' CHECK (card_kind IN ('PHYSICAL','VIRTUAL')),
    is_single_use    BOOLEAN NOT NULL DEFAULT FALSE,     -- Feature 3: disposable card
    status           TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','BLOCKED','USED','EXPIRED','CANCELLED')),
    expiry_month     SMALLINT NOT NULL CHECK (expiry_month BETWEEN 1 AND 12),
    expiry_year      SMALLINT NOT NULL CHECK (expiry_year BETWEEN 2024 AND 2100),
    spending_limit   NUMERIC(19,4) CHECK (spending_limit IS NULL OR spending_limit > 0),
    used_at          TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_card_single_use_virtual CHECK (NOT is_single_use OR card_kind = 'VIRTUAL'),
    CONSTRAINT ck_card_used_single_use    CHECK (status <> 'USED' OR is_single_use)
);
CREATE TABLE card_transactions (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    card_id        UUID NOT NULL REFERENCES bank_cards(id),
    merchant_id    UUID REFERENCES merchants(id),
    transaction_id UUID REFERENCES transactions(id),
    amount         NUMERIC(19,4) NOT NULL CHECK (amount > 0),
    currency       CHAR(3) NOT NULL REFERENCES currencies(code),
    status         TEXT NOT NULL CHECK (status IN ('AUTHORIZED','SETTLED','DECLINED','REVERSED')),
    decline_reason TEXT,
    occurred_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_ctx_decline CHECK (status <> 'DECLINED' OR decline_reason IS NOT NULL)
);
CREATE TABLE subscriptions (            -- recurring-payment tracking (Feature 4)
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id      UUID NOT NULL REFERENCES customers(id),
    account_id       UUID NOT NULL REFERENCES accounts(id),
    merchant_id      UUID NOT NULL REFERENCES merchants(id),
    amount           NUMERIC(19,4) NOT NULL CHECK (amount > 0),
    currency         CHAR(3) NOT NULL REFERENCES currencies(code),
    frequency        TEXT NOT NULL CHECK (frequency IN ('WEEKLY','MONTHLY','QUARTERLY','YEARLY')),
    status           TEXT NOT NULL DEFAULT 'DETECTED' CHECK (status IN ('DETECTED','CONFIRMED','DISMISSED','CANCELLED')),
    confidence_score NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (confidence_score BETWEEN 0 AND 100),
    first_seen_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_charged_at  TIMESTAMPTZ,
    next_expected_at TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (customer_id, account_id, merchant_id)
);
CREATE TABLE subscription_transactions (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    subscription_id     UUID NOT NULL REFERENCES subscriptions(id),
    card_transaction_id UUID NOT NULL UNIQUE REFERENCES card_transactions(id),
    charged_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE merchant_blocks (          -- Feature 4: "Merchant Block"
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES customers(id),
    merchant_id UUID NOT NULL REFERENCES merchants(id),
    card_id     UUID REFERENCES bank_cards(id),      -- NULL = block on every card of the customer
    reason      TEXT,
    blocked_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    unblocked_at TIMESTAMPTZ
);
CREATE UNIQUE INDEX ux_merchant_blocks_active
    ON merchant_blocks (customer_id, merchant_id, COALESCE(card_id, '00000000-0000-0000-0000-000000000000'::uuid))
    WHERE unblocked_at IS NULL;

-- ============================ MODULE 13: SAVINGS GOALS =======================
CREATE TABLE savings_goals (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id        UUID NOT NULL REFERENCES customers(id),
    account_id         UUID NOT NULL,
    currency           CHAR(3) NOT NULL,
    name               TEXT NOT NULL,
    target_amount      NUMERIC(19,4) NOT NULL CHECK (target_amount > 0),
    current_amount     NUMERIC(19,4) NOT NULL DEFAULT 0 CHECK (current_amount >= 0),  -- = funds held on the account
    target_date        DATE,
    status             TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','COMPLETED','CANCELLED')),
    round_up_enabled   BOOLEAN NOT NULL DEFAULT FALSE,                -- Feature 5: spare-change rule
    round_up_increment NUMERIC(19,4) NOT NULL DEFAULT 100 CHECK (round_up_increment > 0),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (account_id, currency) REFERENCES accounts (id, currency)
);
CREATE TABLE savings_goal_transactions (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    goal_id               UUID NOT NULL REFERENCES savings_goals(id),
    movement_type         TEXT NOT NULL CHECK (movement_type IN ('ALLOCATE','RELEASE','ROUND_UP')),
    amount                NUMERIC(19,4) NOT NULL CHECK (amount > 0),
    balance_after         NUMERIC(19,4) NOT NULL CHECK (balance_after >= 0),
    source_transaction_id UUID REFERENCES transactions(id),
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================ MODULE 10c: PAYMENT LINKS & BILL SPLITS ========
CREATE TABLE payment_links (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    token_hash    CHAR(64) NOT NULL UNIQUE,       -- SHA-256 of a random 256-bit token; token never stored
    customer_id   UUID NOT NULL REFERENCES customers(id),
    account_id    UUID NOT NULL,
    currency      CHAR(3) NOT NULL,
    amount        NUMERIC(19,4) NOT NULL CHECK (amount > 0),
    description   TEXT,
    qr_payload    TEXT,                            -- content encoded in the QR image
    status        TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','PAID','CANCELLED','EXPIRED')),
    max_uses      INTEGER NOT NULL DEFAULT 1 CHECK (max_uses >= 1),
    use_count     INTEGER NOT NULL DEFAULT 0 CHECK (use_count >= 0),
    expires_at    TIMESTAMPTZ NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (account_id, currency) REFERENCES accounts (id, currency),
    CONSTRAINT ck_pl_uses CHECK (use_count <= max_uses)
);
CREATE TABLE payment_link_payments (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    payment_link_id UUID NOT NULL REFERENCES payment_links(id),
    transaction_id  UUID NOT NULL UNIQUE REFERENCES transactions(id),   -- one transaction can settle only one link payment
    paid_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE bill_splits (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    creator_id      UUID NOT NULL REFERENCES customers(id),
    title           TEXT NOT NULL,
    total_amount    NUMERIC(19,4) NOT NULL CHECK (total_amount > 0),
    currency        CHAR(3) NOT NULL REFERENCES currencies(code),
    payment_link_id UUID REFERENCES payment_links(id),
    status          TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','PARTIALLY_PAID','SETTLED','CANCELLED')),
    expires_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE bill_split_participants (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bill_split_id       UUID NOT NULL REFERENCES bill_splits(id),
    customer_id         UUID REFERENCES customers(id),          -- NULL = external participant
    display_name        TEXT NOT NULL,
    share_amount        NUMERIC(19,4) NOT NULL CHECK (share_amount > 0),
    status              TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','PAID','DECLINED')),
    paid_transaction_id UUID UNIQUE REFERENCES transactions(id),
    paid_at             TIMESTAMPTZ,
    CONSTRAINT ck_bsp_paid CHECK ((status = 'PAID') = (paid_transaction_id IS NOT NULL OR paid_at IS NOT NULL))
);

-- ============================ MODULE 12: LOANS ===============================
CREATE TABLE loan_products (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code            TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    currency        CHAR(3) NOT NULL REFERENCES currencies(code),
    min_amount      NUMERIC(19,4) NOT NULL CHECK (min_amount > 0),
    max_amount      NUMERIC(19,4) NOT NULL,
    annual_rate     NUMERIC(7,4)  NOT NULL CHECK (annual_rate >= 0),   -- percent, e.g. 6.5000
    min_term_months SMALLINT NOT NULL CHECK (min_term_months > 0),
    max_term_months SMALLINT NOT NULL,
    max_dti_ratio   NUMERIC(5,4) NOT NULL DEFAULT 0.4000 CHECK (max_dti_ratio > 0 AND max_dti_ratio <= 1),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    CHECK (max_amount >= min_amount), CHECK (max_term_months >= min_term_months)
);
CREATE TABLE loan_applications (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id        UUID NOT NULL REFERENCES customers(id),
    product_id         UUID NOT NULL REFERENCES loan_products(id),
    account_id         UUID NOT NULL REFERENCES accounts(id),     -- disbursement account
    requested_amount   NUMERIC(19,4) NOT NULL CHECK (requested_amount > 0),
    term_months        SMALLINT NOT NULL CHECK (term_months > 0),
    status             TEXT NOT NULL DEFAULT 'SUBMITTED' CHECK (status IN
                       ('SUBMITTED','DOCS_PENDING','UNDER_REVIEW','APPROVED','REJECTED','CANCELLED','DISBURSED')),
    eligibility_score  NUMERIC(5,2) CHECK (eligibility_score IS NULL OR eligibility_score BETWEEN 0 AND 100),
    eligibility_result JSONB,                    -- raw output of the Prolog rule engine (explainability)
    decided_by         UUID REFERENCES users(id),
    decided_at         TIMESTAMPTZ,
    rejection_reason   TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE loans (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id         UUID NOT NULL UNIQUE REFERENCES loan_applications(id),
    customer_id            UUID NOT NULL REFERENCES customers(id),
    currency               CHAR(3) NOT NULL REFERENCES currencies(code),
    principal              NUMERIC(19,4) NOT NULL CHECK (principal > 0),
    annual_rate            NUMERIC(7,4)  NOT NULL CHECK (annual_rate >= 0),   -- frozen at approval
    term_months            SMALLINT NOT NULL CHECK (term_months > 0),
    status                 TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','PAID_OFF','OVERDUE','DEFAULTED','WRITTEN_OFF')),
    disbursed_at           TIMESTAMPTZ,
    disbursement_transaction_id UUID REFERENCES transactions(id),
    first_due_date         DATE NOT NULL,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE loan_installments (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    loan_id       UUID NOT NULL REFERENCES loans(id),
    installment_no SMALLINT NOT NULL CHECK (installment_no > 0),
    due_date      DATE NOT NULL,
    principal_due NUMERIC(19,4) NOT NULL CHECK (principal_due >= 0),
    interest_due  NUMERIC(19,4) NOT NULL CHECK (interest_due  >= 0),
    total_due     NUMERIC(19,4) GENERATED ALWAYS AS (principal_due + interest_due) STORED,
    paid_amount   NUMERIC(19,4) NOT NULL DEFAULT 0 CHECK (paid_amount >= 0),
    status        TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','PARTIAL','PAID','OVERDUE')),
    paid_at       TIMESTAMPTZ,
    UNIQUE (loan_id, installment_no),
    CONSTRAINT ck_inst_paid_le_due CHECK (paid_amount <= principal_due + interest_due)
);
CREATE TABLE loan_payments (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    loan_id        UUID NOT NULL REFERENCES loans(id),
    installment_id UUID REFERENCES loan_installments(id),
    transaction_id UUID NOT NULL UNIQUE REFERENCES transactions(id),
    amount         NUMERIC(19,4) NOT NULL CHECK (amount > 0),
    paid_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE loan_status_history (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    application_id UUID REFERENCES loan_applications(id),
    loan_id        UUID REFERENCES loans(id),
    old_status     TEXT,
    new_status     TEXT NOT NULL,
    note           TEXT,
    changed_by     UUID REFERENCES users(id),
    changed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (application_id IS NOT NULL OR loan_id IS NOT NULL)
);

-- ============================ MODULE 15: CASH SESSIONS =======================
CREATE TABLE cash_sessions (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id   UUID NOT NULL REFERENCES employees(id),
    branch_id     UUID NOT NULL REFERENCES branches(id),
    business_date DATE NOT NULL DEFAULT current_date,
    status        TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','CLOSED')),
    opened_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at     TIMESTAMPTZ,
    notes         TEXT,
    UNIQUE (employee_id, business_date),
    UNIQUE (id, branch_id),
    CONSTRAINT ck_cs_closed CHECK ((status = 'CLOSED') = (closed_at IS NOT NULL))
);
-- One row per (session, currency): reconciliation is per agent / session / branch / currency.
CREATE TABLE cash_reconciliations (
    session_id    UUID NOT NULL REFERENCES cash_sessions(id),
    currency      CHAR(3) NOT NULL REFERENCES currencies(code),
    opening_cash  NUMERIC(19,4) NOT NULL DEFAULT 0 CHECK (opening_cash >= 0),
    expected_cash NUMERIC(19,4),
    counted_cash  NUMERIC(19,4) CHECK (counted_cash IS NULL OR counted_cash >= 0),
    difference    NUMERIC(19,4) GENERATED ALWAYS AS (counted_cash - expected_cash) STORED,
    PRIMARY KEY (session_id, currency)
);
-- Physical cash only. Transfers / card payments NEVER appear here.
CREATE TABLE cash_movements (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id     UUID NOT NULL,
    currency       CHAR(3) NOT NULL,
    movement_type  TEXT NOT NULL CHECK (movement_type IN ('DEPOSIT_IN','WITHDRAWAL_OUT','FEE_IN','ADJUSTMENT_IN','ADJUSTMENT_OUT')),
    direction      TEXT NOT NULL CHECK (direction IN ('IN','OUT')),
    amount         NUMERIC(19,4) NOT NULL CHECK (amount > 0),
    transaction_id UUID REFERENCES transactions(id),
    account_id     UUID REFERENCES accounts(id),
    occurred_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (session_id, currency) REFERENCES cash_reconciliations (session_id, currency),
    CONSTRAINT ck_cm_direction CHECK (
        (direction = 'IN'  AND movement_type IN ('DEPOSIT_IN','FEE_IN','ADJUSTMENT_IN')) OR
        (direction = 'OUT' AND movement_type IN ('WITHDRAWAL_OUT','ADJUSTMENT_OUT')))
);

-- ============================ MODULE 16: APPOINTMENTS ========================
CREATE TABLE appointments (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id           UUID NOT NULL REFERENCES customers(id),
    branch_id             UUID NOT NULL REFERENCES branches(id),
    employee_id           UUID REFERENCES employees(id),
    service_type          TEXT NOT NULL CHECK (service_type IN ('DEPOSIT','WITHDRAWAL','LOAN','ACCOUNT_OPENING','KYC','OTHER')),
    scheduled_at          TIMESTAMPTZ NOT NULL,
    duration_minutes      SMALLINT NOT NULL DEFAULT 20 CHECK (duration_minutes BETWEEN 5 AND 240),
    expected_amount       NUMERIC(19,4) CHECK (expected_amount IS NULL OR expected_amount > 0),
    currency              CHAR(3) REFERENCES currencies(code),
    required_documents    JSONB NOT NULL DEFAULT '[]'::jsonb,
    preparation_status    TEXT NOT NULL DEFAULT 'NOT_READY' CHECK (preparation_status IN ('NOT_READY','READY')),
    status                TEXT NOT NULL DEFAULT 'BOOKED' CHECK (status IN
                          ('BOOKED','CHECKED_IN','IN_PROGRESS','COMPLETED','CANCELLED','NO_SHOW')),
    loan_application_id   UUID REFERENCES loan_applications(id),
    notes                 TEXT,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_appt_amount_ccy CHECK ((expected_amount IS NULL) = (currency IS NULL))
);
CREATE UNIQUE INDEX ux_appt_employee_slot ON appointments (employee_id, scheduled_at)
    WHERE employee_id IS NOT NULL AND status IN ('BOOKED','CHECKED_IN','IN_PROGRESS');

-- ============================ MODULE 17: RISK & COMPLIANCE ===================
CREATE TABLE risk_alerts (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id    UUID REFERENCES customers(id),
    account_id     UUID REFERENCES accounts(id),
    transaction_id UUID REFERENCES transactions(id),
    alert_type     TEXT NOT NULL CHECK (alert_type IN
                   ('NEW_BENEFICIARY_LARGE_TRANSFER','LARGE_TRANSFER','STRUCTURING','UNUSUAL_FREQUENCY',
                    'DURESS','CASH_DIFFERENCE','BALANCE_MISMATCH','OTHER')),
    severity       TEXT NOT NULL CHECK (severity IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    risk_score     NUMERIC(5,2) CHECK (risk_score IS NULL OR risk_score BETWEEN 0 AND 100),
    source         TEXT NOT NULL DEFAULT 'SYSTEM' CHECK (source IN ('PROLOG','RULE','MANUAL','SYSTEM')),
    rule_hits      JSONB NOT NULL DEFAULT '[]'::jsonb,        -- which rules fired (explainability)
    recommendation TEXT,                                       -- always "human review", never a verdict
    status         TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN
                   ('OPEN','UNDER_REVIEW','ESCALATED','CLOSED_FALSE_POSITIVE','CLOSED_CONFIRMED')),
    is_silent      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE compliance_cases (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_number  TEXT NOT NULL UNIQUE,
    alert_id     UUID REFERENCES risk_alerts(id),
    customer_id  UUID REFERENCES customers(id),
    assigned_to  UUID REFERENCES users(id),
    priority     TEXT NOT NULL DEFAULT 'MEDIUM' CHECK (priority IN ('LOW','MEDIUM','HIGH','URGENT')),
    status       TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','IN_REVIEW','ESCALATED','CLOSED')),
    resolution   TEXT,
    notes        TEXT,
    opened_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at    TIMESTAMPTZ,
    CONSTRAINT ck_case_closed CHECK ((status = 'CLOSED') = (closed_at IS NOT NULL))
);

-- ============================ MODULE 18: AUDIT ===============================
CREATE SEQUENCE audit_logs_id_seq;
CREATE TABLE audit_logs (               -- append-only + hash-chained (see 04_triggers.sql)
    id            BIGINT PRIMARY KEY DEFAULT nextval('audit_logs_id_seq'),
    occurred_at   TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    actor_user_id UUID,
    action        TEXT NOT NULL,
    entity_type   TEXT NOT NULL,
    entity_id     TEXT,
    old_data      JSONB,
    new_data      JSONB,
    ip_address    INET,
    prev_hash     CHAR(64),
    row_hash      CHAR(64)
);

-- ============================ MISC: NOTIFICATIONS, PARAMETERS, OUTBOX ========
CREATE TABLE notifications (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users(id),
    category   TEXT NOT NULL,
    title      TEXT NOT NULL,
    body       TEXT,
    channel    TEXT NOT NULL DEFAULT 'IN_APP' CHECK (channel IN ('IN_APP','EMAIL','SMS')),
    is_read    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    read_at    TIMESTAMPTZ
);
CREATE TABLE system_parameters (       -- configurable policies (NOT legal facts)
    key          TEXT PRIMARY KEY CHECK (key ~ '^[a-z0-9_]+$'),
    value        TEXT NOT NULL,
    value_type   TEXT NOT NULL DEFAULT 'TEXT' CHECK (value_type IN ('TEXT','INTEGER','NUMERIC','BOOLEAN')),
    description  TEXT,
    updated_by   UUID REFERENCES users(id),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE outbox_events (            -- Transactional Outbox: written in the same TX as the business change
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    aggregate_type TEXT NOT NULL,
    aggregate_id   TEXT NOT NULL,
    event_type     TEXT NOT NULL,
    payload        JSONB NOT NULL DEFAULT '{}'::jsonb,
    dedup_key      TEXT UNIQUE,            -- lets consumers / producers de-duplicate
    status         TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','PROCESSING','PROCESSED','FAILED','DEAD')),
    attempts       INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    locked_by      TEXT,
    locked_at      TIMESTAMPTZ,
    last_error     TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at   TIMESTAMPTZ
);

-- #############################################################################
-- ##  PART: 02_indexes.sql
-- #############################################################################
-- =============================================================================
-- 02_indexes.sql — indexes for FK lookups and hot query paths.
-- (PRIMARY KEY / UNIQUE constraints already create their own indexes.)
-- =============================================================================
SET search_path = bank, public;

-- Identity & security
CREATE INDEX ix_refresh_tokens_user_active ON refresh_tokens (user_id) WHERE revoked_at IS NULL;
CREATE INDEX ix_refresh_tokens_family      ON refresh_tokens (family_id);
CREATE INDEX ix_security_events_user_time  ON security_events (user_id, occurred_at DESC);
CREATE INDEX ix_security_events_type_time  ON security_events (event_type, occurred_at DESC);
CREATE INDEX ix_user_roles_role            ON user_roles (role_id);

-- Customers / staff
CREATE INDEX ix_customers_home_branch      ON customers (home_branch_id);
CREATE INDEX ix_customers_kyc              ON customers (kyc_status);
CREATE INDEX ix_customer_documents_cust    ON customer_documents (customer_id, document_type);
CREATE INDEX ix_employees_branch           ON employees (branch_id);

-- Accounts
CREATE INDEX ix_accounts_customer          ON accounts (customer_id);
CREATE INDEX ix_accounts_branch            ON accounts (branch_id);
CREATE INDEX ix_accounts_status            ON accounts (status);
CREATE INDEX ix_account_status_hist_acct   ON account_status_history (account_id, changed_at DESC);
CREATE INDEX ix_beneficiaries_benef_acct   ON beneficiaries (beneficiary_account_id);

-- Transactions
CREATE INDEX ix_tx_source_time             ON transactions (source_account_id, created_at DESC);
CREATE INDEX ix_tx_dest_time               ON transactions (dest_account_id, created_at DESC);
CREATE INDEX ix_tx_status_pending          ON transactions (status, cooling_off_until)
       WHERE status IN ('PENDING','PENDING_COOLING_OFF','PENDING_REVIEW');
CREATE INDEX ix_tx_initiated_by            ON transactions (initiated_by, created_at DESC);
CREATE INDEX ix_tx_beneficiary             ON transactions (beneficiary_id) WHERE beneficiary_id IS NOT NULL;
CREATE INDEX ix_idempotency_expires        ON idempotency_records (expires_at);
CREATE INDEX ix_idempotency_tx             ON idempotency_records (transaction_id) WHERE transaction_id IS NOT NULL;

-- Ledger
CREATE INDEX ix_journal_entries_tx         ON journal_entries (transaction_id);
CREATE INDEX ix_journal_entries_period     ON journal_entries (period_id, status);
CREATE INDEX ix_journal_lines_entry        ON journal_lines (journal_entry_id);
CREATE INDEX ix_journal_lines_account      ON journal_lines (ledger_account_id, currency);

-- FX
CREATE INDEX ix_exchange_rates_lookup      ON exchange_rates (base_currency, quote_currency, valid_from DESC);
CREATE INDEX ix_fxo_pending                ON fx_limit_orders (expires_at) WHERE status = 'PENDING';
CREATE INDEX ix_fxo_customer               ON fx_limit_orders (customer_id, status);
CREATE INDEX ix_fx_hist_order              ON fx_execution_history (order_id, attempted_at DESC);

-- Cards / subscriptions
CREATE INDEX ix_cards_customer             ON bank_cards (customer_id, status);
CREATE INDEX ix_cards_account              ON bank_cards (account_id);
CREATE INDEX ix_card_tx_card_time          ON card_transactions (card_id, occurred_at DESC);
CREATE INDEX ix_card_tx_merchant_time      ON card_transactions (merchant_id, occurred_at DESC);   -- subscription detection
CREATE INDEX ix_subscriptions_customer     ON subscriptions (customer_id, status);
CREATE INDEX ix_subscriptions_next         ON subscriptions (next_expected_at) WHERE status IN ('DETECTED','CONFIRMED');
CREATE INDEX ix_merchant_blocks_merchant   ON merchant_blocks (merchant_id);

-- Savings / links / splits
CREATE INDEX ix_goals_customer             ON savings_goals (customer_id, status);
CREATE INDEX ix_goals_account_roundup      ON savings_goals (account_id) WHERE round_up_enabled AND status = 'ACTIVE';
CREATE INDEX ix_goal_tx_goal               ON savings_goal_transactions (goal_id, created_at DESC);
CREATE INDEX ix_payment_links_customer     ON payment_links (customer_id, status);
CREATE INDEX ix_payment_links_expiry       ON payment_links (expires_at) WHERE status = 'ACTIVE';
CREATE INDEX ix_bill_splits_creator        ON bill_splits (creator_id);
CREATE INDEX ix_bill_split_part_split      ON bill_split_participants (bill_split_id);
CREATE INDEX ix_bill_split_part_customer   ON bill_split_participants (customer_id) WHERE customer_id IS NOT NULL;

-- Loans
CREATE INDEX ix_loan_apps_customer         ON loan_applications (customer_id, status);
CREATE INDEX ix_loans_customer             ON loans (customer_id, status);
CREATE INDEX ix_installments_due           ON loan_installments (due_date) WHERE status IN ('PENDING','PARTIAL','OVERDUE');
CREATE INDEX ix_loan_payments_loan         ON loan_payments (loan_id);
CREATE INDEX ix_loan_status_hist_app       ON loan_status_history (application_id, changed_at DESC);
CREATE INDEX ix_loan_status_hist_loan      ON loan_status_history (loan_id, changed_at DESC);

-- Agency
CREATE INDEX ix_cash_sessions_branch_date  ON cash_sessions (branch_id, business_date);
CREATE INDEX ix_cash_movements_session     ON cash_movements (session_id, currency);
CREATE INDEX ix_cash_movements_tx          ON cash_movements (transaction_id) WHERE transaction_id IS NOT NULL;
CREATE INDEX ix_appointments_branch_time   ON appointments (branch_id, scheduled_at);
CREATE INDEX ix_appointments_customer      ON appointments (customer_id, scheduled_at DESC);

-- Risk / compliance / audit
CREATE INDEX ix_risk_alerts_open           ON risk_alerts (severity, created_at DESC) WHERE status IN ('OPEN','UNDER_REVIEW','ESCALATED');
CREATE INDEX ix_risk_alerts_customer       ON risk_alerts (customer_id);
CREATE INDEX ix_cases_assigned             ON compliance_cases (assigned_to, status);
CREATE INDEX ix_audit_entity               ON audit_logs (entity_type, entity_id, occurred_at DESC);
CREATE INDEX ix_audit_actor                ON audit_logs (actor_user_id, occurred_at DESC);
CREATE INDEX ix_notifications_unread       ON notifications (user_id, created_at DESC) WHERE NOT is_read;

-- Outbox: the worker polls PENDING / retryable rows
CREATE INDEX ix_outbox_pollable            ON outbox_events (next_attempt_at) WHERE status IN ('PENDING','FAILED');
CREATE INDEX ix_outbox_aggregate           ON outbox_events (aggregate_type, aggregate_id);

-- #############################################################################
-- ##  PART: 03_functions.sql
-- #############################################################################
-- =============================================================================
-- 03_functions.sql — helper functions, trigger functions, and the financial API.
--
-- Error codes (SQLSTATE) raised by business functions — map them to HTTP in FastAPI:
--   BS400 validation error      BS402 insufficient funds / cash   BS403 forbidden
--   BS404 not found             BS409 conflict (idempotency, state) BS423 account not active
--
-- ALL money-moving functions are SECURITY DEFINER: the application role has NO direct
-- INSERT/UPDATE privilege on ledger / balance / transaction tables (see 06_security.sql),
-- so the only way to move money is through these audited, atomic functions.
-- =============================================================================
SET search_path = bank, public;

-- ============================================================================
-- A. PURE / HELPER FUNCTIONS
-- ============================================================================
CREATE FUNCTION fn_sha256_hex(p_text text) RETURNS char(64)
LANGUAGE sql IMMUTABLE AS $$ SELECT encode(public.digest(p_text, 'sha256'), 'hex')::char(64) $$;

CREATE FUNCTION fn_get_param(p_key text, p_default text DEFAULT NULL) RETURNS text
LANGUAGE sql STABLE AS $$
    SELECT COALESCE((SELECT value FROM system_parameters WHERE key = p_key), p_default) $$;

CREATE FUNCTION fn_param_numeric(p_key text, p_default numeric DEFAULT NULL) RETURNS numeric
LANGUAGE sql STABLE AS $$
    SELECT COALESCE((SELECT value::numeric FROM system_parameters WHERE key = p_key), p_default) $$;

CREATE FUNCTION fn_round_money(p_amount numeric, p_currency char(3)) RETURNS numeric
LANGUAGE sql STABLE AS $$
    SELECT round(p_amount, (SELECT minor_units FROM currencies WHERE code = p_currency)::int) $$;

-- Rate lookup: direct, inverse, or cross through the base currency (DZD). Never used to
-- recompute history: executed transactions store the exact rate they used.
CREATE FUNCTION fn_rate_direct_or_inverse(p_from char(3), p_to char(3), p_at timestamptz) RETURNS numeric
LANGUAGE plpgsql STABLE AS $$
DECLARE v numeric;
BEGIN
    SELECT rate INTO v FROM exchange_rates
     WHERE base_currency = p_from AND quote_currency = p_to AND valid_from <= p_at
     ORDER BY valid_from DESC LIMIT 1;
    IF v IS NOT NULL THEN RETURN v; END IF;
    SELECT round(1 / rate, 10) INTO v FROM exchange_rates
     WHERE base_currency = p_to AND quote_currency = p_from AND valid_from <= p_at
     ORDER BY valid_from DESC LIMIT 1;
    RETURN v;
END $$;

CREATE FUNCTION fn_get_rate(p_from char(3), p_to char(3), p_at timestamptz DEFAULT now()) RETURNS numeric
LANGUAGE plpgsql STABLE AS $$
DECLARE v numeric; v_base char(3); a numeric; b numeric;
BEGIN
    IF p_from = p_to THEN RETURN 1; END IF;
    v := fn_rate_direct_or_inverse(p_from, p_to, p_at);
    IF v IS NOT NULL THEN RETURN v; END IF;
    SELECT code INTO v_base FROM currencies WHERE is_base;
    IF v_base IS NULL OR v_base IN (p_from, p_to) THEN RETURN NULL; END IF;
    a := fn_rate_direct_or_inverse(p_from, v_base, p_at);
    b := fn_rate_direct_or_inverse(v_base, p_to, p_at);
    IF a IS NULL OR b IS NULL THEN RETURN NULL; END IF;
    RETURN round(a * b, 10);
END $$;

-- Functional-style pure calculations (no side effects)
CREATE FUNCTION fn_calculate_installment(p_principal numeric, p_annual_rate_pct numeric, p_months int) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE r numeric := p_annual_rate_pct / 100 / 12;
BEGIN
    IF p_principal <= 0 OR p_months <= 0 THEN RAISE EXCEPTION 'invalid loan parameters' USING ERRCODE = 'BS400'; END IF;
    IF r = 0 THEN RETURN round(p_principal / p_months, 4); END IF;
    RETURN round(p_principal * r / (1 - power(1 + r, -p_months)), 4);
END $$;

-- Spare change to reach the next multiple of the increment. Exact multiples give 0.
CREATE FUNCTION fn_calculate_round_up(p_amount numeric, p_increment numeric) RETURNS numeric
LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE WHEN p_increment IS NULL OR p_increment <= 0 THEN 0
                ELSE ceil(p_amount / p_increment) * p_increment - p_amount END $$;

CREATE FUNCTION fn_next_reference(p_prefix text) RETURNS text
LANGUAGE sql AS $$
    SELECT p_prefix || to_char(now(), 'YYYYMMDD') || lpad(nextval('transaction_reference_seq')::text, 8, '0') $$;

-- Simulated, NOT an official IBAN/RIB.
CREATE FUNCTION fn_generate_account_number(p_currency char(3)) RETURNS text
LANGUAGE sql AS $$ SELECT 'BS-' || p_currency || '-' || nextval('account_number_seq')::text $$;

CREATE FUNCTION fn_is_staff(p_user uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = bank, public AS $$
    SELECT EXISTS (SELECT 1 FROM employees WHERE user_id = p_user AND is_active) $$;

CREATE FUNCTION fn_user_can_operate_account(p_user uuid, p_account uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = bank, public AS $$
    SELECT EXISTS (SELECT 1 FROM accounts a JOIN customers c ON c.id = a.customer_id
                    WHERE a.id = p_account AND c.user_id = p_user)
        OR fn_is_staff(p_user) $$;

CREATE FUNCTION fn_system_ledger(p_code text) RETURNS uuid
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v uuid;
BEGIN
    SELECT id INTO v FROM ledger_accounts WHERE code = p_code AND is_active;
    IF v IS NULL THEN RAISE EXCEPTION 'System ledger account % not found', p_code USING ERRCODE = 'BS404'; END IF;
    RETURN v;
END $$;

CREATE FUNCTION fn_enqueue_outbox(p_aggregate_type text, p_aggregate_id text, p_event_type text,
                                  p_payload jsonb, p_dedup_key text DEFAULT NULL) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = bank, public AS $$
    INSERT INTO outbox_events (aggregate_type, aggregate_id, event_type, payload, dedup_key)
    VALUES (p_aggregate_type, p_aggregate_id, p_event_type, p_payload, p_dedup_key)
    ON CONFLICT (dedup_key) DO NOTHING $$;

-- Locks the balance rows of the given accounts in ASCENDING id order => no lock-order deadlocks.
CREATE FUNCTION fn_lock_balances(p_accounts uuid[]) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
BEGIN
    PERFORM set_config('lock_timeout', '5s', true);          -- never wait forever for a lock
    PERFORM 1 FROM account_balances WHERE account_id = ANY (p_accounts) ORDER BY account_id FOR UPDATE;
END $$;

-- ============================================================================
-- B. IDEMPOTENCY
-- ============================================================================
CREATE FUNCTION fn_idempotency_begin(p_user uuid, p_key uuid, p_hash char(64), p_endpoint text)
RETURNS TABLE (idem_id uuid, already_done boolean, existing_transaction_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v_id uuid; r idempotency_records%ROWTYPE;
BEGIN
    -- A concurrent request with the same key BLOCKS here until the first one commits/rolls back.
    INSERT INTO idempotency_records (user_id, idempotency_key, endpoint, request_hash)
    VALUES (p_user, p_key, p_endpoint, p_hash)
    ON CONFLICT (user_id, idempotency_key) DO NOTHING
    RETURNING id INTO v_id;
    IF v_id IS NOT NULL THEN RETURN QUERY SELECT v_id, false, NULL::uuid; RETURN; END IF;

    SELECT * INTO r FROM idempotency_records WHERE user_id = p_user AND idempotency_key = p_key;
    IF r.request_hash <> p_hash OR r.endpoint <> p_endpoint THEN
        RAISE EXCEPTION 'IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_PAYLOAD' USING ERRCODE = 'BS409';
    END IF;
    IF r.status = 'COMPLETED' THEN RETURN QUERY SELECT r.id, true, r.transaction_id; RETURN; END IF;
    RAISE EXCEPTION 'REQUEST_ALREADY_IN_PROGRESS' USING ERRCODE = 'BS409';
END $$;

CREATE FUNCTION fn_idempotency_complete(p_idem uuid, p_tx uuid, p_code int DEFAULT 200) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = bank, public AS $$
    UPDATE idempotency_records
       SET status = 'COMPLETED', transaction_id = p_tx, response_code = p_code,
           response_body = jsonb_build_object('transaction_id', p_tx)
     WHERE id = p_idem $$;

-- ============================================================================
-- C. TRIGGER FUNCTIONS
-- ============================================================================
CREATE FUNCTION trg_set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at := now(); RETURN NEW; END $$;

-- Append-only tables: no UPDATE / DELETE, for anyone (owner included, unless the trigger is dropped).
CREATE FUNCTION trg_block_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is append-only: % is not allowed', TG_TABLE_NAME, TG_OP USING ERRCODE = 'BS403';
END $$;

CREATE FUNCTION trg_block_truncate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'TRUNCATE is not allowed on %', TG_TABLE_NAME USING ERRCODE = 'BS403';
END $$;

-- Ensures an accounting period exists for the date (monthly periods are created on demand).
CREATE FUNCTION fn_ensure_period(p_date date) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v uuid; v_start date := date_trunc('month', p_date)::date;
BEGIN
    SELECT id INTO v FROM accounting_periods WHERE p_date BETWEEN period_start AND period_end;
    IF v IS NULL THEN
        INSERT INTO accounting_periods (period_start, period_end)
        VALUES (v_start, (v_start + interval '1 month - 1 day')::date)
        ON CONFLICT (period_start) DO NOTHING;
        SELECT id INTO v FROM accounting_periods WHERE p_date BETWEEN period_start AND period_end;
    END IF;
    RETURN v;
END $$;

-- THE CORE ACCOUNTING TRIGGER. Fires when a journal entry goes DRAFT -> POSTED.
--   1. refuses any modification of an already POSTED entry (immutability)
--   2. requires >= 2 lines and debits = credits PER CURRENCY
--   3. requires an OPEN accounting period
--   4. updates the cached balances atomically (rows locked in ascending account id order)
CREATE FUNCTION trg_journal_entries_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v_lines int; v_unbalanced int; v_period text; r record;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'journal entries can never be deleted' USING ERRCODE = 'BS403';
    END IF;
    IF OLD.status = 'POSTED' THEN
        RAISE EXCEPTION 'POSTED journal entry % is immutable; use a reversal', OLD.id USING ERRCODE = 'BS403';
    END IF;
    IF NEW.status = 'POSTED' THEN
        SELECT count(*) INTO v_lines FROM journal_lines WHERE journal_entry_id = NEW.id;
        IF v_lines < 2 THEN
            RAISE EXCEPTION 'journal entry needs at least 2 lines (has %)', v_lines USING ERRCODE = 'BS400';
        END IF;
        SELECT count(*) INTO v_unbalanced FROM (
            SELECT currency FROM journal_lines WHERE journal_entry_id = NEW.id
             GROUP BY currency HAVING sum(debit) <> sum(credit)) x;
        IF v_unbalanced > 0 THEN
            RAISE EXCEPTION 'UNBALANCED_JOURNAL: debits <> credits in % currency group(s)', v_unbalanced USING ERRCODE = 'BS400';
        END IF;
        SELECT status INTO v_period FROM accounting_periods WHERE id = NEW.period_id;
        IF v_period <> 'OPEN' THEN
            RAISE EXCEPTION 'accounting period is closed' USING ERRCODE = 'BS409';
        END IF;
        NEW.posted_at := now();
        -- customer accounts are liabilities of the bank: balance = credits - debits
        FOR r IN SELECT a.id AS account_id, sum(l.credit - l.debit) AS delta
                   FROM journal_lines l JOIN accounts a ON a.ledger_account_id = l.ledger_account_id
                  WHERE l.journal_entry_id = NEW.id
                  GROUP BY a.id ORDER BY a.id LOOP
            UPDATE account_balances
               SET ledger_balance = ledger_balance + r.delta, version = version + 1,
                   last_journal_entry_id = NEW.id, updated_at = now()
             WHERE account_id = r.account_id;      -- CHECK constraints reject overspending
        END LOOP;
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION trg_journal_lines_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_status text; v_id uuid;
BEGIN
    v_id := CASE WHEN TG_OP = 'INSERT' THEN NEW.journal_entry_id ELSE OLD.journal_entry_id END;
    SELECT status INTO v_status FROM journal_entries WHERE id = v_id;
    IF v_status = 'POSTED' THEN
        RAISE EXCEPTION 'lines of a POSTED journal entry are immutable' USING ERRCODE = 'BS403';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$;

-- A reversal row must really mirror the original entry (every line with debit/credit swapped).
CREATE FUNCTION trg_ledger_reversals_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE o journal_entries%ROWTYPE; v journal_entries%ROWTYPE; v_diff int;
BEGIN
    SELECT * INTO o FROM journal_entries WHERE id = NEW.original_entry_id;
    SELECT * INTO v FROM journal_entries WHERE id = NEW.reversal_entry_id;
    IF o.status <> 'POSTED' OR v.status <> 'POSTED' OR v.entry_type <> 'REVERSAL' OR o.entry_type = 'REVERSAL' THEN
        RAISE EXCEPTION 'invalid reversal: both entries must be POSTED and the new one of type REVERSAL' USING ERRCODE = 'BS400';
    END IF;
    SELECT count(*) INTO v_diff FROM (
        (SELECT ledger_account_id, currency, debit, credit FROM journal_lines WHERE journal_entry_id = o.id
         EXCEPT SELECT ledger_account_id, currency, credit, debit FROM journal_lines WHERE journal_entry_id = v.id)
        UNION ALL
        (SELECT ledger_account_id, currency, credit, debit FROM journal_lines WHERE journal_entry_id = v.id
         EXCEPT SELECT ledger_account_id, currency, debit, credit FROM journal_lines WHERE journal_entry_id = o.id)) d;
    IF v_diff > 0 THEN
        RAISE EXCEPTION 'reversal entry does not mirror the original entry' USING ERRCODE = 'BS400';
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION trg_transactions_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'transactions can never be deleted' USING ERRCODE = 'BS403';
    END IF;
    IF (NEW.id, NEW.reference, NEW.transaction_type, NEW.source_account_id, NEW.dest_account_id, NEW.amount,
        NEW.currency, NEW.dest_currency, NEW.dest_amount, NEW.exchange_rate, NEW.fee_amount, NEW.created_at,
        NEW.initiated_by, NEW.beneficiary_id, NEW.cooling_off_until)
       IS DISTINCT FROM
       (OLD.id, OLD.reference, OLD.transaction_type, OLD.source_account_id, OLD.dest_account_id, OLD.amount,
        OLD.currency, OLD.dest_currency, OLD.dest_amount, OLD.exchange_rate, OLD.fee_amount, OLD.created_at,
        OLD.initiated_by, OLD.beneficiary_id, OLD.cooling_off_until) THEN
        RAISE EXCEPTION 'financial fields of a transaction are immutable' USING ERRCODE = 'BS403';
    END IF;
    IF NEW.status IS DISTINCT FROM OLD.status AND NOT (
          (OLD.status = 'PENDING'             AND NEW.status IN ('COMPLETED','FAILED','CANCELLED','PENDING_COOLING_OFF','PENDING_REVIEW'))
       OR (OLD.status = 'PENDING_COOLING_OFF' AND NEW.status IN ('COMPLETED','CANCELLED','PENDING_REVIEW'))
       OR (OLD.status = 'PENDING_REVIEW'      AND NEW.status IN ('COMPLETED','CANCELLED'))
       OR (OLD.status = 'COMPLETED'           AND NEW.status = 'REVERSED')) THEN
        RAISE EXCEPTION 'illegal transaction status change % -> %', OLD.status, NEW.status USING ERRCODE = 'BS409';
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION fn_try_uuid(p_value text) RETURNS uuid
LANGUAGE plpgsql IMMUTABLE
SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF p_value IS NULL OR btrim(p_value) = '' THEN RETURN NULL; END IF;
    RETURN btrim(p_value)::uuid;
EXCEPTION WHEN invalid_text_representation THEN
    RETURN NULL;
END $$;

CREATE FUNCTION fn_try_inet(p_value text) RETURNS inet
LANGUAGE plpgsql IMMUTABLE
SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF p_value IS NULL OR btrim(p_value) = '' THEN RETURN NULL; END IF;
    RETURN btrim(p_value)::inet;
EXCEPTION WHEN invalid_text_representation THEN
    RETURN NULL;
END $$;

CREATE FUNCTION trg_account_status_history() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO account_status_history (account_id, old_status, new_status, reason)
        VALUES (NEW.id, NULL, NEW.status, 'account created');
    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO account_status_history (account_id, old_status, new_status, changed_by, reason)
        VALUES (NEW.id, OLD.status, NEW.status,
                fn_try_uuid(current_setting('app.user_id', true)),
                current_setting('app.reason', true));
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION trg_cash_movements_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_status text;
BEGIN
    SELECT status INTO v_status FROM cash_sessions WHERE id = NEW.session_id;
    IF v_status <> 'OPEN' THEN
        RAISE EXCEPTION 'cash movements are only allowed in an OPEN session' USING ERRCODE = 'BS409';
    END IF;
    RETURN NEW;
END $$;

-- Single-use cards + merchant blocks are enforced at the database level.
CREATE FUNCTION trg_card_transactions_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE c bank_cards%ROWTYPE;
BEGIN
    IF NEW.status NOT IN ('AUTHORIZED','SETTLED') THEN RETURN NEW; END IF;
    SELECT * INTO c FROM bank_cards WHERE id = NEW.card_id FOR UPDATE;     -- serializes concurrent uses
    IF c.status <> 'ACTIVE' THEN
        RAISE EXCEPTION 'CARD_NOT_USABLE (status=%)', c.status USING ERRCODE = 'BS409';
    END IF;
    IF NEW.merchant_id IS NOT NULL AND EXISTS (
        SELECT 1 FROM merchant_blocks
         WHERE customer_id = c.customer_id AND merchant_id = NEW.merchant_id AND unblocked_at IS NULL
           AND (card_id IS NULL OR card_id = c.id)) THEN
        RAISE EXCEPTION 'MERCHANT_BLOCKED' USING ERRCODE = 'BS403';
    END IF;
    IF c.is_single_use THEN
        UPDATE bank_cards SET status = 'USED', used_at = now() WHERE id = c.id;   -- first successful payment
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION trg_bill_split_total() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE v_split uuid; v_total numeric; v_sum numeric;
BEGIN
    v_split := CASE WHEN TG_OP = 'DELETE' THEN OLD.bill_split_id ELSE NEW.bill_split_id END;
    SELECT total_amount INTO v_total FROM bill_splits WHERE id = v_split;
    IF v_total IS NULL THEN RETURN NULL; END IF;
    SELECT COALESCE(sum(share_amount), 0) INTO v_sum FROM bill_split_participants WHERE bill_split_id = v_split;
    IF v_sum <> v_total THEN
        RAISE EXCEPTION 'bill split shares (%) must add up to the total (%)', v_sum, v_total USING ERRCODE = 'BS400';
    END IF;
    RETURN NULL;
END $$;

CREATE FUNCTION trg_fx_order_validate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT count(*) FROM accounts WHERE id IN (NEW.source_account_id, NEW.dest_account_id)
                                        AND customer_id = NEW.customer_id) <> 2 THEN
        RAISE EXCEPTION 'both accounts of an FX order must belong to the ordering customer' USING ERRCODE = 'BS403';
    END IF;
    IF NEW.expires_at <= now() THEN
        RAISE EXCEPTION 'expires_at must be in the future' USING ERRCODE = 'BS400';
    END IF;
    RETURN NEW;
END $$;

-- ---- audit chain -----------------------------------------------------------
CREATE FUNCTION fn_audit_canonical(a audit_logs) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
    SELECT concat_ws('|', a.id, extract(epoch FROM a.occurred_at)::text, a.actor_user_id, a.action,
                     a.entity_type, a.entity_id, COALESCE(a.old_data::text, ''), COALESCE(a.new_data::text, ''),
                     a.ip_address::text, a.prev_hash) $$;

-- Each row stores SHA-256(prev_hash || row content): editing/deleting any row breaks the chain.
-- An advisory lock serializes writers so the chain has a single, well-defined order.
CREATE FUNCTION trg_audit_chain() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v_prev char(64);
BEGIN
    PERFORM pg_advisory_xact_lock(727001);
    SELECT row_hash INTO v_prev FROM audit_logs ORDER BY id DESC LIMIT 1;
    NEW.id          := nextval('audit_logs_id_seq');
    NEW.occurred_at := clock_timestamp();
    NEW.prev_hash   := COALESCE(v_prev, repeat('0', 64));
    NEW.row_hash    := fn_sha256_hex(fn_audit_canonical(NEW));
    RETURN NEW;
END $$;

CREATE FUNCTION fn_verify_audit_chain() RETURNS TABLE (is_valid boolean, first_bad_id bigint, rows_checked bigint)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE r audit_logs; v_prev char(64) := repeat('0', 64); n bigint := 0;
BEGIN
    FOR r IN SELECT * FROM audit_logs ORDER BY id LOOP
        n := n + 1;
        IF r.prev_hash IS DISTINCT FROM v_prev OR r.row_hash IS DISTINCT FROM fn_sha256_hex(fn_audit_canonical(r)) THEN
            RETURN QUERY SELECT false, r.id, n; RETURN;
        END IF;
        v_prev := r.row_hash;
    END LOOP;
    RETURN QUERY SELECT true, NULL::bigint, n;
END $$;

-- Generic row auditing (sensitive columns are stripped before being logged).
CREATE FUNCTION trg_audit_row() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v_old jsonb; v_new jsonb; v_id text;
        v_strip text[] := ARRAY['password_hash','duress_pin_hash','mfa_secret_encrypted','national_id_encrypted'];
BEGIN
    IF TG_OP <> 'INSERT' THEN v_old := to_jsonb(OLD) - v_strip; END IF;
    IF TG_OP <> 'DELETE' THEN v_new := to_jsonb(NEW) - v_strip; END IF;
    IF TG_OP = 'UPDATE' AND (v_old - 'updated_at') = (v_new - 'updated_at') THEN RETURN NEW; END IF;
    v_id := COALESCE(v_new->>'id', v_new->>'key', v_old->>'id', v_old->>'key');
    INSERT INTO audit_logs (actor_user_id, action, entity_type, entity_id, old_data, new_data, ip_address)
    VALUES (fn_try_uuid(current_setting('app.user_id', true)), TG_OP, TG_TABLE_NAME, v_id, v_old, v_new,
            fn_try_inet(current_setting('app.ip', true)));
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$;

-- Application-level audit entry (e.g. "client viewed statement").
CREATE FUNCTION fn_write_audit(p_actor uuid, p_action text, p_entity_type text, p_entity_id text,
                               p_details jsonb DEFAULT NULL, p_ip inet DEFAULT NULL) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = bank, public AS $$
    INSERT INTO audit_logs (actor_user_id, action, entity_type, entity_id, new_data, ip_address)
    VALUES (p_actor, p_action, p_entity_type, p_entity_id, p_details, p_ip) $$;

-- ============================================================================
-- D. ACCOUNTS
-- ============================================================================
CREATE FUNCTION fn_create_account(p_customer uuid, p_branch uuid, p_type text, p_currency char(3),
                                  p_overdraft numeric DEFAULT 0, p_status text DEFAULT 'ACTIVE') RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v_number text; v_ledger uuid; v_acct uuid; t account_types%ROWTYPE;
BEGIN
    SELECT * INTO t FROM account_types WHERE code = p_type AND is_active;
    IF NOT FOUND THEN RAISE EXCEPTION 'unknown account type %', p_type USING ERRCODE = 'BS404'; END IF;
    IF p_overdraft > 0 AND NOT t.allows_overdraft THEN
        RAISE EXCEPTION 'account type % does not allow an overdraft', p_type USING ERRCODE = 'BS400';
    END IF;
    v_number := fn_generate_account_number(p_currency);
    INSERT INTO ledger_accounts (code, name, account_class, normal_side, currency)
    VALUES ('CUST-' || v_number, 'Customer account ' || v_number, 'LIABILITY', 'CREDIT', p_currency)
    RETURNING id INTO v_ledger;
    INSERT INTO accounts (account_number, customer_id, branch_id, account_type_code, currency, ledger_account_id, status)
    VALUES (v_number, p_customer, p_branch, p_type, p_currency, v_ledger, p_status) RETURNING id INTO v_acct;
    INSERT INTO account_balances (account_id, currency, overdraft_limit) VALUES (v_acct, p_currency, p_overdraft);
    RETURN v_acct;
END $$;

-- ============================================================================
-- E. JOURNAL BUILDING BLOCKS
-- ============================================================================
CREATE FUNCTION fn_create_journal(p_tx uuid, p_type text, p_desc text, p_user uuid,
                                  p_value_date date DEFAULT current_date) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v uuid;
BEGIN
    INSERT INTO journal_entries (transaction_id, period_id, entry_type, description, value_date, created_by)
    VALUES (p_tx, fn_ensure_period(p_value_date), p_type, p_desc, p_value_date, p_user) RETURNING id INTO v;
    RETURN v;
END $$;

CREATE FUNCTION fn_add_line(p_entry uuid, p_ledger uuid, p_currency char(3), p_debit numeric, p_credit numeric,
                            p_memo text DEFAULT NULL) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = bank, public AS $$
    INSERT INTO journal_lines (journal_entry_id, line_number, ledger_account_id, currency, debit, credit, memo)
    VALUES (p_entry,
            (SELECT COALESCE(max(line_number), 0) + 1 FROM journal_lines WHERE journal_entry_id = p_entry),
            p_ledger, p_currency, p_debit, p_credit, p_memo) $$;

CREATE FUNCTION fn_post_journal(p_entry uuid) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = bank, public AS $$
    UPDATE journal_entries SET status = 'POSTED' WHERE id = p_entry $$;   -- trigger does the real work

CREATE FUNCTION fn_complete_transaction(p_tx uuid) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = bank, public AS $$
    UPDATE transactions SET status = 'COMPLETED', completed_at = now() WHERE id = p_tx $$;

-- ============================================================================
-- F. TRANSFERS (+ Scam Shield cooling-off)
-- ============================================================================
CREATE FUNCTION fn_execute_transfer(p_tx uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE t transactions%ROWTYPE; v_entry uuid; v_total numeric(19,4); v_same boolean;
BEGIN
    SELECT * INTO t FROM transactions WHERE id = p_tx FOR UPDATE;
    IF t.status NOT IN ('PENDING','PENDING_COOLING_OFF','PENDING_REVIEW') THEN
        RAISE EXCEPTION 'transaction % is not executable (status %)', p_tx, t.status USING ERRCODE = 'BS409';
    END IF;
    PERFORM fn_lock_balances(ARRAY[t.source_account_id, t.dest_account_id]);
    v_total := t.amount + t.fee_amount;
    IF t.status IN ('PENDING_COOLING_OFF','PENDING_REVIEW') THEN         -- release the earmarked funds first
        UPDATE account_balances SET hold_amount = hold_amount - v_total WHERE account_id = t.source_account_id;
    END IF;
    v_entry := fn_create_journal(t.id, 'STANDARD', 'Transfer ' || t.reference, t.initiated_by);
    PERFORM fn_add_line(v_entry, (SELECT ledger_account_id FROM accounts WHERE id = t.source_account_id), t.currency, v_total, 0);
    PERFORM fn_add_line(v_entry, (SELECT ledger_account_id FROM accounts WHERE id = t.dest_account_id), t.currency, 0, t.amount);
    IF t.fee_amount > 0 THEN
        PERFORM fn_add_line(v_entry, fn_system_ledger('FEES_REVENUE_' || t.currency), t.currency, 0, t.fee_amount, 'transfer fee');
    END IF;
    PERFORM fn_post_journal(v_entry);
    PERFORM fn_complete_transaction(t.id);
    SELECT a.customer_id = b.customer_id INTO v_same FROM accounts a, accounts b
     WHERE a.id = t.source_account_id AND b.id = t.dest_account_id;
    PERFORM fn_enqueue_outbox('transaction', t.id::text, 'TransactionCompleted',
            jsonb_build_object('transaction_id', t.id, 'type', t.transaction_type, 'amount', t.amount::text,
                               'currency', t.currency, 'fee', t.fee_amount::text),
            'TransactionCompleted:' || t.id);
    IF NOT v_same THEN PERFORM fn_apply_round_up(t.id); END IF;          -- Feature 5
END $$;

CREATE FUNCTION fn_transfer(p_user_id uuid, p_idempotency_key uuid, p_source uuid, p_dest uuid,
                            p_amount numeric, p_description text DEFAULT NULL,
                            p_beneficiary_id uuid DEFAULT NULL) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE
    v_src accounts%ROWTYPE; v_dst accounts%ROWTYPE; v_ben beneficiaries%ROWTYPE;
    v_hash char(64); v_idem record; v_tx uuid;
    v_fee numeric(19,4) := 0; v_total numeric(19,4); v_avail numeric;
    v_thr numeric; v_cool timestamptz := NULL; v_ben_age_min numeric;
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 OR p_amount <> round(p_amount, 4) THEN
        RAISE EXCEPTION 'amount must be positive with at most 4 decimals' USING ERRCODE = 'BS400';
    END IF;
    IF p_source = p_dest THEN RAISE EXCEPTION 'source and destination must differ' USING ERRCODE = 'BS400'; END IF;

    v_hash := fn_sha256_hex(concat_ws('|', 'TRANSFER', p_source, p_dest, p_amount::numeric(19,4)::text,
                                      COALESCE(p_beneficiary_id::text, '')));
    SELECT * INTO v_idem FROM fn_idempotency_begin(p_user_id, p_idempotency_key, v_hash, 'transfer');
    IF v_idem.already_done THEN RETURN v_idem.existing_transaction_id; END IF;

    PERFORM fn_lock_balances(ARRAY[p_source, p_dest]);       -- ascending order, timeout 5s
    SELECT * INTO v_src FROM accounts WHERE id = p_source;
    SELECT * INTO v_dst FROM accounts WHERE id = p_dest;
    IF v_src.id IS NULL OR v_dst.id IS NULL THEN RAISE EXCEPTION 'account not found' USING ERRCODE = 'BS404'; END IF;
    IF NOT fn_user_can_operate_account(p_user_id, p_source) THEN
        RAISE EXCEPTION 'user may not operate the source account' USING ERRCODE = 'BS403';
    END IF;
    IF v_src.status <> 'ACTIVE' OR v_dst.status <> 'ACTIVE' THEN
        RAISE EXCEPTION 'ACCOUNT_NOT_ACTIVE (source=%, destination=%)', v_src.status, v_dst.status USING ERRCODE = 'BS423';
    END IF;
    IF v_src.currency <> v_dst.currency THEN
        RAISE EXCEPTION 'currencies differ: use an FX exchange instead' USING ERRCODE = 'BS400';
    END IF;

    IF v_src.customer_id <> v_dst.customer_id THEN
        v_fee := fn_round_money(p_amount * fn_param_numeric('transfer_fee_rate', 0), v_src.currency);
    END IF;
    v_total := p_amount + v_fee;
    SELECT available_balance + overdraft_limit INTO v_avail FROM account_balances WHERE account_id = p_source;
    IF v_avail < v_total THEN
        RAISE EXCEPTION 'INSUFFICIENT_FUNDS: available % < required %', v_avail, v_total USING ERRCODE = 'BS402';
    END IF;

    -- Scam Shield: large transfer to a recently added beneficiary => cooling-off period
    IF p_beneficiary_id IS NOT NULL THEN
        SELECT * INTO v_ben FROM beneficiaries WHERE id = p_beneficiary_id;
        IF NOT FOUND OR v_ben.customer_id <> v_src.customer_id OR v_ben.beneficiary_account_id <> p_dest
           OR v_ben.status <> 'ACTIVE' THEN
            RAISE EXCEPTION 'invalid beneficiary' USING ERRCODE = 'BS400';
        END IF;
        v_thr := fn_param_numeric('cooling_off_threshold_' || lower(v_src.currency), NULL);
        v_ben_age_min := extract(epoch FROM (now() - v_ben.created_at)) / 60;
        IF NOT v_ben.is_trusted AND v_thr IS NOT NULL AND p_amount >= v_thr
           AND v_ben_age_min < fn_param_numeric('cooling_off_minutes', 30) THEN
            v_cool := now() + make_interval(mins => fn_param_numeric('cooling_off_minutes', 30)::int);
        END IF;
    END IF;

    INSERT INTO transactions (reference, transaction_type, status, source_account_id, dest_account_id, amount,
                              currency, dest_currency, fee_amount, description, initiated_by, beneficiary_id, cooling_off_until)
    VALUES (fn_next_reference('TRF'), 'TRANSFER',
            CASE WHEN v_cool IS NULL THEN 'PENDING' ELSE 'PENDING_COOLING_OFF' END,
            p_source, p_dest, p_amount, v_src.currency, v_dst.currency, v_fee, p_description, p_user_id,
            p_beneficiary_id, v_cool)
    RETURNING id INTO v_tx;

    IF v_cool IS NOT NULL THEN
        UPDATE account_balances SET hold_amount = hold_amount + v_total WHERE account_id = p_source;
        INSERT INTO risk_alerts (customer_id, account_id, transaction_id, alert_type, severity, risk_score, source,
                                 rule_hits, recommendation)
        VALUES (v_src.customer_id, p_source, v_tx, 'NEW_BENEFICIARY_LARGE_TRANSFER', 'MEDIUM', 60, 'RULE',
                jsonb_build_array(jsonb_build_object('rule', 'new_beneficiary_large_amount',
                                  'beneficiary_age_minutes', round(v_ben_age_min, 1), 'threshold', v_thr)),
                'Heuristic only: confirm with the customer before release. Not a finding of wrongdoing.');
        INSERT INTO notifications (user_id, category, title, body)
        VALUES (p_user_id, 'SCAM_SHIELD', 'Transfer on hold',
                'A transfer to a new beneficiary is on hold until ' || to_char(v_cool, 'YYYY-MM-DD HH24:MI') || '. You can cancel it.');
        PERFORM fn_enqueue_outbox('transaction', v_tx::text, 'TransferPendingCoolingOff',
                jsonb_build_object('transaction_id', v_tx, 'cooling_off_until', v_cool));
    ELSE
        PERFORM fn_execute_transfer(v_tx);
    END IF;
    PERFORM fn_idempotency_complete(v_idem.idem_id, v_tx);
    RETURN v_tx;
END $$;

CREATE FUNCTION fn_release_cooling_off(p_actor uuid, p_tx uuid, p_force boolean DEFAULT false) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE t transactions%ROWTYPE;
BEGIN
    SELECT * INTO t FROM transactions WHERE id = p_tx FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'transaction not found' USING ERRCODE = 'BS404'; END IF;
    IF t.status <> 'PENDING_COOLING_OFF' THEN
        RAISE EXCEPTION 'transaction is not in cooling-off (status %)', t.status USING ERRCODE = 'BS409';
    END IF;
    IF now() < t.cooling_off_until THEN
        IF NOT p_force THEN RAISE EXCEPTION 'COOLING_OFF_NOT_ELAPSED until %', t.cooling_off_until USING ERRCODE = 'BS409'; END IF;
        IF NOT fn_is_staff(p_actor) THEN RAISE EXCEPTION 'only staff may release early' USING ERRCODE = 'BS403'; END IF;
    END IF;
    PERFORM fn_execute_transfer(p_tx);
    RETURN p_tx;
END $$;

CREATE FUNCTION fn_cancel_pending_transaction(p_actor uuid, p_tx uuid, p_reason text DEFAULT NULL) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE t transactions%ROWTYPE;
BEGIN
    SELECT * INTO t FROM transactions WHERE id = p_tx FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'transaction not found' USING ERRCODE = 'BS404'; END IF;
    IF t.initiated_by IS DISTINCT FROM p_actor AND NOT fn_is_staff(p_actor) THEN
        RAISE EXCEPTION 'not allowed to cancel this transaction' USING ERRCODE = 'BS403';
    END IF;
    IF t.status NOT IN ('PENDING_COOLING_OFF','PENDING_REVIEW') THEN
        RAISE EXCEPTION 'only held transactions can be cancelled (status %)', t.status USING ERRCODE = 'BS409';
    END IF;
    PERFORM fn_lock_balances(ARRAY[t.source_account_id]);
    UPDATE account_balances SET hold_amount = hold_amount - (t.amount + t.fee_amount) WHERE account_id = t.source_account_id;
    UPDATE transactions SET status = 'CANCELLED', failure_reason = p_reason WHERE id = p_tx;
    PERFORM fn_enqueue_outbox('transaction', p_tx::text, 'TransactionCancelled', jsonb_build_object('transaction_id', p_tx));
END $$;

-- ============================================================================
-- G. CASH SESSIONS, DEPOSITS, WITHDRAWALS
-- ============================================================================
CREATE FUNCTION fn_open_cash_session(p_user uuid, p_opening jsonb DEFAULT '{}'::jsonb) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE e employees%ROWTYPE; v uuid;
BEGIN
    SELECT * INTO e FROM employees WHERE user_id = p_user AND is_active AND job_title = 'AGENT';
    IF NOT FOUND THEN RAISE EXCEPTION 'only an active agent can open a cash session' USING ERRCODE = 'BS403'; END IF;
    INSERT INTO cash_sessions (employee_id, branch_id) VALUES (e.id, e.branch_id) RETURNING id INTO v;
    INSERT INTO cash_reconciliations (session_id, currency, opening_cash)
    SELECT v, c.code, COALESCE((p_opening ->> c.code)::numeric, 0) FROM currencies c WHERE c.is_active;
    RETURN v;
END $$;

CREATE FUNCTION fn_close_cash_session(p_user uuid, p_session uuid, p_counted jsonb, p_notes text DEFAULT NULL) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE s cash_sessions%ROWTYPE; r record; v_exp numeric; v_cnt numeric; v_out jsonb := '{}'::jsonb;
BEGIN
    SELECT * INTO s FROM cash_sessions WHERE id = p_session FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'session not found' USING ERRCODE = 'BS404'; END IF;
    IF s.status <> 'OPEN' THEN RAISE EXCEPTION 'session already closed' USING ERRCODE = 'BS409'; END IF;
    IF NOT EXISTS (SELECT 1 FROM employees WHERE id = s.employee_id AND user_id = p_user) THEN
        RAISE EXCEPTION 'only the session owner can close it' USING ERRCODE = 'BS403';
    END IF;
    FOR r IN SELECT * FROM cash_reconciliations WHERE session_id = p_session ORDER BY currency FOR UPDATE LOOP
        v_cnt := (p_counted ->> r.currency)::numeric;
        IF v_cnt IS NULL THEN RAISE EXCEPTION 'counted cash required for %', r.currency USING ERRCODE = 'BS400'; END IF;
        SELECT r.opening_cash + COALESCE(sum(CASE direction WHEN 'IN' THEN amount ELSE -amount END), 0)
          INTO v_exp FROM cash_movements WHERE session_id = p_session AND currency = r.currency;
        UPDATE cash_reconciliations SET expected_cash = v_exp, counted_cash = v_cnt
         WHERE session_id = p_session AND currency = r.currency;
        v_out := v_out || jsonb_build_object(r.currency, jsonb_build_object(
                 'expected', v_exp::text, 'counted', v_cnt::text, 'difference', (v_cnt - v_exp)::text));
        IF v_cnt <> v_exp THEN
            INSERT INTO risk_alerts (alert_type, severity, source, rule_hits, recommendation)
            VALUES ('CASH_DIFFERENCE', 'MEDIUM', 'SYSTEM',
                    jsonb_build_array(jsonb_build_object('session_id', p_session, 'currency', r.currency,
                                                         'difference', (v_cnt - v_exp)::text)),
                    'Branch manager to review the cash difference.');
        END IF;
    END LOOP;
    UPDATE cash_sessions SET status = 'CLOSED', closed_at = now(), notes = p_notes WHERE id = p_session;
    RETURN v_out;
END $$;

CREATE FUNCTION fn_cash_deposit(p_user uuid, p_idempotency_key uuid, p_account uuid, p_amount numeric,
                                p_session uuid, p_description text DEFAULT NULL) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE a accounts%ROWTYPE; s cash_sessions%ROWTYPE; v_hash char(64); v_idem record; v_tx uuid; v_entry uuid;
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 OR p_amount <> round(p_amount, 4) THEN
        RAISE EXCEPTION 'amount must be positive' USING ERRCODE = 'BS400';
    END IF;
    v_hash := fn_sha256_hex(concat_ws('|', 'DEPOSIT', p_account, p_amount::numeric(19,4)::text, p_session));
    SELECT * INTO v_idem FROM fn_idempotency_begin(p_user, p_idempotency_key, v_hash, 'cash_deposit');
    IF v_idem.already_done THEN RETURN v_idem.existing_transaction_id; END IF;

    PERFORM fn_lock_balances(ARRAY[p_account]);
    SELECT * INTO a FROM accounts WHERE id = p_account;
    IF NOT FOUND THEN RAISE EXCEPTION 'account not found' USING ERRCODE = 'BS404'; END IF;
    IF a.status <> 'ACTIVE' THEN RAISE EXCEPTION 'ACCOUNT_NOT_ACTIVE' USING ERRCODE = 'BS423'; END IF;
    SELECT cs.* INTO s FROM cash_sessions cs JOIN employees e ON e.id = cs.employee_id
     WHERE cs.id = p_session AND e.user_id = p_user;
    IF NOT FOUND OR s.status <> 'OPEN' THEN
        RAISE EXCEPTION 'an OPEN cash session owned by the agent is required' USING ERRCODE = 'BS409';
    END IF;
    PERFORM 1 FROM cash_reconciliations WHERE session_id = p_session AND currency = a.currency FOR UPDATE;

    INSERT INTO transactions (reference, transaction_type, status, dest_account_id, amount, currency, dest_currency,
                              description, initiated_by)
    VALUES (fn_next_reference('DEP'), 'DEPOSIT', 'PENDING', p_account, p_amount, a.currency, a.currency,
            p_description, p_user) RETURNING id INTO v_tx;
    v_entry := fn_create_journal(v_tx, 'STANDARD', 'Cash deposit', p_user);
    PERFORM fn_add_line(v_entry, fn_system_ledger('CASH_' || a.currency), a.currency, p_amount, 0);
    PERFORM fn_add_line(v_entry, a.ledger_account_id, a.currency, 0, p_amount);
    PERFORM fn_post_journal(v_entry);
    PERFORM fn_complete_transaction(v_tx);
    INSERT INTO cash_movements (session_id, currency, movement_type, direction, amount, transaction_id, account_id)
    VALUES (p_session, a.currency, 'DEPOSIT_IN', 'IN', p_amount, v_tx, p_account);
    PERFORM fn_enqueue_outbox('transaction', v_tx::text, 'TransactionCompleted',
            jsonb_build_object('transaction_id', v_tx, 'type', 'DEPOSIT', 'amount', p_amount::text, 'currency', a.currency),
            'TransactionCompleted:' || v_tx);
    PERFORM fn_idempotency_complete(v_idem.idem_id, v_tx);
    RETURN v_tx;
END $$;

CREATE FUNCTION fn_cash_withdraw(p_user uuid, p_idempotency_key uuid, p_account uuid, p_amount numeric,
                                 p_session uuid, p_description text DEFAULT NULL) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE a accounts%ROWTYPE; s cash_sessions%ROWTYPE; v_hash char(64); v_idem record; v_tx uuid; v_entry uuid;
        v_avail numeric; v_cash numeric;
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 OR p_amount <> round(p_amount, 4) THEN
        RAISE EXCEPTION 'amount must be positive' USING ERRCODE = 'BS400';
    END IF;
    v_hash := fn_sha256_hex(concat_ws('|', 'WITHDRAWAL', p_account, p_amount::numeric(19,4)::text, p_session));
    SELECT * INTO v_idem FROM fn_idempotency_begin(p_user, p_idempotency_key, v_hash, 'cash_withdrawal');
    IF v_idem.already_done THEN RETURN v_idem.existing_transaction_id; END IF;

    PERFORM fn_lock_balances(ARRAY[p_account]);
    SELECT * INTO a FROM accounts WHERE id = p_account;
    IF NOT FOUND THEN RAISE EXCEPTION 'account not found' USING ERRCODE = 'BS404'; END IF;
    IF a.status <> 'ACTIVE' THEN RAISE EXCEPTION 'ACCOUNT_NOT_ACTIVE' USING ERRCODE = 'BS423'; END IF;
    SELECT cs.* INTO s FROM cash_sessions cs JOIN employees e ON e.id = cs.employee_id
     WHERE cs.id = p_session AND e.user_id = p_user;
    IF NOT FOUND OR s.status <> 'OPEN' THEN
        RAISE EXCEPTION 'an OPEN cash session owned by the agent is required' USING ERRCODE = 'BS409';
    END IF;
    SELECT available_balance + overdraft_limit INTO v_avail FROM account_balances WHERE account_id = p_account;
    IF v_avail < p_amount THEN RAISE EXCEPTION 'INSUFFICIENT_FUNDS: available % < %', v_avail, p_amount USING ERRCODE = 'BS402'; END IF;
    -- the teller drawer must physically contain the cash (row lock serializes concurrent withdrawals)
    SELECT opening_cash + COALESCE((SELECT sum(CASE direction WHEN 'IN' THEN amount ELSE -amount END)
                                      FROM cash_movements m WHERE m.session_id = p_session AND m.currency = a.currency), 0)
      INTO v_cash FROM cash_reconciliations WHERE session_id = p_session AND currency = a.currency FOR UPDATE;
    IF v_cash < p_amount THEN
        RAISE EXCEPTION 'INSUFFICIENT_TELLER_CASH: drawer % < %', v_cash, p_amount USING ERRCODE = 'BS402';
    END IF;

    INSERT INTO transactions (reference, transaction_type, status, source_account_id, amount, currency,
                              description, initiated_by)
    VALUES (fn_next_reference('WDR'), 'WITHDRAWAL', 'PENDING', p_account, p_amount, a.currency, p_description, p_user)
    RETURNING id INTO v_tx;
    v_entry := fn_create_journal(v_tx, 'STANDARD', 'Cash withdrawal', p_user);
    PERFORM fn_add_line(v_entry, a.ledger_account_id, a.currency, p_amount, 0);
    PERFORM fn_add_line(v_entry, fn_system_ledger('CASH_' || a.currency), a.currency, 0, p_amount);
    PERFORM fn_post_journal(v_entry);
    PERFORM fn_complete_transaction(v_tx);
    INSERT INTO cash_movements (session_id, currency, movement_type, direction, amount, transaction_id, account_id)
    VALUES (p_session, a.currency, 'WITHDRAWAL_OUT', 'OUT', p_amount, v_tx, p_account);
    PERFORM fn_enqueue_outbox('transaction', v_tx::text, 'TransactionCompleted',
            jsonb_build_object('transaction_id', v_tx, 'type', 'WITHDRAWAL', 'amount', p_amount::text, 'currency', a.currency),
            'TransactionCompleted:' || v_tx);
    PERFORM fn_idempotency_complete(v_idem.idem_id, v_tx);
    RETURN v_tx;
END $$;

-- ============================================================================
-- H. REVERSAL (corrections never edit history; they add a mirrored entry)
-- ============================================================================
CREATE FUNCTION fn_reverse_transaction(p_user uuid, p_tx uuid, p_reason text, p_session uuid DEFAULT NULL) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE t transactions%ROWTYPE; o journal_entries%ROWTYPE; v_rev uuid; r record; m record; v_accts uuid[];
BEGIN
    IF NOT fn_is_staff(p_user) THEN RAISE EXCEPTION 'only staff may reverse transactions' USING ERRCODE = 'BS403'; END IF;
    IF p_reason IS NULL OR length(trim(p_reason)) = 0 THEN RAISE EXCEPTION 'a reason is required' USING ERRCODE = 'BS400'; END IF;
    SELECT * INTO t FROM transactions WHERE id = p_tx FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'transaction not found' USING ERRCODE = 'BS404'; END IF;
    IF t.status <> 'COMPLETED' THEN RAISE EXCEPTION 'only COMPLETED transactions can be reversed (status %)', t.status USING ERRCODE = 'BS409'; END IF;
    SELECT * INTO o FROM journal_entries WHERE transaction_id = p_tx AND entry_type = 'STANDARD' AND status = 'POSTED';
    IF NOT FOUND THEN RAISE EXCEPTION 'no posted entry for this transaction' USING ERRCODE = 'BS404'; END IF;

    SELECT array_agg(DISTINCT a.id) INTO v_accts FROM journal_lines l JOIN accounts a ON a.ledger_account_id = l.ledger_account_id
     WHERE l.journal_entry_id = o.id;
    PERFORM fn_lock_balances(v_accts);

    IF EXISTS (SELECT 1 FROM cash_movements WHERE transaction_id = p_tx) THEN       -- keep the drawer consistent
        IF p_session IS NULL THEN
            RAISE EXCEPTION 'reversing a cash transaction requires an OPEN cash session' USING ERRCODE = 'BS400';
        END IF;
        FOR m IN SELECT * FROM cash_movements WHERE transaction_id = p_tx LOOP
            INSERT INTO cash_movements (session_id, currency, movement_type, direction, amount, transaction_id, account_id)
            VALUES (p_session, m.currency, CASE m.direction WHEN 'IN' THEN 'ADJUSTMENT_OUT' ELSE 'ADJUSTMENT_IN' END,
                    CASE m.direction WHEN 'IN' THEN 'OUT' ELSE 'IN' END, m.amount, p_tx, m.account_id);
        END LOOP;
    END IF;

    v_rev := fn_create_journal(p_tx, 'REVERSAL', 'Reversal of ' || t.reference || ': ' || p_reason, p_user);
    FOR r IN SELECT * FROM journal_lines WHERE journal_entry_id = o.id ORDER BY line_number LOOP
        PERFORM fn_add_line(v_rev, r.ledger_account_id, r.currency, r.credit, r.debit, 'reversal');   -- swapped
    END LOOP;
    PERFORM fn_post_journal(v_rev);                    -- fails (check_violation) if a balance would go negative
    INSERT INTO ledger_reversals (original_entry_id, reversal_entry_id, reason, reversed_by)
    VALUES (o.id, v_rev, p_reason, p_user);
    UPDATE transactions SET status = 'REVERSED' WHERE id = p_tx;
    PERFORM fn_enqueue_outbox('transaction', p_tx::text, 'TransactionReversed',
            jsonb_build_object('transaction_id', p_tx, 'reversal_entry_id', v_rev), 'TransactionReversed:' || p_tx);
    RETURN v_rev;
END $$;

-- ============================================================================
-- I. AUTO-FX LIMIT ORDERS (Feature 2)
-- ============================================================================
-- Called by a background worker. Safe to call repeatedly: the order row lock + status check
-- make execution idempotent. Business refusals (no funds, rate not reached) do NOT raise, so
-- the execution history is committed.
CREATE FUNCTION fn_execute_fx_order(p_order uuid) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE o fx_limit_orders%ROWTYPE; v_rate numeric; v_dest numeric(19,4); v_tx uuid; v_entry uuid;
        v_avail numeric; v_user uuid; sa accounts%ROWTYPE; da accounts%ROWTYPE;
BEGIN
    SELECT * INTO o FROM fx_limit_orders WHERE id = p_order FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'order not found' USING ERRCODE = 'BS404'; END IF;
    IF o.status <> 'PENDING' THEN RETURN o.transaction_id; END IF;               -- already handled
    IF o.expires_at <= now() THEN
        UPDATE fx_limit_orders SET status = 'EXPIRED' WHERE id = p_order;
        INSERT INTO fx_execution_history (order_id, outcome, message) VALUES (p_order, 'EXPIRED', 'order expired');
        RETURN NULL;
    END IF;
    v_rate := fn_get_rate(o.source_currency, o.dest_currency);
    IF v_rate IS NULL THEN
        INSERT INTO fx_execution_history (order_id, outcome, message) VALUES (p_order, 'FAILED', 'no exchange rate available');
        RETURN NULL;
    END IF;
    IF v_rate < o.target_rate THEN
        INSERT INTO fx_execution_history (order_id, rate_observed, outcome, message)
        VALUES (p_order, v_rate, 'SKIPPED_RATE_NOT_REACHED', 'target ' || o.target_rate);
        RETURN NULL;
    END IF;

    PERFORM fn_lock_balances(ARRAY[o.source_account_id, o.dest_account_id]);
    SELECT * INTO sa FROM accounts WHERE id = o.source_account_id;
    SELECT * INTO da FROM accounts WHERE id = o.dest_account_id;
    SELECT available_balance INTO v_avail FROM account_balances WHERE account_id = o.source_account_id;
    IF sa.status <> 'ACTIVE' OR da.status <> 'ACTIVE' OR v_avail < o.source_amount THEN
        UPDATE fx_limit_orders SET status = 'FAILED',
               failure_reason = CASE WHEN v_avail < o.source_amount THEN 'INSUFFICIENT_FUNDS' ELSE 'ACCOUNT_NOT_ACTIVE' END
         WHERE id = p_order;
        INSERT INTO fx_execution_history (order_id, rate_observed, outcome, message)
        VALUES (p_order, v_rate, 'FAILED', 'balance or account check failed at execution');
        RETURN NULL;
    END IF;

    v_dest := fn_round_money(o.source_amount * v_rate, o.dest_currency);
    SELECT user_id INTO v_user FROM customers WHERE id = o.customer_id;
    INSERT INTO transactions (reference, transaction_type, status, source_account_id, dest_account_id, amount, currency,
                              dest_currency, dest_amount, exchange_rate, description, initiated_by)
    VALUES (fn_next_reference('FXO'), 'FX_EXCHANGE', 'PENDING', o.source_account_id, o.dest_account_id, o.source_amount,
            o.source_currency, o.dest_currency, v_dest, v_rate, 'Auto-FX order ' || o.id, v_user)
    RETURNING id INTO v_tx;

    -- Each currency balances on its own through the FX position (clearing) accounts:
    --   EUR leg:  Dr customer EUR        / Cr FX_POSITION_EUR
    --   DZD leg:  Dr FX_POSITION_DZD     / Cr customer DZD
    v_entry := fn_create_journal(v_tx, 'STANDARD', 'FX exchange ' || o.source_currency || '->' || o.dest_currency, v_user);
    PERFORM fn_add_line(v_entry, sa.ledger_account_id, o.source_currency, o.source_amount, 0);
    PERFORM fn_add_line(v_entry, fn_system_ledger('FX_POSITION_' || o.source_currency), o.source_currency, 0, o.source_amount);
    PERFORM fn_add_line(v_entry, fn_system_ledger('FX_POSITION_' || o.dest_currency), o.dest_currency, v_dest, 0);
    PERFORM fn_add_line(v_entry, da.ledger_account_id, o.dest_currency, 0, v_dest);
    PERFORM fn_post_journal(v_entry);
    PERFORM fn_complete_transaction(v_tx);

    UPDATE fx_limit_orders SET status = 'EXECUTED', transaction_id = v_tx, executed_at = now() WHERE id = p_order;
    INSERT INTO fx_execution_history (order_id, rate_observed, outcome, transaction_id, message)
    VALUES (p_order, v_rate, 'EXECUTED', v_tx, 'executed at rate ' || v_rate);
    PERFORM fn_enqueue_outbox('transaction', v_tx::text, 'TransactionCompleted',
            jsonb_build_object('transaction_id', v_tx, 'type', 'FX_EXCHANGE', 'rate', v_rate::text),
            'TransactionCompleted:' || v_tx);
    RETURN v_tx;
END $$;

-- ============================================================================
-- J. SAVINGS GOALS & ROUND-UP (Feature 5)
--    Goal money stays on the customer's account but is EARMARKED via hold_amount,
--    so allocations can never exceed the available balance.
-- ============================================================================
CREATE FUNCTION fn_goal_allocate(p_goal uuid, p_amount numeric, p_type text DEFAULT 'ALLOCATE',
                                 p_source_tx uuid DEFAULT NULL) RETURNS numeric
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE g savings_goals%ROWTYPE; v_avail numeric; v_new numeric;
BEGIN
    IF p_amount <= 0 THEN RAISE EXCEPTION 'amount must be positive' USING ERRCODE = 'BS400'; END IF;
    SELECT account_id INTO g.account_id FROM savings_goals WHERE id = p_goal;
    PERFORM fn_lock_balances(ARRAY[g.account_id]);                    -- balance first, then goal (fixed order)
    SELECT * INTO g FROM savings_goals WHERE id = p_goal FOR UPDATE;
    IF g.status <> 'ACTIVE' THEN RAISE EXCEPTION 'goal is not ACTIVE' USING ERRCODE = 'BS409'; END IF;
    SELECT available_balance INTO v_avail FROM account_balances WHERE account_id = g.account_id;
    IF v_avail < p_amount THEN RAISE EXCEPTION 'INSUFFICIENT_FUNDS for allocation' USING ERRCODE = 'BS402'; END IF;
    UPDATE account_balances SET hold_amount = hold_amount + p_amount WHERE account_id = g.account_id;
    v_new := g.current_amount + p_amount;
    UPDATE savings_goals SET current_amount = v_new,
           status = CASE WHEN v_new >= target_amount THEN 'COMPLETED' ELSE status END WHERE id = p_goal;
    INSERT INTO savings_goal_transactions (goal_id, movement_type, amount, balance_after, source_transaction_id)
    VALUES (p_goal, p_type, p_amount, v_new, p_source_tx);
    RETURN v_new;
END $$;

CREATE FUNCTION fn_goal_release(p_goal uuid, p_amount numeric) RETURNS numeric
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE g savings_goals%ROWTYPE; v_new numeric;
BEGIN
    IF p_amount <= 0 THEN RAISE EXCEPTION 'amount must be positive' USING ERRCODE = 'BS400'; END IF;
    SELECT account_id INTO g.account_id FROM savings_goals WHERE id = p_goal;
    PERFORM fn_lock_balances(ARRAY[g.account_id]);
    SELECT * INTO g FROM savings_goals WHERE id = p_goal FOR UPDATE;
    IF g.current_amount < p_amount THEN RAISE EXCEPTION 'cannot release more than the goal holds' USING ERRCODE = 'BS402'; END IF;
    UPDATE account_balances SET hold_amount = hold_amount - p_amount WHERE account_id = g.account_id;
    v_new := g.current_amount - p_amount;
    UPDATE savings_goals SET current_amount = v_new,
           status = CASE WHEN status = 'COMPLETED' AND v_new < target_amount THEN 'ACTIVE' ELSE status END
     WHERE id = p_goal;
    INSERT INTO savings_goal_transactions (goal_id, movement_type, amount, balance_after) VALUES (p_goal, 'RELEASE', p_amount, v_new);
    RETURN v_new;
END $$;

CREATE FUNCTION fn_apply_round_up(p_tx uuid) RETURNS numeric
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE t transactions%ROWTYPE; g record; v_spare numeric; v_total numeric := 0;
BEGIN
    SELECT * INTO t FROM transactions WHERE id = p_tx;
    IF NOT FOUND OR t.status <> 'COMPLETED' OR t.source_account_id IS NULL
       OR t.transaction_type NOT IN ('TRANSFER','WITHDRAWAL','CARD_PAYMENT') THEN RETURN 0; END IF;
    FOR g IN SELECT id, round_up_increment FROM savings_goals
              WHERE account_id = t.source_account_id AND round_up_enabled AND status = 'ACTIVE' ORDER BY created_at LOOP
        v_spare := fn_calculate_round_up(t.amount, g.round_up_increment);
        CONTINUE WHEN v_spare <= 0;
        BEGIN
            PERFORM fn_goal_allocate(g.id, v_spare, 'ROUND_UP', p_tx);
            v_total := v_total + v_spare;
        EXCEPTION WHEN SQLSTATE 'BS402' THEN NULL;           -- not enough spare funds: skip silently
        END;
    END LOOP;
    RETURN v_total;
END $$;

-- ============================================================================
-- K. LOANS: amortization schedule (equal installments; last one absorbs rounding)
-- ============================================================================
CREATE FUNCTION fn_generate_loan_schedule(p_loan uuid) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE l loans%ROWTYPE; r numeric; v_pay numeric; v_bal numeric; v_int numeric; v_prin numeric; i int;
BEGIN
    SELECT * INTO l FROM loans WHERE id = p_loan FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'loan not found' USING ERRCODE = 'BS404'; END IF;
    IF EXISTS (SELECT 1 FROM loan_installments WHERE loan_id = p_loan) THEN
        RAISE EXCEPTION 'schedule already generated' USING ERRCODE = 'BS409';
    END IF;
    r := l.annual_rate / 100 / 12;
    v_pay := fn_round_money(fn_calculate_installment(l.principal, l.annual_rate, l.term_months), l.currency);
    v_bal := l.principal;
    FOR i IN 1 .. l.term_months LOOP
        v_int := fn_round_money(v_bal * r, l.currency);
        v_prin := CASE WHEN i = l.term_months THEN v_bal ELSE v_pay - v_int END;
        INSERT INTO loan_installments (loan_id, installment_no, due_date, principal_due, interest_due)
        VALUES (p_loan, i, (l.first_due_date + make_interval(months => i - 1))::date, v_prin, v_int);
        v_bal := v_bal - v_prin;
    END LOOP;
    RETURN l.term_months;
END $$;

-- ============================================================================
-- L. DURESS PIN (Feature 8) — silent: nothing is shown to the user, nothing is moved.
-- ============================================================================
CREATE FUNCTION fn_record_duress_event(p_user uuid, p_ip inet DEFAULT NULL, p_details jsonb DEFAULT '{}'::jsonb) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v_cust uuid; v_alert uuid;
BEGIN
    SELECT id INTO v_cust FROM customers WHERE user_id = p_user;
    INSERT INTO security_events (user_id, event_type, severity, is_silent, ip_address, details)
    VALUES (p_user, 'DURESS_PIN_USED', 'CRITICAL', true, p_ip, p_details);
    INSERT INTO risk_alerts (customer_id, alert_type, severity, source, is_silent, rule_hits, recommendation)
    VALUES (v_cust, 'DURESS', 'CRITICAL', 'SYSTEM', true,
            jsonb_build_array(jsonb_build_object('rule', 'duress_pin_entered')),
            'Contact the customer through a verified safe channel. Do not alert via the app.')
    RETURNING id INTO v_alert;
    PERFORM fn_enqueue_outbox('security', p_user::text, 'SecurityAlertCreated',
            jsonb_build_object('alert_id', v_alert, 'silent', true, 'kind', 'DURESS'));
    -- deliberately NO notification row for the user, and no balance / transaction change
    RETURN v_alert;
END $$;

-- #############################################################################
-- ##  PART: 04_triggers.sql
-- #############################################################################
-- =============================================================================
-- 04_triggers.sql — attaches the trigger functions defined in 03_functions.sql.
-- =============================================================================
SET search_path = bank, public;

-- updated_at maintenance
CREATE TRIGGER trg_users_updated        BEFORE UPDATE ON users            FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();
CREATE TRIGGER trg_customers_updated    BEFORE UPDATE ON customers        FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();
CREATE TRIGGER trg_accounts_updated     BEFORE UPDATE ON accounts         FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();
CREATE TRIGGER trg_goals_updated        BEFORE UPDATE ON savings_goals    FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();
CREATE TRIGGER trg_loan_apps_updated    BEFORE UPDATE ON loan_applications FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();
CREATE TRIGGER trg_risk_alerts_updated  BEFORE UPDATE ON risk_alerts      FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();
CREATE TRIGGER trg_sysparams_updated    BEFORE UPDATE ON system_parameters FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

-- Double-entry ledger protection
CREATE TRIGGER trg_journal_entries_guard BEFORE UPDATE OR DELETE ON journal_entries
    FOR EACH ROW EXECUTE FUNCTION trg_journal_entries_guard();
CREATE TRIGGER trg_journal_lines_guard   BEFORE INSERT OR UPDATE OR DELETE ON journal_lines
    FOR EACH ROW EXECUTE FUNCTION trg_journal_lines_guard();
CREATE TRIGGER trg_ledger_reversals_guard BEFORE INSERT ON ledger_reversals
    FOR EACH ROW EXECUTE FUNCTION trg_ledger_reversals_guard();
CREATE TRIGGER trg_transactions_guard    BEFORE UPDATE OR DELETE ON transactions
    FOR EACH ROW EXECUTE FUNCTION trg_transactions_guard();

-- Append-only tables (no UPDATE / DELETE)
CREATE TRIGGER trg_audit_logs_immutable  BEFORE UPDATE OR DELETE ON audit_logs            FOR EACH ROW EXECUTE FUNCTION trg_block_mutation();
CREATE TRIGGER trg_sec_events_immutable  BEFORE UPDATE OR DELETE ON security_events       FOR EACH ROW EXECUTE FUNCTION trg_block_mutation();
CREATE TRIGGER trg_reversals_immutable   BEFORE UPDATE OR DELETE ON ledger_reversals      FOR EACH ROW EXECUTE FUNCTION trg_block_mutation();
CREATE TRIGGER trg_acct_hist_immutable   BEFORE UPDATE OR DELETE ON account_status_history FOR EACH ROW EXECUTE FUNCTION trg_block_mutation();
CREATE TRIGGER trg_loan_hist_immutable   BEFORE UPDATE OR DELETE ON loan_status_history   FOR EACH ROW EXECUTE FUNCTION trg_block_mutation();
CREATE TRIGGER trg_fx_hist_immutable     BEFORE UPDATE OR DELETE ON fx_execution_history  FOR EACH ROW EXECUTE FUNCTION trg_block_mutation();
CREATE TRIGGER trg_goal_tx_immutable     BEFORE UPDATE OR DELETE ON savings_goal_transactions FOR EACH ROW EXECUTE FUNCTION trg_block_mutation();
CREATE TRIGGER trg_cash_mov_immutable    BEFORE UPDATE OR DELETE ON cash_movements        FOR EACH ROW EXECUTE FUNCTION trg_block_mutation();
CREATE TRIGGER trg_loan_pay_immutable    BEFORE UPDATE OR DELETE ON loan_payments         FOR EACH ROW EXECUTE FUNCTION trg_block_mutation();
CREATE TRIGGER trg_link_pay_immutable    BEFORE UPDATE OR DELETE ON payment_link_payments FOR EACH ROW EXECUTE FUNCTION trg_block_mutation();

-- TRUNCATE protection on every financial / audit table
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['audit_logs','security_events','ledger_reversals','journal_entries','journal_lines',
        'transactions','account_status_history','loan_status_history','fx_execution_history',
        'savings_goal_transactions','cash_movements','loan_payments','payment_link_payments','ledger_accounts','accounting_periods']
    LOOP
        EXECUTE format('CREATE TRIGGER trg_%s_no_truncate BEFORE TRUNCATE ON bank.%I FOR EACH STATEMENT EXECUTE FUNCTION bank.trg_block_truncate()', t, t);
    END LOOP;
END $$;

-- Hash-chained audit trail + business-row auditing
CREATE TRIGGER trg_audit_chain BEFORE INSERT ON audit_logs FOR EACH ROW EXECUTE FUNCTION trg_audit_chain();
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['users','customers','accounts','beneficiaries','bank_cards','merchant_blocks',
                             'fx_limit_orders','loan_applications','cash_sessions','system_parameters']
    LOOP
        EXECUTE format('CREATE TRIGGER trg_%s_audit AFTER INSERT OR UPDATE OR DELETE ON bank.%I FOR EACH ROW EXECUTE FUNCTION bank.trg_audit_row()', t, t);
    END LOOP;
END $$;

-- Domain rules
CREATE TRIGGER trg_accounts_status_history AFTER INSERT OR UPDATE OF status ON accounts
    FOR EACH ROW EXECUTE FUNCTION trg_account_status_history();
-- Replaced by trg_cash_movement_open_session in PART 08, which also locks the
-- session row and validates the movement/account currency.
CREATE TRIGGER trg_card_transactions_guard BEFORE INSERT ON card_transactions
    FOR EACH ROW EXECUTE FUNCTION trg_card_transactions_guard();
CREATE CONSTRAINT TRIGGER trg_bill_split_total AFTER INSERT OR UPDATE OR DELETE ON bill_split_participants
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION trg_bill_split_total();
CREATE TRIGGER trg_fx_order_validate BEFORE INSERT ON fx_limit_orders
    FOR EACH ROW EXECUTE FUNCTION trg_fx_order_validate();

-- #############################################################################
-- ##  PART: 05_views.sql
-- #############################################################################
-- =============================================================================
-- 05_views.sql — reporting & reconciliation views (read-only).
-- =============================================================================
SET search_path = bank, public;

-- Ledger vs cached balance. Any row with is_consistent = false must raise an alert; history is never edited.
CREATE VIEW v_account_balance_reconciliation AS
SELECT a.id AS account_id, a.account_number, a.currency,
       b.ledger_balance AS cached_balance,
       COALESCE(l.calc, 0) AS ledger_calculated_balance,
       b.ledger_balance - COALESCE(l.calc, 0) AS difference,
       (b.ledger_balance = COALESCE(l.calc, 0)) AS is_consistent
  FROM accounts a
  JOIN account_balances b ON b.account_id = a.id
  LEFT JOIN LATERAL (
        SELECT sum(jl.credit - jl.debit) AS calc
          FROM journal_lines jl JOIN journal_entries je ON je.id = jl.journal_entry_id AND je.status = 'POSTED'
         WHERE jl.ledger_account_id = a.ledger_account_id) l ON true;

-- Trial balance per ledger account + per-currency control totals.
CREATE VIEW v_trial_balance AS
SELECT la.code, la.name, la.account_class, la.currency,
       COALESCE(sum(jl.debit), 0)  AS total_debit,
       COALESCE(sum(jl.credit), 0) AS total_credit,
       COALESCE(sum(jl.debit), 0) - COALESCE(sum(jl.credit), 0) AS net_debit
  FROM ledger_accounts la
  LEFT JOIN journal_lines jl ON jl.ledger_account_id = la.id
  LEFT JOIN journal_entries je ON je.id = jl.journal_entry_id AND je.status = 'POSTED'
 WHERE jl.id IS NULL OR je.id IS NOT NULL
 GROUP BY la.code, la.name, la.account_class, la.currency;

CREATE VIEW v_trial_balance_check AS
SELECT currency, sum(total_debit) AS total_debit, sum(total_credit) AS total_credit,
       (sum(total_debit) = sum(total_credit)) AS is_balanced
  FROM v_trial_balance GROUP BY currency;

CREATE VIEW v_latest_exchange_rates AS
SELECT DISTINCT ON (base_currency, quote_currency)
       base_currency, quote_currency, rate, source, valid_from
  FROM exchange_rates ORDER BY base_currency, quote_currency, valid_from DESC;

-- Feature 1: total wealth in the base currency, each balance converted explicitly
-- (currencies are never added together directly).
CREATE VIEW v_customer_wealth AS
SELECT c.id AS customer_id, c.customer_number,
       cur.code AS base_currency,
       sum(b.ledger_balance * fn_get_rate(a.currency, cur.code)) AS total_wealth,
       min(fn_get_rate(a.currency, cur.code, now())) FILTER (WHERE a.currency <> cur.code) IS NOT NULL AS has_fx_rates,
       (SELECT max(valid_from) FROM exchange_rates) AS rates_as_of
  FROM customers c
  JOIN accounts a ON a.customer_id = c.id AND a.status <> 'CLOSED'
  JOIN account_balances b ON b.account_id = a.id
  CROSS JOIN (SELECT code FROM currencies WHERE is_base) cur
 GROUP BY c.id, c.customer_number, cur.code;

-- Feature 10: expected cash per session & currency (cash flow only — transfers never appear here)
CREATE VIEW v_cash_session_summary AS
SELECT s.id AS session_id, s.employee_id, s.branch_id, s.business_date, s.status AS session_status,
       r.currency, r.opening_cash,
       COALESCE(sum(m.amount) FILTER (WHERE m.direction = 'IN'),  0) AS cash_in,
       COALESCE(sum(m.amount) FILTER (WHERE m.direction = 'OUT'), 0) AS cash_out,
       r.opening_cash + COALESCE(sum(m.amount) FILTER (WHERE m.direction = 'IN'), 0)
                      - COALESCE(sum(m.amount) FILTER (WHERE m.direction = 'OUT'), 0) AS expected_cash_live,
       r.counted_cash, r.difference
  FROM cash_sessions s
  JOIN cash_reconciliations r ON r.session_id = s.id
  LEFT JOIN cash_movements m ON m.session_id = s.id AND m.currency = r.currency
 GROUP BY s.id, s.employee_id, s.branch_id, s.business_date, s.status, r.currency, r.opening_cash, r.counted_cash, r.difference;

CREATE VIEW v_branch_cash_reconciliation AS
SELECT branch_id, business_date, currency, sum(opening_cash) AS opening_cash, sum(cash_in) AS cash_in,
       sum(cash_out) AS cash_out, sum(expected_cash_live) AS expected_cash, sum(counted_cash) AS counted_cash,
       sum(difference) AS difference
  FROM v_cash_session_summary GROUP BY branch_id, business_date, currency;

CREATE VIEW v_savings_goal_progress AS
SELECT g.id AS goal_id, g.customer_id, g.name, g.currency, g.target_amount, g.current_amount,
       round(100 * g.current_amount / g.target_amount, 2) AS progress_pct, g.status, g.round_up_enabled
  FROM savings_goals g;

CREATE VIEW v_loan_progress AS
SELECT l.id AS loan_id, l.customer_id, l.currency, l.principal, l.status,
       count(i.*) AS installments_total,
       count(i.*) FILTER (WHERE i.status = 'PAID') AS installments_paid,
       COALESCE(sum(i.principal_due) FILTER (WHERE i.status = 'PAID'), 0) AS principal_repaid,
       l.principal - COALESCE(sum(i.principal_due) FILTER (WHERE i.status = 'PAID'), 0) AS principal_outstanding,
       min(i.due_date) FILTER (WHERE i.status IN ('PENDING','PARTIAL','OVERDUE')) AS next_due_date
  FROM loans l LEFT JOIN loan_installments i ON i.loan_id = l.id
 GROUP BY l.id;

CREATE VIEW v_pending_cooling_off AS
SELECT t.id AS transaction_id, t.reference, t.amount, t.currency, t.cooling_off_until, t.initiated_by,
       a.customer_id, t.cooling_off_until <= now() AS can_be_released
  FROM transactions t JOIN accounts a ON a.id = t.source_account_id
 WHERE t.status = 'PENDING_COOLING_OFF';

-- Hides silent (duress) alerts from anything that is not explicitly allowed to read them.
CREATE VIEW v_open_risk_alerts AS
SELECT id, customer_id, alert_type, severity, risk_score, status, created_at
  FROM risk_alerts WHERE status IN ('OPEN','UNDER_REVIEW','ESCALATED') AND NOT is_silent;

CREATE VIEW v_outbox_backlog AS
SELECT status, count(*) AS events, min(created_at) AS oldest FROM outbox_events GROUP BY status;

-- #############################################################################
-- ##  PART: 06_security.sql
-- #############################################################################
-- =============================================================================
-- 06_security.sql — roles & privileges (least privilege).
--
--   bank_app       NOLOGIN group role used by the FastAPI service.
--                  Direct DML on ledger / balances / transactions is REVOKED: money moves only
--                  through SECURITY DEFINER functions (fn_transfer, fn_cash_deposit, ...).
--   bank_reporting SELECT on views only (BI / dashboards).
--   bank_auditor   read-only on audit / ledger / security data; no access to secrets.
--
-- Create login users separately and add them to these groups (see README), e.g.
--   CREATE ROLE bank_api LOGIN PASSWORD :'API_PASSWORD' IN ROLE bank_app;
-- Limitation: a PostgreSQL superuser / the schema owner can always drop triggers. Pair this with
-- independent backups and exporting the audit hash chain head to an external system.
-- =============================================================================
SET search_path = bank, public;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bank_app')       THEN CREATE ROLE bank_app       NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bank_reporting') THEN CREATE ROLE bank_reporting NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bank_auditor')   THEN CREATE ROLE bank_auditor   NOLOGIN; END IF;
END $$;

DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='bank_worker') THEN CREATE ROLE bank_worker NOLOGIN; END IF; END $$;
GRANT USAGE ON SCHEMA bank TO bank_worker;
REVOKE ALL ON SCHEMA bank FROM PUBLIC;
REVOKE ALL ON ALL TABLES    IN SCHEMA bank FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA bank FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA bank FROM PUBLIC;

GRANT USAGE ON SCHEMA bank TO bank_app, bank_reporting, bank_auditor;

-- ---------------- bank_app ----------------
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA bank TO bank_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA bank TO bank_app;
-- rows that are legitimately purged / cleaned up
GRANT DELETE ON refresh_tokens, idempotency_records, notifications, outbox_events TO bank_app;
-- no direct money movement and no direct audit writes: only through the functions
REVOKE INSERT, UPDATE ON journal_entries, journal_lines, ledger_reversals, account_balances, transactions,
                         accounting_periods, ledger_accounts, audit_logs, security_events,
                         account_status_history, loan_status_history, fx_execution_history,
                         savings_goal_transactions, cash_movements, loan_payments, payment_link_payments,
                         cash_reconciliations FROM bank_app;
-- accounts: the app may change status/metadata but never the ledger link, currency or number
REVOKE UPDATE ON accounts FROM bank_app;
GRANT UPDATE (status, closed_at, branch_id, updated_at) ON accounts TO bank_app;
-- security events are written by the login service through a function-free narrow grant (append only)
GRANT INSERT ON security_events TO bank_app;
-- reference / seed data: read-only for the app
REVOKE INSERT, UPDATE ON currencies, roles, permissions, role_permissions, account_types FROM bank_app;

-- Functions the application may call
DO $$
DECLARE f record;
BEGIN
    FOR f IN SELECT p.oid::regprocedure AS sig FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
              WHERE n.nspname = 'bank' AND p.proname LIKE 'fn\_%' LOOP
        EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO bank_app', f.sig);
    END LOOP;
END $$;
-- low-level building blocks are internal: only callable from other SECURITY DEFINER functions
REVOKE EXECUTE ON FUNCTION fn_create_journal(uuid,text,text,uuid,date), fn_add_line(uuid,uuid,char,numeric,numeric,text),
                           fn_post_journal(uuid), fn_complete_transaction(uuid), fn_execute_transfer(uuid),
                           fn_lock_balances(uuid[]), fn_idempotency_begin(uuid,uuid,char,text),
                           fn_idempotency_complete(uuid,uuid,int), fn_ensure_period(date), fn_system_ledger(text),
                           fn_enqueue_outbox(text,text,text,jsonb,text) FROM bank_app;
GRANT EXECUTE ON FUNCTION fn_enqueue_outbox(text,text,text,jsonb,text) TO bank_app;   -- services publish events too

-- ---------------- bank_reporting: views only ----------------
GRANT SELECT ON v_latest_exchange_rates, v_customer_wealth, v_savings_goal_progress, v_loan_progress,
                v_open_risk_alerts, v_outbox_backlog, v_branch_cash_reconciliation TO bank_reporting;

-- ---------------- bank_auditor: read-only, secrets excluded ----------------
GRANT SELECT ON audit_logs, security_events, journal_entries, journal_lines, ledger_reversals, ledger_accounts,
                transactions, risk_alerts, compliance_cases, account_status_history, accounting_periods,
                v_account_balance_reconciliation, v_trial_balance, v_trial_balance_check TO bank_auditor;
GRANT EXECUTE ON FUNCTION fn_verify_audit_chain() TO bank_auditor;

-- #############################################################################
-- ##  PART: 07_seed_data.sql
-- #############################################################################
-- =============================================================================
-- 07_seed_data.sql — reference/configuration seed data only; no demo identities or balances.
-- Demo login password for every demo user : ChangeMe!2026      (Argon2id hash below)
-- Demo duress PIN for client1             : Duress#1357
-- !! Never load the demo users in a real deployment. !!
-- =============================================================================
SET search_path = bank, public;

INSERT INTO currencies (code, name, minor_units, is_base) VALUES
  ('DZD','Algerian Dinar',2,true), ('EUR','Euro',2,false), ('USD','US Dollar',2,false);

INSERT INTO roles (code, name, description) VALUES
  ('CLIENT','Client','Bank customer'),
  ('AGENT','Bank agent','Teller / front-office agent'),
  ('COMPLIANCE_OFFICER','Compliance officer','Reviews risk alerts and cases'),
  ('ADMIN','Administrator','Platform administration and supervision');

INSERT INTO permissions (code, description) VALUES
  ('account:read_own','Read own accounts'),      ('account:read_any','Read any account'),
  ('transfer:create','Create transfers'),        ('transaction:reverse','Reverse a transaction'),
  ('cash:operate','Open sessions, cash deposit/withdrawal'),
  ('loan:apply','Apply for a loan'),             ('loan:decide','Approve or reject loans'),
  ('risk:review','Review risk alerts'),          ('audit:read','Read the audit trail'),
  ('fx:manage_rates','Manage exchange rates'),   ('policy:manage','Manage internal policies'),
  ('user:manage','Manage users and roles');

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r JOIN permissions p ON
   (r.code = 'CLIENT' AND p.code IN ('account:read_own','transfer:create','loan:apply'))
OR (r.code = 'AGENT'  AND p.code IN ('account:read_any','cash:operate','loan:decide'))
OR (r.code = 'COMPLIANCE_OFFICER' AND p.code IN ('account:read_any','risk:review','audit:read'))
OR (r.code = 'ADMIN'  AND p.code IN ('account:read_any','transaction:reverse','audit:read','fx:manage_rates','policy:manage','user:manage'));

INSERT INTO account_types (code, name, allows_overdraft, min_balance, annual_interest_rate) VALUES
  ('CURRENT','Current account',true,0,0), ('SAVINGS','Savings account',false,0,1.5000);

-- System ledger accounts (chart of accounts), one set per currency
INSERT INTO ledger_accounts (code, name, account_class, normal_side, currency, is_system)
SELECT p.prefix || '_' || c.code, p.name || ' ' || c.code, p.cls, p.side, c.code, true
  FROM currencies c
 CROSS JOIN (VALUES
    ('CASH',             'Cash in branches',      'ASSET',    'DEBIT'),
    ('FEES_REVENUE',     'Fee revenue',           'REVENUE',  'CREDIT'),
    ('INTEREST_REVENUE', 'Interest revenue',      'REVENUE',  'CREDIT'),
    ('LOAN_RECEIVABLE',  'Loans receivable',      'ASSET',    'DEBIT'),
    ('FX_POSITION',      'FX position (clearing)','CLEARING', 'DEBIT')
 ) AS p(prefix, name, cls, side);

-- Configurable POLICIES (academic heuristics — NOT legal thresholds)
INSERT INTO system_parameters (key, value, value_type, description) VALUES
  ('transfer_fee_rate',          '0.0010', 'NUMERIC', 'Fee rate on transfers to other customers (academic value)'),
  ('cooling_off_minutes',        '30',     'INTEGER', 'Cooling-off duration for large transfers to new beneficiaries (configurable policy, not a legal rule)'),
  ('cooling_off_threshold_dzd',  '200000', 'NUMERIC', 'Amount from which a transfer to a new beneficiary is held (heuristic)'),
  ('cooling_off_threshold_eur',  '1000',   'NUMERIC', 'idem, EUR (heuristic)'),
  ('cooling_off_threshold_usd',  '1000',   'NUMERIC', 'idem, USD (heuristic)'),
  ('max_failed_logins',          '5',      'INTEGER', 'Failed logins before temporary lock'),
  ('lockout_minutes',            '15',     'INTEGER', 'Temporary lock duration'),
  ('idempotency_ttl_hours',      '24',     'INTEGER', 'Retention of idempotency records');

-- Production-safe build: no demo users, no demo branch, no demo balances, no simulated FX rates.

INSERT INTO loan_products (code, name, currency, min_amount, max_amount, annual_rate, min_term_months, max_term_months, max_dti_ratio)
VALUES ('PERSONAL_DZD','Personal loan (demo)','DZD', 100000, 5000000, 6.5000, 6, 60, 0.4000);

INSERT INTO merchants (name, normalized_name, category) VALUES
  ('Streamly','streamly','Streaming'), ('FitGym','fitgym','Fitness'), ('Local Market','local market','Groceries');

-- No demo cash sessions or opening balances are created in this production-safe build.

-- #############################################################################
-- ##  PART 08: POST-REVIEW HARDENING PATCH
-- ##  Adds ownership integrity, currency precision enforcement, cash-session
-- ##  guards and least-privilege function grants.
-- ##  IMPORTANT: identity assurance still requires a trusted authentication
-- ##  gateway; see the security notes immediately below.
-- #############################################################################

-- 8.1 Customer/account ownership: prevent attaching another customer's account
--     to a card, subscription, savings goal, payment link or loan application.
ALTER TABLE accounts
    ADD CONSTRAINT uq_accounts_id_customer UNIQUE (id, customer_id);

ALTER TABLE bank_cards
    ADD CONSTRAINT fk_bank_cards_account_owner
    FOREIGN KEY (account_id, customer_id) REFERENCES accounts (id, customer_id);

ALTER TABLE subscriptions
    ADD CONSTRAINT fk_subscriptions_account_owner
    FOREIGN KEY (account_id, customer_id) REFERENCES accounts (id, customer_id);

ALTER TABLE savings_goals
    ADD CONSTRAINT fk_savings_goals_account_owner
    FOREIGN KEY (account_id, customer_id) REFERENCES accounts (id, customer_id);

ALTER TABLE payment_links
    ADD CONSTRAINT fk_payment_links_account_owner
    FOREIGN KEY (account_id, customer_id) REFERENCES accounts (id, customer_id);

ALTER TABLE loan_applications
    ADD CONSTRAINT fk_loan_applications_account_owner
    FOREIGN KEY (account_id, customer_id) REFERENCES accounts (id, customer_id);

-- A loan's disbursement account and selected product must use the same currency.
CREATE FUNCTION trg_validate_loan_application_currency()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = bank, pg_temp
AS $$
DECLARE
    v_account_currency CHAR(3);
    v_product_currency CHAR(3);
BEGIN
    SELECT currency INTO v_account_currency
      FROM accounts WHERE id = NEW.account_id;
    SELECT currency INTO v_product_currency
      FROM loan_products WHERE id = NEW.product_id;

    IF v_account_currency IS NULL OR v_product_currency IS NULL
       OR v_account_currency <> v_product_currency THEN
        RAISE EXCEPTION 'loan product and disbursement account currencies must match'
            USING ERRCODE = 'BS400';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_loan_application_currency
BEFORE INSERT OR UPDATE OF account_id, product_id
ON loan_applications
FOR EACH ROW EXECUTE FUNCTION trg_validate_loan_application_currency();

-- 8.2 Enforce each currency's configured minor_units consistently.
CREATE FUNCTION trg_validate_journal_line_scale()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = bank, pg_temp
AS $$
DECLARE
    v_minor_units SMALLINT;
BEGIN
    SELECT minor_units INTO v_minor_units
      FROM currencies WHERE code = NEW.currency AND is_active;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'unknown or inactive currency %', NEW.currency
            USING ERRCODE = 'BS400';
    END IF;

    IF NEW.debit <> round(NEW.debit, v_minor_units)
       OR NEW.credit <> round(NEW.credit, v_minor_units) THEN
        RAISE EXCEPTION 'journal amount exceeds % minor units for currency %',
            v_minor_units, NEW.currency USING ERRCODE = 'BS400';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_journal_line_currency_scale
BEFORE INSERT OR UPDATE OF currency, debit, credit
ON journal_lines
FOR EACH ROW EXECUTE FUNCTION trg_validate_journal_line_scale();

CREATE FUNCTION trg_validate_transaction_money_scale()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = bank, pg_temp
AS $$
DECLARE
    v_source_units SMALLINT;
    v_dest_units SMALLINT;
BEGIN
    SELECT minor_units INTO v_source_units
      FROM currencies WHERE code = NEW.currency AND is_active;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'unknown or inactive transaction currency %', NEW.currency
            USING ERRCODE = 'BS400';
    END IF;

    IF NEW.amount <> round(NEW.amount, v_source_units)
       OR NEW.fee_amount <> round(NEW.fee_amount, v_source_units) THEN
        RAISE EXCEPTION 'transaction amount/fee exceeds currency % precision (% decimals)',
            NEW.currency, v_source_units USING ERRCODE = 'BS400';
    END IF;

    IF NEW.dest_currency IS NOT NULL THEN
        SELECT minor_units INTO v_dest_units
          FROM currencies WHERE code = NEW.dest_currency AND is_active;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'unknown or inactive destination currency %', NEW.dest_currency
                USING ERRCODE = 'BS400';
        END IF;
        IF NEW.dest_amount IS NOT NULL AND NEW.dest_amount <> round(NEW.dest_amount, v_dest_units) THEN
            RAISE EXCEPTION 'destination amount exceeds currency % precision (% decimals)',
                NEW.dest_currency, v_dest_units USING ERRCODE = 'BS400';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_transaction_currency_scale
BEFORE INSERT OR UPDATE OF amount, fee_amount, currency, dest_amount, dest_currency
ON transactions
FOR EACH ROW EXECUTE FUNCTION trg_validate_transaction_money_scale();

-- 8.3 Account overdraft policy is enforced in the database, not only in the UI.
CREATE FUNCTION trg_validate_account_overdraft_policy()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = bank, pg_temp
AS $$
DECLARE
    v_allows_overdraft BOOLEAN;
    v_minor_units SMALLINT;
BEGIN
    SELECT t.allows_overdraft INTO v_allows_overdraft
      FROM accounts a
      JOIN account_types t ON t.code = a.account_type_code
     WHERE a.id = NEW.account_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'account or account type not found' USING ERRCODE = 'BS404';
    END IF;
    IF NEW.overdraft_limit > 0 AND NOT v_allows_overdraft THEN
        RAISE EXCEPTION 'this account type does not permit overdrafts' USING ERRCODE = 'BS400';
    END IF;

    SELECT minor_units INTO v_minor_units
      FROM currencies WHERE code = NEW.currency;
    IF NEW.overdraft_limit <> round(NEW.overdraft_limit, v_minor_units) THEN
        RAISE EXCEPTION 'overdraft limit exceeds currency precision' USING ERRCODE = 'BS400';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_account_overdraft_policy
BEFORE INSERT OR UPDATE OF overdraft_limit, account_id, currency
ON account_balances
FOR EACH ROW EXECUTE FUNCTION trg_validate_account_overdraft_policy();

-- 8.4 A cash movement is only permitted while its cash session is OPEN.
--     Its currency must match the linked account when an account is supplied.
CREATE FUNCTION trg_validate_cash_movement_session()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = bank, pg_temp
AS $$
DECLARE
    v_session_status TEXT;
    v_account_currency CHAR(3);
BEGIN
    SELECT status INTO v_session_status
      FROM cash_sessions WHERE id = NEW.session_id
      FOR UPDATE;

    IF NOT FOUND OR v_session_status <> 'OPEN' THEN
        RAISE EXCEPTION 'cash movements require an OPEN cash session'
            USING ERRCODE = 'BS409';
    END IF;

    IF NEW.account_id IS NOT NULL THEN
        SELECT currency INTO v_account_currency
          FROM accounts WHERE id = NEW.account_id;
        IF v_account_currency IS NULL OR v_account_currency <> NEW.currency THEN
            RAISE EXCEPTION 'cash movement currency must match account currency'
                USING ERRCODE = 'BS400';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_cash_movement_open_session
BEFORE INSERT OR UPDATE
ON cash_movements
FOR EACH ROW EXECUTE FUNCTION trg_validate_cash_movement_session();

-- 8.5 Least privilege: remove the blanket EXECUTE grant on every fn_* routine.
--     Only application-facing business APIs are granted below. Internal ledger,
--     identity/audit helpers and worker-only routines remain unavailable directly.
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA bank FROM bank_app;

GRANT EXECUTE ON FUNCTION fn_create_account(uuid,uuid,text,char,numeric,text) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_transfer(uuid,uuid,uuid,uuid,numeric,text,uuid) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_release_cooling_off(uuid,uuid,boolean) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_cancel_pending_transaction(uuid,uuid,text) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_open_cash_session(uuid,jsonb) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_close_cash_session(uuid,uuid,jsonb,text) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_cash_deposit(uuid,uuid,uuid,numeric,uuid,text) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_cash_withdraw(uuid,uuid,uuid,numeric,uuid,text) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_reverse_transaction(uuid,uuid,text,uuid), fn_cancel_pending_transaction(uuid,uuid,text) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_goal_allocate(uuid,numeric,text,uuid) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_goal_release(uuid,numeric) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_record_duress_event(uuid,inet,jsonb) TO bank_app;

-- Read-only utility functions that do not mutate banking state.
GRANT EXECUTE ON FUNCTION fn_round_money(numeric,char) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_get_rate(char,char,timestamptz) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_calculate_installment(numeric,numeric,int) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_calculate_round_up(numeric,numeric) TO bank_app;

-- SECURITY NOTE — identity trust boundary:
-- Several application APIs above accept p_user/p_actor UUID parameters. PostgreSQL
-- cannot prove that such a UUID belongs to the connected human when every API
-- connection shares the bank_app login. Never expose bank_app credentials to a
-- desktop/mobile client. The trusted server must authenticate the user, authorize
-- the action, and supply the actor ID. For stronger database-enforced identity,
-- use per-user database identities or a trusted gateway that maps authenticated
-- database principals to users; a client-set custom GUC (e.g. app.user_id) alone
-- is NOT a secure identity mechanism. Review every SECURITY DEFINER function,
-- keep its fixed search_path, and do not grant unreviewed routines to bank_app.
--
-- PRODUCTION READINESS CHECKLIST (operational controls, not executable SQL):
--  * Add automated migration-based tests and concurrency/ledger invariant tests.
--  * Configure encrypted backups, point-in-time recovery, restore drills and DR.
--  * Monitor outbox retries/dead-letter events, audit-chain checkpoints and locks.
--  * Rotate application/MFA/encryption keys and keep secrets outside the database.
--  * Run EXPLAIN (ANALYZE, BUFFERS) against representative production workloads.
--  * Keep demo users and simulated FX rates out of production deployments.
--  * Have financial, security, privacy and regulatory controls independently reviewed.


-- #############################################################################
-- ##  PART 09: API READINESS FIXES (review items 1–5)
-- #############################################################################

-- 9.1 Worker permissions. These functions are intentionally callable by the
--     trusted bank_app service role (never by an untrusted end-user DB client).
GRANT EXECUTE ON FUNCTION fn_execute_fx_order(uuid) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_generate_loan_schedule(uuid) TO bank_app;

-- 9.2 Add a dedicated card-clearing liability ledger for each active currency.
--     Card settlement debits the customer's deposit liability and credits this
--     clearing liability. Settlement to an external acquirer is a separate process.
INSERT INTO ledger_accounts (code, name, account_class, normal_side, currency, is_system)
SELECT 'CARD_CLEARING_' || c.code,
       'Card settlement clearing ' || c.code,
       'LIABILITY', 'CREDIT', c.code, TRUE
  FROM currencies c
 WHERE NOT EXISTS (
       SELECT 1 FROM ledger_accounts la
        WHERE la.code = 'CARD_CLEARING_' || c.code AND la.currency = c.code
 );

-- 9.3 Secure public savings-goal APIs. The underlying functions remain internal
--     so fn_apply_round_up can call them as a trusted database operation.
REVOKE EXECUTE ON FUNCTION fn_goal_allocate(uuid,numeric,text,uuid) FROM bank_app;
REVOKE EXECUTE ON FUNCTION fn_goal_release(uuid,numeric) FROM bank_app;

CREATE FUNCTION fn_goal_allocate_for_user(
    p_user_id uuid,
    p_goal_id uuid,
    p_amount numeric,
    p_type text DEFAULT 'ALLOCATE',
    p_source_tx uuid DEFAULT NULL
) RETURNS numeric
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, pg_temp AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM savings_goals g
          JOIN accounts a ON a.id = g.account_id
          JOIN customers c ON c.id = a.customer_id
         WHERE g.id = p_goal_id AND c.user_id = p_user_id
    ) THEN
        RAISE EXCEPTION 'goal not found or not owned by this user' USING ERRCODE = 'BS403';
    END IF;
    RETURN fn_goal_allocate(p_goal_id, p_amount, p_type, p_source_tx);
END;
$$;

CREATE FUNCTION fn_goal_release_for_user(
    p_user_id uuid,
    p_goal_id uuid,
    p_amount numeric
) RETURNS numeric
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, pg_temp AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM savings_goals g
          JOIN accounts a ON a.id = g.account_id
          JOIN customers c ON c.id = a.customer_id
         WHERE g.id = p_goal_id AND c.user_id = p_user_id
    ) THEN
        RAISE EXCEPTION 'goal not found or not owned by this user' USING ERRCODE = 'BS403';
    END IF;
    RETURN fn_goal_release(p_goal_id, p_amount);
END;
$$;

GRANT EXECUTE ON FUNCTION fn_goal_allocate_for_user(uuid,uuid,numeric,text,uuid) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_goal_release_for_user(uuid,uuid,numeric) TO bank_app;

-- 9.4 Loan disbursement. The approved application is converted into a loan,
--     the borrower deposit account is credited, the loan receivable is debited,
--     and the amortization schedule is generated in the same DB transaction.
CREATE FUNCTION fn_disburse_loan(
    p_user_id uuid,
    p_application_id uuid
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, pg_temp AS $$
DECLARE
    a loan_applications%ROWTYPE;
    p loan_products%ROWTYPE;
    v_account accounts%ROWTYPE;
    v_loan_id uuid;
    v_tx_id uuid;
    v_entry_id uuid;
BEGIN
    SELECT * INTO a
      FROM loan_applications
     WHERE id = p_application_id
     FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'loan application not found' USING ERRCODE = 'BS404';
    END IF;
    IF a.status <> 'APPROVED' THEN
        RAISE EXCEPTION 'only an APPROVED loan application can be disbursed' USING ERRCODE = 'BS409';
    END IF;
    IF EXISTS (SELECT 1 FROM loans WHERE application_id = a.id) THEN
        RAISE EXCEPTION 'loan already created for this application' USING ERRCODE = 'BS409';
    END IF;

    SELECT * INTO p FROM loan_products WHERE id = a.product_id AND is_active;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'loan product is missing or inactive' USING ERRCODE = 'BS409';
    END IF;

    SELECT * INTO v_account FROM accounts WHERE id = a.account_id FOR UPDATE;
    IF NOT FOUND OR v_account.status <> 'ACTIVE' THEN
        RAISE EXCEPTION 'disbursement account not found or not ACTIVE' USING ERRCODE = 'BS409';
    END IF;
    IF v_account.customer_id <> a.customer_id
       OR NOT EXISTS (SELECT 1 FROM customers c WHERE c.id = a.customer_id AND c.user_id = p_user_id) THEN
        RAISE EXCEPTION 'loan application is not owned by this user' USING ERRCODE = 'BS403';
    END IF;
    IF NOT fn_user_can_operate_account(p_user_id, a.account_id) THEN
        RAISE EXCEPTION 'user may not operate the disbursement account' USING ERRCODE = 'BS403';
    END IF;
    IF v_account.currency <> p.currency
       OR a.requested_amount < p.min_amount
       OR a.requested_amount > p.max_amount
       OR a.term_months < p.min_term_months
       OR a.term_months > p.max_term_months THEN
        RAISE EXCEPTION 'application terms do not match the loan product' USING ERRCODE = 'BS400';
    END IF;

    INSERT INTO transactions (
        reference, transaction_type, status, dest_account_id, amount,
        currency, dest_currency, dest_amount, description, initiated_by
    )
    VALUES (
        fn_next_reference('LND'), 'LOAN_DISBURSEMENT', 'PENDING',
        a.account_id, a.requested_amount, p.currency, p.currency,
        a.requested_amount, 'Loan disbursement for application ' || a.id, p_user_id
    )
    RETURNING id INTO v_tx_id;

    INSERT INTO loans (
        application_id, customer_id, currency, principal, annual_rate,
        term_months, status, disbursed_at, disbursement_transaction_id,
        first_due_date
    )
    VALUES (
        a.id, a.customer_id, p.currency, a.requested_amount, p.annual_rate,
        a.term_months, 'ACTIVE', now(), v_tx_id,
        (current_date + interval '1 month')::date
    )
    RETURNING id INTO v_loan_id;

    v_entry_id := fn_create_journal(
        v_tx_id, 'STANDARD', 'Loan disbursement ' || v_loan_id, p_user_id
    );
    PERFORM fn_add_line(
        v_entry_id, fn_system_ledger('LOAN_RECEIVABLE_' || p.currency),
        p.currency, a.requested_amount, 0, 'loan principal receivable'
    );
    PERFORM fn_add_line(
        v_entry_id, v_account.ledger_account_id,
        p.currency, 0, a.requested_amount, 'loan proceeds credited to customer'
    );
    PERFORM fn_post_journal(v_entry_id);
    PERFORM fn_complete_transaction(v_tx_id);

    UPDATE loan_applications
       SET status = 'DISBURSED', updated_at = now()
     WHERE id = a.id;

    PERFORM fn_generate_loan_schedule(v_loan_id);
    PERFORM fn_enqueue_outbox(
        'loan', v_loan_id::text, 'LoanDisbursed',
        jsonb_build_object('loan_id', v_loan_id, 'transaction_id', v_tx_id,
                           'principal', a.requested_amount::text, 'currency', p.currency),
        'LoanDisbursed:' || v_loan_id
    );
    RETURN v_loan_id;
END;
$$;

-- 9.5 Loan repayment. Payment is allocated to each due installment, interest
--     first then principal. A single payment row references the resulting
--     transaction; installment paid_amount records the allocation by schedule.
CREATE FUNCTION fn_repay_loan(
    p_user_id uuid,
    p_loan_id uuid,
    p_debit_account_id uuid,
    p_amount numeric
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, pg_temp AS $$
DECLARE
    l loans%ROWTYPE;
    a accounts%ROWTYPE;
    i loan_installments%ROWTYPE;
    v_remaining numeric(19,4);
    v_interest_due numeric(19,4);
    v_principal_due numeric(19,4);
    v_interest_paid numeric(19,4) := 0;
    v_principal_paid numeric(19,4) := 0;
    v_interest_part numeric(19,4);
    v_principal_part numeric(19,4);
    v_tx_id uuid;
    v_entry_id uuid;
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 THEN
        RAISE EXCEPTION 'repayment amount must be positive' USING ERRCODE = 'BS400';
    END IF;

    SELECT * INTO l FROM loans WHERE id = p_loan_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'loan not found' USING ERRCODE = 'BS404'; END IF;
    IF l.status NOT IN ('ACTIVE','OVERDUE') THEN
        RAISE EXCEPTION 'loan is not repayable (status=%)', l.status USING ERRCODE = 'BS409';
    END IF;

    SELECT * INTO a FROM accounts WHERE id = p_debit_account_id FOR UPDATE;
    IF NOT FOUND OR a.status <> 'ACTIVE' THEN
        RAISE EXCEPTION 'repayment account not found or not ACTIVE' USING ERRCODE = 'BS409';
    END IF;
    IF a.customer_id <> l.customer_id
       OR NOT EXISTS (SELECT 1 FROM customers c WHERE c.id = l.customer_id AND c.user_id = p_user_id)
       OR NOT fn_user_can_operate_account(p_user_id, p_debit_account_id) THEN
        RAISE EXCEPTION 'repayment account is not owned/operable by this user' USING ERRCODE = 'BS403';
    END IF;
    IF a.currency <> l.currency OR p_amount <> round(p_amount, (SELECT minor_units FROM currencies WHERE code = l.currency)) THEN
        RAISE EXCEPTION 'repayment currency or precision is invalid' USING ERRCODE = 'BS400';
    END IF;

    PERFORM fn_lock_balances(ARRAY[p_debit_account_id]);
    IF (SELECT available_balance + overdraft_limit
          FROM account_balances WHERE account_id = p_debit_account_id) < p_amount THEN
        RAISE EXCEPTION 'INSUFFICIENT_FUNDS' USING ERRCODE = 'BS402';
    END IF;

    v_remaining := p_amount;
    FOR i IN
        SELECT * FROM loan_installments
         WHERE loan_id = p_loan_id AND status <> 'PAID'
         ORDER BY due_date, installment_no
         FOR UPDATE
    LOOP
        EXIT WHEN v_remaining <= 0;

        -- paid_amount is accumulated interest-first, so prior payments can be
        -- split back into their interest and principal portions deterministically.
        v_interest_due := GREATEST(i.interest_due - LEAST(i.paid_amount, i.interest_due), 0);
        v_principal_due := GREATEST(
            i.principal_due - GREATEST(i.paid_amount - i.interest_due, 0), 0
        );

        v_interest_part := LEAST(v_remaining, v_interest_due);
        v_remaining := v_remaining - v_interest_part;
        v_interest_paid := v_interest_paid + v_interest_part;

        v_principal_part := LEAST(v_remaining, v_principal_due);
        v_remaining := v_remaining - v_principal_part;
        v_principal_paid := v_principal_paid + v_principal_part;

        UPDATE loan_installments
           SET paid_amount = paid_amount + v_interest_part + v_principal_part,
               status = CASE
                   WHEN paid_amount + v_interest_part + v_principal_part >= total_due THEN 'PAID'
                   ELSE 'PARTIAL'
               END,
               paid_at = CASE
                   WHEN paid_amount + v_interest_part + v_principal_part >= total_due THEN now()
                   ELSE NULL
               END
         WHERE id = i.id;
    END LOOP;

    IF v_remaining > 0 THEN
        RAISE EXCEPTION 'repayment exceeds outstanding scheduled amount' USING ERRCODE = 'BS400';
    END IF;

    INSERT INTO transactions (
        reference, transaction_type, status, source_account_id, amount,
        currency, description, initiated_by
    )
    VALUES (
        fn_next_reference('LRP'), 'LOAN_REPAYMENT', 'PENDING',
        p_debit_account_id, p_amount, l.currency,
        'Loan repayment ' || p_loan_id, p_user_id
    )
    RETURNING id INTO v_tx_id;

    v_entry_id := fn_create_journal(
        v_tx_id, 'STANDARD', 'Loan repayment ' || p_loan_id, p_user_id
    );
    PERFORM fn_add_line(
        v_entry_id, a.ledger_account_id, l.currency, p_amount, 0,
        'customer loan repayment'
    );
    IF v_principal_paid > 0 THEN
        PERFORM fn_add_line(
            v_entry_id, fn_system_ledger('LOAN_RECEIVABLE_' || l.currency),
            l.currency, 0, v_principal_paid, 'principal repaid'
        );
    END IF;
    IF v_interest_paid > 0 THEN
        PERFORM fn_add_line(
            v_entry_id, fn_system_ledger('INTEREST_REVENUE_' || l.currency),
            l.currency, 0, v_interest_paid, 'loan interest revenue'
        );
    END IF;
    PERFORM fn_post_journal(v_entry_id);
    PERFORM fn_complete_transaction(v_tx_id);

    INSERT INTO loan_payments (loan_id, installment_id, transaction_id, amount)
    VALUES (p_loan_id, NULL, v_tx_id, p_amount);

    IF NOT EXISTS (
        SELECT 1 FROM loan_installments
         WHERE loan_id = p_loan_id AND status <> 'PAID'
    ) THEN
        UPDATE loans SET status = 'PAID_OFF' WHERE id = p_loan_id;
    END IF;

    PERFORM fn_enqueue_outbox(
        'loan', p_loan_id::text, 'LoanPaymentReceived',
        jsonb_build_object('loan_id', p_loan_id, 'transaction_id', v_tx_id,
                           'amount', p_amount::text, 'currency', l.currency),
        'LoanPaymentReceived:' || v_tx_id
    );
    RETURN v_tx_id;
END;
$$;

-- 9.6 Card transaction settlement. This posts the customer's debit against the
--     card-clearing liability; acquirer payout/reconciliation is a separate
--     treasury operation and is deliberately not represented as completed here.
CREATE FUNCTION fn_settle_card_transaction(
    p_user_id uuid,
    p_card_transaction_id uuid
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, pg_temp AS $$
DECLARE
    ct card_transactions%ROWTYPE;
    c bank_cards%ROWTYPE;
    a accounts%ROWTYPE;
    v_tx_id uuid;
    v_entry_id uuid;
BEGIN
    SELECT * INTO ct
      FROM card_transactions
     WHERE id = p_card_transaction_id
     FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'card transaction not found' USING ERRCODE = 'BS404'; END IF;
    IF ct.status = 'SETTLED' THEN RETURN ct.transaction_id; END IF;
    IF ct.status <> 'AUTHORIZED' THEN
        RAISE EXCEPTION 'only AUTHORIZED card transactions can be settled' USING ERRCODE = 'BS409';
    END IF;

    SELECT * INTO c FROM bank_cards WHERE id = ct.card_id FOR UPDATE;
    IF NOT FOUND OR c.status NOT IN ('ACTIVE','USED') THEN
        RAISE EXCEPTION 'card is not eligible for settlement' USING ERRCODE = 'BS409';
    END IF;
    SELECT * INTO a FROM accounts WHERE id = c.account_id FOR UPDATE;
    IF NOT FOUND OR a.status <> 'ACTIVE' OR a.currency <> ct.currency THEN
        RAISE EXCEPTION 'card account is inactive or currency does not match' USING ERRCODE = 'BS409';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM customers cu
         WHERE cu.id = c.customer_id AND cu.user_id = p_user_id
    ) OR NOT fn_user_can_operate_account(p_user_id, c.account_id) THEN
        RAISE EXCEPTION 'card does not belong to this user' USING ERRCODE = 'BS403';
    END IF;

    PERFORM fn_lock_balances(ARRAY[c.account_id]);
    IF (SELECT available_balance + overdraft_limit
          FROM account_balances WHERE account_id = c.account_id) < ct.amount THEN
        RAISE EXCEPTION 'INSUFFICIENT_FUNDS for card settlement' USING ERRCODE = 'BS402';
    END IF;

    INSERT INTO transactions (
        reference, transaction_type, status, source_account_id, amount,
        currency, description, initiated_by
    )
    VALUES (
        fn_next_reference('CDP'), 'CARD_PAYMENT', 'PENDING',
        c.account_id, ct.amount, ct.currency,
        'Card settlement ' || ct.id, p_user_id
    )
    RETURNING id INTO v_tx_id;

    v_entry_id := fn_create_journal(
        v_tx_id, 'STANDARD', 'Card settlement ' || ct.id, p_user_id
    );
    PERFORM fn_add_line(
        v_entry_id, a.ledger_account_id, ct.currency, ct.amount, 0,
        'customer card purchase'
    );
    PERFORM fn_add_line(
        v_entry_id, fn_system_ledger('CARD_CLEARING_' || ct.currency),
        ct.currency, 0, ct.amount, 'amount payable to card acquirer'
    );
    PERFORM fn_post_journal(v_entry_id);
    PERFORM fn_complete_transaction(v_tx_id);

    UPDATE card_transactions
       SET status = 'SETTLED', transaction_id = v_tx_id
     WHERE id = ct.id;

    PERFORM fn_enqueue_outbox(
        'card_transaction', ct.id::text, 'CardTransactionSettled',
        jsonb_build_object('card_transaction_id', ct.id, 'transaction_id', v_tx_id,
                           'amount', ct.amount::text, 'currency', ct.currency),
        'CardTransactionSettled:' || ct.id
    );
    RETURN v_tx_id;
END;
$$;

-- 9.7 Explicit grants for the new business APIs.
GRANT EXECUTE ON FUNCTION fn_disburse_loan(uuid,uuid) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_repay_loan(uuid,uuid,uuid,numeric) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_settle_card_transaction(uuid,uuid) TO bank_app;

-- Ensure the legacy cash guard is not installed alongside the comprehensive guard.
DROP TRIGGER IF EXISTS trg_cash_movements_guard ON cash_movements;
DROP FUNCTION IF EXISTS trg_cash_movements_guard();

-- Security reminder: bank_app is a trusted backend service role. Never expose
-- its credentials to end-user clients. All p_user_id values must come from the
-- authenticated server-side session, not from a client-supplied request field.


-- Final privilege sweep: functions introduced after the original security
-- section must not inherit PostgreSQL's default PUBLIC EXECUTE privilege.
-- Explicit bank_app grants above remain in force.
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA bank FROM PUBLIC;


-- #############################################################################
-- ## PART 10: BANKSERVICES V2 — SECURITY, GOVERNANCE & NEW BUSINESS MODULES
-- ## Apply only to a NEW, EMPTY PostgreSQL 15+ database using this full file.
-- #############################################################################
SET search_path = bank, public;

-- 10.1 Extensions and safer schema defaults.
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;
REVOKE CREATE ON SCHEMA bank FROM PUBLIC;

-- 10.2 Explicit account ownership supports joint accounts without duplicating customers.
CREATE TABLE account_owners (
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    customer_id UUID NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    ownership_role TEXT NOT NULL DEFAULT 'PRIMARY'
        CHECK (ownership_role IN ('PRIMARY','JOINT','BENEFICIAL')),
    ownership_pct NUMERIC(5,2) CHECK (ownership_pct IS NULL OR ownership_pct BETWEEN 0 AND 100),
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at TIMESTAMPTZ,
    PRIMARY KEY (account_id, customer_id),
    CHECK (ended_at IS NULL OR ended_at >= added_at)
);
INSERT INTO account_owners(account_id, customer_id, ownership_role, ownership_pct)
SELECT id, customer_id, 'PRIMARY', 100 FROM accounts
ON CONFLICT DO NOTHING;
CREATE INDEX ix_account_owners_customer ON account_owners(customer_id, account_id) WHERE ended_at IS NULL;
CREATE UNIQUE INDEX ux_account_one_primary_owner ON account_owners(account_id)
 WHERE ended_at IS NULL AND ownership_role='PRIMARY';
CREATE OR REPLACE FUNCTION trg_v2_seed_primary_owner() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=bank,pg_temp AS $$
BEGIN
 INSERT INTO account_owners(account_id,customer_id,ownership_role,ownership_pct)
 VALUES(NEW.id,NEW.customer_id,'PRIMARY',100) ON CONFLICT(account_id,customer_id) DO NOTHING;
 RETURN NEW;
END $$;
CREATE TRIGGER trg_v2_account_primary_owner AFTER INSERT ON accounts
FOR EACH ROW EXECUTE FUNCTION trg_v2_seed_primary_owner();

CREATE TABLE account_mandates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    granted_by_customer_id UUID NOT NULL REFERENCES customers(id),
    delegate_customer_id UUID NOT NULL REFERENCES customers(id),
    can_view BOOLEAN NOT NULL DEFAULT TRUE,
    can_transfer BOOLEAN NOT NULL DEFAULT FALSE,
    can_manage_beneficiaries BOOLEAN NOT NULL DEFAULT FALSE,
    per_transaction_limit NUMERIC(19,4) CHECK (per_transaction_limit IS NULL OR per_transaction_limit > 0),
    daily_limit NUMERIC(19,4) CHECK (daily_limit IS NULL OR daily_limit > 0),
    valid_from TIMESTAMPTZ NOT NULL DEFAULT now(),
    valid_until TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (delegate_customer_id <> granted_by_customer_id),
    CHECK (valid_until IS NULL OR valid_until > valid_from)
);
CREATE INDEX ix_account_mandates_active ON account_mandates(account_id, delegate_customer_id)
WHERE revoked_at IS NULL;

-- 10.3 Fine-grained permissions. Roles are not equivalent to employee status.
INSERT INTO roles(code,name,description) VALUES
 ('TELLER','Teller','Branch teller with scoped cash and account service permissions'),
 ('BRANCH_MANAGER','Branch manager','Branch-scoped supervisor'),
 ('RISK_ANALYST','Risk analyst','Reviews risk and fraud cases'),
 ('AUDITOR','Auditor','Read-only audit access'),
 ('SYSTEM_WORKER','System worker','Narrow background processing role')
ON CONFLICT(code) DO NOTHING;
INSERT INTO permissions(code,description) VALUES
 ('account:service','Service customer accounts within assigned branch'),
 ('transaction:release_hold','Release an elapsed cooling-off hold'),
 ('transaction:release_hold_early','Approve early release of a cooling-off hold'),
 ('transaction:cancel_hold','Cancel held transactions within assigned branch'),
 ('transaction:reverse','Reverse a completed transaction'),
 ('risk:review','Review risk and fraud alerts'),
 ('dispute:manage','Manage disputes and chargebacks'),
 ('role:grant','Grant or revoke roles'),
 ('policy:manage','Manage configurable bank policies'),
 ('outbox:process','Process transactional outbox events'),
 ('card:manage','Manage card controls')
ON CONFLICT(code) DO NOTHING;
INSERT INTO role_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
WHERE (r.code='TELLER' AND p.code IN ('account:service'))
   OR (r.code='BRANCH_MANAGER' AND p.code IN ('account:service','transaction:release_hold','transaction:release_hold_early','transaction:cancel_hold','transaction:reverse','card:manage'))
   OR (r.code='RISK_ANALYST' AND p.code IN ('risk:review','transaction:release_hold','dispute:manage'))
   OR (r.code='AUDITOR' AND p.code IN ('audit:read'))
   OR (r.code='SYSTEM_WORKER' AND p.code IN ('outbox:process'))
ON CONFLICT DO NOTHING;
-- Legacy AGENT role is explicitly mapped to teller-grade permissions, still branch-scoped.
INSERT INTO role_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
WHERE r.code='AGENT' AND p.code IN ('account:service','cash:operate')
ON CONFLICT DO NOTHING;
INSERT INTO role_permissions(role_id,permission_id)
SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
WHERE r.code='TELLER' AND p.code='cash:operate'
ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION fn_user_has_permission(p_user UUID, p_permission TEXT)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = bank, pg_temp AS $$
 SELECT EXISTS (
   SELECT 1 FROM users u
   JOIN user_roles ur ON ur.user_id=u.id
   JOIN roles r ON r.id=ur.role_id
   JOIN role_permissions rp ON rp.role_id=r.id
   JOIN permissions p ON p.id=rp.permission_id
   WHERE u.id=p_user AND u.status='ACTIVE' AND p.code=p_permission
 )
$$;

CREATE OR REPLACE FUNCTION fn_is_staff(p_user UUID)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = bank, pg_temp AS $$
 SELECT EXISTS (SELECT 1 FROM employees e JOIN users u ON u.id=e.user_id
                WHERE e.user_id=p_user AND e.is_active AND u.status='ACTIVE')
$$;

-- A customer may operate only an account they own (or a valid delegated mandate).
-- Staff access requires a specific permission AND same-branch scope.
CREATE OR REPLACE FUNCTION fn_user_can_operate_account(p_user UUID, p_account UUID)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = bank, pg_temp AS $$
 SELECT EXISTS (
   SELECT 1 FROM accounts a JOIN account_owners ao ON ao.account_id=a.id
   JOIN customers c ON c.id=ao.customer_id
   WHERE a.id=p_account AND ao.ended_at IS NULL AND c.user_id=p_user
 ) OR EXISTS (
   SELECT 1 FROM account_mandates m JOIN customers c ON c.id=m.delegate_customer_id
   WHERE m.account_id=p_account AND c.user_id=p_user AND m.can_transfer
     AND m.revoked_at IS NULL AND now() >= m.valid_from
     AND (m.valid_until IS NULL OR now() < m.valid_until)
 ) OR EXISTS (
   SELECT 1 FROM employees e JOIN accounts a ON a.id=p_account
   WHERE e.user_id=p_user AND e.is_active AND e.branch_id=a.branch_id
     AND fn_user_has_permission(p_user,'account:service')
 );
$$;

-- 10.4 Cooling-off release: actor authorization is mandatory in every path.
CREATE OR REPLACE FUNCTION fn_release_cooling_off(p_actor UUID, p_tx UUID, p_force BOOLEAN DEFAULT FALSE)
RETURNS UUID LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, pg_temp AS $$
DECLARE t transactions%ROWTYPE; v_branch UUID; v_owner BOOLEAN;
BEGIN
 IF p_actor IS NULL THEN RAISE EXCEPTION 'actor required' USING ERRCODE='BS403'; END IF;
 SELECT * INTO t FROM transactions WHERE id=p_tx FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'transaction not found' USING ERRCODE='BS404'; END IF;
 IF t.status <> 'PENDING_COOLING_OFF' THEN RAISE EXCEPTION 'transaction is not held' USING ERRCODE='BS409'; END IF;
 SELECT branch_id INTO v_branch FROM accounts WHERE id=t.source_account_id;
 SELECT EXISTS(SELECT 1 FROM accounts a JOIN account_owners ao ON ao.account_id=a.id
               JOIN customers c ON c.id=ao.customer_id
               WHERE a.id=t.source_account_id AND c.user_id=p_actor AND ao.ended_at IS NULL)
 INTO v_owner;
 IF p_force THEN
   IF NOT fn_is_staff(p_actor)
      OR NOT fn_user_has_permission(p_actor,'transaction:release_hold_early')
      OR NOT EXISTS(SELECT 1 FROM employees e WHERE e.user_id=p_actor AND e.branch_id=v_branch AND e.is_active)
   THEN RAISE EXCEPTION 'early release requires scoped approval permission' USING ERRCODE='BS403'; END IF;
 ELSE
   IF now() < t.cooling_off_until THEN RAISE EXCEPTION 'cooling-off period has not elapsed' USING ERRCODE='BS409'; END IF;
   IF NOT (t.initiated_by=p_actor OR v_owner OR
       (fn_user_has_permission(p_actor,'transaction:release_hold') AND EXISTS
        (SELECT 1 FROM employees e WHERE e.user_id=p_actor AND e.branch_id=v_branch AND e.is_active)))
   THEN RAISE EXCEPTION 'actor is not authorized to release this hold' USING ERRCODE='BS403'; END IF;
 END IF;
 PERFORM fn_execute_transfer(p_tx);
 RETURN p_tx;
END $$;

-- Cancellation of a held transaction: owner/initiator or specifically authorized branch staff.
CREATE OR REPLACE FUNCTION fn_cancel_pending_transaction(p_actor UUID,p_tx UUID,p_reason TEXT DEFAULT NULL)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=bank,pg_temp AS $$
DECLARE t transactions%ROWTYPE; v_branch UUID; v_is_owner BOOLEAN;
BEGIN
 IF p_actor IS NULL OR NOT EXISTS(SELECT 1 FROM users WHERE id=p_actor AND status='ACTIVE')
 THEN RAISE EXCEPTION 'active actor required' USING ERRCODE='BS403'; END IF;
 SELECT * INTO t FROM transactions WHERE id=p_tx FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'transaction not found' USING ERRCODE='BS404'; END IF;
 IF t.status NOT IN ('PENDING_COOLING_OFF','PENDING_REVIEW')
 THEN RAISE EXCEPTION 'only held transactions may be cancelled' USING ERRCODE='BS409'; END IF;
 SELECT branch_id INTO v_branch FROM accounts WHERE id=t.source_account_id;
 SELECT EXISTS(SELECT 1 FROM accounts a JOIN account_owners ao ON ao.account_id=a.id
   JOIN customers c ON c.id=ao.customer_id WHERE a.id=t.source_account_id AND c.user_id=p_actor AND ao.ended_at IS NULL)
 INTO v_is_owner;
 IF t.initiated_by IS DISTINCT FROM p_actor AND NOT v_is_owner AND NOT
   (fn_is_staff(p_actor) AND fn_user_has_permission(p_actor,'transaction:cancel_hold') AND EXISTS
    (SELECT 1 FROM employees e WHERE e.user_id=p_actor AND e.branch_id=v_branch AND e.is_active))
 THEN RAISE EXCEPTION 'actor cannot cancel this transaction' USING ERRCODE='BS403'; END IF;
 PERFORM fn_lock_balances(ARRAY[t.source_account_id]);
 UPDATE account_balances SET hold_amount=hold_amount-(t.amount+t.fee_amount) WHERE account_id=t.source_account_id;
 UPDATE transactions SET status='CANCELLED',failure_reason=p_reason WHERE id=p_tx;
 PERFORM fn_enqueue_outbox('transaction',p_tx::text,'TransactionCancelled',jsonb_build_object('transaction_id',p_tx));
END $$;

-- 10.5 Reversal now requires explicit permission and same-branch scope.
CREATE OR REPLACE FUNCTION fn_reverse_transaction(p_user UUID, p_tx UUID, p_reason TEXT, p_session UUID DEFAULT NULL)
RETURNS UUID LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, pg_temp AS $$
DECLARE t transactions%ROWTYPE; o journal_entries%ROWTYPE; v_rev UUID; r RECORD; m RECORD;
        v_accts UUID[]; v_branch UUID; v_branch_count INTEGER;
BEGIN
 IF NOT fn_is_staff(p_user) OR NOT fn_user_has_permission(p_user,'transaction:reverse')
 THEN RAISE EXCEPTION 'transaction:reverse permission required' USING ERRCODE='BS403'; END IF;
 IF p_reason IS NULL OR length(trim(p_reason))=0 THEN RAISE EXCEPTION 'reason required' USING ERRCODE='BS400'; END IF;
 SELECT * INTO t FROM transactions WHERE id=p_tx FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'transaction not found' USING ERRCODE='BS404'; END IF;
 IF t.status<>'COMPLETED' THEN RAISE EXCEPTION 'only completed transactions can be reversed' USING ERRCODE='BS409'; END IF;
 SELECT * INTO o FROM journal_entries WHERE transaction_id=p_tx AND entry_type='STANDARD' AND status='POSTED';
 IF NOT FOUND THEN RAISE EXCEPTION 'posted journal not found' USING ERRCODE='BS404'; END IF;
 SELECT array_agg(DISTINCT a.id), count(DISTINCT a.branch_id), (array_agg(DISTINCT a.branch_id))[1]
 INTO v_accts,v_branch_count,v_branch
 FROM journal_lines l JOIN accounts a ON a.ledger_account_id=l.ledger_account_id
 WHERE l.journal_entry_id=o.id;
 IF v_branch_count<>1 THEN RAISE EXCEPTION 'cross-branch reversal requires central approval workflow' USING ERRCODE='BS403'; END IF;
 IF NOT EXISTS(SELECT 1 FROM employees e WHERE e.user_id=p_user AND e.is_active AND e.branch_id=v_branch)
 THEN RAISE EXCEPTION 'cross-branch reversal denied' USING ERRCODE='BS403'; END IF;
 PERFORM fn_lock_balances(v_accts);
 IF EXISTS(SELECT 1 FROM cash_movements WHERE transaction_id=p_tx) THEN
   IF p_session IS NULL THEN RAISE EXCEPTION 'cash reversal requires an open session' USING ERRCODE='BS400'; END IF;
   IF NOT EXISTS(SELECT 1 FROM cash_sessions cs JOIN employees e ON e.id=cs.employee_id
                 WHERE cs.id=p_session AND cs.status='OPEN' AND e.user_id=p_user AND e.is_active)
   THEN RAISE EXCEPTION 'cash session not owned by active actor' USING ERRCODE='BS403'; END IF;
   FOR m IN SELECT * FROM cash_movements WHERE transaction_id=p_tx LOOP
     INSERT INTO cash_movements(session_id,currency,movement_type,direction,amount,transaction_id,account_id)
     VALUES(p_session,m.currency,CASE m.direction WHEN 'IN' THEN 'ADJUSTMENT_OUT' ELSE 'ADJUSTMENT_IN' END,
            CASE m.direction WHEN 'IN' THEN 'OUT' ELSE 'IN' END,m.amount,p_tx,m.account_id);
   END LOOP;
 END IF;
 v_rev:=fn_create_journal(p_tx,'REVERSAL','Reversal of '||t.reference||': '||p_reason,p_user);
 FOR r IN SELECT * FROM journal_lines WHERE journal_entry_id=o.id ORDER BY line_number LOOP
   PERFORM fn_add_line(v_rev,r.ledger_account_id,r.currency,r.credit,r.debit,'reversal');
 END LOOP;
 PERFORM fn_post_journal(v_rev);
 INSERT INTO ledger_reversals(original_entry_id,reversal_entry_id,reason,reversed_by) VALUES(o.id,v_rev,p_reason,p_user);
 UPDATE transactions SET status='REVERSED' WHERE id=p_tx;
 PERFORM fn_enqueue_outbox('transaction',p_tx::text,'TransactionReversed',
   jsonb_build_object('transaction_id',p_tx,'reversal_entry_id',v_rev),'TransactionReversed:'||p_tx);
 RETURN v_rev;
END $$;

-- 10.6 Branch/session integrity for physical cash operations.
CREATE OR REPLACE FUNCTION trg_v2_validate_cash_session()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=bank,pg_temp AS $$
DECLARE v_user UUID;
BEGIN
 SELECT e.user_id INTO v_user FROM employees e JOIN users u ON u.id=e.user_id
 WHERE e.id=NEW.employee_id AND e.is_active AND u.status='ACTIVE' AND e.branch_id=NEW.branch_id;
 IF v_user IS NULL OR NOT fn_user_has_permission(v_user,'cash:operate')
 THEN RAISE EXCEPTION 'active branch employee with cash:operate permission required' USING ERRCODE='BS403'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER trg_v2_cash_session_guard BEFORE INSERT OR UPDATE OF employee_id,branch_id ON cash_sessions
FOR EACH ROW EXECUTE FUNCTION trg_v2_validate_cash_session();

CREATE OR REPLACE FUNCTION trg_v2_validate_cash_movement()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=bank,pg_temp AS $$
DECLARE s cash_sessions%ROWTYPE; a accounts%ROWTYPE; v_actor UUID;
BEGIN
 SELECT * INTO s FROM cash_sessions WHERE id=NEW.session_id FOR UPDATE;
 IF NOT FOUND OR s.status<>'OPEN' THEN RAISE EXCEPTION 'cash session must be open' USING ERRCODE='BS409'; END IF;
 SELECT e.user_id INTO v_actor FROM employees e JOIN users u ON u.id=e.user_id
 WHERE e.id=s.employee_id AND e.is_active AND u.status='ACTIVE';
 IF v_actor IS NULL OR NOT fn_user_has_permission(v_actor,'cash:operate')
 THEN RAISE EXCEPTION 'active employee with cash:operate permission required' USING ERRCODE='BS403'; END IF;
 IF NEW.account_id IS NOT NULL THEN
   SELECT * INTO a FROM accounts WHERE id=NEW.account_id;
   IF NOT FOUND OR a.branch_id<>s.branch_id OR a.currency<>NEW.currency
   THEN RAISE EXCEPTION 'cash session/account branch or currency mismatch' USING ERRCODE='BS403'; END IF;
 END IF;
 RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_v2_cash_movement_guard ON cash_movements;
CREATE TRIGGER trg_v2_cash_movement_guard BEFORE INSERT ON cash_movements
FOR EACH ROW EXECUTE FUNCTION trg_v2_validate_cash_movement();

-- 10.7 Appointment overlap prevention (not just equal start times).
DROP INDEX IF EXISTS ux_appt_employee_slot;
-- FIX: timestamptz + interval is only STABLE, so it cannot be used in an index/exclusion expression.
-- Normalising to UTC (a constant zone) makes the expression IMMUTABLE and the constraint valid.
ALTER TABLE appointments ADD CONSTRAINT ex_appointments_no_overlap
EXCLUDE USING gist (
 employee_id WITH =,
 tsrange((scheduled_at AT TIME ZONE 'UTC'),
         (scheduled_at AT TIME ZONE 'UTC') + make_interval(mins => duration_minutes), '[)') WITH &&
) WHERE (employee_id IS NOT NULL AND status IN ('BOOKED','CHECKED_IN','IN_PROGRESS'));
CREATE OR REPLACE FUNCTION trg_v2_validate_appointment_branch()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.employee_id IS NOT NULL AND NOT EXISTS
   (SELECT 1 FROM employees e WHERE e.id=NEW.employee_id AND e.branch_id=NEW.branch_id AND e.is_active)
 THEN RAISE EXCEPTION 'employee must be active and assigned to appointment branch' USING ERRCODE='BS400'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER trg_v2_appointment_branch BEFORE INSERT OR UPDATE OF employee_id,branch_id ON appointments
FOR EACH ROW EXECUTE FUNCTION trg_v2_validate_appointment_branch();

-- 10.8 Card controls and authorization-time checks.
CREATE TABLE card_controls (
 card_id UUID PRIMARY KEY REFERENCES bank_cards(id) ON DELETE RESTRICT,
 online_enabled BOOLEAN NOT NULL DEFAULT TRUE,
 international_enabled BOOLEAN NOT NULL DEFAULT FALSE,
 contactless_enabled BOOLEAN NOT NULL DEFAULT TRUE,
 daily_limit NUMERIC(19,4) CHECK (daily_limit IS NULL OR daily_limit>0),
 monthly_limit NUMERIC(19,4) CHECK (monthly_limit IS NULL OR monthly_limit>0),
 per_transaction_limit NUMERIC(19,4) CHECK (per_transaction_limit IS NULL OR per_transaction_limit>0),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE card_control_events (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 card_id UUID NOT NULL REFERENCES bank_cards(id),
 actor_user_id UUID NOT NULL REFERENCES users(id),
 action TEXT NOT NULL CHECK(action IN ('FREEZE','UNFREEZE','LIMIT_CHANGE','ONLINE_TOGGLE','INTERNATIONAL_TOGGLE','CONTACTLESS_TOGGLE')),
 old_values JSONB NOT NULL DEFAULT '{}'::jsonb,
 new_values JSONB NOT NULL DEFAULT '{}'::jsonb,
 occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE OR REPLACE FUNCTION trg_v2_card_authorization()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=bank,pg_temp AS $$
DECLARE c bank_cards%ROWTYPE; a accounts%ROWTYPE; ctl card_controls%ROWTYPE; v_day NUMERIC; v_month NUMERIC;
BEGIN
 IF NEW.status<>'AUTHORIZED' THEN RETURN NEW; END IF;
 SELECT * INTO c FROM bank_cards WHERE id=NEW.card_id FOR UPDATE;
 IF NOT FOUND OR c.status<>'ACTIVE' THEN RAISE EXCEPTION 'card is not active' USING ERRCODE='BS403'; END IF;
 IF (c.expiry_year*100+c.expiry_month) < (extract(year from current_date)::int*100+extract(month from current_date)::int)
 THEN RAISE EXCEPTION 'card expired' USING ERRCODE='BS403'; END IF;
 SELECT * INTO a FROM accounts WHERE id=c.account_id;
 IF NOT FOUND OR a.status<>'ACTIVE' OR a.currency<>NEW.currency
 THEN RAISE EXCEPTION 'card account unavailable or currency mismatch' USING ERRCODE='BS409'; END IF;
 SELECT * INTO ctl FROM card_controls WHERE card_id=c.id;
 IF FOUND THEN
   IF ctl.per_transaction_limit IS NOT NULL AND NEW.amount>ctl.per_transaction_limit THEN RAISE EXCEPTION 'per-transaction card limit exceeded' USING ERRCODE='BS402'; END IF;
   SELECT COALESCE(sum(amount),0) INTO v_day FROM card_transactions
    WHERE card_id=c.id AND id<>NEW.id AND status IN ('AUTHORIZED','SETTLED') AND occurred_at>=date_trunc('day',now());
   SELECT COALESCE(sum(amount),0) INTO v_month FROM card_transactions
    WHERE card_id=c.id AND id<>NEW.id AND status IN ('AUTHORIZED','SETTLED') AND occurred_at>=date_trunc('month',now());
   IF ctl.daily_limit IS NOT NULL AND v_day+NEW.amount>ctl.daily_limit THEN RAISE EXCEPTION 'daily card limit exceeded' USING ERRCODE='BS402'; END IF;
   IF ctl.monthly_limit IS NOT NULL AND v_month+NEW.amount>ctl.monthly_limit THEN RAISE EXCEPTION 'monthly card limit exceeded' USING ERRCODE='BS402'; END IF;
 END IF;
 IF EXISTS(SELECT 1 FROM merchant_blocks mb WHERE mb.customer_id=c.customer_id AND mb.merchant_id=NEW.merchant_id
           AND mb.unblocked_at IS NULL AND (mb.card_id IS NULL OR mb.card_id=c.id))
 THEN RAISE EXCEPTION 'merchant blocked by customer' USING ERRCODE='BS403'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER trg_v2_card_authorization BEFORE INSERT OR UPDATE OF status,amount,merchant_id ON card_transactions
FOR EACH ROW EXECUTE FUNCTION trg_v2_card_authorization();

-- 10.9 Fraud decisions are explainable and never silently auto-deny a customer.
CREATE TABLE fraud_detection_results (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 transaction_id UUID NOT NULL REFERENCES transactions(id),
 customer_id UUID REFERENCES customers(id),
 risk_score NUMERIC(5,2) NOT NULL CHECK(risk_score BETWEEN 0 AND 100),
 detected_rules JSONB NOT NULL DEFAULT '[]'::jsonb,
 model_version TEXT,
 decision TEXT NOT NULL CHECK(decision IN ('ALLOW','STEP_UP','HOLD_FOR_REVIEW','ESCALATE')),
 reviewed_by UUID REFERENCES users(id),
 reviewed_at TIMESTAMPTZ,
 review_notes TEXT,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 CHECK ((reviewed_by IS NULL)=(reviewed_at IS NULL))
);
CREATE INDEX ix_fraud_results_customer ON fraud_detection_results(customer_id,created_at DESC);

-- 10.10 Disputes / chargebacks and complete status history.
CREATE TABLE transaction_disputes (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 dispute_reference TEXT NOT NULL UNIQUE,
 transaction_id UUID NOT NULL REFERENCES transactions(id),
 customer_id UUID NOT NULL REFERENCES customers(id),
 reason_code TEXT NOT NULL,
 description TEXT NOT NULL,
 disputed_amount NUMERIC(19,4) NOT NULL CHECK(disputed_amount>0),
 currency CHAR(3) NOT NULL REFERENCES currencies(code),
 status TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN','UNDER_REVIEW','INFO_REQUESTED','ACCEPTED','REJECTED','CHARGEBACK_FILED','CLOSED')),
 assigned_to UUID REFERENCES users(id),
 opened_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 resolved_at TIMESTAMPTZ,
 CHECK(resolved_at IS NULL OR resolved_at>=opened_at)
);
CREATE TABLE dispute_documents (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 dispute_id UUID NOT NULL REFERENCES transaction_disputes(id),
 file_reference TEXT NOT NULL,
 sha256 CHAR(64),
 uploaded_by UUID NOT NULL REFERENCES users(id),
 uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE dispute_status_history (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 dispute_id UUID NOT NULL REFERENCES transaction_disputes(id),
 old_status TEXT,
 new_status TEXT NOT NULL,
 changed_by UUID NOT NULL REFERENCES users(id),
 reason TEXT,
 changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 10.11 Financial intelligence: normalized categories + derived insights.
CREATE TABLE financial_categories (
 id SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 code TEXT NOT NULL UNIQUE,
 name_ar TEXT NOT NULL,
 name_fr TEXT NOT NULL,
 category_type TEXT NOT NULL CHECK(category_type IN ('INCOME','EXPENSE','TRANSFER','FEE','OTHER')),
 parent_id SMALLINT REFERENCES financial_categories(id),
 is_active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE transaction_categories (
 transaction_id UUID PRIMARY KEY REFERENCES transactions(id),
 category_id SMALLINT NOT NULL REFERENCES financial_categories(id),
 source TEXT NOT NULL DEFAULT 'RULE' CHECK(source IN ('RULE','USER','MODEL')),
 confidence NUMERIC(5,2) CHECK(confidence IS NULL OR confidence BETWEEN 0 AND 100),
 classified_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE financial_insights (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 customer_id UUID NOT NULL REFERENCES customers(id),
 period_start DATE NOT NULL,
 period_end DATE NOT NULL,
 insight_type TEXT NOT NULL CHECK(insight_type IN ('SPENDING_TREND','SAVING_OPPORTUNITY','BUDGET_ALERT','DEBT_RATIO','CASHFLOW')),
 payload JSONB NOT NULL,
 generated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 expires_at TIMESTAMPTZ,
 CHECK(period_end>=period_start),
 CHECK(expires_at IS NULL OR expires_at>generated_at)
);

-- 10.12 Four-eyes approval for sensitive actions above configured thresholds.
CREATE TABLE approval_requests (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 action_type TEXT NOT NULL,
 entity_type TEXT NOT NULL,
 entity_id TEXT NOT NULL,
 requested_by UUID NOT NULL REFERENCES users(id),
 required_approvals SMALLINT NOT NULL DEFAULT 1 CHECK(required_approvals BETWEEN 1 AND 5),
 status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','APPROVED','REJECTED','EXPIRED','CANCELLED')),
 reason TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 expires_at TIMESTAMPTZ NOT NULL,
 CHECK(expires_at>created_at)
);
CREATE TABLE approval_decisions (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 request_id UUID NOT NULL REFERENCES approval_requests(id),
 approver_id UUID NOT NULL REFERENCES users(id),
 decision TEXT NOT NULL CHECK(decision IN ('APPROVE','REJECT')),
 comment TEXT,
 decided_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(request_id,approver_id)
);

-- 10.13 Outbox retry history; consumers must still be idempotent.
CREATE TABLE outbox_delivery_attempts (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 outbox_event_id UUID NOT NULL REFERENCES outbox_events(id),
 attempt_no INTEGER NOT NULL CHECK(attempt_no>0),
 attempted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 outcome TEXT NOT NULL CHECK(outcome IN ('SUCCESS','RETRY','DEAD')),
 error_summary TEXT,
 UNIQUE(outbox_event_id,attempt_no)
);
CREATE INDEX ix_outbox_ready_v2 ON outbox_events(next_attempt_at,created_at)
WHERE status IN ('PENDING','FAILED');

-- 10.14 Explicit customer consent and privacy evidence.
CREATE TABLE customer_consents (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 customer_id UUID NOT NULL REFERENCES customers(id),
 purpose_code TEXT NOT NULL,
 policy_version TEXT NOT NULL,
 granted BOOLEAN NOT NULL,
 captured_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 withdrawn_at TIMESTAMPTZ,
 capture_channel TEXT NOT NULL CHECK(capture_channel IN ('WEB','MOBILE','BRANCH','API')),
 CHECK(withdrawn_at IS NULL OR withdrawn_at>=captured_at)
);
CREATE INDEX ix_customer_consents_current ON customer_consents(customer_id,purpose_code,captured_at DESC);

-- 10.15 Hash-chain audit stays append-only. External anchoring is still required.
REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs, security_events, dispute_status_history,
    card_control_events, outbox_delivery_attempts FROM bank_app;

-- 10.16 Remove all broad app DML inherited from the original script.
-- The FastAPI service is a trusted server role, never a role for browser/mobile clients.
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA bank FROM bank_app;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA bank FROM bank_app;
-- No blanket table reads: expose only static reference data directly.
REVOKE SELECT ON ALL TABLES IN SCHEMA bank FROM bank_app;
GRANT SELECT ON currencies, account_types, branches, merchants, financial_categories TO bank_app;
-- Customer/account/transaction reads must be exposed through authenticated, scoped API queries.
-- Do not grant global wealth, balance, audit, fraud or dispute views to the app role.
-- Reporting and audit roles remain read-only; no write privileges are granted.
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA bank FROM bank_reporting, bank_auditor;

-- Revoke legacy release/reversal entry points and explicitly restore only the guarded versions.
REVOKE EXECUTE ON FUNCTION fn_release_cooling_off(uuid,uuid,boolean) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION fn_reverse_transaction(uuid,uuid,text,uuid), fn_cancel_pending_transaction(uuid,uuid,text) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION fn_enqueue_outbox(text,text,text,jsonb,text) FROM bank_app;
REVOKE EXECUTE ON FUNCTION fn_execute_fx_order(uuid), fn_generate_loan_schedule(uuid), fn_settle_card_transaction(uuid,uuid) FROM bank_app;
GRANT EXECUTE ON FUNCTION fn_release_cooling_off(uuid,uuid,boolean) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_execute_fx_order(uuid), fn_generate_loan_schedule(uuid), fn_settle_card_transaction(uuid,uuid) TO bank_worker;
GRANT EXECUTE ON FUNCTION fn_user_has_permission(uuid,text), fn_user_can_operate_account(uuid,uuid) TO bank_worker;
GRANT EXECUTE ON FUNCTION fn_reverse_transaction(uuid,uuid,text,uuid), fn_cancel_pending_transaction(uuid,uuid,text) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_user_has_permission(uuid,text), fn_user_can_operate_account(uuid,uuid) TO bank_app;

-- New tables are not directly writable by the application role.
REVOKE ALL ON account_owners, account_mandates, card_controls, card_control_events,
    fraud_detection_results, transaction_disputes, dispute_documents, dispute_status_history,
    financial_categories, transaction_categories, financial_insights, approval_requests,
    approval_decisions, outbox_delivery_attempts, customer_consents FROM PUBLIC, bank_app;
GRANT SELECT ON financial_categories TO bank_app;
GRANT SELECT ON dispute_documents, card_control_events, outbox_delivery_attempts TO bank_auditor;

-- Prevent PUBLIC from invoking any function added by this patch.
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA bank FROM PUBLIC;

ALTER TABLE customers ADD COLUMN national_id_hmac CHAR(64);
CREATE UNIQUE INDEX ux_customers_national_id_hmac ON customers(national_id_hmac) WHERE national_id_hmac IS NOT NULL;
COMMENT ON COLUMN customers.national_id_hmac IS 'Keyed HMAC lookup token computed by the trusted application using a KMS-held secret; never store the HMAC key in this database.';
COMMENT ON COLUMN customers.national_id_hash IS
'DEPRECATED for new records: plain SHA-256 is vulnerable to offline guessing of low-entropy IDs. Use keyed HMAC-SHA-256 with a secret held outside PostgreSQL (KMS/secret manager), or a tokenized lookup value.';
COMMENT ON TABLE audit_logs IS
'Append-only tamper-evident chain. Export/anchor the latest row_hash to independent immutable storage; DB-local hash chain alone is not sufficient against a privileged DBA.';
COMMENT ON TABLE account_owners IS
'Canonical ownership relation for individual and joint accounts; existing accounts are seeded with their current customer as PRIMARY.';
COMMENT ON TABLE approval_requests IS
'Four-eyes workflow primitive. Sensitive business functions must require the configured approval count before execution.';

-- #############################################################################
-- ##  PART 10: API / WORKER ACCESS FIX (FastAPI readiness)
-- #############################################################################
-- Problem found by testing as the real application role: Part 8 revoked SELECT on every table from
-- bank_app, so the API could not read users/accounts/transactions (no login, no balances), and
-- bank_worker had no table access at all. Writes still go through SECURITY DEFINER functions;
-- these grants are READ-ONLY and exclude ledger / audit / internal-fraud data.
-- NOTE: row-level scoping ("a client sees only their own rows") is the API's responsibility.
GRANT SELECT ON
    users, roles, permissions, role_permissions, user_roles, refresh_tokens, security_events,
    customers, customer_documents, customer_consents, employees, branches,
    accounts, account_types, account_owners, account_mandates, account_balances, account_status_history,
    beneficiaries, transactions, transaction_categories, idempotency_records,
    bank_cards, card_controls, card_control_events, card_transactions, subscriptions, merchants, merchant_blocks,
    savings_goals, savings_goal_transactions, payment_links, payment_link_payments,
    bill_splits, bill_split_participants,
    loan_products, loan_applications, loans, loan_installments, loan_payments, loan_status_history,
    currencies, exchange_rates, fx_limit_orders, fx_execution_history,
    appointments, cash_sessions, cash_movements, cash_reconciliations,
    risk_alerts, compliance_cases, transaction_disputes, dispute_documents, dispute_status_history,
    approval_requests, approval_decisions, financial_categories, financial_insights,
    notifications, system_parameters, outbox_events
TO bank_app;
-- Deliberately NOT readable by bank_app: audit_logs, journal_entries, journal_lines, ledger_accounts,
-- ledger_reversals, accounting_periods, fraud_detection_results, outbox_delivery_attempts.

-- Controlled DML for the API role (Part 8 removed ALL write access but shipped no functions for
-- sign-up, sessions, beneficiaries, etc., which made the API unusable). Money, ledger, balances,
-- audit, ownership/mandates and reference data stay write-protected: they change only via functions.
GRANT INSERT, UPDATE ON
    users, customers, customer_documents, customer_consents, employees,
    refresh_tokens, beneficiaries, bank_cards, card_controls, subscriptions, merchant_blocks,
    payment_links, bill_splits, bill_split_participants,
    loan_applications, fx_limit_orders, appointments,
    risk_alerts, compliance_cases, transaction_disputes, dispute_documents,
    approval_requests, approval_decisions, financial_insights, notifications
TO bank_app;
GRANT INSERT ON security_events, card_control_events, dispute_status_history, card_transactions TO bank_app;
GRANT INSERT, UPDATE, DELETE ON user_roles TO bank_app;
GRANT UPDATE ON system_parameters TO bank_app;                -- policy:manage (enforced by the API)
GRANT INSERT ON exchange_rates TO bank_app;                   -- fx:manage_rates (enforced by the API)
GRANT DELETE ON refresh_tokens, idempotency_records, notifications, outbox_events TO bank_app;  -- retention purges
-- Account metadata only; never ledger link, currency or account number.
GRANT UPDATE (status, closed_at, branch_id, updated_at) ON accounts TO bank_app;
-- Savings goals: balance columns (current_amount) move only through fn_goal_allocate/release.
GRANT INSERT (customer_id, account_id, currency, name, target_amount, target_date, round_up_enabled, round_up_increment)
    ON savings_goals TO bank_app;
GRANT UPDATE (name, target_amount, target_date, status, round_up_enabled, round_up_increment)
    ON savings_goals TO bank_app;

-- Application-level audit entries (append-only, hash-chained inside the function).
GRANT EXECUTE ON FUNCTION fn_write_audit(uuid,text,text,text,jsonb,inet) TO bank_app;

-- Background worker: outbox dispatch, FX limit orders, card settlement, loan schedules.
GRANT SELECT ON outbox_events, outbox_delivery_attempts, fx_limit_orders, exchange_rates, currencies,
                card_transactions, bank_cards, loans, loan_installments, loan_applications,
                transactions, accounts, system_parameters, users, employees, user_roles,
                roles, role_permissions, permissions TO bank_worker;
GRANT UPDATE ON outbox_events TO bank_worker;
GRANT INSERT ON outbox_delivery_attempts TO bank_worker;

-- Final verification queries (run manually after successful installation):
-- SELECT count(*) AS tables FROM information_schema.tables WHERE table_schema='bank' AND table_type='BASE TABLE';
-- SELECT * FROM fn_verify_audit_chain();
-- SELECT grantee,table_name,privilege_type FROM information_schema.role_table_grants
--  WHERE table_schema='bank' AND grantee='bank_app' ORDER BY table_name,privilege_type;
-- Never interpret a successful CREATE as proof of application-level security.
-- ============================================================================
-- BankServices Enterprise â€” RELEASE 2.0.0 CORRECTIVE SECURITY CONTRACT
-- ============================================================================
-- Canonical corrective layer applied on top of the audited baseline.
-- This file is appended to database/schema.sql. It is intentionally additive:
-- it never drops a financial table and never rewrites posted journal data.
-- Apply only with the full schema.sql to a NEW, EMPTY PostgreSQL 15+ database.
-- Existing databases must use the Alembic migrations in backend/migrations.

SET search_path = bank, public;

-- ---------------------------------------------------------------------------
-- R2-001 / R2-014: one canonical schema version.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS schema_version (
    version       TEXT PRIMARY KEY,
    applied_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    description   TEXT NOT NULL
);
INSERT INTO schema_version(version, description)
VALUES ('2.0.0', 'Canonical reconciled schema: idempotency, duress, policy, RBAC and privilege corrections')
ON CONFLICT (version) DO NOTHING;
-- Readiness must verify the deployed version through the application role.
GRANT SELECT ON schema_version TO bank_app;

-- Technical identity used only to namespace pre-authentication idempotency keys.
-- It has no roles, no customer record and no usable password hash.
INSERT INTO users (id, email, password_hash, status, preferred_language)
VALUES (
    '00000000-0000-0000-0000-000000000001',
    'system-idempotency@bankservices.internal',
    fn_sha256_hex(gen_random_uuid()::text),
    'ACTIVE',
    'fr'
)
ON CONFLICT (id) DO NOTHING;

-- Narrow privilege for assigning the built-in CLIENT role during registration.
CREATE OR REPLACE FUNCTION fn_assign_client_role(p_user UUID)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM users WHERE id = p_user) THEN
        RAISE EXCEPTION 'user not found' USING ERRCODE = 'BS404';
    END IF;
    INSERT INTO user_roles (user_id, role_id)
    SELECT p_user, r.id FROM roles r WHERE r.code = 'CLIENT'
    ON CONFLICT (user_id, role_id) DO NOTHING;
END $$;
GRANT EXECUTE ON FUNCTION fn_assign_client_role(uuid) TO bank_app;

-- Registration is a distinct security event, not a successful login.
ALTER TABLE security_events DROP CONSTRAINT IF EXISTS security_events_event_type_check;
ALTER TABLE security_events ADD CONSTRAINT security_events_event_type_check
    CHECK (event_type IN (
        'LOGIN_SUCCESS','LOGIN_FAILED','ACCOUNT_LOCKED','TOKEN_REUSE_DETECTED',
        'MFA_FAILED','PASSWORD_CHANGED','PERMISSION_DENIED','DURESS_PIN_USED',
        'SUSPICIOUS_ACTIVITY','REGISTER'
    ));

-- Baseline SQL-language helpers and trigger functions relied on the caller's
-- search_path to resolve bank tables.  Admin/test sessions use the default
-- public search_path, so pin every function that has no explicit configuration.
-- This is metadata-only: no table data or function body is rewritten.
DO $search_path_fix$
DECLARE
    f RECORD;
BEGIN
    FOR f IN
        SELECT p.oid::regprocedure AS signature
          FROM pg_proc p
          JOIN pg_namespace n ON n.oid = p.pronamespace
         WHERE n.nspname = 'bank'
           AND (p.proconfig IS NULL OR cardinality(p.proconfig) = 0)
    LOOP
        EXECUTE format('ALTER FUNCTION %s SET search_path = bank, public', f.signature);
    END LOOP;
END $search_path_fix$;

-- ---------------------------------------------------------------------------
-- R2-016: database-backed currency and transaction policy with effective dates.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS currency_policies (
    currency       CHAR(3) NOT NULL REFERENCES currencies(code),
    version        INTEGER NOT NULL CHECK (version > 0),
    effective_from TIMESTAMPTZ NOT NULL,
    effective_to   TIMESTAMPTZ,
    minor_units    SMALLINT NOT NULL CHECK (minor_units BETWEEN 0 AND 4),
    min_tx         NUMERIC(19,4) NOT NULL CHECK (min_tx > 0),
    max_tx         NUMERIC(19,4) NOT NULL CHECK (max_tx >= min_tx),
    max_cash       NUMERIC(19,4) NOT NULL CHECK (max_cash >= min_tx),
    PRIMARY KEY (currency, version),
    CONSTRAINT ck_currency_policy_window CHECK (effective_to IS NULL OR effective_to > effective_from),
    CONSTRAINT ex_currency_policy_no_overlap EXCLUDE USING gist (
        currency WITH =,
        tstzrange(effective_from, COALESCE(effective_to, 'infinity'::timestamptz), '[)') WITH &&
    )
);

INSERT INTO currency_policies(currency, version, effective_from, minor_units, min_tx, max_tx, max_cash)
VALUES
    ('DZD', 1, '2026-01-01T00:00:00Z', 2, 100.0000, 50000000.0000, 100000000.0000),
    ('EUR', 1, '2026-01-01T00:00:00Z', 2, 1.0000, 250000.0000, 500000.0000),
    ('USD', 1, '2026-01-01T00:00:00Z', 2, 1.0000, 250000.0000, 500000.0000)
ON CONFLICT (currency, version) DO NOTHING;

CREATE OR REPLACE FUNCTION fn_current_currency_policy(
    p_currency CHAR(3),
    p_at       TIMESTAMPTZ DEFAULT now()
)
RETURNS TABLE (currency CHAR(3), policy_version INTEGER, minor_units SMALLINT,
               min_tx NUMERIC(19,4), max_tx NUMERIC(19,4), max_cash NUMERIC(19,4))
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = bank, public AS $$
    SELECT cp.currency, cp.version, cp.minor_units, cp.min_tx, cp.max_tx, cp.max_cash
      FROM currency_policies cp
     WHERE cp.currency = p_currency
       AND cp.effective_from <= p_at
       AND (cp.effective_to IS NULL OR cp.effective_to > p_at)
     ORDER BY cp.effective_from DESC, cp.version DESC
     LIMIT 1
$$;

-- ---------------------------------------------------------------------------
-- R2-002: one canonical idempotency hash and endpoint identity.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_request_hash(p_endpoint TEXT, p_payload JSONB)
RETURNS CHAR(64)
LANGUAGE sql IMMUTABLE SECURITY DEFINER SET search_path = bank, public AS $$
    SELECT fn_sha256_hex(p_endpoint || '|' || p_payload::text)
$$;

-- ---------------------------------------------------------------------------
-- R2-001 / R2-003: narrow application-facing idempotency functions.
-- The internal primitives stay revoked from bank_app. The API uses only these
-- two wrappers; direct UPDATE/INSERT/DELETE on idempotency_records is removed.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_app_idempotency_begin(
    p_user     UUID,
    p_key      UUID,
    p_endpoint TEXT,
    p_hash     CHAR(64)
)
RETURNS TABLE (idem_id UUID, already_done BOOLEAN, existing_transaction_id UUID, existing_response JSONB)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v_internal RECORD;
BEGIN
    IF p_user IS NULL OR p_key IS NULL OR NULLIF(btrim(p_endpoint), '') IS NULL OR p_hash IS NULL THEN
        RAISE EXCEPTION 'invalid idempotency parameters' USING ERRCODE = 'BS400';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM users WHERE id = p_user) THEN
        RAISE EXCEPTION 'idempotency actor does not exist' USING ERRCODE = 'BS403';
    END IF;
    SELECT * INTO v_internal
      FROM fn_idempotency_begin(p_user, p_key, p_hash, p_endpoint) AS ib;
    IF v_internal.already_done THEN
        SELECT v_internal.idem_id, TRUE, v_internal.existing_transaction_id, r.response_body
          INTO idem_id, already_done, existing_transaction_id, existing_response
          FROM idempotency_records r
         WHERE r.id = v_internal.idem_id;
    ELSE
        idem_id := v_internal.idem_id;
        already_done := FALSE;
        existing_transaction_id := NULL;
        existing_response := NULL;
    END IF;
    RETURN NEXT;
END $$;

CREATE OR REPLACE FUNCTION fn_app_idempotency_set_response(
    p_user UUID,
    p_key  UUID,
    p_code INTEGER,
    p_body JSONB
)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE
    v_id     UUID;
    v_status TEXT;
BEGIN
    IF p_user IS NULL OR p_key IS NULL OR p_body IS NULL THEN
        RAISE EXCEPTION 'invalid idempotency completion parameters' USING ERRCODE = 'BS400';
    END IF;

    SELECT id, status INTO v_id, v_status
      FROM idempotency_records
     WHERE user_id = p_user AND idempotency_key = p_key
     FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'idempotency record not found' USING ERRCODE = 'BS404';
    END IF;
    IF v_status = 'FAILED' THEN
        RAISE EXCEPTION 'failed idempotency record cannot be completed' USING ERRCODE = 'BS409';
    END IF;

    UPDATE idempotency_records
       SET status = 'COMPLETED',
           response_code = p_code,
           response_body = p_body,
           expires_at = now() + interval '24 hours'
     WHERE id = v_id;
END $$;

CREATE OR REPLACE FUNCTION fn_app_idempotency_fail(
    p_user UUID,
    p_key  UUID,
    p_code INTEGER,
    p_body JSONB
)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
BEGIN
    UPDATE idempotency_records
       SET status = 'FAILED', response_code = p_code, response_body = p_body
     WHERE user_id = p_user AND idempotency_key = p_key AND status = 'IN_PROGRESS';
END $$;

REVOKE ALL ON idempotency_records FROM bank_app;
REVOKE EXECUTE ON FUNCTION fn_idempotency_begin(uuid,uuid,char,text),
                           fn_idempotency_complete(uuid,uuid,int) FROM bank_app;
GRANT EXECUTE ON FUNCTION fn_app_idempotency_begin(uuid,uuid,text,char) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_app_idempotency_set_response(uuid,uuid,int,jsonb) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_app_idempotency_fail(uuid,uuid,int,jsonb) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_request_hash(text,jsonb), fn_current_currency_policy(char(3),timestamptz) TO bank_app;
GRANT SELECT ON currency_policies TO bank_app;

-- ---------------------------------------------------------------------------
-- R2-002: replace the three SQL-owned idempotency hash calculations so they
-- use the same canonical algorithm as the backend and the same endpoint id.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_transfer(p_user_id uuid, p_idempotency_key uuid, p_source uuid, p_dest uuid,
                                       p_amount numeric, p_description text DEFAULT NULL,
                                       p_beneficiary_id uuid DEFAULT NULL) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE
    v_src accounts%ROWTYPE; v_dst accounts%ROWTYPE; v_ben beneficiaries%ROWTYPE;
    v_hash char(64); v_idem record; v_tx uuid;
    v_fee numeric(19,4) := 0; v_total numeric(19,4); v_avail numeric;
    v_thr numeric; v_cool timestamptz := NULL; v_ben_age_min numeric;
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 OR p_amount <> round(p_amount, 4) THEN
        RAISE EXCEPTION 'amount must be positive with at most 4 decimals' USING ERRCODE = 'BS400';
    END IF;
    IF p_source = p_dest THEN RAISE EXCEPTION 'source and destination must differ' USING ERRCODE = 'BS400'; END IF;

    v_hash := fn_request_hash('transfer', jsonb_build_object(
        'source', p_source,
        'destination', p_dest,
        'amount', p_amount::numeric(19,4)::text,
        'beneficiary_id', COALESCE(p_beneficiary_id::text, '')
    ));
    SELECT * INTO v_idem FROM fn_app_idempotency_begin(p_user_id, p_idempotency_key, 'transfer', v_hash);
    IF v_idem.already_done THEN RETURN v_idem.existing_transaction_id; END IF;

    PERFORM fn_lock_balances(ARRAY[p_source, p_dest]);
    SELECT * INTO v_src FROM accounts WHERE id = p_source;
    SELECT * INTO v_dst FROM accounts WHERE id = p_dest;
    IF v_src.id IS NULL OR v_dst.id IS NULL THEN RAISE EXCEPTION 'account not found' USING ERRCODE = 'BS404'; END IF;
    IF NOT fn_user_can_operate_account(p_user_id, p_source) THEN
        RAISE EXCEPTION 'user may not operate the source account' USING ERRCODE = 'BS403';
    END IF;
    IF v_src.status <> 'ACTIVE' OR v_dst.status <> 'ACTIVE' THEN
        RAISE EXCEPTION 'ACCOUNT_NOT_ACTIVE (source=%, destination=%)', v_src.status, v_dst.status USING ERRCODE = 'BS423';
    END IF;
    IF v_src.currency <> v_dst.currency THEN
        RAISE EXCEPTION 'currencies differ: use an FX exchange instead' USING ERRCODE = 'BS400';
    END IF;

    IF v_src.customer_id <> v_dst.customer_id THEN
        v_fee := fn_round_money(p_amount * fn_param_numeric('transfer_fee_rate', 0), v_src.currency);
    END IF;
    v_total := p_amount + v_fee;
    SELECT available_balance + overdraft_limit INTO v_avail FROM account_balances WHERE account_id = p_source;
    IF v_avail < v_total THEN
        RAISE EXCEPTION 'INSUFFICIENT_FUNDS: available % < required %', v_avail, v_total USING ERRCODE = 'BS402';
    END IF;

    IF p_beneficiary_id IS NOT NULL THEN
        SELECT * INTO v_ben FROM beneficiaries WHERE id = p_beneficiary_id;
        IF NOT FOUND OR v_ben.customer_id <> v_src.customer_id OR v_ben.beneficiary_account_id <> p_dest
           OR v_ben.status <> 'ACTIVE' THEN
            RAISE EXCEPTION 'invalid beneficiary' USING ERRCODE = 'BS400';
        END IF;
        v_thr := fn_param_numeric('cooling_off_threshold_' || lower(v_src.currency), NULL);
        v_ben_age_min := extract(epoch FROM (now() - v_ben.created_at)) / 60;
        IF NOT v_ben.is_trusted AND v_thr IS NOT NULL AND p_amount >= v_thr
           AND v_ben_age_min < fn_param_numeric('cooling_off_minutes', 30) THEN
            v_cool := now() + make_interval(mins => fn_param_numeric('cooling_off_minutes', 30)::int);
        END IF;
    END IF;

    INSERT INTO transactions (reference, transaction_type, status, source_account_id, dest_account_id, amount,
                              currency, dest_currency, fee_amount, description, initiated_by, beneficiary_id, cooling_off_until)
    VALUES (fn_next_reference('TRF'), 'TRANSFER',
            CASE WHEN v_cool IS NULL THEN 'PENDING' ELSE 'PENDING_COOLING_OFF' END,
            p_source, p_dest, p_amount, v_src.currency, v_dst.currency, v_fee, p_description, p_user_id,
            p_beneficiary_id, v_cool)
    RETURNING id INTO v_tx;

    IF v_cool IS NOT NULL THEN
        UPDATE account_balances SET hold_amount = hold_amount + v_total WHERE account_id = p_source;
        INSERT INTO risk_alerts (customer_id, account_id, transaction_id, alert_type, severity, risk_score, source,
                                 rule_hits, recommendation)
        VALUES (v_src.customer_id, p_source, v_tx, 'NEW_BENEFICIARY_LARGE_TRANSFER', 'MEDIUM', 60, 'RULE',
                jsonb_build_array(jsonb_build_object('rule', 'new_beneficiary_large_amount',
                                  'beneficiary_age_minutes', round(v_ben_age_min, 1), 'threshold', v_thr)),
                'Heuristic only: confirm with the customer before release. Not a finding of wrongdoing.');
        INSERT INTO notifications (user_id, category, title, body)
        VALUES (p_user_id, 'SCAM_SHIELD', 'Transfer on hold',
                'A transfer to a new beneficiary is on hold until ' || to_char(v_cool, 'YYYY-MM-DD HH24:MI') || '. You can cancel it.');
        PERFORM fn_enqueue_outbox('transaction', v_tx::text, 'TransferPendingCoolingOff',
                 jsonb_build_object('transaction_id', v_tx, 'cooling_off_until', v_cool));
    ELSE
        PERFORM fn_execute_transfer(v_tx);
    END IF;
    PERFORM fn_idempotency_complete(v_idem.idem_id, v_tx);
    RETURN v_tx;
END $$;

CREATE OR REPLACE FUNCTION fn_cash_deposit(p_user uuid, p_idempotency_key uuid, p_account uuid, p_amount numeric,
                                           p_session uuid, p_description text DEFAULT NULL) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE a accounts%ROWTYPE; s cash_sessions%ROWTYPE; v_hash char(64); v_idem record; v_tx uuid; v_entry uuid;
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 OR p_amount <> round(p_amount, 4) THEN
        RAISE EXCEPTION 'amount must be positive' USING ERRCODE = 'BS400';
    END IF;
    v_hash := fn_request_hash('cash_deposit', jsonb_build_object(
        'account', p_account, 'amount', p_amount::numeric(19,4)::text, 'session', p_session
    ));
    SELECT * INTO v_idem FROM fn_app_idempotency_begin(p_user, p_idempotency_key, 'cash_deposit', v_hash);
    IF v_idem.already_done THEN RETURN v_idem.existing_transaction_id; END IF;

    PERFORM fn_lock_balances(ARRAY[p_account]);
    SELECT * INTO a FROM accounts WHERE id = p_account;
    IF NOT FOUND THEN RAISE EXCEPTION 'account not found' USING ERRCODE = 'BS404'; END IF;
    IF a.status <> 'ACTIVE' THEN RAISE EXCEPTION 'ACCOUNT_NOT_ACTIVE' USING ERRCODE = 'BS423'; END IF;
    SELECT cs.* INTO s FROM cash_sessions cs JOIN employees e ON e.id = cs.employee_id
     WHERE cs.id = p_session AND e.user_id = p_user;
    IF NOT FOUND OR s.status <> 'OPEN' THEN
        RAISE EXCEPTION 'an OPEN cash session owned by the agent is required' USING ERRCODE = 'BS409';
    END IF;
    PERFORM 1 FROM cash_reconciliations WHERE session_id = p_session AND currency = a.currency FOR UPDATE;

    INSERT INTO transactions (reference, transaction_type, status, dest_account_id, amount, currency, dest_currency,
                              description, initiated_by)
    VALUES (fn_next_reference('DEP'), 'DEPOSIT', 'PENDING', p_account, p_amount, a.currency, a.currency,
            p_description, p_user) RETURNING id INTO v_tx;
    v_entry := fn_create_journal(v_tx, 'STANDARD', 'Cash deposit', p_user);
    PERFORM fn_add_line(v_entry, fn_system_ledger('CASH_' || a.currency), a.currency, p_amount, 0);
    PERFORM fn_add_line(v_entry, a.ledger_account_id, a.currency, 0, p_amount);
    PERFORM fn_post_journal(v_entry);
    PERFORM fn_complete_transaction(v_tx);
    INSERT INTO cash_movements (session_id, currency, movement_type, direction, amount, transaction_id, account_id)
    VALUES (p_session, a.currency, 'DEPOSIT_IN', 'IN', p_amount, v_tx, p_account);
    PERFORM fn_enqueue_outbox('transaction', v_tx::text, 'TransactionCompleted',
            jsonb_build_object('transaction_id', v_tx, 'type', 'DEPOSIT', 'amount', p_amount::text, 'currency', a.currency),
            'TransactionCompleted:' || v_tx);
    PERFORM fn_idempotency_complete(v_idem.idem_id, v_tx);
    RETURN v_tx;
END $$;

CREATE OR REPLACE FUNCTION fn_cash_withdraw(p_user uuid, p_idempotency_key uuid, p_account uuid, p_amount numeric,
                                            p_session uuid, p_description text DEFAULT NULL) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE a accounts%ROWTYPE; s cash_sessions%ROWTYPE; v_hash char(64); v_idem record; v_tx uuid; v_entry uuid;
        v_avail numeric; v_cash numeric;
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 OR p_amount <> round(p_amount, 4) THEN
        RAISE EXCEPTION 'amount must be positive' USING ERRCODE = 'BS400';
    END IF;
    v_hash := fn_request_hash('cash_withdraw', jsonb_build_object(
        'account', p_account, 'amount', p_amount::numeric(19,4)::text, 'session', p_session
    ));
    SELECT * INTO v_idem FROM fn_app_idempotency_begin(p_user, p_idempotency_key, 'cash_withdraw', v_hash);
    IF v_idem.already_done THEN RETURN v_idem.existing_transaction_id; END IF;

    PERFORM fn_lock_balances(ARRAY[p_account]);
    SELECT * INTO a FROM accounts WHERE id = p_account;
    IF NOT FOUND THEN RAISE EXCEPTION 'account not found' USING ERRCODE = 'BS404'; END IF;
    IF a.status <> 'ACTIVE' THEN RAISE EXCEPTION 'ACCOUNT_NOT_ACTIVE' USING ERRCODE = 'BS423'; END IF;
    SELECT cs.* INTO s FROM cash_sessions cs JOIN employees e ON e.id = cs.employee_id
     WHERE cs.id = p_session AND e.user_id = p_user;
    IF NOT FOUND OR s.status <> 'OPEN' THEN
        RAISE EXCEPTION 'an OPEN cash session owned by the agent is required' USING ERRCODE = 'BS409';
    END IF;
    SELECT available_balance + overdraft_limit INTO v_avail FROM account_balances WHERE account_id = p_account;
    IF v_avail < p_amount THEN RAISE EXCEPTION 'INSUFFICIENT_FUNDS: available % < %', v_avail, p_amount USING ERRCODE = 'BS402'; END IF;
    SELECT opening_cash + COALESCE((SELECT sum(CASE direction WHEN 'IN' THEN amount ELSE -amount END)
                                      FROM cash_movements m WHERE m.session_id = p_session AND m.currency = a.currency), 0)
      INTO v_cash FROM cash_reconciliations WHERE session_id = p_session AND currency = a.currency FOR UPDATE;
    IF v_cash < p_amount THEN
        RAISE EXCEPTION 'INSUFFICIENT_TELLER_CASH: drawer % < %', v_cash, p_amount USING ERRCODE = 'BS402';
    END IF;

    INSERT INTO transactions (reference, transaction_type, status, source_account_id, amount, currency,
                              description, initiated_by)
    VALUES (fn_next_reference('WDR'), 'WITHDRAWAL', 'PENDING', p_account, p_amount, a.currency, p_description, p_user)
    RETURNING id INTO v_tx;
    v_entry := fn_create_journal(v_tx, 'STANDARD', 'Cash withdrawal', p_user);
    PERFORM fn_add_line(v_entry, a.ledger_account_id, a.currency, p_amount, 0);
    PERFORM fn_add_line(v_entry, fn_system_ledger('CASH_' || a.currency), a.currency, 0, p_amount);
    PERFORM fn_post_journal(v_entry);
    PERFORM fn_complete_transaction(v_tx);
    INSERT INTO cash_movements (session_id, currency, movement_type, direction, amount, transaction_id, account_id)
    VALUES (p_session, a.currency, 'WITHDRAWAL_OUT', 'OUT', p_amount, v_tx, p_account);
    PERFORM fn_enqueue_outbox('transaction', v_tx::text, 'TransactionCompleted',
            jsonb_build_object('transaction_id', v_tx, 'type', 'WITHDRAWAL', 'amount', p_amount::text, 'currency', a.currency),
            'TransactionCompleted:' || v_tx);
    PERFORM fn_idempotency_complete(v_idem.idem_id, v_tx);
    RETURN v_tx;
END $$;

-- ---------------------------------------------------------------------------
-- R2-005: duress sessions are a distinct, restricted session mode.
-- ---------------------------------------------------------------------------
ALTER TABLE refresh_tokens ADD COLUMN IF NOT EXISTS session_mode TEXT NOT NULL DEFAULT 'NORMAL'
    CHECK (session_mode IN ('NORMAL','DURESS'));

-- ---------------------------------------------------------------------------
-- R2-009 / R2-018: real loan approval workflow with independent decisions.
-- ---------------------------------------------------------------------------
INSERT INTO permissions(code, description)
SELECT 'beneficiary:trust', 'Trust a beneficiary and bypass cooling-off'
WHERE NOT EXISTS (SELECT 1 FROM permissions WHERE code = 'beneficiary:trust');
INSERT INTO permissions(code, description)
SELECT 'dispute:manage', 'Manage disputes and status transitions'
WHERE NOT EXISTS (SELECT 1 FROM permissions WHERE code = 'dispute:manage');

INSERT INTO role_permissions(role_id, permission_id)
SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code = 'beneficiary:trust'
WHERE r.code IN ('BRANCH_MANAGER','ADMIN')
  AND NOT EXISTS (SELECT 1 FROM role_permissions rp WHERE rp.role_id=r.id AND rp.permission_id=p.id);
INSERT INTO role_permissions(role_id, permission_id)
SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code = 'dispute:manage'
WHERE r.code IN ('COMPLIANCE_OFFICER','BRANCH_MANAGER','ADMIN')
  AND NOT EXISTS (SELECT 1 FROM role_permissions rp WHERE rp.role_id=r.id AND rp.permission_id=p.id);

CREATE OR REPLACE FUNCTION fn_decide_loan_application(
    p_actor          UUID,
    p_application_id UUID,
    p_decision       TEXT,
    p_comment        TEXT DEFAULT NULL
) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE
    v_app loan_applications%ROWTYPE;
    v_request_id UUID;
    v_approvals INTEGER;
    v_required SMALLINT;
BEGIN
    IF p_decision NOT IN ('APPROVE','REJECT') THEN
        RAISE EXCEPTION 'decision must be APPROVE or REJECT' USING ERRCODE = 'BS400';
    END IF;
    IF NOT fn_user_has_permission(p_actor, 'loan:decide') THEN
        RAISE EXCEPTION 'loan:decide permission required' USING ERRCODE = 'BS403';
    END IF;

    SELECT * INTO v_app FROM loan_applications WHERE id = p_application_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'loan application not found' USING ERRCODE = 'BS404'; END IF;
    IF v_app.status IN ('APPROVED','REJECTED','DISBURSED','CANCELLED') THEN
        RAISE EXCEPTION 'loan application is already decided' USING ERRCODE = 'BS409';
    END IF;

    SELECT id INTO v_request_id
      FROM approval_requests
     WHERE action_type = 'LOAN_DECISION'
       AND entity_type = 'loan_application'
       AND entity_id = p_application_id::text
       AND status = 'PENDING'
     ORDER BY created_at DESC
     LIMIT 1;

    IF v_request_id IS NULL THEN
        INSERT INTO approval_requests(
            action_type, entity_type, entity_id, requested_by, required_approvals, status, reason,
            created_at, expires_at
        )
        VALUES (
            'LOAN_DECISION', 'loan_application', p_application_id::text, p_actor, 1, 'PENDING',
            COALESCE(p_comment, 'Loan underwriting decision'), now(), now() + interval '30 days'
        )
        RETURNING id INTO v_request_id;
    END IF;

    INSERT INTO approval_decisions(request_id, approver_id, decision, comment)
    VALUES (v_request_id, p_actor, p_decision, p_comment);

    IF p_decision = 'APPROVE' THEN
        SELECT count(DISTINCT ad.approver_id), ar.required_approvals
          INTO v_approvals, v_required
          FROM approval_requests ar
          JOIN approval_decisions ad ON ad.request_id = ar.id AND ad.decision = 'APPROVE'
         WHERE ar.id = v_request_id
         GROUP BY ar.required_approvals;

        IF v_approvals >= v_required THEN
            UPDATE approval_requests SET status = 'APPROVED' WHERE id = v_request_id;
            UPDATE loan_applications
               SET status = 'APPROVED', decided_by = p_actor, decided_at = now(), updated_at = now()
             WHERE id = p_application_id;
            PERFORM fn_write_audit(p_actor, 'LOAN_APPROVED', 'loan_application', p_application_id::text,
                                   jsonb_build_object('approval_request_id', v_request_id), NULL);
        END IF;
    ELSE
        UPDATE approval_requests SET status = 'REJECTED' WHERE id = v_request_id;
        UPDATE loan_applications
           SET status = 'REJECTED', decided_by = p_actor, decided_at = now(),
               rejection_reason = p_comment, updated_at = now()
         WHERE id = p_application_id;
        PERFORM fn_write_audit(p_actor, 'LOAN_REJECTED', 'loan_application', p_application_id::text,
                               jsonb_build_object('approval_request_id', v_request_id), NULL);
    END IF;

    RETURN v_request_id;
END $$;

CREATE OR REPLACE FUNCTION fn_disburse_loan(
    p_user_id uuid,
    p_application_id uuid
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE
    a loan_applications%ROWTYPE;
    p loan_products%ROWTYPE;
    v_account accounts%ROWTYPE;
    v_loan_id uuid;
    v_tx_id uuid;
    v_entry_id uuid;
BEGIN
    SELECT * INTO a FROM loan_applications WHERE id = p_application_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'loan application not found' USING ERRCODE = 'BS404'; END IF;
    IF a.status <> 'APPROVED' THEN
        RAISE EXCEPTION 'only an APPROVED loan application can be disbursed' USING ERRCODE = 'BS409';
    END IF;
    IF NOT EXISTS (
        SELECT 1
          FROM approval_requests ar
         WHERE ar.action_type = 'LOAN_DECISION'
           AND ar.entity_type = 'loan_application'
           AND ar.entity_id = a.id::text
           AND ar.status = 'APPROVED'
           AND (SELECT count(DISTINCT ad.approver_id)
                  FROM approval_decisions ad
                 WHERE ad.request_id = ar.id AND ad.decision = 'APPROVE') >= ar.required_approvals
           AND NOT EXISTS (
                SELECT 1 FROM approval_decisions ad
                  JOIN customers c ON c.user_id = ad.approver_id
                 WHERE ad.request_id = ar.id
                   AND ad.decision = 'APPROVE'
                   AND c.id = a.customer_id
           )
    ) THEN
        RAISE EXCEPTION 'an independent approved loan decision is required' USING ERRCODE = 'BS403';
    END IF;
    IF EXISTS (SELECT 1 FROM loans WHERE application_id = a.id) THEN
        RAISE EXCEPTION 'loan already created for this application' USING ERRCODE = 'BS409';
    END IF;

    SELECT * INTO p FROM loan_products WHERE id = a.product_id AND is_active;
    IF NOT FOUND THEN RAISE EXCEPTION 'loan product is missing or inactive' USING ERRCODE = 'BS409'; END IF;

    -- R2-015: balances are always locked before any other account row lock.
    PERFORM fn_lock_balances(ARRAY[a.account_id]);
    SELECT * INTO v_account FROM accounts WHERE id = a.account_id FOR UPDATE;
    IF NOT FOUND OR v_account.status <> 'ACTIVE' THEN
        RAISE EXCEPTION 'disbursement account not found or not ACTIVE' USING ERRCODE = 'BS409';
    END IF;
    IF v_account.customer_id <> a.customer_id
       OR NOT EXISTS (SELECT 1 FROM customers c WHERE c.id = a.customer_id AND c.user_id = p_user_id) THEN
        RAISE EXCEPTION 'loan application is not owned by this user' USING ERRCODE = 'BS403';
    END IF;
    IF NOT fn_user_can_operate_account(p_user_id, a.account_id) THEN
        RAISE EXCEPTION 'user may not operate the disbursement account' USING ERRCODE = 'BS403';
    END IF;
    IF v_account.currency <> p.currency
       OR a.requested_amount < p.min_amount OR a.requested_amount > p.max_amount
       OR a.term_months < p.min_term_months OR a.term_months > p.max_term_months THEN
        RAISE EXCEPTION 'application terms do not match the loan product' USING ERRCODE = 'BS400';
    END IF;

    INSERT INTO transactions (reference, transaction_type, status, dest_account_id, amount,
                              currency, dest_currency, dest_amount, description, initiated_by)
    VALUES (fn_next_reference('LND'), 'LOAN_DISBURSEMENT', 'PENDING',
            a.account_id, a.requested_amount, p.currency, p.currency,
            a.requested_amount, 'Loan disbursement for application ' || a.id, p_user_id)
    RETURNING id INTO v_tx_id;

    INSERT INTO loans (application_id, customer_id, currency, principal, annual_rate,
                       term_months, status, disbursed_at, disbursement_transaction_id, first_due_date)
    VALUES (a.id, a.customer_id, p.currency, a.requested_amount, p.annual_rate,
            a.term_months, 'ACTIVE', now(), v_tx_id, (current_date + interval '1 month')::date)
    RETURNING id INTO v_loan_id;

    v_entry_id := fn_create_journal(v_tx_id, 'STANDARD', 'Loan disbursement ' || v_loan_id, p_user_id);
    PERFORM fn_add_line(v_entry_id, fn_system_ledger('LOAN_RECEIVABLE_' || p.currency),
                        p.currency, a.requested_amount, 0, 'loan principal receivable');
    PERFORM fn_add_line(v_entry_id, v_account.ledger_account_id,
                        p.currency, 0, a.requested_amount, 'loan proceeds credited to customer');
    PERFORM fn_post_journal(v_entry_id);
    PERFORM fn_complete_transaction(v_tx_id);

    UPDATE loan_applications SET status = 'DISBURSED', updated_at = now() WHERE id = a.id;
    PERFORM fn_generate_loan_schedule(v_loan_id);
    PERFORM fn_enqueue_outbox('loan', v_loan_id::text, 'LoanDisbursed',
            jsonb_build_object('loan_id', v_loan_id, 'transaction_id', v_tx_id,
                               'principal', a.requested_amount::text, 'currency', p.currency),
            'LoanDisbursed:' || v_loan_id);
    RETURN v_loan_id;
END $$;

-- ---------------------------------------------------------------------------
-- R2-010: beneficiary trust is a bank decision, never a client field.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_trust_beneficiary(
    p_actor        UUID,
    p_beneficiary  UUID
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v_ben beneficiaries%ROWTYPE;
BEGIN
    IF NOT fn_user_has_permission(p_actor, 'beneficiary:trust') THEN
        RAISE EXCEPTION 'beneficiary:trust permission required' USING ERRCODE = 'BS403';
    END IF;
    SELECT * INTO v_ben FROM beneficiaries WHERE id = p_beneficiary FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'beneficiary not found' USING ERRCODE = 'BS404'; END IF;
    IF v_ben.status <> 'ACTIVE' THEN RAISE EXCEPTION 'beneficiary is not ACTIVE' USING ERRCODE = 'BS409'; END IF;
    IF extract(epoch FROM (now() - v_ben.created_at)) < 300 THEN
        RAISE EXCEPTION 'beneficiary must be at least 5 minutes old before trust approval' USING ERRCODE = 'BS409';
    END IF;

    UPDATE beneficiaries SET is_trusted = TRUE WHERE id = p_beneficiary;
    PERFORM fn_write_audit(p_actor, 'BENEFICIARY_TRUSTED', 'beneficiary', p_beneficiary::text,
                           jsonb_build_object('customer_id', v_ben.customer_id), NULL);
END $$;

-- ---------------------------------------------------------------------------
-- R2-019: complete the reachable card lifecycle primitives.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_set_card_status(
    p_user  UUID,
    p_card  UUID,
    p_status TEXT
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE
    v_card bank_cards%ROWTYPE;
    v_customer_id UUID;
BEGIN
    IF p_status NOT IN ('ACTIVE','BLOCKED','CANCELLED') THEN
        RAISE EXCEPTION 'unsupported card status' USING ERRCODE = 'BS400';
    END IF;
    SELECT bc.* INTO v_card FROM bank_cards bc
      JOIN customers c ON c.id = bc.customer_id
     WHERE bc.id = p_card AND c.user_id = p_user
     FOR UPDATE OF bc;
    IF NOT FOUND THEN RAISE EXCEPTION 'card not found or not owned by user' USING ERRCODE = 'BS404'; END IF;
    IF v_card.status = 'USED' THEN RAISE EXCEPTION 'single-use card is already used' USING ERRCODE = 'BS409'; END IF;

    UPDATE bank_cards SET status = p_status WHERE id = p_card;
    -- card_control_events.action has a fixed CHECK vocabulary; a status transition
    -- is represented as a freeze/unfreeze control event, not a new action literal.
    INSERT INTO card_control_events(card_id, actor_user_id, action, old_values, new_values)
    VALUES (
        p_card,
        p_user,
        CASE WHEN p_status = 'ACTIVE' THEN 'UNFREEZE' ELSE 'FREEZE' END,
        jsonb_build_object('status', v_card.status),
        jsonb_build_object('status', p_status)
    );
    PERFORM fn_write_audit(p_user, 'CARD_STATUS_CHANGE', 'bank_card', p_card::text,
                           jsonb_build_object('status', p_status), NULL);
END $$;

CREATE OR REPLACE FUNCTION fn_set_merchant_block(
    p_user     UUID,
    p_merchant UUID,
    p_card     UUID,
    p_block    BOOLEAN,
    p_reason   TEXT DEFAULT NULL
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v_customer_id UUID;
BEGIN
    SELECT c.id INTO v_customer_id FROM customers c WHERE c.user_id = p_user;
    IF v_customer_id IS NULL THEN RAISE EXCEPTION 'customer profile not found' USING ERRCODE = 'BS404'; END IF;

    IF p_card IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM bank_cards bc
         WHERE bc.id = p_card AND bc.customer_id = v_customer_id
    ) THEN
        RAISE EXCEPTION 'card not found or not owned by user' USING ERRCODE = 'BS404';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM merchants WHERE id = p_merchant) THEN
        RAISE EXCEPTION 'merchant not found' USING ERRCODE = 'BS404';
    END IF;

    IF p_block THEN
        INSERT INTO merchant_blocks(customer_id, merchant_id, card_id, reason)
        VALUES (v_customer_id, p_merchant, p_card, p_reason)
        ON CONFLICT DO NOTHING;
    ELSE
        UPDATE merchant_blocks
           SET unblocked_at = now()
         WHERE customer_id = v_customer_id
           AND merchant_id = p_merchant
           AND card_id IS NOT DISTINCT FROM p_card
           AND unblocked_at IS NULL;
    END IF;
    PERFORM fn_write_audit(p_user, 'MERCHANT_BLOCK_CHANGE', 'merchant', p_merchant::text,
                           jsonb_build_object('blocked', p_block, 'card_id', p_card), NULL);
END $$;

-- ---------------------------------------------------------------------------
-- R2-018: consent withdrawal and dispute decisions become real workflows.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_withdraw_consent(
    p_user    UUID,
    p_consent UUID
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM customer_consents kc
          JOIN customers c ON c.id = kc.customer_id
         WHERE kc.id = p_consent AND c.user_id = p_user AND kc.withdrawn_at IS NULL
    ) THEN
        RAISE EXCEPTION 'consent not found, not owned, or already withdrawn' USING ERRCODE = 'BS404';
    END IF;
    UPDATE customer_consents SET withdrawn_at = now() WHERE id = p_consent;
    PERFORM fn_write_audit(p_user, 'CONSENT_WITHDRAWN', 'customer_consent', p_consent::text, '{}'::jsonb, NULL);
END $$;

CREATE OR REPLACE FUNCTION fn_update_dispute_status(
    p_actor   UUID,
    p_dispute UUID,
    p_status  TEXT,
    p_reason  TEXT DEFAULT NULL
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = bank, public AS $$
DECLARE v_old TEXT;
BEGIN
    IF NOT fn_user_has_permission(p_actor, 'dispute:manage') THEN
        RAISE EXCEPTION 'dispute:manage permission required' USING ERRCODE = 'BS403';
    END IF;
    SELECT status INTO v_old FROM transaction_disputes WHERE id = p_dispute FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'dispute not found' USING ERRCODE = 'BS404'; END IF;
    IF v_old = p_status THEN RAISE EXCEPTION 'dispute status is unchanged' USING ERRCODE = 'BS409'; END IF;

    UPDATE transaction_disputes
       SET status = p_status,
           assigned_to = COALESCE(assigned_to, p_actor),
           resolved_at = CASE WHEN p_status IN ('ACCEPTED','REJECTED','CLOSED') THEN now() ELSE NULL END
     WHERE id = p_dispute;
    INSERT INTO dispute_status_history(dispute_id, old_status, new_status, changed_by, reason)
    VALUES (p_dispute, v_old, p_status, p_actor, p_reason);
    PERFORM fn_write_audit(p_actor, 'DISPUTE_STATUS_CHANGE', 'transaction_dispute', p_dispute::text,
                           jsonb_build_object('old', v_old, 'new', p_status), NULL);
END $$;

GRANT EXECUTE ON FUNCTION fn_decide_loan_application(uuid,uuid,text,text) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_trust_beneficiary(uuid,uuid) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_set_card_status(uuid,uuid,text) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_set_merchant_block(uuid,uuid,uuid,boolean,text) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_withdraw_consent(uuid,uuid) TO bank_app;
GRANT EXECUTE ON FUNCTION fn_update_dispute_status(uuid,uuid,text,text) TO bank_app;

-- ---------------------------------------------------------------------------
-- R2-013: remove privileges that are not used by any API path.
-- Bank_app remains a trusted backend service role; row scoping is enforced
-- by the API and by SECURITY DEFINER functions. RBAC writes are no longer
-- granted directly to the application role.
-- ---------------------------------------------------------------------------
REVOKE DELETE ON user_roles, refresh_tokens, notifications, outbox_events FROM bank_app;
REVOKE UPDATE ON system_parameters FROM bank_app;
REVOKE INSERT ON exchange_rates FROM bank_app;
REVOKE INSERT, UPDATE ON employees, risk_alerts, compliance_cases FROM bank_app;
REVOKE UPDATE ON user_roles FROM bank_app;
REVOKE INSERT ON user_roles FROM bank_app;

-- R2-021 / correctness: the branch-scoped staff reconciliation endpoint reads this view.
GRANT SELECT ON v_cash_session_summary TO bank_app;

-- Readiness must check the wrappers the API actually calls.
-- (Application code asserts these with has_function_privilege.)

-- End of RELEASE 2.0.0 corrective contract.

