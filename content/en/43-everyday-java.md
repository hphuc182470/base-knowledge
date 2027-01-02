---
number: 43
title: "Everyday Java: money, time, streams, files"
core: "Small things cause many bugs in production: rounding money, mixing up time zones, reading a whole file into memory."
ideas:
- "Create `BigDecimal` from a **string**, compare it with `compareTo`, and always say how to round."
- "Something happened at a moment: `Instant`. A day in the calendar: `LocalDate`. A meeting in the future: local time plus the time zone."
- "`Collectors.toMap` throws an error when a key comes twice, unless you say what to do with the two values."
- "With a sealed interface and records, the compiler checks that you did not forget a case."
quiz:
- q: "Why is `new BigDecimal(0.1)` wrong?"
  a: "`0.1` is a `double`, and a double cannot hold 0.1 exactly. So you get a long tail of digits. Write `new BigDecimal(\"0.1\")` or `BigDecimal.valueOf(0.1)`."
- q: "Why does `new BigDecimal(\"2.0\").equals(new BigDecimal(\"2.00\"))` return false?"
  a: "`equals` also compares the scale (number of decimals). `compareTo` compares only the value and returns 0."
- q: "`Instant`, `LocalDateTime` or `ZonedDateTime`?"
  a: "`Instant` for something that happened. `ZonedDateTime` (or local time plus a zone name) for a future appointment in a place. `LocalDateTime` alone does not identify a moment."
- q: "How do you read a 10 GB file?"
  a: "Line by line with `Files.lines` or a `BufferedReader` in try-with-resources, and write results in batches. Never `readAllLines`."
sources:
- title: 'Java 25 API: BigDecimal'
  url: https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/math/BigDecimal.html
- title: 'Java 25 API: java.time'
  url: https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/time/package-summary.html
- title: 'Java 25 API: Collectors'
  url: https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/stream/Collectors.html
- title: 'JEP 400: UTF-8 by Default'
  url: https://openjdk.org/jeps/400
---

Every example here was compiled and run on Java 21.

### 43.1 Money: BigDecimal

```java
System.out.println(0.1 + 0.2);                                        // 0.30000000000000004
System.out.println(new BigDecimal("0.1").add(new BigDecimal("0.2"))); // 0.3

BigDecimal price = new BigDecimal("100000");
BigDecimal each  = price.divide(new BigDecimal("3"), 0, RoundingMode.DOWN);   // 33333
BigDecimal rest  = price.subtract(each.multiply(new BigDecimal("3")));        // 1, give it to one person
```

