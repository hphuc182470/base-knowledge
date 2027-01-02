---
number: 43
title: "Java hằng ngày: tiền, thời gian, stream, file"
core: "Chuyện nhỏ gây ra nhiều bug trên production: làm tròn tiền, lẫn múi giờ, đọc cả file vào bộ nhớ."
ideas:
- "Tạo `BigDecimal` từ **chuỗi**, so sánh bằng `compareTo`, và luôn nói rõ cách làm tròn."
- "Việc đã xảy ra lúc nào: `Instant`. Một ngày trên lịch: `LocalDate`. Cuộc hẹn trong tương lai: giờ địa phương kèm múi giờ."
- "`Collectors.toMap` báo lỗi khi một key xuất hiện hai lần, trừ khi bạn nói phải làm gì với hai giá trị."
- "Với sealed interface và record, trình biên dịch kiểm tra bạn có quên trường hợp nào không."
quiz:
- q: "Vì sao `new BigDecimal(0.1)` là sai?"
  a: "`0.1` là `double`, mà double không giữ được đúng 0.1. Nên bạn nhận một đuôi số rất dài. Hãy viết `new BigDecimal(\"0.1\")` hoặc `BigDecimal.valueOf(0.1)`."
- q: "Vì sao `new BigDecimal(\"2.0\").equals(new BigDecimal(\"2.00\"))` trả về false?"
  a: "`equals` so cả scale (số chữ số thập phân). `compareTo` chỉ so giá trị và trả về 0."
- q: "Dùng `Instant`, `LocalDateTime` hay `ZonedDateTime`?"
  a: "`Instant` cho việc đã xảy ra. `ZonedDateTime` (hoặc giờ địa phương kèm tên múi giờ) cho lịch hẹn sắp tới ở một nơi. Riêng `LocalDateTime` không xác định được một thời điểm."
- q: "Đọc file 10 GB thế nào?"
  a: "Đọc từng dòng bằng `Files.lines` hoặc `BufferedReader` trong try-with-resources, ghi kết quả theo lô. Không bao giờ dùng `readAllLines`."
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

Mọi ví dụ ở đây đã được biên dịch và chạy thử trên Java 21.

### 43.1 Tiền: BigDecimal

```java
System.out.println(0.1 + 0.2);                                        // 0.30000000000000004
System.out.println(new BigDecimal("0.1").add(new BigDecimal("0.2"))); // 0.3

BigDecimal price = new BigDecimal("100000");
BigDecimal each  = price.divide(new BigDecimal("3"), 0, RoundingMode.DOWN);   // 33333
BigDecimal rest  = price.subtract(each.multiply(new BigDecimal("3")));        // 1, đưa cho một người
```

- `divide` mà không ghi cách làm tròn sẽ ném `ArithmeticException` khi phép chia không dứt (100000 / 3).
- So sánh bằng `compareTo`: `2.0` và `2.00` bằng nhau về giá trị nhưng `equals` nói khác. Điều này cũng ảnh hưởng khi làm key trong `HashMap`.
- **Chia nhỏ** một số tiền: làm tròn xuống, rồi phân phát phần dư. Các phần cộng lại phải đúng bằng số ban đầu.
- `RoundingMode.HALF_EVEN` (làm tròn kiểu ngân hàng) làm tròn lên và xuống ngang nhau, nên tổng nhiều giao dịch vẫn đúng. Dùng kiểu nào là luật nghiệp vụ: hãy hỏi.
- Gói số tiền và loại tiền vào một kiểu: `record Money(BigDecimal amount, Currency currency)`. VND không có số lẻ, USD có 2, KWD có 3: `Currency.getDefaultFractionDigits()` biết điều này.

### 43.2 Số nguyên: tràn số và cache của Integer

```java
int a = 2_000_000_000;
System.out.println(a + a);                       // -294967296, không báo lỗi
System.out.println(Math.addExact(1, 2));         // 3, tràn số thì ném ArithmeticException

Integer x = 127, y = 127, p = 128, q = 128;
System.out.println((x == y) + " " + (p == q));   // true false
```

`==` trên `Integer` so sánh tham chiếu. Giá trị từ -128 đến 127 lấy từ cache, nên lỗi chỉ lộ ra với số lớn hơn. Hãy dùng `equals`. Mở hộp một `Integer` bằng `null` sẽ ném `NullPointerException`.

### 43.3 Thời gian

| Kiểu | Trả lời câu hỏi | Ví dụ |
| --- | --- | --- |
| `Instant` | Xảy ra vào thời điểm nào? | giờ thanh toán, giờ ghi log |
| `LocalDate` | Ngày nào trên lịch? | ngày sinh, đêm khách sạn |
| `ZonedDateTime` | Đồng hồ ở một nơi chỉ mấy giờ? | giờ máy bay cất cánh |
| `Duration` / `Period` | Dài bao lâu, tính bằng giây / bằng ngày tháng? | timeout / gói thuê bao |

