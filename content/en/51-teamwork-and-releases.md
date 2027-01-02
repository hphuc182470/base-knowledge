---
number: 51
title: "Teamwork: Git, builds, releases, incidents, personal data"
core: "Make small changes, release them often, and always have a way back. Almost every good habit helps with one of these three."
ideas:
- "Putting code on the server (**deploy**) and showing a feature to users (**release**) are two different things. A feature flag stands between them."
- "In an incident: reduce the damage first, find the cause later."
- "Do not rebase commits that other people already use."
- "Every table with tenant data needs a tenant filter that nobody can forget."
quiz:
- q: "Merge or rebase?"
  a: "Rebase your own local branch to keep history straight. Never rebase commits that others have built on, because it replaces them with new ones. To bring a finished branch into main, follow the team's rule (often squash and merge)."
- q: "A bad commit is already on main and deployed. What do you do?"
  a: "`git revert` creates a new commit that undoes it, without rewriting shared history. Roll back the deploy or switch off the flag first if users are affected."
- q: "What belongs in a good postmortem?"
  a: "A timeline, the effect on users, why it happened, why it was not noticed earlier, and a few actions with an owner and a date. It looks for weaknesses in the system, not for a guilty person."
- q: "How do you stop one tenant from seeing another tenant's data?"
  a: "Take the tenant from the verified token, never from the request. Add the filter in one central place, and use PostgreSQL row-level security as the second guard. Write a test that tries to read across tenants."
sources:
- title: 'Pro Git: Rebasing'
  url: https://git-scm.com/book/en/v2/Git-Branching-Rebasing
- title: 'Maven: Dependency Mechanism'
  url: https://maven.apache.org/guides/introduction/introduction-to-dependency-mechanism.html
- title: 'Google SRE Book: Postmortem Culture'
  url: https://sre.google/sre-book/postmortem-culture/
- title: 'PostgreSQL: Row Security Policies'
  url: https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- title: 'GDPR, Article 17: Right to erasure'
  url: https://gdpr-info.eu/art-17-gdpr/
---

### 51.1 Git you need every day

```
merge                                   rebase
 main   A──B──────M                      main   A──B
            \    /                                  \
 feature     C──D                        feature     C'──D'     (new commits, new ids)
```

| Situation | Command |
| --- | --- |
| Update my branch with main | `git fetch`, then `git rebase origin/main` (only if nobody else uses my branch) |
| Push after a rebase | `git push --force-with-lease` (refuses if someone else has pushed) |
| Undo a commit that is already shared | `git revert <commit>` |
| "I lost my commits!" | `git reflog`, then `git switch -c rescue <id>` |
| Which commit broke it? | `git bisect start`, mark `good` and `bad`: about 10 steps for 1,000 commits |
| Save half-finished work | `git stash -u`, later `git stash pop` |

⚠️ A password in a commit stays in history even after you delete the file. Change the password first, then clean the history.

### 51.2 Branches and pull requests

- **Trunk-based:** short branches (one or two days), merged to `main` often, unfinished work hidden behind a flag. This fits continuous delivery.
- **Long-lived branches** (Git Flow) fit software with several supported versions. For a web service they mostly delay the pain of merging.

**A good pull request** does one thing, is small (a few hundred lines), and says *why*, how it was tested, and how to undo it.

**A good review** looks in this order: Is it correct (errors, concurrency, edge cases)? Is it safe (permissions, input, data)? Can it be tested and undone? Is it clear? Leave formatting to a tool. Say what you would do instead, and mark small wishes as optional.

### 51.3 Maven and Gradle

- **Two versions of the same library:** Maven takes the **nearest** in the tree (the first one if equally near), even if it is older. Gradle takes the **highest**. That is where a sudden `NoSuchMethodError` comes from.
- Look at it: `mvn dependency:tree` or `./gradlew dependencyInsight --dependency jackson-databind`.
- Fix the versions in one place: a **BOM** (`spring-boot-dependencies`) in `dependencyManagement`.
- Commit the wrapper (`mvnw`, `gradlew`), so everybody builds with the same version.
- Scopes: `compile`, `provided` (the server has it), `runtime` (JDBC driver), `test`.

