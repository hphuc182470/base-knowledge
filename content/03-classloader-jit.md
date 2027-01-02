---
number: 3
title: ClassLoader & JIT
core: "ClassLoader tìm class và đưa vào JVM. JIT lấy phần code chạy nhiều nhất và biến nó thành mã máy chạy nhanh."
ideas:
- "**Parent delegation**: hỏi cha trước, cha không có mới tự nạp. Nhờ vậy không ai thay được class gốc của Java bằng class giả."
- "Với JVM, một class là **tên đầy đủ + loader đã nạp nó**. Cùng tên nhưng hai loader khác nhau là hai class khác nhau."
- "`ClassNotFoundException`: code đi tìm class theo tên mà không thấy. `NoClassDefFoundError`: lúc biên dịch có class đó, nhưng lúc chạy thì thiếu hoặc không khởi tạo được."
- "App Java **chậm trong những phút đầu**, vì JIT chưa biên dịch gì. Hãy làm nóng app trước khi đo tốc độ."
quiz:
- q: Vì sao không thể tự viết class java.lang.String để thay bản gốc?
  a: "Loader nào cũng hỏi cha trước, nên Bootstrap loader trả về String thật. JVM cũng không cho loader khác tạo class trong các package java.*."
- q: Khi nào static block của class chạy?
  a: "Ở bước Initialize, lần đầu bạn thật sự dùng class: tạo object, gọi hàm static, hoặc đọc field static không phải hằng số lúc biên dịch."
- q: Tomcat cho hai app dùng hai phiên bản thư viện khác nhau bằng cách nào?
  a: "Mỗi app có WebappClassLoader riêng, và loader này tìm trong WEB-INF trước rồi mới hỏi cha."
sources:
- title: Tomcat 11 Class Loader How-To
  url: https://tomcat.apache.org/tomcat-11.0-doc/class-loader-howto.html
- title: 'JEP 514: Ahead-of-Time Command-Line Ergonomics'
  url: https://openjdk.org/jeps/514
- title: 'JVM Specification, chương 5: Loading, Linking, Initializing'
  url: https://docs.oracle.com/javase/specs/jvms/se25/html/jvms-5.html
---

### 3.1 ClassLoader & Parent Delegation

**ClassLoader** đưa file `.class` vào JVM khi chương trình cần tới. Có **3 tầng**:

```
Bootstrap  (class lõi: java.lang.*, viết bằng native → getClassLoader() trả null)
   ↑ ủy quyền
Extension / Platform
   ↑ ủy quyền
Application (classpath của app bạn)
```

🧪 **Kiểm chứng:**

```java
System.out.println(String.class.getClassLoader());   // null  (Bootstrap, không có đối tượng Java)
System.out.println(MyApp.class.getClassLoader());    // jdk.internal.loader.ClassLoaders$AppClassLoader@...
```

**Parent delegation:** muốn nạp class `X`, loader **hỏi cha trước**, cha lại hỏi cha của nó. Chỉ khi **không ai ở trên** có class đó, loader mới tự nạp.

**Vì sao Java làm vậy?**

1. **An toàn:** không ai nhét được `java.lang.String` giả vào classpath. Bootstrap luôn được hỏi đầu tiên và trả về `String` thật.
2. **Không nạp trùng:** nếu 2 loader cùng nạp class `com.x.Foo`, JVM coi đó là **2 kiểu khác nhau**. Khi đó bạn gặp lỗi `ClassCastException` rất khó hiểu: "`Foo cannot be cast to Foo`".

🧪 **Chuyện có thật:** một server Tomcat chạy nhiều web app, mỗi app một ClassLoader. Hai loader cùng nạp một thư viện. Khi app này đưa object sang app kia, bạn gặp lỗi ép kiểu, dù tên class giống hệt nhau.

### 3.2 JIT – Tiered Compilation

**Vấn đề:** **interpreter** chạy bytecode từng lệnh một. Nó **khởi động ngay nhưng chạy chậm**. Mã máy thì chạy nhanh, nhưng mất thời gian để tạo ra.

**Cách JVM làm:** nó theo dõi chương trình và **chỉ biên dịch phần "nóng"**, tức là code chạy đi chạy lại nhiều lần.

- **C1 compiler:** biên dịch **nhanh**, code nhanh hơn **một chút**.
- **C2 compiler:** biên dịch **chậm**, code nhanh hơn **nhiều**. Nó chép hàm nhỏ vào thẳng nơi gọi (inlining), tìm object không bao giờ ra khỏi hàm (*escape analysis*), và bỏ các lần kiểm tra mảng không cần thiết.

**Các tier:**

```
Tier 0: Interpreter
Tier 1,2,3: C1 (có/không thu thập profiling)
Tier 4: C2 (tối ưu cao nhất)
```

JVM **đếm** mỗi hàm được gọi bao nhiêu lần và mỗi **vòng lặp** quay bao nhiêu vòng. Đủ số thì code được đưa lên tầng cao hơn.

**Deoptimization:** C2 dựa vào **phỏng đoán**, ví dụ "biến này luôn là `ArrayList`". Khi đoán sai, JVM **bỏ phần code nhanh, quay về interpreter**, rồi sau đó biên dịch lại.

**Điều này có nghĩa gì với bạn:**

