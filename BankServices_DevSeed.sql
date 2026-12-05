-- =============================================================================
-- BankServices_DevSeed.sql — DEVELOPMENT / DEMO DATA ONLY. NEVER load in production.
-- Run AFTER BankServices_Database_Complete_Fixed.sql, on a dev database.
-- Demo login password for every demo user : ChangeMe!2026
-- Demo duress PIN for client1             : Duress#1357
-- Fictitious people and SIMULATED exchange rates.
-- =============================================================================
SET search_path = bank,
public;
INSERT INTO branches (code, name, wilaya, address) VALUES ('ALG-001', 'Agence Centrale', 'Alger', 'Demo address');

-- Demo users ---------------------------------------------------------------
INSERT INTO users (email, phone, password_hash, duress_pin_hash, duress_pin_set_at, status, preferred_language) VALUES
  ('admin@bankservices.test',  '+213550000001', '$argon2id$v=19$m=65536,t=3,p=4$kaW7n5bnSVaTotIsOXlaCg$nEWOdJHUCO+Q+Mbkq/HmZAmBP9kR5E6xlf7h7m1BhrA', NULL, NULL, 'ACTIVE', 'fr'),
  ('agent1@bankservices.test', '+213550000002', '$argon2id$v=19$m=65536,t=3,p=4$kaW7n5bnSVaTotIsOXlaCg$nEWOdJHUCO+Q+Mbkq/HmZAmBP9kR5E6xlf7h7m1BhrA', NULL, NULL, 'ACTIVE', 'fr'),
  ('client1@bankservices.test','+213550000003', '$argon2id$v=19$m=65536,t=3,p=4$kaW7n5bnSVaTotIsOXlaCg$nEWOdJHUCO+Q+Mbkq/HmZAmBP9kR5E6xlf7h7m1BhrA',
        '$argon2id$v=19$m=65536,t=3,p=4$wsUADsBf2s+oDglG+AttIQ$EEL2MXYwlq9l7H1b0XVym83vlt6/wjCZwfjLn3oNIoI', now(), 'ACTIVE', 'ar'),
  ('client2@bankservices.test','+213550000004', '$argon2id$v=19$m=65536,t=3,p=4$kaW7n5bnSVaTotIsOXlaCg$nEWOdJHUCO+Q+Mbkq/HmZAmBP9kR5E6xlf7h7m1BhrA', NULL, NULL, 'ACTIVE', 'fr');

INSERT INTO user_roles (user_id, role_id)
SELECT u.id, r.id FROM users u JOIN roles r ON
   (u.email LIKE 'admin@%'  AND r.code = 'ADMIN')
OR (u.email LIKE 'agent1@%' AND r.code = 'AGENT')
OR (u.email LIKE 'client%'  AND r.code = 'CLIENT');

INSERT INTO employees (user_id, branch_id, employee_number, job_title)
SELECT u.id, (SELECT id FROM branches WHERE code = 'ALG-001'),
       CASE WHEN u.email LIKE 'admin@%' THEN 'EMP-0001' ELSE 'EMP-0002' END,
       CASE WHEN u.email LIKE 'admin@%' THEN 'ADMIN_STAFF' ELSE 'AGENT' END
  FROM users u WHERE u.email IN ('admin@bankservices.test','agent1@bankservices.test');

INSERT INTO customers (user_id, customer_number, first_name, last_name, date_of_birth, kyc_status, kyc_reviewed_at,
                       monthly_income, income_currency, home_branch_id)
SELECT u.id, v.num, v.fn, v.ln, v.dob, 'APPROVED', now(), v.inc, 'DZD', (SELECT id FROM branches WHERE code='ALG-001')
  FROM users u JOIN (VALUES
       ('client1@bankservices.test','C-0001','Amine','Benali',   DATE '1990-04-12', 120000::numeric),
       ('client2@bankservices.test','C-0002','Sara', 'Mansouri', DATE '1994-09-30',  90000::numeric)
  ) AS v(email,num,fn,ln,dob,inc) ON v.email = u.email;

-- Accounts (through the official function: ledger account + cached balance created together)
DO $$
DECLARE c1 uuid; c2 uuid; b uuid := (SELECT id FROM branches WHERE code = 'ALG-001');
BEGIN
    SELECT c.id INTO c1 FROM customers c WHERE c.customer_number = 'C-0001';
    SELECT c.id INTO c2 FROM customers c WHERE c.customer_number = 'C-0002';
    PERFORM fn_create_account(c1, b, 'CURRENT', 'DZD');
    PERFORM fn_create_account(c1, b, 'CURRENT', 'EUR');
    PERFORM fn_create_account(c1, b, 'CURRENT', 'USD');
    PERFORM fn_create_account(c2, b, 'CURRENT', 'DZD');
END $$;

-- SIMULATED exchange rates (1 base = rate quote). Replace with a certified provider in production.
INSERT INTO exchange_rates (base_currency, quote_currency, rate, source) VALUES
  ('EUR','DZD',147.5000000000,'SIMULATED'), ('USD','DZD',135.2000000000,'SIMULATED');

-- Opening funds through REAL cash deposits (ledger entries, balances, outbox events, cash movements)
DO $$
DECLARE agent uuid; sess uuid;
BEGIN
    SELECT id INTO agent FROM users WHERE email = 'agent1@bankservices.test';
    sess := fn_open_cash_session(agent, '{"DZD": 1000000, "EUR": 10000, "USD": 10000}'::jsonb);
    PERFORM fn_cash_deposit(agent, gen_random_uuid(),
        (SELECT a.id FROM accounts a JOIN customers c ON c.id=a.customer_id WHERE c.customer_number='C-0001' AND a.currency='DZD'), 500000, sess, 'seed deposit');
    PERFORM fn_cash_deposit(agent, gen_random_uuid(),
        (SELECT a.id FROM accounts a JOIN customers c ON c.id=a.customer_id WHERE c.customer_number='C-0001' AND a.currency='EUR'), 2000, sess, 'seed deposit');
    PERFORM fn_cash_deposit(agent, gen_random_uuid(),
        (SELECT a.id FROM accounts a JOIN customers c ON c.id=a.customer_id WHERE c.customer_number='C-0001' AND a.currency='USD'), 1500, sess, 'seed deposit');
    PERFORM fn_cash_deposit(agent, gen_random_uuid(),
        (SELECT a.id FROM accounts a JOIN customers c ON c.id=a.customer_id WHERE c.customer_number='C-0002' AND a.currency='DZD'), 100000, sess, 'seed deposit');
END $$;
