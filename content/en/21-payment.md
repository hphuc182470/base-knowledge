---
number: 21
title: Payment System
part: E
core: "In payments, being right matters more than being fast: every unit of money must be traceable, and every command must take effect only once."
ideas:
- "An **idempotency key** on every command that creates a payment, from the client all the way to the gateway."
- "The **double-entry ledger** is append-only: total debits equal total credits; mistakes are fixed with reversing entries."
- "A timeout is **not** a failure. Keep it `PENDING` and ask again."
- "Daily **reconciliation** with the gateway is the last safety net, not an option."
quiz:
- q: "Why not store money as double?"
  a: "0.1 + 0.2 is not exactly 0.3 in binary floating point. Use BIGINT in the smallest unit, or DECIMAL."
- q: "For a refund, do you edit the old entry?"
  a: "No. Add two reversing entries. History must stay intact for audits."
- q: "When do you write to the ledger?"
  a: "When the gateway confirms success, in the same transaction that changes the payment's status."
- q: "If the gateway tokenises cards, are you free of PCI-DSS?"
  a: "No. Your scope is much smaller, but you still have to complete the appropriate self-assessment."
sources:
- title: 'Stripe: Idempotent requests'
  url: https://docs.stripe.com/api/idempotent_requests
- title: 'Stripe: Webhooks'
  url: https://docs.stripe.com/webhooks
- title: PCI Security Standards Council
  url: https://www.pcisecuritystandards.org/
---

### 21.1 Different non-functional needs

- **Absolutely strong consistency:** money never disappears and never doubles.
- **Effect exactly once** (effectively-once): a request may arrive many times, but the money moves once, thanks to idempotency.
- **An immutable audit trail:** every change can be traced.
- **Compliance:** **PCI-DSS** (the card security standard), usually with a **reduced scope** through gateway **tokenization** (you never touch real card numbers; you still complete the appropriate SAQ self-assessment).

### 21.2 Estimate & API

- **5M transactions/day ≈ 58 TPS**, peak ×10 ≈ **580 TPS**. Many writes, few reads → the focus is **correctness**, no ES needed.
- **API:**
  - `POST /payments`: `Idempotency-Key` is **required**; body `{sourceAccountId, destAccountId, amount, currency}`
  - `GET /payments/{id}`
  - `POST /payments/{id}/refund`: its own key

### 21.3 Bad → Good: Double-Entry Ledger

**❌ Bad:** `accounts(balance)` + 2 `UPDATE`s. No audit trail, hard to reconcile, and a wrong edit leaves no trace.

**✅ Good: a double-entry ledger:**

```sql
ledger_entries(id, transaction_id, account_id, entry_type DEBIT/CREDIT, amount, currency, created_at)
```

- Each transaction has **≥ 2 rows** (DEBIT & CREDIT) that **sum to 0**.
- **INSERT only**, no UPDATE/DELETE (immutable).
- **A customer account's balance = `SUM(CREDIT) − SUM(DEBIT)`** (to the system, customers' money is a **liability**, so CREDIT increases it; asset accounts are the opposite). It can be cached, but **the ledger is the source of truth**.
- **Total DEBIT ≠ CREDIT = there is a bug.**

🧪 **An transfers 100 to Binh (transaction T1):**

| id | transaction_id | account | type | amount |
| --- | --- | --- | --- | --- |
| 1 | T1 | An | DEBIT | 100 |
| 2 | T1 | Binh | CREDIT | 100 |

A refund = **add** 2 reversing rows (T2), **do not edit** the old ones.

- **Amount** is a **`BIGINT` in the currency's smallest unit** (USD: cents; **VND and JPY have no fractional part**, so store the amount directly), always with a `currency` column, ❌ never FLOAT/DOUBLE (rounding errors). 🧪 `0.1 + 0.2 = 0.30000000000000004` in double.

### 21.4 State machine, idempotency, architecture

**State machine:**

```
PENDING → PROCESSING → SUCCEEDED | FAILED
SUCCEEDED → REFUND_PENDING → REFUNDED
```

Write to `payment_status_history`; **no skipping states** (e.g. not from `FAILED` straight to `REFUNDED`).

**Idempotency:** `idempotency_key UNIQUE` in the DB. ⚠️ **Check-then-insert still races** (2 requests both check "not there" and both insert) → rely on the UNIQUE constraint so that one fails.

