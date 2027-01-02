---
number: 41
title: "NoSQL and search in practice"
core: "With SQL you store the data first, and later you can ask anything. With NoSQL you write down your questions first, and store the data so that it answers them."
ideas:
- "MongoDB: put things **inside** if you read them together and they stay small (embed). Keep only an **id** if the list grows for ever (reference)."
- "DynamoDB and Cassandra: the partition key decides on which machine the data is, and which questions are cheap."
- "Quorum: with `R + W > N`, a read always meets the newest write."
- "Elasticsearch is only a **copy** for searching. The real data is somewhere else."
quiz:
- q: "When do you embed and when do you reference in MongoDB?"
  a: "Embed: you read both together, and the list stays small (the lines of an order). Reference: the list grows for ever, or others use the child too. One document can be at most 16 MiB."
- q: "What is a hot partition and how do you fix it?"
  a: "Almost everybody uses the same partition key, for example today's date. One machine does all the work, and the others sleep. Take a key with many values, or add a number (`2026-01-01#7`) and read all the numbers."
- q: "With N = 3, why are R = 2 and W = 2 a common choice?"
  a: "2 + 2 > 3. So every read meets at least one copy that has the newest write. And it still works when one copy is down."
- q: "A document was just indexed but search does not find it. Is it a bug?"
  a: "Usually not. Elasticsearch shows new documents only after a refresh, normally every second."
sources:
- title: 'MongoDB: Data Modeling'
  url: https://www.mongodb.com/docs/manual/data-modeling/
- title: 'MongoDB: Limits and Thresholds'
  url: https://www.mongodb.com/docs/manual/reference/limits/
- title: 'DynamoDB: partition key design'
  url: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html
- title: 'Elasticsearch: Near real-time search'
  url: https://www.elastic.co/docs/manage-data/data-store/near-real-time-search
- title: 'Cassandra: Data modeling'
  url: https://cassandra.apache.org/doc/latest/cassandra/developing/data-modeling/
---

### 41.1 Do you need NoSQL?

Start with PostgreSQL or MySQL. One server with good indexes can do thousands of transactions a second, and `jsonb` is enough for a lot of "free" data. Move only **a part** of the data, and only when you can say why:

| Reason | Possible choice |
| --- | --- |
| Writes no longer fit on one server, access is always by key | DynamoDB, Cassandra |
| Documents with many shapes, read and written as a whole | MongoDB |
| Full-text search, typos, ranking, filters with counts | Elasticsearch / OpenSearch |
| Very fast temporary data, counters, rankings | Redis (chapter 14) |
| Questions about relations of relations | Neo4j, or a recursive CTE first |

### 41.2 MongoDB: embed or reference

```json
{
  "_id": "order-10",
  "customerId": "c-1",
  "status": "PAID",
  "lines": [
    { "sku": "SEAT-12A", "price": "150000", "qty": 1 }
  ],
  "customerName": "An"
}
```

- `lines` is **embedded**: always read with the order, and small.
- `customerId` is a **reference**: a customer has many orders, and changes on its own.
- `customerName` is **copied on purpose**. What should happen when the customer changes the name? For an invoice the old name is right.

**What to remember:**

- Writing **one** document is all or nothing, with everything inside it. Transactions over several documents exist, but they cost more. So build your documents so that you rarely need them.
- A document may not exceed **16 MiB**. An array that grows forever (comments, events) will reach it, and slows down long before.
- In which order do the fields go into an index? **ESR**: first **E**quality (`=`), then the **S**ort field, then **R**ange (`>`, `<`).
- For data you cannot lose, write with `w: "majority"`.

### 41.3 DynamoDB: design from the questions

List the questions first, then choose the **partition key (PK)** and **sort key (SK)**.

