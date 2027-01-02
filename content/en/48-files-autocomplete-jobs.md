---
number: 48
title: "File storage, autocomplete, job scheduler"
core: "Three short designs. People ask them often, and you will use their parts again in bigger ones."
ideas:
- "Files go **directly** from the client to object storage. Your API only gives permission and keeps the metadata."
- "Autocomplete only looks something up. The best answers for every beginning are ready before you type."
- "A job scheduler is a table, a lock with an expiry time, and workers that may die at any moment."
- "A worker that lost its lock must not be able to finish the job: check a **fencing token** when writing."
quiz:
- q: "Why use a presigned URL instead of uploading through your API?"
  a: "A 2 GB upload would hold your threads, memory and bandwidth. With a presigned URL the client sends the file straight to storage, for one object and a short time, and your API stays small."
- q: "Two workers took the same job because the first one paused. How do you protect the result?"
  a: "Each time a job is taken, its token increases. The result is written only if the token is still the same, so the old worker updates 0 rows."
- q: "How does autocomplete answer in under 100 ms?"
  a: "The top 10 for each prefix is computed in advance and read by key from memory. The client also waits about 200 ms after the last key press and caches answers."
sources:
- title: 'Amazon S3: presigned URLs'
  url: https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html
- title: 'Amazon S3: multipart upload limits'
  url: https://docs.aws.amazon.com/AmazonS3/latest/userguide/qfacts.html
- title: 'PostgreSQL: SELECT … FOR UPDATE SKIP LOCKED'
  url: https://www.postgresql.org/docs/current/sql-select.html
---

### 48.1 Uploading and serving files

```
 1. client ─▶ API       POST /files (name, size, type, hash)
              API       checks the quota, saves a PENDING row, returns a file id + presigned URLs
 2. client ═▶ S3        PUT the parts, several at once (the API is not involved)
 3. client ─▶ API       POST /files/{id}/complete
              API       joins the parts, checks size and hash
              worker    scans for viruses → READY
 4. client ─▶ API       GET /files/{id}: allowed to see it? → short-lived download link
    client ◀═ CDN ◀═ S3
```

| Question | Answer |
| --- | --- |
| The network breaks at 80%? | Large files go in parts (5 MiB to 5 GiB each on S3, at most 10,000). Send only the missing ones |
| The client never calls "complete"? | A job deletes `PENDING` rows after a day, and a storage rule removes unfinished parts |
| Two users upload the same file? | Store it once under its SHA-256 and count references. ⚠️ Do not tell a user "this file already exists": that reveals what others have |
| Someone uploads `invoice.pdf.exe`? | Do not trust the name or type from the client. Check the content, use your own object names, and serve files from a **separate domain** |
| Old versions? | Every version is a new object. The metadata table points to the current one |

**Syncing folders between devices** (like Dropbox): cut files into blocks of about 4 MB and hash each block. Only changed blocks are sent. Every change gets an increasing number per user, and devices ask "what changed after number N?", the same idea as chat (46.4). If two people edit offline, keep both files and mark one as a conflicting copy.

### 48.2 Autocomplete

**Requirements:** suggestions while typing, under 100 ms, the 10 most popular, updated within hours.

```
 WRITE PATH (slow, in the background)
  search logs ─▶ Kafka ─▶ count per hour ─▶ clean and filter ─▶ top 10 for each prefix ─▶ store
 READ PATH (fast)
  "ha n" ─▶ CDN / browser cache ─▶ Suggest service ─▶ Redis  sug:han → [hanoi, hanoi hotel, …]
```

- Why not `LIKE 'han%' ORDER BY popularity`? For a short prefix it must read and sort a huge number of rows, on every key press.
- A **trie** is the classic structure: each node is one letter and stores its own top 10, so reading does not walk the whole branch. A key–value table of "prefix → top 10" is the same idea and easier to split across machines.
- Only keep prefixes of up to about 20 characters, and only searches that appeared more than a few times.
- Normalise both sides: lowercase, no accents, so that "Café" and "cafe" give the same result.
- Trending words: mix the long-term count with the last hour.
- Filter insults and personal data **before** storing. People type private things into search boxes.
- For typing mistakes or search in the middle of a word, use Elasticsearch (41.5).

### 48.3 Distributed job scheduler

**Requirements:** run a job at a given time, survive a worker that dies, retry, never lose a job.

```sql
CREATE TABLE jobs (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  run_at       timestamptz NOT NULL,
  status       text NOT NULL DEFAULT 'WAITING',
  attempts     int  NOT NULL DEFAULT 0,
  locked_until timestamptz,
  token        bigint NOT NULL DEFAULT 0,
  payload      jsonb NOT NULL
);
CREATE INDEX jobs_due ON jobs (run_at) WHERE status IN ('WAITING', 'RUNNING');
INSERT INTO jobs (run_at, payload) VALUES (now(), '{"send": "ticket-10"}');

-- a worker takes up to 10 jobs; other workers skip the rows it has locked
UPDATE jobs SET status = 'RUNNING', attempts = attempts + 1, token = token + 1,
                locked_until = now() + interval '5 minutes'
WHERE id IN (
  SELECT id FROM jobs
  WHERE (status = 'WAITING' AND run_at <= now())
     OR (status = 'RUNNING' AND locked_until < now())     -- its worker died
  ORDER BY run_at
  LIMIT 10
  FOR UPDATE SKIP LOCKED
)
RETURNING id, token, payload;

-- finishing: only the worker that still owns the job may write
UPDATE jobs SET status = 'DONE' WHERE id = 1 AND token = 1 AND status = 'RUNNING';
```

```
 time      worker 1                          worker 2
 09:00     takes job 1 (token 1)
 09:01     long pause
 09:05     lock expires                      takes job 1 (token 2)
 09:06                                       DONE ✔
 09:07     finishes: token 1 ≠ 2 → 0 rows
```

- The job may still **run twice**. The token protects this table, not the outside world, so a call to a payment partner needs its own idempotency key (13.23).
- After an error: back to `WAITING` with `run_at = now() + backoff`. After N attempts: `FAILED`, and alert somebody.
- A long job renews `locked_until` while it works.
- One PostgreSQL table handles a lot: thousands of jobs per second with batches. Beyond that, split by `hash(id)`, or put due jobs into Kafka or SQS and keep the table for the future ones.
- Repeating jobs: store the cron text, and insert the next run in the **same transaction** that finishes this one.
- Many jobs at exactly 00:00? Spread them by a random few minutes.

🎤 **"Why not just `@Scheduled`?"** "It lives in the memory of one process: a restart loses the work, and three instances run it three times. A table survives restarts, shows what is waiting, and `SKIP LOCKED` shares the work between instances."