```java
ZoneId paris = ZoneId.of("Europe/Paris");
ZonedDateTime before = ZonedDateTime.of(2026, 3, 28, 12, 0, 0, 0, paris);
System.out.println(before.plusDays(1));                 // 2026-03-29T12:00+02:00[Europe/Paris]
System.out.println(before.plus(Duration.ofHours(24)));  // 2026-03-29T13:00+02:00[Europe/Paris]
```

Đêm đó đồng hồ được chỉnh, nên "giờ này ngày mai" và "24 tiếng sau" là hai kết quả khác nhau.

- Tiêm `Clock` vào và gọi `Instant.now(clock)` để test cố định được thời gian.
- Cuộc hẹn **sắp tới**: lưu giờ địa phương và tên múi giờ. Các nước có thể đổi luật giờ, `Instant` tính hôm nay đến lúc đó có thể sai.
- `DateTimeFormatter` là immutable, dùng chung thoải mái. `SimpleDateFormat` cũ không thread-safe.
- Đo khoảng thời gian bằng `System.nanoTime()`. `currentTimeMillis()` có thể nhảy khi đồng hồ được chỉnh lại.

### 43.4 Những đoạn Stream hay dùng thật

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

- `toMap` không có tham số thứ ba sẽ ném `IllegalStateException` khi trùng key, và không nhận giá trị `null`.
- `stream.toList()` trả về list không sửa được.
- Đừng sửa biến bên ngoài trong `map` hay `filter`. Đừng dùng `parallelStream()` cho I/O: nó dùng chung một pool với cả JVM (4.3).
- Vòng `for` bình thường vẫn tốt khi nó dễ đọc hơn.

### 43.5 Optional

- Dùng làm **kiểu trả về** để nói "có thể không có gì". Không dùng cho field, tham số hay collection (trả về list rỗng).
- `orElse(load())` **luôn** gọi `load()`. `orElseGet(() -> load())` chỉ gọi khi cần.
- Ưu tiên `map`, `filter`, `orElseThrow` thay cho `isPresent()` + `get()`.

### 43.6 File và văn bản

```java
Path file = Files.createTempFile("orders", ".csv");
Files.writeString(file, "id,total\n1,100\n2,250\n");

try (Stream<String> lines = Files.lines(file)) {           // mỗi lần một dòng
    int sum = lines.skip(1).mapToInt(l -> Integer.parseInt(l.split(",")[1])).sum();
    System.out.println(sum);                                       // 350
}
```

- `Files.lines` giữ file mở: luôn dùng try-with-resources.
- Từ Java 18, charset mặc định là **UTF-8** trên mọi hệ điều hành (JEP 400). Bản cũ hơn thì tự truyền `StandardCharsets.UTF_8`.
- CSV thật có dấu phẩy và xuống dòng bên trong dấu nháy, nên dùng thư viện thay cho `split`.
- Không ghép đường dẫn từ dữ liệu người dùng mà không kiểm tra: `../../etc/passwd`. Gọi `normalize()` rồi kiểm tra kết quả vẫn nằm trong thư mục của bạn.

### 43.7 Mô hình hoá bằng sealed type và record

```java
sealed interface PaymentResult permits Paid, Declined, Unknown {}
record Paid(String transactionId) implements PaymentResult {}
record Declined(String reason) implements PaymentResult {}
record Unknown() implements PaymentResult {}

static String next(PaymentResult r) {
    return switch (r) {
        case Paid p              -> "xác nhận " + p.transactionId();
        case Declined(var why)   -> "nhả ghế: " + why;
        case Unknown u           -> "hỏi cổng thanh toán trước khi thử lại";
    };
}
```

Không có `default`. Ai đó thêm kết quả thứ tư thì `switch` này **không biên dịch được nữa**, và trình biên dịch chỉ ra mọi chỗ phải sửa. Với `enum` kèm các field lúc có lúc `null`, bạn chỉ phát hiện ra khi đã lên production.

### 43.8 Annotation và reflection

Annotation chỉ là một cái **nhãn**. Phải có thứ gì đó đọc nó: compiler (`@Override`), công cụ lúc build (Lombok, MapStruct), hoặc code lúc chạy (Spring).

```java
@Retention(RetentionPolicy.RUNTIME) @Target(ElementType.METHOD)
@interface Audited { String value(); }

static class Transfers { @Audited("TRANSFER") public void send() {} }

static String auditName() throws Exception {
    Method m = Transfers.class.getMethod("send");
    return m.getAnnotation(Audited.class).value();     // TRANSFER
}
```

⚠️ Không có `RetentionPolicy.RUNTIME` thì lúc app chạy annotation đã mất, và `getAnnotation` trả về `null`. Reflection còn che lỗi khỏi trình biên dịch, và native image của GraalVM phải được khai báo trước. Framework cần reflection. Code nghiệp vụ gần như không bao giờ cần.

🎤 **"Bạn lưu tiền thế nào?"** "Trong Java là `BigDecimal`, trong database là `numeric`, luôn đi kèm loại tiền. Em tạo từ chuỗi, chỉ làm tròn ở những điểm đã định với cách làm tròn ghi rõ, và khi chia tiền thì đảm bảo các phần cộng lại đúng bằng số gốc. Không bao giờ dùng `double`."