```
Question                              Key that answers it
get a customer                        PK = CUST#1          SK = PROFILE
orders of a customer, newest first    PK = CUST#1          SK begins_with ORDER#   (read backwards)
one order by its id                   GSI1: PK = ORDER#10

 PK        SK                    attributes
 CUST#1    PROFILE               name=An
 CUST#1    ORDER#2026-01-05#11   total=250  GSI1PK=ORDER#11
 CUST#1    ORDER#2026-01-01#10   total=100  GSI1PK=ORDER#10
```

- `Query` reads one partition and is cheap. `Scan` reads the whole table: fine for a one-off job, not for an API.
- Each partition serves up to **3,000 read units and 1,000 write units per second**, and an item is at most **400 KB**.
- A **GSI** is a copy with another key. It is updated afterwards, so reading it is always **eventually consistent**.
- Prevent overselling with a **condition** on the write, the same idea as the conditional `UPDATE` in section 15.4c:

```
UpdateItem  Key = { PK: "SEAT#A1", SK: "STATE" }
  UpdateExpression    SET holder = :saga, #s = :reserved
  ConditionExpression #s = :available          → fails with ConditionalCheckFailedException
```

### 41.4 Cassandra: one table per question

```sql
CREATE TABLE messages_by_conversation (
  conversation_id uuid,
  bucket          text,        -- month, e.g. 2026-01
  message_id      timeuuid,
  sender_id       uuid,
  body            text,
  PRIMARY KEY ((conversation_id, bucket), message_id)
) WITH CLUSTERING ORDER BY (message_id DESC);
```

- `(conversation_id, bucket)` is the **partition key**: it chooses the machines. `message_id` is the **clustering key**: it sorts inside the partition.
- `bucket` stops a busy conversation from growing one partition forever.
- There are no joins. If you have two questions, write the data into two tables.

**Quorum.** N copies, a write waits for W, a read asks R. `R + W > N` means the two groups share at least one copy.

| N = 3 | Meaning |
| --- | --- |
| W = 1, R = 1 | Fastest, may read old data |
| W = 2, R = 2 | The usual `QUORUM`; still works with one copy down |
| W = 3, R = 1 | Fast reads, but writes fail when one copy is down |

⚠️ This is not a transaction. If two people write at the same moment, **the last one wins**, and the other write is lost. And a delete only writes a mark (a **tombstone**). If you use a table as a queue, it fills up with tombstones and gets slow.

### 41.5 Elasticsearch: how search works

```
documents                          inverted index
 1: "Cheap flights to Hanoi"        cheap   → 1
 2: "Hanoi hotels"                  flight  → 1, 3
 3: "Flight to Da Nang"             hanoi   → 1, 2
                                    hotel   → 2
search "flights hanoi" → analyse to [flight, hanoi] → 1 matches both → highest score
```

- The document and the search text must go through the same **analyzer** (small letters, accents, word endings). If not, they do not match.
- `text` is for searching words, `keyword` is for exact filters, sorting and counting (15.7).
- New documents appear after a **refresh**, by default about one second. That is why it is called *near* real time.
- You cannot change the type of a field later. Make a new index, copy everything, and then move the **alias** to it. So your app should always use the alias, not the real name.
- Keep the real data in a database, and send changes through CDC or an outbox (15.17, 15.22). You must always be able to rebuild the index.

### 41.6 Common mistakes

| Mistake | What happens | Instead |
| --- | --- | --- |
| Taking NoSQL "because it scales" | You write joins and rules again in your own code | Say which query SQL cannot do |
| The date as partition key | All of today's writes go to one partition | A key with many values, plus the date |
| An array with no limit inside a document | Slow updates, then the 16 MiB limit | A collection of its own, or buckets |
| Reading Elasticsearch to decide on money or stock | Old data, wrong decision | Ask the primary database |

🎤 **"Why not MongoDB for booking?"** "A booking has rules over several rows: one seat, one owner, one payment that fits. SQL gives me constraints and transactions for that. I would use MongoDB for a product catalogue, where every product has other fields and I read it as a whole."
