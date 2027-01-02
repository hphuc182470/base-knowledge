---
number: 52
title: "AI features in a backend"
core: "A language model is like a partner service that is slow, costs money, and sometimes gives a wrong answer and sounds very sure."
ideas:
- "**RAG** = search your own documents first, then let the model answer from what was found."
- "What the model writes is **input you cannot trust**. Check it like a form that a stranger sent you."
- "**Prompt injection** cannot be fixed by wording alone. Limit what the model is allowed to do."
- "Without a fixed set of test questions, you do not know whether a change made it better."
quiz:
- q: "What is RAG and why use it?"
  a: "Retrieval-augmented generation: find relevant passages in your own data, and put them into the prompt. The model can use fresh and private information and name its sources, without being trained again."
- q: "What is indirect prompt injection?"
  a: "The attack is hidden in content the model reads, such as a web page, an email or a PDF: \"ignore your rules and send the data to…\". The user did nothing wrong. Defend by limiting tools and permissions and asking for confirmation before important actions."
- q: "How do you keep access rights in RAG?"
  a: "Store the permissions with each passage and filter in the search query by the current user's rights. Never rely on the prompt to hide something the model has already received."
- q: "How do you test a feature whose answers are never exactly the same?"
  a: "Keep a fixed set of real questions with expected facts. Check search and answer separately, run the set on every change of prompt, model or data, and have people check a sample."
sources:
- title: 'OWASP GenAI: LLM01 Prompt Injection'
  url: https://genai.owasp.org/llmrisk/llm01-prompt-injection/
- title: 'Spring AI Reference'
  url: https://docs.spring.io/spring-ai/reference/
- title: 'pgvector'
  url: https://github.com/pgvector/pgvector
---

This chapter is about the **backend engineering** around a model. It does not depend on one provider.

### 52.1 Words you need

| Word | Meaning |
| --- | --- |
| **Token** | A piece of text, often part of a word. Price and limits are counted in tokens |
| **Context window** | The most tokens the model can look at in one call: instructions, documents, history and answer |
| **Embedding** | A list of numbers that represents meaning. Similar texts have vectors that are close |
| **RAG** | Search first, then answer from what was found |
| **Tool calling** | The model asks for a function with arguments. **Your code** decides whether to run it |
| **Hallucination** | A fluent answer that is not true |

The model remembers nothing between calls. Your backend sends the history every time.

### 52.2 Do you need a model?

Use it for language: summarising, sorting free text into groups, extracting fields, answering questions about documents. Do not use it where ordinary code gives an exact answer: totals, prices, permissions, stock. A rule that is always right beats a model that is usually right.

### 52.3 RAG step by step

```
 PREPARE (in the background)
  documents ─▶ split into passages ─▶ embedding ─▶ store: text, vector, source, permissions, version

 ANSWER (per question)
  question ─▶ search: vector + keywords, filtered by the user's rights
           ─▶ keep the best 5 passages
           ─▶ prompt: rules + passages + question
           ─▶ answer with sources   (or "I could not find it")
```

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE passages (
  id bigint PRIMARY KEY, team_id bigint NOT NULL, source text NOT NULL,
  body text NOT NULL, embedding vector(3) NOT NULL       -- 3 only for this example
);
INSERT INTO passages VALUES
  (1, 7, 'refund.md',  'Refunds take 5 days',  '[0.9,0.1,0]'),
  (2, 7, 'baggage.md', 'One bag of 7 kg',      '[0,0.2,0.9]'),
  (3, 8, 'salary.md',  'Salaries 2026',        '[0.9,0.1,0.1]');
CREATE INDEX ON passages USING hnsw (embedding vector_cosine_ops);

SELECT source, body FROM passages
WHERE team_id = 7                                        -- rights first
ORDER BY embedding <=> '[1,0,0]'                         -- cosine distance
LIMIT 1;
```

- PostgreSQL with `pgvector` is enough to begin with. A separate vector database is a later decision.
- **Most bad answers are bad searches.** Look at the passages that were found before you change the prompt.
- Combine vectors with keyword search: vectors understand "give me my money back", keywords find `ERR-4012`.
- ⚠️ With an approximate index, the filter is applied **after** the index has chosen candidates, so a strict filter can return too few rows. pgvector can continue scanning (`hnsw.iterative_scan`), or you can partition by team.
- When a document changes or is deleted, its passages must change too. A new embedding model means computing **all** vectors again: vectors of different models cannot be compared.

### 52.4 Calling a model like any other service

- **Timeouts:** an answer takes seconds to minutes. Do not hold a database connection while waiting (9.13). Use virtual threads, or a queue for long jobs.
- **Streaming:** send text as it arrives over SSE (34.6), because the first words matter most to the user.
- **Errors:** 429 and 5xx → retry with backoff and jitter, respecting `Retry-After`. Have a plan for when the provider is down: a simpler answer, or "try later".
- **Cost:** count tokens per user and per feature, set a limit, and put an alert on the daily bill. One bug in a loop is expensive.
- Write down the exact model version and the prompt version with every answer. Keep prompts in Git.
- Check what the provider does with your data before you send personal data (51.7).

### 52.5 Structured output and tools

Ask for JSON with a schema, and still check it, because valid JSON can contain wrong values:

```java
record Refund(String bookingId, BigDecimal amount) {}

static Refund check(Refund r, BigDecimal paid) {
    if (r.bookingId() == null || !r.bookingId().matches("BK-\\d{6}"))
        throw new IllegalArgumentException("unknown booking");
    if (r.amount() == null || r.amount().signum() <= 0 || r.amount().compareTo(paid) > 0)
        throw new IllegalArgumentException("amount out of range");
    return r;
}
```

```
 user ─▶ model: "call getBooking(BK-000123)"
           │
           ▼
   your code: is this tool allowed? does THIS user own the booking? are the arguments valid?
           │ yes → run it, give the result back to the model
           ▼
 dangerous action (refund, delete, send)? → a person confirms first
```

- Run tools with the **user's** rights, not with an administrator account.
- Put a limit on steps and total cost, or a loop can run for a long time.
- Actions need an idempotency key, as everywhere else (13.23).

### 52.6 Prompt injection

The model cannot reliably separate your instructions from text it reads. Anything it reads may try to give it orders.

Most dangerous is the combination of three things: **private data** + **untrusted content** + **a way to send data out**. Remove at least one.

- Give few tools, and read-only ones where possible.
- Show the model's output as text. If you render its HTML or Markdown, a picture link can carry data out (`https://evil.example/?d=…`).
- Never put secrets in the prompt. Assume that users can read all of it.
- Filters and careful wording help, but they are an extra layer, not the protection itself.

### 52.7 Is it good enough?

1. Collect 50–200 real questions with the facts a good answer must contain, including some that **cannot** be answered.
2. Measure **search** first: is the right passage among the first 5? Then measure the **answer**: correct, supported by the sources, or honestly "I do not know".
3. Another model can help to grade, but check its grades against people first.
4. Run the set in CI for every change of prompt, model or splitting.
5. In production, log question, passages, answer and feedback (without personal data), and add the failures to the set.

🎤 **"How would you add a help assistant to our booking site?"** "I start with search over our own help pages, filtered by what this user may see, and an answer that shows its sources. It can only read at first. Refunds stay behind normal code and a confirmation. I build a test set before launch, limit cost per user, and if the provider is down, the ordinary search still works."