**Architecture:** Payment Service + **Ledger DB** (ACID for each DEBIT/CREDIT pair) + an idempotency table + publishing `PaymentSucceeded` to Kafka; Gateway ↔ **HMAC webhook**.

**Reconciliation:** an **end-of-day** job compares the ledger with the gateway's **settlement report**.

- **Only detect & alert** (discrepancy report), ❌ **never fix automatically** (real money, a person must approve).

### 21.5 📊 The double-entry ledger

```
 An transfers 100 to Binh (transaction T1)              Refund (transaction T2): old rows are NOT edited
 ┌────┬─────┬─────────┬────────┬───────────┐          ┌────┬─────┬───────────┬────────┬────────┐
 │ id │ txn │ account │ type   │ amount    │          │ id │ txn │ account   │ type   │ amount │
 ├────┼─────┼─────────┼────────┼───────────┤          ├────┼─────┼───────────┼────────┼────────┤
 │ 1  │ T1  │ An      │ DEBIT  │ 100       │          │ 3  │ T2  │ Binh      │ DEBIT  │ 100    │
 │ 2  │ T1  │ Binh    │ CREDIT │ 100       │          │ 4  │ T2  │ An        │ CREDIT │ 100    │
 └────┴─────┴─────────┴────────┴───────────┘          └────┴─────┴───────────┴────────┴────────┘
 Each txn: total DEBIT = total CREDIT.  Balance = Σ CREDIT − Σ DEBIT.  INSERT only, no UPDATE/DELETE.
```

### 21.6 📊 The payment state machine

```
 PENDING ──▶ PROCESSING ───▶ SUCCEEDED ──▶ REFUND_PENDING ──▶ REFUNDED
                  │
                  └───────▶ FAILED
 No skipping states (e.g. FAILED → REFUNDED). Each status change writes 1 row to payment_status_history.
```

### 21.7 📊 Sequence: a safe payment with idempotency

```
 Client     Payment API                                                    Gateway       Kafka
   │ POST /payments (Idempotency-Key=K)                                      │             │
   │──────────▶│ INSERT idempotency(K)                                       │             │
   │           │    duplicate key? ─▶ return the OLD RESULT (do not process again)         │
   │           │ BEGIN                                                       │             │
   │           │   INSERT payment(PENDING)                                   │             │
   │           │ COMMIT   (no ledger yet: money has not moved)               │             │
   │           │──────────── call the payment gateway ──────────────────────▶│             │
   │           │◀─────────── result / webhook ───────────────────────────────│             │
   │           │ BEGIN                                                       │             │
   │           │   UPDATE SUCCEEDED + INSERT ledger DEBIT/CREDIT + outbox    │             │
   │           │ COMMIT                                                      │             │
   │           │ outbox ──▶ publish "PaymentSucceeded" ───────────────────────────────────▶│
   │◀──────────│ 200/202 + paymentId                                         │             │
```

### 21.8 📊 End-of-day reconciliation

```
   Our ledger ─────────┐
                       ├─▶ Reconciliation job: compare each transaction by id/amount/status
   Settlement report ──┘              │
   from the Gateway                   ├─ match ──────────────────────────────▶ OK
                                      └─ mismatch (missing/extra/wrong amount) ─▶ REPORT + alert
 ❌ do NOT fix automatically (real money): a person/process approves and handles it.
```

### 21.9 Going further: payment concepts to know

- **Authorization vs Capture:** *authorize* = **hold** the amount on the card; *capture* = **take** the money for real (hotels/airlines often authorise first and capture later).
- **Chargeback:** the customer disputes with their card issuer → the money is pulled back; keep **evidence** (`price_locked`, logs, webhooks).
- **Tokenization:** the gateway returns a token instead of the card number → your system **never touches card data** (smaller PCI-DSS scope).
- **Double-spend:** the same money spent twice because of a race → prevent it with `idempotency_key UNIQUE` + locks/constraints in the DB.

### 21.10 Updates and further notes

**Verifying webhooks properly**

1. Verify the **signature** on the **raw body** of the request, before parsing JSON.
2. Check the timestamp to block replays.
3. Store the event (the event ID is the unique key) and return `2xx` at once; process it later through a queue.
4. Do not rely on arrival order. Stripe retries for up to **3 days** and does not promise ordering.

**Money and data types.** Do not use `double`. The number of decimals depends on the currency: USD 2, VND and JPY 0, KWD 3. When splitting money, assign the remainder explicitly to one side so the total always matches.
