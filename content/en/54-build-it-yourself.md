---
number: 54
title: "Build it yourself: a seat booking service"
part: H
core: "Reading gives you words. Building one small system, and breaking it on purpose, gives you answers of your own."
ideas:
- "Eight steps. Each ends with something you can **see**: a failing request, a test, a chart."
- "First make the bug happen, then fix it. That is the story you will tell."
- "Keep a diary: what you expected, what happened, why."
quiz:
- q: "How do you prove that your service does not oversell?"
  a: "Send hundreds of requests for one seat at the same moment, then count in the database: exactly one booking. Run it many times, and also against two instances of the service."
- q: "How do you test that no event is lost?"
  a: "Kill the process between the database commit and the send. Start it again, and compare the number of bookings with the number of different events on the topic."
sources:
- title: 'Testcontainers for Java'
  url: https://java.testcontainers.org/
- title: 'Apache Kafka Docker image'
  url: https://hub.docker.com/r/apache/kafka
- title: 'PostgreSQL Docker image'
  url: https://hub.docker.com/_/postgres
- title: 'k6 documentation'
  url: https://grafana.com/docs/k6/latest/
---

You need Java 21 or later, Docker, and about 20 hours. Put it on GitHub: it is the best attachment to a CV.

### 54.1 Everything you need on one computer

```yaml
services:
  db:
    image: postgres:18
    environment: { POSTGRES_PASSWORD: local, POSTGRES_DB: booking }
    ports: ["5432:5432"]
    volumes: ["db:/var/lib/postgresql"]
  redis:
    image: redis:8
    ports: ["6379:6379"]
  kafka:
    image: apache/kafka:4.4.0
    ports: ["9092:9092"]
volumes:
  db: {}
```

`docker compose up -d` starts it, and `docker compose down -v` deletes everything, data included. ⚠️ From version 18, the PostgreSQL image keeps its data under `/var/lib/postgresql`, not `/var/lib/postgresql/data`.

Create the project at start.spring.io with Web, Data JPA, PostgreSQL, Flyway, Validation, Actuator, Kafka, Redis and Testcontainers.

### 54.2 The eight steps

| Step | Build | You are done when | Read |
| --- | --- | --- | --- |
| 1 | `POST /bookings`, one table, Flyway | A booking is saved, and bad input gets a clear 400 | 42.1, 40.11 |
| 2 | **Make it oversell**: read, check, write | 200 parallel requests give more than one owner | 7.11, 15.4c |
| 3 | Fix it three ways: conditional `UPDATE`, `@Version`, `FOR UPDATE` | The test passes, and you have measured all three | 10.3 |
| 4 | `Idempotency-Key` | The same request sent 10 times gives one booking and the same answer | 13.23 |
| 5 | Hold a seat for 10 minutes, release it by a job | Two instances run, and each seat is released once | 42.5, 48.3 |
| 6 | Outbox + Kafka + a consumer that sends "email" | `kill -9` at any moment loses nothing | 15.22 |
| 7 | A fake payment service that is slow and fails at random | The booking API stays fast while it is down | 15.5, 42.3 |
| 8 | Metrics, load test, a dashboard | You can say what breaks first, and at how many requests per second | 49 |

### 54.3 The test that matters most (steps 2 and 3)

```java
static int winners(int people, Callable<Boolean> book) throws Exception {
    var start = new CountDownLatch(1);
    var won = new AtomicInteger();
    try (var pool = Executors.newVirtualThreadPerTaskExecutor()) {
        for (int i = 0; i < people; i++) {
            pool.submit(() -> {
                start.await();                       // everybody waits at the line
                if (book.call()) won.incrementAndGet();
                return null;
            });
        }
        start.countDown();                           // go
    }                                                // close() waits for all of them
    return won.get();
}
```

Call it with a real HTTP request, and expect `winners(200, …) == 1`. Then look at the database too: the answer to the client and the saved row must agree.

💡 A test for a race can pass by luck. Run it 50 times, and make sure it **fails** with the code of step 2. A test you have never seen fail proves little.

### 54.4 Break it on purpose

| Do this | What should happen |
| --- | --- |
| `docker compose stop redis` during a load test | Slower or limited, but no wrong booking (15.5) |
| `docker compose pause db` for 20 seconds | Fast errors, not hanging requests; recovers by itself |
| Stop Kafka for 5 minutes | Bookings continue, the outbox grows and then empties |
| Put a broken message on the topic | It goes to the dead letter topic, the rest continues (13.24) |
| Start the consumer twice with the same group | Partitions are shared, nobody gets two emails |
| Set the pool to 2 connections | You see the queue in the metrics (49.7) |

Write down each result in the README. "I stopped Kafka for five minutes and here is the chart" is stronger than any list of technologies.

### 54.5 Tell it in an interview

"I built a small booking service to understand races. My first version sold one seat eleven times under 200 parallel requests. I compared three fixes; the conditional update was the simplest and the fastest in my test. Then I killed the process between the commit and the send, and lost an event, and that is why I added an outbox."

Use **your** numbers. And say what is missing: no real payment, one machine, no real traffic. Knowing the limits is a good sign.

### 54.6 What to build next

- Move the search to Elasticsearch and keep it in sync (41.5).
- Deploy it on a small Kubernetes cluster (`kind`) with probes and a rolling update without errors (33).
- Add a second service and make the payment a real Saga, with compensation (15.4).
- Add login with Keycloak (32.1).
