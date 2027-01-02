---
number: 46
title: "Chat and notification system"
core: "Sending a message is easy. The hard parts: the right order, no doubles, and people who are offline."
ideas:
- "Save the message **first**, then deliver it. Delivery can be repeated; a lost message cannot."
- "The server gives each conversation its own increasing number (`seq`). Order and catching up both use it."
- "Read status is **one number per member**, not one row per message."
- "Notifications need a queue per channel, user preferences, and protection against duplicates."
quiz:
- q: "How does a phone catch up after being offline?"
  a: "It remembers the last `seq` of each conversation and asks for everything after it. The same request also repairs gaps when a live message was missed."
- q: "How do you stop a message from appearing twice when the client retries?"
  a: "The client creates an id for the message. The server has a unique constraint on (sender, client id) and returns the existing message when it sees the id again."
- q: "How does a message reach a user who is connected to another server?"
  a: "A shared registry (Redis) says which gateway server holds the user's connection. The message goes to that server through pub/sub or a queue, and the server writes it to the WebSocket."
- q: "Why not order messages by the phone's clock?"
  a: "Phone clocks are wrong and can be changed. Show the time to people, but order by the number the server gave."
sources:
- title: 'RFC 6455: The WebSocket Protocol'
  url: https://www.rfc-editor.org/rfc/rfc6455
- title: 'Redis Pub/Sub'
  url: https://redis.io/docs/latest/develop/pubsub/
- title: 'Firebase Cloud Messaging'
  url: https://firebase.google.com/docs/cloud-messaging
---

### 46.1 Clarify and estimate

**Ask:** one-to-one only, or groups (how large)? Is history kept forever? Several devices per user? Read receipts, files, end-to-end encryption?

**Assume:** 50 million users a day, 40 messages each, groups up to 500 people.

```
messages      50M × 40 = 2 billion/day  ≈ 23,000/s, peak × 3 ≈ 70,000/s
storage       2 billion × 200 bytes     ≈ 400 GB/day, before copies
connections   10M online at once, 100,000 per server → about 100 gateway servers
```

What this tells you: very many writes, always read by conversation and time, and millions of open connections. So store the messages by conversation (41.4), and let a separate part look after the connections.

### 46.2 Architecture

```
 phone A ══ WebSocket ══▶ Gateway 1 ──▶ Chat service ──▶ Message store (by conversation)
                                            │
                                            ├─▶ registry in Redis: user B → Gateway 7
 phone B ══ WebSocket ══▶ Gateway 7 ◀───────┤
                                            └─▶ user offline → queue → Push service → APNs / FCM
```

- The **gateway** only keeps connections. It holds no business logic, so you can deploy the chat service without cutting 100,000 connections.
- The client opens the WebSocket (34.6) after an ordinary login. Check the token when the connection opens, and close the connection when the session is revoked.
- When a gateway dies, 100,000 clients reconnect together. They must wait a random time first (jitter, 15.14).

### 46.3 Sending one message

```
 A                Gateway          Chat service                     B
 │ send(clientId=x1, "hi") ─────────▶│
 │                                   │ seq = next number of the conversation (121)
 │                                   │ save (conversation, 121, x1, "hi")
 │◀──────────── ack(x1, seq=121) ────│  ← only after saving   ✓ sent
 │                                   │──── deliver(121, "hi") ───────▶│
 │                                   │◀─── received(121) ─────────────│  ✓✓ delivered
```

- No ack? A sends again with the **same** `clientId`. A unique constraint means the message is stored once.
- `seq` comes from one place per conversation: an atomic `INCR` in Redis, or the one partition that owns the conversation. If Redis loses its newest data, the number could repeat, so the store must also refuse a duplicate `(conversation, seq)`.
- Gaps in `seq` are harmless. Repeated numbers are not.

### 46.4 Offline and several devices

Each device stores its last `seq` and asks on reconnect: `GET /conversations/42/messages?after=120&limit=100`. Live delivery is then only an **optimisation**: if it fails, this request still brings everything. If a device receives 123 after 121, it knows 122 is missing and asks for it.

### 46.5 Groups

- **Up to a few hundred people:** store the message once, and deliver it to each online member.
- **Very large channels:** do not push the content to everyone. Send "something new" and let clients load it when they open the channel.

### 46.6 Read receipts, unread count, presence

```sql
CREATE TABLE members (
  conversation_id bigint,
  user_id         bigint,
  last_read_seq   bigint NOT NULL DEFAULT 0,
  PRIMARY KEY (conversation_id, user_id)
);
-- never move backwards, even when requests arrive out of order
UPDATE members SET last_read_seq = GREATEST(last_read_seq, 121)
WHERE conversation_id = 42 AND user_id = 7;
```

- Unread = latest `seq` − `last_read_seq`. One row per member instead of one row per message per person. It is approximate if there are gaps or deleted messages, which is fine for a badge.
- **Presence:** the client sends a heartbeat every 30 seconds, and Redis keeps `online:7` with a TTL of 60–90 seconds. No heartbeat, and the key disappears by itself. Only tell people who are looking at that user.

### 46.7 Notification service

```
 services ─▶ topic "notifications" ─▶ Notification service
                                        │ 1. seen this event id before? → stop
                                        │ 2. does the user want it? quiet hours? language?
                                        │ 3. too many already? → group them
                                        ├─▶ push queue  ─▶ APNs / FCM
                                        ├─▶ email queue ─▶ email provider
                                        └─▶ SMS queue   ─▶ SMS provider (costs money)
```

- **One queue per channel**, so a slow SMS provider does not delay push (bulkhead, 15.15). Login codes go through a separate, faster lane than marketing.
- Retry with backoff, then a dead letter queue. Keep a second provider for login codes.
- Providers can still deliver twice: a timeout does not tell you whether it was sent. Aim for "rarely twice", and never put anything in a message that is harmful if repeated.
- When a push provider says a token is no longer valid, delete it.

### 46.8 What if…

| Question | Answer |
| --- | --- |
| Redis registry is lost? | Clients reconnect and register again. Messages are safe in the store |
| B is connected twice? | The registry holds a set of connections, not one. Deliver to all |
| A message must be deleted? | Keep the row, mark it deleted, and send a "deleted" event with its own `seq` |
| End-to-end encryption? | The server stores text it cannot read, so server-side search and content checks no longer work |
| Is WebSocket required? | Only when the client also sends a lot. For notifications alone, SSE is simpler (34.6) |

🎤 **Opening sentence:** "I save first and deliver second. Order comes from a number per conversation, and the same number lets a device catch up, so live delivery is allowed to fail."
