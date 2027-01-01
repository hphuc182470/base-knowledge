---
number: 3
title: ClassLoader & JIT
part: A
core: ClassLoader quyết định class nào được nạp và từ đâu; JIT biến đoạn code chạy nhiều thành mã máy tối ưu.
ideas:
- '**Parent delegation**: hỏi cha trước, tự nạp sau. Nhờ vậy class lõi không bị giả mạo.'
- Danh tính của class = **tên đầy đủ + classloader**. Cùng tên nhưng khác loader là hai class khác nhau.
- '`ClassNotFoundException` là không tìm thấy khi nạp theo tên; `NoClassDefFoundError` là lúc compile có, lúc chạy thiếu hoặc khởi tạo thất bại.'
- App Java **chậm lúc mới chạy** vì JIT chưa biên dịch. Đo hiệu năng phải có warm-up.
quiz:
- q: Vì sao không thể tự viết class java.lang.String để thay bản gốc?
  a: Parent delegation khiến Bootstrap loader nạp bản gốc trước. Ngoài ra JVM cấm mọi loader tự định nghĩa class trong gói java.*.
- q: Khi nào static block của class chạy?
  a: 'Ở bước Initialize, khi class được dùng chủ động lần đầu: tạo instance, gọi static method, hoặc đọc static field không phải hằng số compile-time.'
- q: Tomcat cho hai app dùng hai phiên bản thư viện khác nhau bằng cách nào?
  a: Mỗi app có WebappClassLoader riêng và loader này tìm trong WEB-INF trước khi hỏi cha.
sources:
- title: Tomcat 11 Class Loader How-To
  url: https://tomcat.apache.org/tomcat-11.0-doc/class-loader-howto.html
- title: 'JEP 514: Ahead-of-Time Command-Line Ergonomics'
  url: https://openjdk.org/jeps/514
- title: 'JVM Specification, chương 5: Loading, Linking, Initializing'
  url: https://docs.oracle.com/javase/specs/jvms/se25/html/jvms-5.html
---

### 3.1 ClassLoader & Parent Delegation

**ClassLoader** là thành phần nạp file `.class` vào JVM khi cần. Có **3 tầng**:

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

**Parent delegation (ủy quyền lên cha):** khi cần load class `X`, loader **hỏi cha trước**, cha hỏi ông… Chỉ khi **không ai ở trên** tìm thấy thì loader hiện tại mới tự load.

**Vì sao thiết kế như vậy?**

1. **Bảo mật:** không ai tự viết một `java.lang.String` giả đặt vào classpath để ghi đè class lõi — vì Bootstrap luôn được hỏi trước và sẽ trả về `String` thật.
2. **Tránh load trùng:** nếu 2 loader khác nhau cùng load một class tên `com.x.Foo`, JVM coi đó là **2 kiểu khác nhau** → lỗi `ClassCastException` rất khó hiểu: "`Foo cannot be cast to Foo`".

🧪 **Ví dụ thực tế của lỗi thứ hai:** trong app server (Tomcat) có nhiều web app, mỗi app có ClassLoader riêng. Nếu một thư viện bị load 2 lần bởi 2 loader khác nhau rồi truyền object qua lại, bạn sẽ thấy lỗi cast kỳ lạ dù tên class giống hệt nhau.

### 3.2 JIT – Tiered Compilation

**Vấn đề:** bytecode chạy bằng **interpreter** (thông dịch từng lệnh) thì **khởi động nhanh nhưng chạy chậm**. Machine code chạy nhanh nhưng biên dịch tốn thời gian.

**Giải pháp của JVM:** vừa chạy vừa theo dõi, **chỉ biên dịch phần code "nóng"** (chạy nhiều lần) ra machine code.

- **C1 compiler:** compile **nhanh**, tối ưu **ít**.
- **C2 compiler:** compile **chậm**, tối ưu **sâu** (inline method, *escape analysis*, bỏ kiểm tra biên mảng…).

**Các tier:**

```
Tier 0: Interpreter
Tier 1,2,3: C1 (có/không thu thập profiling)
Tier 4: C2 (tối ưu cao nhất)
```

JVM **đếm số lần gọi method** và **số vòng lặp (loop back-edge)**; vượt ngưỡng thì thăng cấp.

**Deoptimization:** C2 tối ưu dựa trên **giả định** (VD "biến này luôn là kiểu `ArrayList`"). Nếu giả định sai về sau → JVM **bỏ code đã tối ưu, quay về interpreter** rồi compile lại.

**Hệ quả thực tế:**

- Cần **JIT warm-up**: app vừa khởi động thường chậm hơn sau vài phút. Đó là lý do load test phải "làm nóng" trước.
- **Microbenchmark viết tay** (chạy `for` vài nghìn lần rồi đo `System.nanoTime`) hay cho kết quả **sai lệch** → dùng **JMH** (Java Microbenchmark Harness) vì nó tự warm-up và chống tối ưu hoá làm hỏng phép đo.

💡 **Ví von:** như một người mới vào làm — lúc đầu làm từng việc theo sách hướng dẫn (interpreter); việc nào lặp lại nhiều thì họ rút ra quy trình tắt (C1), rồi thành chuyên gia làm cực nhanh (C2). Nhưng nếu đổi yêu cầu bất ngờ thì phải quay lại đọc sách (deopt).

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

🧪 `static int x = 5;` — ở **Prepare** `x = 0`; tới **Initialization** mới thành `5`.
Class được khởi tạo **lần đầu bị dùng** (tạo object, gọi static method, truy cập static field), không phải lúc JVM start → đây là lý do lỗi `ExceptionInInitializerError` xuất hiện "bất ngờ" giữa chừng.

### 3.5 Mở rộng: cây ClassLoader trong Tomcat (vì sao mỗi webapp có thế giới riêng)

```
Bootstrap
   └─ Platform
        └─ Application (JVM của Tomcat)
              └─ Common  (thư viện dùng chung cho mọi webapp)
                    ├─ WebappClassLoader của app1  (lib riêng của app1)
                    └─ WebappClassLoader của app2  (lib riêng của app2)
```

- App1 và App2 có thể dùng **2 phiên bản khác nhau** của cùng 1 thư viện mà không đụng nhau.
- ⚠️ Để làm được vậy, WebappClassLoader **đảo ngược** parent delegation: tìm trong `WEB-INF/classes` và `WEB-INF/lib` **trước**, rồi mới hỏi cha. Ngoại lệ là class của JRE và của Servlet API (Jakarta EE) vẫn hỏi cha trước.
- Đổi lại: object tạo từ loader này **không cast được** sang loader kia ("`Foo cannot be cast to Foo`").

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

**Khởi động nhanh hơn với AOT cache (Project Leyden).** JVM có thể lưu kết quả nạp và liên kết class từ một lần chạy thử rồi dùng lại:

```bash
# Java 25+: một bước để tạo cache, bước sau để chạy
java -XX:AOTCacheOutput=app.aot -jar app.jar
java -XX:AOTCache=app.aot -jar app.jar
```

Khác với GraalVM native image, cách này **vẫn là JVM đầy đủ**: JIT vẫn chạy, reflection vẫn dùng được, chỉ là phần khởi động ngắn lại.

**Resolve có thể diễn ra muộn.** Bước Resolve trong Linking không bắt buộc xong trước khi Initialize; JVM được phép đợi tới lúc tham chiếu được dùng lần đầu.
