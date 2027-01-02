---
number: 35
title: Testing
core: "You write tests so that you are not afraid to change the code. Test what the code does, not how it does it."
ideas:
- "Many fast unit tests. Some integration tests. Very few end-to-end tests."
- "**Fake** what is not yours (other people's APIs). But use a **real database**, with Testcontainers, not H2."
- "A **contract test** tells you when two services do not understand each other any more."
- "Coverage shows you what has **no** test. It does not tell you that the rest is right."
quiz:
- q: "Why not use H2 in place of PostgreSQL in tests?"
  a: "H2 is different: other SQL, other locks, other isolation. The test is green on H2, and production still breaks."
- q: "How do a mock and a stub differ?"
  a: "A stub just gives an answer that you prepared. A mock also checks that it was called in the right way."
- q: "What bugs does @Transactional on a test hide?"
  a: "The test rolls back and never commits. So you do not see errors that come at the commit, AFTER_COMMIT listeners do not run, and lazy loading works although it would fail in real life."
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

### 35.2 Five kinds of fake objects

| Kind | What it is | Example |
| --- | --- | --- |
| **Dummy** | You need it only to fill a parameter | `null` or an empty object |
| **Stub** | Always gives the same answer | `when(repo.find(1)).thenReturn(user)` |
| **Mock** | Checks: **was it called?** | `verify(email).send(...)` |
| **Fake** | Simple, but it really works | A repository in memory, H2 |
| **Spy** | The real object, and you can see who calls it |  |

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

- **Two people want the last seat.** Start N threads together (`ExecutorService` + `CountDownLatch`) and check that **exactly 1 wins**.
- **Count the queries** in a test, and you will see N+1 (section 10.2).

### 35.4 📊 Contract testing (microservice)

```
 Consumer (Booking) ───────────▶ defines the "contract": I call POST /payments {amount} and expect {id, status}
            │ publish contract
            ▼
 Provider (Payment) ──▶ CI replays the contract against the real code: if an API change breaks it ⇒ the build goes RED before deployment
 Tools: Pact, Spring Cloud Contract.             Replaces standing up the whole system for end-to-end tests.
```

### 35.5 Is it fast and strong enough?

| Kind | Purpose | Tools |
| --- | --- | --- |
| **Load test** | Can it take the expected load? | JMeter, Gatling, k6 |
| **Stress test** | Where does it break? |  |
| **Soak test** | Does it leak over a long run? | (with JFR, section 28) |
| **Chaos test** | Kill Redis/Kafka and see whether the fallback works | Chaos Monkey |

### 35.6 Updates and further notes

**Testcontainers is shorter with `@ServiceConnection`** (Spring Boot 3.1+). You do not need `@DynamicPropertySource` any more:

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

**`@MockBean` is now `@MockitoBean`** (Spring Framework 6.2). The old one was deprecated in Spring Boot 3.4 and removed in Spring Boot 4.

**A test for the real danger:** many threads want one seat. Let them all wait at a `CountDownLatch`, start them together, and check that exactly one gets it. For a booking system this is the most valuable test.