- **Làm nóng (warm-up):** app vừa khởi động chậm hơn chính nó vài phút sau. Vì vậy load test phải làm nóng app trước.
- Đừng tin **bài đo tốc độ tự viết** (vòng `for` với `System.nanoTime`). Con số thường **sai**. Hãy dùng **JMH** (Java Microbenchmark Harness): nó tự làm nóng và không để JIT làm hỏng phép đo.

💡 **Hãy nghĩ tới một nhân viên mới.** Lúc đầu họ làm theo sổ tay từng dòng (interpreter). Việc nào lặp lại nhiều, họ tìm ra cách làm tắt (C1). Lâu ngày họ thành chuyên gia, làm cực nhanh (C2). Nhưng khi công việc đột nhiên thay đổi, họ lại phải mở sổ tay (deopt).

### 3.3 📊 Sơ đồ parent delegation

```
Cần load  com.example.MyService
        │
        ▼
┌───────────────────────┐   (1) hỏi cha trước
│ Application ClassLoader│ ─────────────┐
└───────────────────────┘              ▼
        ▲                     ┌────────────────────────┐   (2) hỏi cha tiếp
        │ (5) tự load         │ Platform ClassLoader   │ ────────────┐
        │ nếu cha đều không   └────────────────────────┘             ▼
        │ tìm thấy                     ▲                    ┌──────────────────┐
        │                              │ (4) không thấy     │ Bootstrap Loader │
        └──────────────────────────────┴────────────────────│ (java.lang.*)    │
                                          (3) không thấy    └──────────────────┘
Load java.lang.String: Bootstrap có sẵn → trả về luôn → class "giả" của bạn không bao giờ được dùng.
```

### 3.4 📊 Vòng đời một class (3 giai đoạn)

```
 LOADING            LINKING                                  INITIALIZATION
 đọc .class   ──▶  Verify   ──▶  Prepare   ──▶  Resolve ──▶  chạy static block,
 tạo Class obj     (kiểm tra      (cấp bộ nhớ    (đổi tên      gán giá trị static
                    bytecode       cho static,    symbolic      thật sự
                    hợp lệ)        gán giá trị    thành địa
                                   mặc định 0/    chỉ thật)
                                   null)
```

🧪 Ví dụ `static int x = 5;`. Ở bước **Prepare**, `x = 0`. Tới bước **Initialization** nó mới thành `5`.
Class được khởi tạo ở **lần đầu bạn dùng nó** (tạo object, gọi hàm static, đọc field static), không phải lúc JVM khởi động. Vì vậy `ExceptionInInitializerError` có thể bất ngờ hiện ra khi app đang chạy.

### 3.5 Mở rộng: cây ClassLoader trong Tomcat (vì sao mỗi webapp có thế giới riêng)

```
Bootstrap
   └─ Platform
        └─ Application (JVM của Tomcat)
              └─ Common  (thư viện dùng chung cho mọi webapp)
                    ├─ WebappClassLoader của app1  (lib riêng của app1)
                    └─ WebappClassLoader của app2  (lib riêng của app2)
```

- App1 và App2 có thể dùng **2 phiên bản** của cùng một thư viện mà không đụng nhau.
- ⚠️ Để làm được vậy, WebappClassLoader **đảo ngược quy tắc**. Nó tìm trong `WEB-INF/classes` và `WEB-INF/lib` **trước**, rồi mới hỏi cha. Chỉ class của JRE và Servlet API (Jakarta EE) là vẫn hỏi cha trước.
- Cái giá: **không ép kiểu được** object của loader này sang kiểu của loader kia ("`Foo cannot be cast to Foo`").

### 3.6 📊 Sơ đồ JIT tiered compilation

```
Bắt đầu ──▶ Tier 0: Interpreter (chậm, khởi động nhanh, ĐẾM số lần gọi/vòng lặp)
                   │ vượt ngưỡng "nóng"
                   ▼
            Tier 1-3: C1 (compile nhanh, tối ưu ít; có thể thêm profiling)
                   │ nóng hơn nữa
                   ▼
            Tier 4: C2 (compile chậm, tối ưu sâu: inline, escape analysis...)
                   │ giả định sai (VD kiểu object bất ngờ)
                   ▼
            DEOPTIMIZE ──▶ quay về Interpreter ──▶ lặp lại chu trình

Tốc độ chạy:  ░ ▒▒ ▓▓▓ ████   (thấp ───────────────────▶ cao)
Thời gian:    0 ................ warm-up (vài giây..vài phút) ................ ổn định
```

### 3.7 Cập nhật và mở rộng

**Khởi động nhanh hơn với AOT cache (Project Leyden).** Bạn chạy thử app một lần. JVM lưu lại các class đã nạp, lần sau dùng lại:

```bash
# Java 25+: một bước để tạo cache, bước sau để chạy
java -XX:AOTCacheOutput=app.aot -jar app.jar
java -XX:AOTCache=app.aot -jar app.jar
```

Đây không phải native image của GraalVM. Nó **vẫn là JVM bình thường**: JIT vẫn chạy, reflection vẫn dùng được. Chỉ có lúc khởi động là ngắn lại.

**Bước Resolve có thể tới muộn.** Trong Linking, Resolve không bắt buộc xong trước Initialize. JVM có thể đợi tới lúc code cần tham chiếu đó lần đầu.
