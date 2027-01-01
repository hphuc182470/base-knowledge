---
number: 42
title: "Spring in production"
part: B
core: "The code is the easy half. The other half is validation, clear errors, timeouts, caches that expire, and jobs that do not run twice."
ideas:
- "Every call to another system needs a connect timeout **and** a read timeout."
- "One `@RestControllerAdvice` turns exceptions into the same error format for the whole API."
- "`@Cacheable` and `@Scheduled` have traps that only show when you run more than one instance."
- "With virtual threads, ordinary blocking code is enough for most services. WebFlux is for streaming and backpressure."
quiz:
- q: "In which order does Spring Boot read configuration?"
  a: "From weak to strong: `application.yml` inside the jar, the profile file, files outside the jar, environment variables, Java system properties, command line arguments. The later one wins."
- q: "An app with 3 instances sends the same report three times. Why, and how do you fix it?"
  a: "`@Scheduled` runs in every instance. Use a shared lock (ShedLock), a Kubernetes CronJob, or a job table with `FOR UPDATE SKIP LOCKED`. Also make the job idempotent, because a lock can expire."
- q: "Why must every outgoing call have a timeout?"
  a: "Without one, a slow partner holds your threads and connections until your own service stops answering. The failure spreads."
- q: "When is WebFlux worth it?"
  a: "When you stream data, need backpressure, or the whole path is already non-blocking. For ordinary request–response with a JDBC database, MVC with virtual threads is simpler and scales well."
sources:
- title: 'Spring Framework: Error Responses'
  url: https://docs.spring.io/spring-framework/reference/web/webmvc/mvc-ann-rest-exceptions.html
- title: 'Spring Boot: Externalized Configuration'
  url: https://docs.spring.io/spring-boot/reference/features/external-config.html
- title: 'Spring Boot: Task Execution and Scheduling'
  url: https://docs.spring.io/spring-boot/reference/features/task-execution-and-scheduling.html
- title: 'Spring Framework: Caching annotations'
  url: https://docs.spring.io/spring-framework/reference/integration/cache/annotations.html
- title: 'ShedLock'
  url: https://github.com/lukas-krecan/ShedLock
---

### 42.1 Validate at the door, answer with one error format

```java
public record CreateBooking(
        @NotNull Long flightId,
        @NotBlank @Size(max = 4) String seat,
        @NotNull @Positive BigDecimal amount) {}

@RestController
class BookingController {
    @PostMapping("/bookings")
    @ResponseStatus(HttpStatus.CREATED)
    CreateBooking create(@Valid @RequestBody CreateBooking req) {
        return req;
    }
}
```

```java
class SeatTakenException extends RuntimeException {
    SeatTakenException(String seat) { super("Seat " + seat + " is already held"); }
}

@RestControllerAdvice
class ApiErrors extends ResponseEntityExceptionHandler {       // handles Spring's own exceptions

    @ExceptionHandler(SeatTakenException.class)
    ProblemDetail seatTaken(SeatTakenException e) {
        ProblemDetail p = ProblemDetail.forStatusAndDetail(HttpStatus.CONFLICT, e.getMessage());
        p.setTitle("Seat taken");
        p.setProperty("code", "SEAT_TAKEN");                   // clients check this, not the text
        return p;
    }

    @ExceptionHandler(Exception.class)
    ProblemDetail unexpected(Exception e) {
        logger.error("Unexpected error", e);                   // the details stay in the log
        return ProblemDetail.forStatusAndDetail(HttpStatus.INTERNAL_SERVER_ERROR, "Something went wrong");
    }
}
```

- Validation annotations check the **shape** of the input. Business rules ("the seat is free") belong in the service, and the last guard is a database constraint.
- For a nested object, put `@Valid` on the field too, or its content is not checked.
- Never send stack traces or SQL to the client.
- ⚠️ A handler for `Exception` also catches `AccessDeniedException` thrown by `@PreAuthorize`, so the client gets 500 instead of 403. Add a handler that rethrows it, and Spring Security will answer correctly.

### 42.2 Configuration and secrets

```
weaker ──────────────────────────────────────────────────────────────▶ stronger
application.yml → application-prod.yml → file outside the jar → env variable → -Dkey → --key=value
```

`BOOKING_HOLD_MINUTES=15` in the environment sets `booking.hold-minutes`.

```java
@Validated
@ConfigurationProperties("booking")
public record BookingProperties(
        @Positive int holdMinutes,
        @NotNull Duration paymentTimeout) {}
```

- Settings in one typed object are checked **at startup**. A wrong value stops the deploy instead of failing at 2 a.m.
- Do not put secrets in Git, not even in a "private" repository. Take them from Vault, AWS Secrets Manager or Kubernetes Secrets (32.5).
- Use profiles for **environments** (`prod`, `test`), not for business features.

