---
number: 47
title: "News feed"
core: "Do you work when somebody posts, or when somebody reads? Real systems do both. It depends on how many followers the author has."
ideas:
- "**Push (fan-out on write)**: put the post into every follower's feed. Reading is fast. But it is expensive when the author has many followers."
- "**Pull (fan-out on read)**: save the post once. Posting is cheap, reading is slow."
- "Do both: push for normal people, pull for stars, and put the two together when somebody reads."
- "The feed stores only **post ids**. Content is loaded afterwards, so edits and deletes just work."
quiz:
- q: "What goes wrong with fan-out on write for an author with 50 million followers?"
  a: "One post means 50 million writes. Queues fill up, other people's posts arrive late, and much of the work is for users who never open the app."
- q: "Why does the feed store ids rather than full posts?"
  a: "It is small, and an edit or a delete happens in one place. When reading, load the posts by id from a cache and drop the ones that are gone or hidden."
- q: "Why is page-number pagination wrong for a feed?"
  a: "New posts push everything down, so page 2 repeats items from page 1. Use a cursor: give me posts older than this one."
sources:
- title: 'Designing Data-Intensive Applications'
  url: https://dataintensive.net/
- title: 'Redis sorted sets'
  url: https://redis.io/docs/latest/develop/data-types/sorted-sets/
---

### 47.1 Clarify and estimate

**Ask:** sorted by time or ranked? How many people can one user follow? How fresh must the feed be? Images and video?

```
readers        300M/day × 10 opens = 3 billion/day  ≈ 35,000 reads/s
posts          50M/day                              ≈ 580 posts/s
average        200 followers → 580 × 200            ≈ 116,000 feed inserts/s
celebrity      1 post × 50M followers               = 50M inserts for ONE post
```

Reads are 60 times more common than posts, so prepare the feed in advance. The last line shows where that plan breaks.

### 47.2 Two basic ways

```
FAN-OUT ON WRITE (push)                        FAN-OUT ON READ (pull)
 An posts ─▶ worker ─▶ feed of follower 1       An posts ─▶ saved in An's own list
                   ├─▶ feed of follower 2
                   └─▶ feed of follower 3       Chi opens the app ─▶ read the lists of everyone
 Chi opens the app ─▶ read her ready feed                            she follows ─▶ merge ─▶ sort
```

| | Push | Pull |
| --- | --- | --- |
| Reading | Very fast, one lookup | Slow when following many people |
| Posting | Cost grows with followers | Cheap |
| Users who never return | Wasted work | No cost |
| Freshness | Delayed by the queue | Immediate |

### 47.3 The usual answer: hybrid

- Authors below a limit (for example 100,000 followers): **push**.
- Celebrities: **do not push**. When someone reads, get the newest posts of the few celebrities they follow (kept in a cache) and merge them into the ready feed.
- Skip users who have not been active for a month. Build their feed with pull when they come back.

### 47.4 Design

```
 POST /posts ─▶ Post service ─▶ posts DB + outbox ─▶ Kafka "post-created"
                                                          │
                                       Fan-out workers ◀──┘  read followers in batches
                                          │
                                          ▼
                     Redis sorted set feed:{user}   score = time, member = postId, keep newest 800

 GET /feed?cursor ─▶ Feed service
      1. ids from feed:{user}
      2. + ids of celebrities they follow
      3. load posts and authors by id from the cache (one batch, not N calls)
      4. remove deleted, blocked and hidden posts
      5. rank, return 20 posts + the next cursor
```

- The **database is the truth**. The Redis feed can be rebuilt with pull, so losing it costs time, not data.
- Fan-out jobs may run twice. `ZADD` with the same post id changes nothing, so the job is idempotent.
- Cursor = (time, post id) of the last item, because two posts can have the same time (12.16).
- **Delete and block** are checked while reading (step 4). Chasing 50 million copies would be slower and less reliable.

### 47.5 Likes and counters

One popular post can receive thousands of likes per second, and they all update the **same row**.

- Store who liked what in a table with the primary key `(post_id, user_id)`. That stops double likes.
- Collect the count in Redis or a stream, and write the total to the database every few seconds.
- If one counter is still too hot, split it into 16 counters and add them up when reading.
- Showing 10,412 instead of 10,415 is fine. Say that in the interview: it is a choice, not a bug.

### 47.6 Ranking

Start with time order. If ranking is required: collect about 500 candidates → remove what must not be shown → give each a score (freshness, closeness to the author, predicted interest) → mix authors so that one person does not fill the screen. Keep the time-ordered list as a fallback for when the scoring service is slow.

### 47.7 What if…

| Question | Answer |
| --- | --- |
| A user follows someone new? | Merge that person's latest posts into the feed in the background |
| A user just posted but does not see it? | Add their own post on the client, or read their own list directly |
| The queue is 10 minutes behind? | Feeds still work, only less fresh. Alert on lag (13.18), add workers, lower the push limit |
| Images and video? | In object storage behind a CDN. The feed carries only the link (48.1) |

🎤 **"Push or pull?"** "Push for ordinary authors, because reads are far more common. Pull for the few with millions of followers, because one post would create millions of writes. I merge both when reading, and I keep only ids, so a delete takes effect at once."
