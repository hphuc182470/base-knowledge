---
number: 35
title: Testing
core: "Tests exist so that you dare to change the code. Tests of behaviour last; tests of implementation break with every refactor."
ideas:
- "Many fast unit tests, just enough integration tests, very few end-to-end."
- "**Mock** what you do not control (external APIs), and use a **real DB** through Testcontainers instead of H2."
- "**Contract tests** keep two services from silently drifting apart."
- "Coverage shows what is **not** tested; it does not prove that the covered parts are right."
quiz:
- q: "Why not use H2 in place of PostgreSQL in tests?"
  a: "Its syntax, locking and isolation differ. Tests pass on H2 and production still fails."
- q: "How do a mock and a stub differ?"
  a: "A stub returns prepared data. A mock also verifies that it was called as expected."
- q: "What bugs does @Transactional on a test hide?"
  a: "The test rolls back, so it never commits: deferred constraint errors, AFTER_COMMIT listeners and lazy loading outside a transaction never show up."
sources:
- title: Testcontainers for Java
  url: https://java.testcontainers.org/
- title: 'Spring Boot: Testcontainers'
  url: https://docs.spring.io/spring-boot/reference/testing/testcontainers.html
- title: 'Martin Fowler: Practical Test Pyramid'
  url: https://martinfowler.com/articles/practical-test-pyramid.html
---

### 35.1 📊 The testing pyramid

```
            ╱╲        E2E / UI test       (few, slow, fragile, expensive)   ← a few dozen
           ╱  ╲
          ╱────╲      Integration test    (moderate; real DB/Kafka via Testcontainers)  ← hundreds
         ╱      ╲
        ╱────────╲    Unit test           (many, fast ~ms, isolated)         ← thousands
       ╱__________╲
 Many cheap tests at the bottom, few expensive ones at the top. Avoid the "inverted pyramid" (only E2E): slow and flaky.
```

### 35.2 Kinds of test double

| Kind | What it is | Example |
| --- | --- | --- |
| **Dummy** | Only fills a parameter | `null`/an empty object |
| **Stub** | Returns a fixed value | `when(repo.find(1)).thenReturn(user)` |
| **Mock** | Checks the **interaction** (was it called?) | `verify(email).send(...)` |
| **Fake** | A simple implementation that really works | H2/in-memory repository |
| **Spy** | A real object whose calls are tracked |  |

🧪 **A unit test with Mockito (constructor injection makes this easy):**

```java
@Test void placeOrder_savesAndCharges() {
    var repo = mock(OrderRepository.class); var gw = mock(PaymentGateway.class);
    when(gw.charge(any(), any())).thenReturn(PaymentResult.ok());
    new OrderService(repo, gw).place(new Order(100));
    verify(repo).save(any());               // check the interaction
}
```

### 35.3 📊 Integration tests with Testcontainers

```
 @SpringBootTest + Testcontainers
   ┌─ Test JVM ──────────────────┐        ┌── Docker (started automatically) ───┐
   │ The real Spring application │ ─────▶ │ REAL PostgreSQL / Redis / Kafka     │ ← like production, removed after the test
   └─────────────────────────────┘        └─────────────────────────────────────┘
 Catches SQL, migration and serialization errors that mocks/H2 miss. Slower than unit tests, so use just enough.
```

- Testing **concurrency** (2 requests for the last seat): run N threads in parallel with `ExecutorService` + `CountDownLatch`, and assert that **exactly 1 request succeeds**.
- Tests that **count queries** catch N+1 (see section 10.2).

### 35.4 📊 Contract testing (microservice)

```
 Consumer (Booking) ───────────▶ defines the "contract": I call POST /payments {amount} and expect {id, status}
            │ publish contract
            ▼
 Provider (Payment) ──▶ CI replays the contract against the real code: if an API change breaks it ⇒ the build goes RED before deployment
 Tools: Pact, Spring Cloud Contract.             Replaces standing up the whole system for end-to-end tests.
```

### 35.5 Non-functional tests

| Kind | Purpose | Tools |
| --- | --- | --- |
| **Load test** | Can it take the expected load? | JMeter, Gatling, k6 |
| **Stress test** | Where does it break? |  |
| **Soak test** | Does it leak over a long run? | (with JFR, section 28) |
| **Chaos test** | Kill Redis/Kafka and see whether the fallback works | Chaos Monkey |

### 35.6 Updates and further notes

**Shorter Testcontainers with `@ServiceConnection`** (Spring Boot 3.1+), with no need to declare `@DynamicPropertySource`:

```java
@SpringBootTest
@Testcontainers
class OrderRepositoryTest {
    @Container
    @ServiceConnection
    static PostgreSQLContainer db = new PostgreSQLContainer("postgres:18");
    // Testcontainers 2 (Spring Boot 4); 1.x wrote PostgreSQLContainer<?>
}
```

**`@MockBean` has been replaced** by `@MockitoBean` (Spring Framework 6.2). `@MockBean` was deprecated in Spring Boot 3.4 and removed in Spring Boot 4.

**A real concurrency test:** let many threads book one seat, have them wait for each other at a `CountDownLatch`, then check that exactly one person succeeds. It is the most valuable test for the booking problems.