### 51.4 Pipeline

```
push ─▶ compile + unit tests ─▶ integration tests ─▶ scan libraries ─▶ build ONE image ─▶ deploy to test
        (under 10 minutes)      (Testcontainers)      and secrets         (tag = commit)        │
 production ◀── canary 5% → 50% → 100% ◀── approval or automatic checks ◀── smoke tests ◀───────┘
```

- Build the image **once** and move the same image through every environment. Only the configuration changes.
- A test that sometimes fails teaches people to ignore red builds. Fix it or remove it from the gate the same day.
- Rolling back must be one step, and tried before you need it. The database must therefore accept the previous version (40.11).

### 51.5 Feature flags

```java
if (flags.isOn("new-pricing", userId)) return newPricing.quote(trip);
return oldPricing.quote(trip);
```

- Turn it on for the team, then 1%, 10%, 100%. Turn it off in seconds without a deploy.
- Choose users by a **hash of the user id**, so the same person always sees the same version.
- Give every flag an owner and an end date. Old flags double the number of paths to test.

### 51.6 When production breaks

1. **Say it:** open a channel, name one person who coordinates.
2. **Reduce the damage:** roll back, switch off the flag, add capacity, block the bad client.
3. **Inform** users and support regularly, even if the news is "still working on it".
4. **Find the cause** when users are fine again. Save evidence first: thread dump, heap dump, logs (28.3).
5. **Write a postmortem** within a few days, without blame. "A person made a mistake" is never the last answer: ask why the system allowed it.

Numbers people use to describe delivery: how often you deploy, how long from commit to production, how many deploys cause a failure, and how long recovery takes (**DORA metrics**).

### 51.7 Personal data

- Collect less. Data you do not have cannot leak.
- Know **where** personal data is: tables, logs, backups, Kafka topics, analytics, search indexes.
- Encrypt in transit and at rest. Encrypt very sensitive fields in the application too, with keys in a KMS. Mask data in logs and test environments.
- A user may ask to be **deleted** (in Europe GDPR Article 17, with exceptions such as invoices that the law requires you to keep). A Kafka topic cannot delete one message in the middle: publish a tombstone on a compacted topic, or encrypt per user and delete the key.
- Many countries have their own law, Vietnam included. Ask the legal team which rules apply; do not guess.

### 51.8 Several customers in one system (multi-tenancy)

| | Shared tables + `tenant_id` | A schema per tenant | A database per tenant |
| --- | --- | --- | --- |
| Cost | Lowest | Medium | Highest |
| Isolation | Weakest: one forgotten filter leaks data | Medium | Strongest |
| Migrations | Once | Once per tenant | Once per tenant |
| Good for | Many small customers | Dozens to hundreds | Few large customers, strict rules |

With shared tables, let PostgreSQL enforce the filter too:

```sql
CREATE TABLE bookings (id bigint PRIMARY KEY, tenant_id bigint NOT NULL, seat text NOT NULL);
ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE bookings FORCE ROW LEVEL SECURITY;              -- also for the table owner
CREATE POLICY only_my_tenant ON bookings
  USING (tenant_id = current_setting('app.tenant_id')::bigint);

-- at the start of every transaction, from the verified token:
BEGIN;
SELECT set_config('app.tenant_id', '7', true);              -- true = only for this transaction
SELECT * FROM bookings;                                     -- only rows of tenant 7
COMMIT;
```

⚠️ Superusers and roles with `BYPASSRLS` skip these rules, so the application must use an ordinary role. If nobody set the tenant, this query fails or returns nothing, which is the safe direction. Use the transaction-only setting: with a connection pool, a session setting would stay for the **next** user.

Also put the tenant in cache keys, file paths, Kafka messages and rate limits. One large customer must not slow down the others (noisy neighbour, 15.1).