### 42.3 Calling another service

```java
@Bean
RestClient paymentClient(RestClient.Builder builder) {
    var http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(1)).build();
    var factory = new JdkClientHttpRequestFactory(http);
    factory.setReadTimeout(Duration.ofSeconds(3));
    return builder.baseUrl("https://payment.internal").requestFactory(factory).build();
}
```

1. **Timeout** first. Set both connect and read.
2. **Retry** only errors that may pass, only for safe or idempotent calls, with backoff and jitter (15.14).
3. **Circuit breaker** when the other side is down for longer (15.13).
4. Add up the worst case: 3 attempts × 3 seconds = 9 seconds, which is longer than most gateways wait.
5. Never call it inside a database transaction: the connection is held the whole time (9.13).

### 42.4 `@Cacheable` and its traps

```java
@Cacheable(cacheNames = "airports", key = "#code", sync = true)
public Airport byCode(String code) { return repository.load(code); }

@CacheEvict(cacheNames = "airports", key = "#airport.code()")
public void update(Airport airport) { repository.save(airport); }
```

| Trap | What to do |
| --- | --- |
| A call inside the same class is not cached | Move the method to another bean (9.1) |
| The default in-memory map never expires and has no limit | Use Caffeine or Redis with a TTL and a maximum size |
| Every instance has its own local cache | Accept a short TTL, or use Redis |
| Returning a mutable object from a local cache | Another caller may change it. Return records |
| `@CacheEvict` runs before the transaction commits | Another request can put the old value back. Evict after the commit (9.13) |
| Many threads load the same key together | `sync = true` limits it to one **per instance** if the cache supports it (14.5) |

### 42.5 Scheduled jobs when there are several instances

`@Scheduled` runs in **every** instance, and by default all jobs share **one thread**, so a slow job delays the others (`spring.task.scheduling.pool.size`).

```java
@Scheduled(cron = "0 */5 * * * *", zone = "Asia/Ho_Chi_Minh")
@SchedulerLock(name = "releaseExpiredSeats", lockAtMostFor = "4m", lockAtLeastFor = "30s")
public void releaseExpiredSeats() {
    // UPDATE seat SET status = 'AVAILABLE' WHERE status = 'RESERVED' AND expires_at < now()
}
```

- ShedLock makes sure at most one instance runs the job at a time. The others **skip** the run, they do not wait.
- `lockAtMostFor` frees the lock if the machine dies. Make it longer than the job normally takes: if the job runs past it, a second copy may start. So the job must be **idempotent** anyway.
- Write down the time zone in `cron`.

### 42.6 Large batch jobs

Processing 5 million rows in one transaction holds locks, fills memory and starts again from zero after an error. Work in **chunks**:

```
read 1,000 rows (id > last id) → process → write → commit → remember the last id
       ▲                                                            │
       └────────────────── repeat until nothing is left ────────────┘
fails at row 3,200,500? → start again from the last committed chunk, not from 0
```

**Spring Batch** gives you this: reader, processor, writer, restart, skip and retry, with the state kept in tables. For one small job, a loop with keyset pagination (12.16) is enough.

### 42.7 MVC with virtual threads, or WebFlux?

| | MVC + virtual threads | WebFlux |
| --- | --- | --- |
| Code style | Ordinary, top to bottom | `Mono` / `Flux` chains |
| Waiting for I/O | A virtual thread waits, which is cheap | No thread waits |
| JDBC / JPA | Works | Blocks the event loop; needs R2DBC |
| Backpressure, streaming | Limited | Built in |
| Debugging | Normal stack traces | Harder |

⚠️ Never block inside WebFlux (`Thread.sleep`, JDBC, `.block()`): a few event-loop threads serve everybody, so one blocked thread stops many users. With virtual threads the limit moves to the **connection pool**, so still cap calls to weak partners (4.11).

### 42.8 Actuator

- `/actuator/health/liveness` and `/actuator/health/readiness` are for Kubernetes (33.4). Keep the database **out** of liveness.
- By default only `health` is exposed over HTTP. Open others by name (`management.endpoints.web.exposure.include=health,prometheus`), on a separate internal port.
- ⚠️ `env`, `heapdump` and `loggers` can leak secrets or change the running app. Never make them public.

### 42.9 Checklist before going live

- Timeouts on every outgoing call, and a limit on every pool and queue
- Health probes, graceful shutdown, memory limits set (1.7, 33.4)
- Logs in JSON with a `traceId`, without passwords, tokens or card numbers
- Metrics and at least one alert that users would feel (49.5)
- Migrations work with the old version too (40.11)
- A tested way to roll back
