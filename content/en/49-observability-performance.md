---
number: 49
title: "Observability and performance"
core: "Metrics say that something is wrong, traces say where, logs say why. Measure before you tune."
ideas:
- "Averages hide pain. Look at **p95 and p99**."
- "Never use a user id or order id as a metric label."
- "Alert on what users feel (errors, slowness), not on CPU."
- "Little's Law: requests in progress = requests per second × time per request."
quiz:
- q: "Average latency is 80 ms, but users complain. How?"
  a: "The average hides the slowest requests. If p99 is 4 seconds, 1 request in 100 is slow, and a page that makes 30 calls has about a 26% chance of meeting at least one."
- q: "Why must you not average the p99 of five servers?"
  a: "Percentiles cannot be averaged. Add up the histogram buckets of all servers first, and then compute the percentile from the total."
- q: "500 requests per second, each taking 200 ms. How many run at the same time?"
  a: "500 × 0.2 = 100. That is the number of threads and, if they use the database the whole time, connections you would need."
- q: "What is an error budget burn rate of 14.4?"
  a: "Errors are 14.4 times more frequent than the SLO allows. At that speed, one hour uses 2% of a 30-day budget, which is a common limit for waking somebody up."
sources:
- title: 'Google SRE Book: Monitoring Distributed Systems'
  url: https://sre.google/sre-book/monitoring-distributed-systems/
- title: 'Google SRE Workbook: Alerting on SLOs'
  url: https://sre.google/workbook/alerting-on-slos/
- title: 'Prometheus: Histograms and summaries'
  url: https://prometheus.io/docs/practices/histograms/
- title: 'OpenTelemetry: Signals'
  url: https://opentelemetry.io/docs/concepts/signals/
- title: 'Micrometer: Timers'
  url: https://docs.micrometer.io/micrometer/reference/concepts/timers.html
---

### 49.1 Three signals, three questions

| Signal | Question | Cost | Example |
| --- | --- | --- | --- |
| **Metrics** | Is something wrong? Since when? | Low, independent of traffic | error rate 4% since 10:32 |
| **Traces** | Where is the time spent? | Medium, usually sampled | 1.8 s of 2 s is in Payment |
| **Logs** | Why, exactly? | High, grows with traffic | `card declined: code 51` |

Put the `traceId` in every log line, so you can go from an alert to a trace to the logs of the same request. OpenTelemetry (15.23) is the common way to send all three. **Profiles** (28) answer the next question: which line of code uses the CPU.

**Sampling:** keeping 1% of traces chosen at the start is cheap, but misses most errors. **Tail sampling** decides at the end, so it can keep every error and every slow request.

### 49.2 What to measure

- **For a service, four numbers:** how long it takes, how many requests come, how many fail, and how full it is (the four golden signals). RED (15.6) is the first three.
- **For a part of the machine** (CPU, disk, pool), **USE:** how busy is it (utilisation), is there a queue (saturation), are there errors?
- **For the business:** bookings per minute. This often finds problems that technical metrics miss: everything is "green", but nobody can pay.

Measure successful and failed requests separately. Fast failures make the average latency look better.

### 49.3 Percentiles and histograms

```
100 requests:  98 take 50 ms, 2 take 5,000 ms
 average  149 ms    ← nobody had this experience
 p50       50 ms
 p99    5,000 ms    ← the problem
```

A **histogram** counts requests in buckets (≤ 50 ms, ≤ 100 ms, ≤ 250 ms…). Buckets from many servers can be added, percentiles cannot:

```
histogram_quantile(0.99, sum by (le) (rate(http_server_requests_seconds_bucket[5m])))
```

The result is an estimate: it is only as exact as the bucket it falls into, so put a bucket edge at your target.

### 49.4 Your own metrics, and the label trap

```java
class BookingMetrics {
    private final Timer payment;
    private final MeterRegistry registry;

    BookingMetrics(MeterRegistry registry) {
        this.registry = registry;
        this.payment = Timer.builder("payment.call").publishPercentileHistogram().register(registry);
    }
    void paid(Runnable call)        { payment.record(call); }
    void rejected(String reason)    { registry.counter("booking.rejected", "reason", reason).increment(); }
}
```