- `divide` without a rounding mode throws `ArithmeticException` when the result never ends (100000 / 3).
- Compare with `compareTo`: `2.0` and `2.00` are equal in value but not with `equals`. That also matters for keys in a `HashMap`.
- **Splitting** an amount: round down, then hand out what is left. The parts must add up to the original.
- `RoundingMode.HALF_EVEN` (banker's rounding) rounds up as often as down, so the sum of many payments stays right. Which way is correct is a rule of the business: ask.
- Keep the amount and the currency in one type: `record Money(BigDecimal amount, Currency currency)`. VND has no decimals, USD has 2, KWD has 3: `Currency.getDefaultFractionDigits()` knows.

### 43.2 Whole numbers: overflow and the Integer cache

```java
int a = 2_000_000_000;
System.out.println(a + a);                       // -294967296, no error
System.out.println(Math.addExact(1, 2));         // 3, throws ArithmeticException on overflow

Integer x = 127, y = 127, p = 128, q = 128;
System.out.println((x == y) + " " + (p == q));   // true false
```

`==` on `Integer` compares references. Values from -128 to 127 come from a cache, so the bug appears only with bigger numbers. Use `equals`. Unboxing a `null` `Integer` throws `NullPointerException`.

### 43.3 Time

| Type | Answers | Example |
| --- | --- | --- |
| `Instant` | At what moment did it happen? | payment time, log time |
| `LocalDate` | Which day on the calendar? | birthday, hotel night |
| `ZonedDateTime` | What does the clock show in a place? | flight departure |
| `Duration` / `Period` | How long, in seconds / in days and months? | timeout / subscription |

```java
ZoneId paris = ZoneId.of("Europe/Paris");
ZonedDateTime before = ZonedDateTime.of(2026, 3, 28, 12, 0, 0, 0, paris);
System.out.println(before.plusDays(1));                 // 2026-03-29T12:00+02:00[Europe/Paris]
System.out.println(before.plus(Duration.ofHours(24)));  // 2026-03-29T13:00+02:00[Europe/Paris]
```

The clocks change that night, so "the same time tomorrow" and "24 hours later" are different.

- Inject a `Clock` and call `Instant.now(clock)`, so tests can fix the time.
- A **future** meeting: store the local time and the zone name. Countries change their rules, and an `Instant` computed today may be wrong by then.
- `DateTimeFormatter` is immutable and safe to share. The old `SimpleDateFormat` is not thread-safe.
- Measure elapsed time with `System.nanoTime()`. `currentTimeMillis()` can jump when the clock is corrected.

### 43.4 Streams you really use

```java
record Order(String customer, String status, BigDecimal total) {}
List<Order> orders = List.of(
    new Order("An", "PAID", new BigDecimal("100")),
    new Order("An", "PAID", new BigDecimal("250")),
    new Order("Binh", "CANCELLED", new BigDecimal("300")));

Map<String, BigDecimal> revenue = orders.stream()
    .filter(o -> o.status().equals("PAID"))
    .collect(Collectors.groupingBy(Order::customer, TreeMap::new,
             Collectors.reducing(BigDecimal.ZERO, Order::total, BigDecimal::add)));
System.out.println(revenue);                                                   // {An=350}

Map<String, Order> biggest = orders.stream()
    .collect(Collectors.toMap(Order::customer, o -> o,
             BinaryOperator.maxBy(Comparator.comparing(Order::total))));
System.out.println(biggest.get("An").total());                                 // 250

Map<Boolean, Long> paid = orders.stream()
    .collect(Collectors.partitioningBy(o -> o.status().equals("PAID"), Collectors.counting()));
System.out.println(paid);                                                      // {false=1, true=2}
```

- `toMap` without the third argument throws `IllegalStateException` on a duplicate key, and it does not accept `null` values.
- `stream.toList()` returns an unmodifiable list.
- Do not change outside variables in `map` or `filter`. Do not use `parallelStream()` for I/O: it shares one pool with the whole JVM (4.3).
- A plain `for` loop is fine when it is easier to read.

### 43.5 Optional

- Use it as a **return type** that says "there may be nothing". Not for fields, parameters or collections (return an empty list).
- `orElse(load())` **always** calls `load()`. `orElseGet(() -> load())` calls it only when needed.
- Prefer `map`, `filter` and `orElseThrow` to `isPresent()` + `get()`.

### 43.6 Files and text

```java
Path file = Files.createTempFile("orders", ".csv");
Files.writeString(file, "id,total\n1,100\n2,250\n");

try (Stream<String> lines = Files.lines(file)) {           // one line at a time
    int sum = lines.skip(1).mapToInt(l -> Integer.parseInt(l.split(",")[1])).sum();
    System.out.println(sum);                                       // 350
}
```

- `Files.lines` holds the file open: always use try-with-resources.
- Since Java 18 the default charset is **UTF-8** on every system (JEP 400). On older versions, pass `StandardCharsets.UTF_8` yourself.
- Real CSV has commas and line breaks inside quotes, so use a library instead of `split`.
- Never build a path from user input without checking: `../../etc/passwd`. Call `normalize()` and check that the result is still inside your folder.

### 43.7 Modelling with sealed types and records

```java
sealed interface PaymentResult permits Paid, Declined, Unknown {}
record Paid(String transactionId) implements PaymentResult {}
record Declined(String reason) implements PaymentResult {}
record Unknown() implements PaymentResult {}

static String next(PaymentResult r) {
    return switch (r) {
        case Paid p              -> "confirm " + p.transactionId();
        case Declined(var why)   -> "release the seat: " + why;
        case Unknown u           -> "ask the gateway before retrying";
    };
}
```

There is no `default`. If somebody adds a fourth result, this `switch` **stops compiling**, and the compiler shows you every place to change. With an `enum` and fields that are sometimes `null`, you would find out in production.

### 43.8 Annotations and reflection

An annotation is only a **label**. Something must read it: the compiler (`@Override`), a tool at build time (Lombok, MapStruct), or code at run time (Spring).

```java
@Retention(RetentionPolicy.RUNTIME) @Target(ElementType.METHOD)
@interface Audited { String value(); }

static class Transfers { @Audited("TRANSFER") public void send() {} }

static String auditName() throws Exception {
    Method m = Transfers.class.getMethod("send");
    return m.getAnnotation(Audited.class).value();     // TRANSFER
}
```

⚠️ Without `RetentionPolicy.RUNTIME`, the annotation is gone when the app runs, and `getAnnotation` returns `null`. Reflection also hides mistakes from the compiler, and a GraalVM native image must be told about it. Frameworks need reflection. Your business code almost never does.

🎤 **"How do you store money?"** "As `BigDecimal` in Java and `numeric` in the database, together with the currency. I create it from strings, round only at defined points with an explicit mode, and when I split an amount I make sure the parts add up. Never `double`."
