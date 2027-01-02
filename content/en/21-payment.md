---
number: 21
title: Payment System
core: "With money, right is more important than fast. You must be able to follow every coin, and every command may work only once."
ideas:
- "Every command that moves money carries an **idempotency key**, all the way from the client to the gateway."
- "In the **ledger** (the account book) you only add lines. What leaves one account arrives in another. A mistake is repaired with a new line in the other direction."
- "No answer does **not** mean \"failed\". Leave it `PENDING` and ask again."
- "**Compare your numbers with the gateway every day.** You cannot leave this out."
quiz:
- q: "Why not store money as double?"
  a: "In a double, 0.1 + 0.2 is not exactly 0.3. Use BIGINT with the smallest unit (cents), or DECIMAL."
- q: "For a refund, do you edit the old entry?"
  a: "No. Add two new lines in the other direction. The old ones must stay, so that you can always check what happened."
- q: "When do you write to the ledger?"
  a: "When the gateway says \"paid\", in the same transaction that changes the status."
- q: "If the gateway tokenises cards, are you free of PCI-DSS?"
  a: "No. You have much less to do, but you still have to fill in the right self-check form."
sources:
- title: 'Stripe: Idempotent requests'
  url: https://docs.stripe.com/api/idempotent_requests
- title: 'Stripe: Webhooks'
  url: https://docs.stripe.com/webhooks
- title: PCI Security Standards Council
  url: https://www.pcisecuritystandards.org/
---

### 21.1 What matters here

- **Always right:** money never disappears and is never there twice.
- **The effect of once:** a request may come many times, but the money moves once.
- **A history that nobody can change.** You can follow every step.
- **The rules for cards (PCI-DSS).** Let the gateway keep the card number and give you a **token**. Then there is much less to check. But you still fill in the self-check form (SAQ).

### 21.2 Estimate & API

- **5M payments a day ≈ 58 a second (TPS)**, at the busiest hour ×10 ≈ **580**. Many writes, few reads. So the work is in **being right**. You do not need ES.
- **API:**
  - `POST /payments`: `Idempotency-Key` is **required**; body `{sourceAccountId, destAccountId, amount, currency}`
  - `GET /payments/{id}`
  - `POST /payments/{id}/refund`: its own key

### 21.3 Bad → Good: Double-Entry Ledger

**❌ Bad:** a table `accounts(balance)` and 2 `UPDATE`s. Nobody can see later what happened, and a mistake leaves no trace.

**✅ Good: a ledger with two lines for each payment (double-entry):**

```sql
ledger_entries(id, transaction_id, account_id, entry_type DEBIT/CREDIT, amount, currency, created_at)
```

- Every payment has **at least 2 lines** (≥ 2): one DEBIT and one CREDIT. **Together they are 0.**
- **Only INSERT.** Never UPDATE, never DELETE.
- **The balance of a customer = `SUM(CREDIT) − SUM(DEBIT)`.** (For you, the customer's money is something you **owe**, so CREDIT makes it bigger. For your own things it is the other way round.) You may cache the balance, but **the ledger is right**.
- **All DEBITs and all CREDITs are not equal? Then there is a bug.**

🧪 **An transfers 100 to Binh (transaction T1):**

| id | transaction_id | account | type | amount |
| --- | --- | --- | --- | --- |
| 1 | T1 | An | DEBIT | 100 |
| 2 | T1 | Binh | CREDIT | 100 |

To give the money back, **add** 2 new lines in the other direction (T2). **Never change** the old ones.

- **The amount** is a **`BIGINT` in the smallest unit** of the currency. For USD that is cents. **VND and JPY have no cents**, so store the number itself. Always add the column `currency`. ❌ Never FLOAT or DOUBLE. 🧪 In a double, `0.1 + 0.2 = 0.30000000000000004`.

### 21.4 State machine, idempotency, architecture

**Which status can follow which:**

```
PENDING → PROCESSING → SUCCEEDED | FAILED
SUCCEEDED → REFUND_PENDING → REFUNDED
```

Write every change into `payment_status_history`. **You cannot jump** (for example from `FAILED` to `REFUNDED`).

**Once only:** `idempotency_key UNIQUE` in the DB. ⚠️ **"Look first, then insert" is not safe**: 2 requests both see "not there" and both insert. With UNIQUE, one of them fails, and that is what you want.

**The parts:** the Payment Service, the **Ledger DB** (both lines in one transaction), a table for the keys, and the event `PaymentSucceeded` to Kafka. The gateway calls us by **webhook with a signature (HMAC)**.

**Reconciliation:** every night a job compares our ledger with the gateway's own list (the **settlement report**).

- It only **finds and reports** differences. ❌ **It never repairs them by itself.** This is real money, so a person decides.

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

### 21.9 Going further: words you should know

- **Authorize and capture:** *authorize* = the money is **held** on the card. *Capture* = now it is really **taken**. Hotels and airlines often hold first and take later.
- **Chargeback:** the customer complains to the card company, and the money is taken back from you. Keep **proof** (`price_locked`, logs, webhooks).
- **Tokenization:** you get a token, not the card number. You **never touch the card data**, so there are fewer PCI-DSS rules for you.
- **Double-spend:** the same money is spent twice, because two requests ran together. `idempotency_key UNIQUE` and a lock or rule in the DB stop it.

### 21.10 Updates and further notes

**Checking a webhook the right way**

1. Check the **signature** on the **raw text**, before you read the JSON.
2. Check the time, so that nobody can send an old one again.
3. Save the event (its id is the unique key) and answer `2xx` at once. Do the work later, from a queue.
4. Do not trust the order. Stripe tries again for up to **3 days** and does not promise any order.

**How to store money.** Never `double`. How many digits come after the point? USD 2, VND and JPY 0, KWD 3. If you split an amount, decide who gets the last cent, so that the sum is always right.