⚠️ Each different combination of labels is a **new time series**. `reason` with 5 values is fine. `userId` with a million values makes a million series and can bring Prometheus down. Put ids in logs and traces. For the same reason use the route `/orders/{id}`, never the real path `/orders/8123`.

### 49.5 Alerts that deserve to wake someone

- Alert on **symptoms**: "3% of payments fail", not "CPU is 85%".
- Every alert needs an action and a link to instructions (a **runbook**). If there is nothing to do, it is a chart, not an alert.
- With an SLO (15.19), alert on how fast the error budget is used:

| Budget used | In | Burn rate | Do |
| --- | --- | --- | --- |
| 2% | 1 hour | 14.4 | Wake somebody |
| 5% | 6 hours | 6 | Wake somebody |
| 10% | 3 days | 1 | Open a ticket |

For an SLO of 99.9%, a burn rate of 14.4 means an error rate above 1.44%.

### 49.6 Logs that help

```json
{"time":"2026-01-05T09:12:44Z","level":"WARN","service":"booking","traceId":"4bf92f35","event":"seat_rejected","flightId":77,"seat":"12A","reason":"TAKEN"}
```

- One event per line, in JSON, with **fields** you can filter on, not values hidden in a sentence.
- `ERROR` = a person should look. `WARN` = unusual but handled. `INFO` = business events. Do not log **and** rethrow: the same error appears five times.
- Never log passwords, tokens, card numbers or whole request bodies.

### 49.7 Little's Law and pools

```
in progress  =  arriving per second  ×  seconds each one takes
   100       =        500            ×      0.2

the database becomes slower, 0.2 s → 1 s:
   500       =        500            ×      1       → a pool of 100 is full, a queue grows
```

This explains most outages: nothing changed in the traffic, **one dependency became slower**, and every pool in front of it filled up. The remedies are timeouts (42.3), limits, and rejecting early.

And it gets slow long before 100%. In a simple queue, when you are 80% busy, a request waits about 4 times as long as the work itself. At 90% it is about 9 times. So plan for 60–70%.

### 49.8 Load testing

1. Write down the goal: "300 bookings per second, p99 under 500 ms, errors under 0.1%".
2. Use realistic data: many different users and flights, an empty and a warm cache, a database of production size.
3. Kinds of test: **load** (the expected peak), **stress** (until it breaks: how does it fail?), **soak** (hours: leaks), **spike** (suddenly × 10).
4. Change one thing at a time, and find the first resource that is full.

⚠️ Many tools wait for an answer before sending the next request. When the server hangs, they stop asking, so the worst moments are hardly measured (**coordinated omission**). Use a constant arrival rate: in k6, `constant-arrival-rate`.

### 49.9 On the machine: first commands

| Question | Command | Look for |
| --- | --- | --- |
| Is the CPU busy, and with what? | `top`, then `top -H -p <pid>` | which thread |
| What does that thread do? | `printf '%x\n' <tid>`, find it as `nid` in `jcmd <pid> Thread.print` | the same stack three times in a row |
| Memory? Was the process killed? | `free -h`, `dmesg -T \| grep -i oom` | `Killed process` |
| Disk full or slow? | `df -h`, `df -i`, `iostat -x 1` | 100% used, high `await` |
| Connections? | `ss -s`, `ss -tnp state close-wait` | many `CLOSE-WAIT` = your code does not close connections |
| Is the other side reachable? | `curl -v --max-time 3 URL`, `dig host` | slow DNS, connect or TLS |
| GC? | `jstat -gcutil <pid> 1000` | old generation full, frequent Full GC (2.3) |

In Kubernetes start with `kubectl describe pod` (reason for the last restart), `kubectl logs --previous` and `kubectl top pod`. CPU limits cause **throttling**: the app is slow although the CPU looks free.

🎤 **"The API is suddenly slow. Talk me through it."** "First: who is affected, and since when? Was there a deploy? If yes, I roll back first and look for the cause later. Then I look at the golden signals, open a slow trace to find the slow part, and check that part: pool full, slow query, GC, a partner. I fix the symptom, then the cause, and then add the alert that would have told us earlier."
