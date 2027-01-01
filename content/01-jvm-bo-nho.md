---
number: 1
title: JVM, JRE, JDK & bộ nhớ
part: A
core: JVM biến bytecode thành lệnh máy và tự quản lý bộ nhớ; hầu hết sự cố production của Java quy về câu hỏi "vùng nhớ nào đang hết".
ideas:
- '**JDK** để viết code, **JRE** để chạy, **JVM** là bộ máy thực thi bytecode nằm bên trong.'
- '**Heap** chứa object và dùng chung cho mọi thread; **stack** chứa biến cục bộ và riêng cho từng thread.'
- Heap chỉ là **một phần** RAM của process. Metaspace, thread stack, direct buffer, code cache nằm ngoài heap, nên pod có thể bị OOMKilled dù heap còn trống.
- 'Đọc đúng **thông báo lỗi** trước khi tăng RAM: mỗi loại OOM chỉ về một vùng nhớ khác nhau.'
quiz:
- q: Pod Java bị OOMKilled nhưng log không có OutOfMemoryError. Vì sao?
  a: Tổng RAM của process (heap + metaspace + stack + direct buffer + code cache) vượt limit của container, nên kernel giết process. JVM không kịp ném lỗi vì bản thân heap chưa đầy.
- q: Biến cục bộ kiểu object nằm ở đâu?
  a: Tham chiếu nằm trên stack của thread, còn object nó trỏ tới nằm trên heap.
- q: Vì sao tăng -Xmx không chữa được "unable to create native thread"?
  a: Lỗi đó do hết giới hạn thread/process của hệ điều hành hoặc hết bộ nhớ ngoài heap. Heap lớn hơn còn làm phần ngoài heap nhỏ lại.
- q: -Xms là gì?
  a: 'Kích thước heap lúc khởi động, cũng là mức sàn: JVM không thu heap xuống thấp hơn.'
sources:
- title: 'JEP 519: Compact Object Headers'
  url: https://openjdk.org/jeps/519
- title: 'JEP 534: Compact Object Headers by Default'
  url: https://openjdk.org/jeps/534
- title: Lệnh java và các cờ JVM
  url: https://docs.oracle.com/en/java/javase/25/docs/specs/man/java.html
---

### 1.1 Quan hệ JDK ⊃ JRE ⊃ JVM

**Nói đơn giản:** JDK chứa JRE, JRE chứa JVM — như ba lớp búp bê Nga lồng nhau.

| Thành phần | Là gì | Dùng để làm gì |
| --- | --- | --- |
| **JVM** | Máy ảo chạy bytecode | Chạy chương trình, quản lý bộ nhớ, GC, JIT |
| **JRE** | JVM + thư viện chuẩn | Chỉ để **chạy** ứng dụng |
| **JDK** | JRE + công cụ phát triển | Để **viết, build, debug, chẩn đoán** ứng dụng |

**JVM chi tiết:**

- JVM là máy ảo chạy **bytecode** (file `.class`). Bạn viết `.java` → `javac` biên dịch ra `.class` → JVM đọc `.class` và chạy.
- Nhờ vậy mà "**viết 1 lần, chạy mọi nơi**": cùng 1 file `.class` chạy được trên Windows, Linux, Mac vì mỗi hệ điều hành có JVM riêng "dịch" bytecode ra lệnh máy phù hợp.
- JVM chỉ là một **đặc tả (specification)** — một bản mô tả "JVM phải hành xử thế nào". Có nhiều bản **cài đặt** theo đặc tả đó:
  - **HotSpot:** bản mặc định của Oracle/OpenJDK, dùng phổ biến nhất.
  - **GraalVM:** hỗ trợ **AOT** (biên dịch trước ra file chạy native), khởi động rất nhanh → hợp cloud-native, serverless.
  - **OpenJ9** (IBM): tối ưu để **tốn ít RAM** hơn.

**JRE chi tiết:** gồm JVM + thư viện chuẩn như `java.lang`, `java.util`, `java.io`… Đủ để chạy app nhưng **không có** trình biên dịch.

**JDK chi tiết:** thêm các công cụ:

- `javac` (biên dịch), `jar` (đóng gói), `javadoc` (sinh tài liệu), `jdb` (debugger);
- `jcmd`, `jconsole`, JMC (**JDK Mission Control**) để theo dõi/chẩn đoán JVM đang chạy.

🧪 **Ví dụ vòng đời một chương trình:**

```bash
javac Hello.java      # JDK: biên dịch ra Hello.class (bytecode)
java Hello            # JVM: nạp Hello.class, chạy
jcmd <pid> Thread.print   # JDK: xem các thread đang chạy của tiến trình
```

**Một số sự thật cần nhớ:**

- Từ **Java 11**, Oracle không phát hành JRE riêng nữa. Muốn runtime gọn nhẹ thì dùng `jlink` để tự đóng gói một runtime tối giản chỉ gồm module cần thiết.
- ✅ **Production thường cài thẳng JDK** (không chỉ JRE) vì khi có sự cố bạn cần `jcmd`, **JFR** để chẩn đoán ngay trên máy đang chạy. Image Docker "distroless/JRE" tuy nhỏ nhưng **không có `jcmd`** → khó debug (xem mục 28).

🎤 **Câu hỏi hay gặp: "JDK, JRE, JVM khác nhau thế nào?"**

> "JVM chạy bytecode và quản lý bộ nhớ. JRE là JVM cộng thư viện chuẩn, đủ để chạy app. JDK là JRE cộng công cụ dev như javac, jcmd. Production em thường cài JDK để có jcmd và JFR khi cần chẩn đoán."

### 1.2 Các vùng nhớ (Memory areas)

| Vùng | Chứa gì | Dùng chung hay riêng | Ghi chú |
| --- | --- | --- | --- |
| **Heap** | Toàn bộ **object** (`new ...`) | Dùng chung mọi thread | Là nơi GC làm việc. Chia **Young** (Eden + 2 Survivor S0/S1) và **Old/Tenured** |
| **Stack** | **Frame** của mỗi lần gọi hàm: biến cục bộ, tham số | **Mỗi thread 1 stack** | Mặc định ~512KB–1MB (`-Xss`). Hàm trả về thì frame bị bỏ |
| **Metaspace** (Java 8+, thay PermGen) | **Metadata của class** (tên class, method, hằng số…) | Dùng chung | Nằm **ngoài heap** (native memory), tự lớn dần |
| **PC register** | Địa chỉ lệnh đang chạy | Mỗi thread 1 | Nhỏ, ít khi phải quan tâm |
| **Native memory** | Bộ nhớ ngoài heap (direct buffer, thread stack, JIT code cache…) | | Không bị `-Xmx` giới hạn |

🧪 **Ví dụ: biến nằm ở đâu?**

```java
void process() {
    int count = 5;                       // count: nằm trong STACK (biến primitive cục bộ)
    User u = new User("An");             // u (tham chiếu): STACK;  object User: HEAP
    String s = "hello";                  // tham chiếu: STACK; chuỗi "hello": String Pool (trong heap)
}   // thoát hàm: frame bị xoá → count, u, s biến mất. Object User còn trên heap
    // cho tới khi không ai tham chiếu nữa và GC dọn.
```

💡 **Phép ví von:** Stack giống **tờ giấy nháp** của mỗi người (riêng tư, vứt đi khi xong việc). Heap giống **kho chung** của công ty (ai cũng lấy được, cần người dọn kho = GC).

⚠️ **Ba lỗi bộ nhớ thường gặp** (hai lỗi đầu là `OutOfMemoryError`, lỗi cuối là `StackOverflowError` — một lỗi khác loại):

- `OutOfMemoryError: Java heap space` → heap đầy.
- `OutOfMemoryError: Metaspace` → quá nhiều class được load (thường do load class động, hot-reload lặp mãi).
- `StackOverflowError` → đệ quy quá sâu, stack của 1 thread đầy.

### 1.3 Thread & OS thread

**Platform thread** (`new Thread()`) map **1–1** với một **thread của hệ điều hành**:

- Mỗi thread **đặt trước** ~**1MB địa chỉ ảo** cho stack (Linux x64); RAM thật chỉ bị chiếm dần theo phần stack đã dùng.
- Chuyển qua lại giữa các thread (**context switch**) tốn CPU.
- Tạo bừa hàng chục nghìn thread → hết RAM hoặc lỗi `unable to create new native thread`.

🧪 **Ví dụ (đừng làm ở production):**

```java
for (int i = 0; i < 100_000; i++) {
    new Thread(() -> sleep(60_000)).start();   // ~100GB địa chỉ ảo cho stack nếu tạo được → OOM / native thread error
}
```

**Ngoại lệ — hai loại thread không map 1–1 với OS thread:**

- **Green thread** (Java 1.0–1.1): JVM tự lập lịch, nhưng không tận dụng được đa core → **đã bỏ**.
- **Virtual thread** (Java 21): xem mục 4.6.

**Vì thế phải dùng thread pool:** tạo sẵn một số thread cố định, tái sử dụng; task dư thì xếp hàng trong queue (xem mục 7.1).

### 1.4 `-Xms` / `-Xmx` (sửa hiểu nhầm hay gặp)

- `-Xms`: kích thước heap JVM **xin sẵn** lúc khởi động (heap khởi đầu).
- `-Xmx`: kích thước heap **tối đa**. Vượt → `OutOfMemoryError: Java heap space`.

⚠️ **Hiểu nhầm phổ biến:** "Xms là mức baseline, GC sẽ cố đưa lượng heap **đang dùng** về mức đó". **Sai.** `-Xms` là kích thước heap lúc khởi động và cũng là **sàn**: JVM có thể thu nhỏ heap sau GC (theo `MinHeapFreeRatio`/`MaxHeapFreeRatio`) nhưng không xuống dưới `-Xms`.

**GC chạy khi nào?** Chủ yếu khi vùng tương ứng **đầy hoặc chạm ngưỡng**:

- **Eden đầy** → Minor GC.
- **Old đầy / gần đầy** → Major / Full GC.
- Ngoài ra: G1 bắt đầu đánh dấu **sớm** khi Old chạm ngưỡng IHOP (mục 2.2), ZGC chạy chủ động theo tốc độ cấp phát, và `System.gc()` yêu cầu GC trực tiếp.

🧪 **Ví dụ:** `-Xms512m -Xmx2g`. Heap đang dùng 1.5GB — **hoàn toàn bình thường**, vì JVM đã mở rộng heap từ 512MB lên và chưa có lý do dọn. Dùng 1.5GB không có nghĩa là "rò rỉ".

✅ **Best practice trong container (Docker/K8s):** đặt **`Xms = Xmx`** để JVM không phải xin thêm RAM từ OS dần dần (xin RAM lúc đang chạy tốn chi phí và có thể gây giật).

⚠️ Trong container, hãy để `Xmx` **nhỏ hơn** giới hạn memory của container (chừa chỗ cho metaspace, thread stack, native) — nếu không, container bị OOM-kill dù heap chưa đầy.

### 1.5 📊 Sơ đồ tổng quan: từ file `.java` tới lúc chạy

```
┌───────────┐  javac   ┌────────────┐          ┌─────────────────────── JVM ───────────────────────┐
│ Hello.java│ ───────▶ │ Hello.class│ ───────▶ │ 1. ClassLoader  : nạp .class vào bộ nhớ            │
│ (source)  │          │ (bytecode) │          │ 2. Runtime Data Areas (các vùng nhớ, xem dưới)     │
└───────────┘          └────────────┘          │ 3. Execution Engine:                               │
                                               │      Interpreter ─ chạy từng lệnh                  │
                                               │      JIT (C1/C2) ─ biên dịch code nóng             │
                                               │      GC           ─ dọn object chết                │
                                               │ 4. Native interface (JNI) ─ gọi code C/C++         │
                                               └────────────────────────────────────────────────────┘
```

### 1.6 📊 Sơ đồ các vùng nhớ (cái nào dùng chung, cái nào riêng)

```
┌─────────────────────── 1 tiến trình JVM ──────────────────────────┐
│                                                                    │
│   DÙNG CHUNG cho mọi thread                                        │
│   ┌───────────────────────────────┐  ┌─────────────────────────┐   │
│   │ HEAP  (-Xms .. -Xmx)          │  │ METASPACE (native mem)  │   │
│   │ ┌───────── Young ──────────┐  │  │ metadata của class,     │   │
│   │ │ Eden │ S0 │ S1           │  │  │ method, hằng số         │   │
│   │ └──────────────────────────┘  │  └─────────────────────────┘   │
│   │ ┌───────── Old / Tenured ──┐  │  ┌─────────────────────────┐   │
│   │ │ object sống lâu          │  │  │ CODE CACHE (code JIT)   │   │
│   │ └──────────────────────────┘  │  └─────────────────────────┘   │
│   └───────────────────────────────┘                                │
│                                                                    │
│   RIÊNG cho từng thread                                            │
│   ┌── Thread-1 ──┐ ┌── Thread-2 ──┐ ┌── Thread-3 ──┐               │
│   │ Stack (-Xss) │ │ Stack        │ │ Stack        │               │
│   │ ┌──────────┐ │ │ ┌──────────┐ │ │ ┌──────────┐ │               │
│   │ │ frame C()│ │ │ │ frame B()│ │ │ │ frame A()│ │               │
│   │ │ frame B()│ │ │ │ frame A()│ │ │ └──────────┘ │               │
│   │ │ frame A()│ │ │ └──────────┘ │ │ PC register  │               │
│   │ └──────────┘ │ │ PC register  │ └──────────────┘               │
│   │ PC register  │ └──────────────┘                                │
│   └──────────────┘                                                 │
└────────────────────────────────────────────────────────────────────┘
```

**Cách đọc:** hàm `A()` gọi `B()` gọi `C()` thì stack có 3 frame chồng lên nhau (C ở trên cùng). `C()` xong thì frame C bị bỏ. Đệ quy không có điểm dừng → stack đầy → `StackOverflowError`.

### 1.7 📊 Bộ nhớ của một container Java (hay bị hỏi khi chạy K8s)

```
Giới hạn của container (VD 2 GiB)  ── vượt là bị OOM-Kill bởi Kubernetes
┌───────────────────────────────────────────────────────────────┐
│  Heap (-Xmx)        │ Metaspace │ Thread stacks │ Native/JIT/GC │
│  ~ 60–75% giới hạn  │ ~100–300MB│ N thread × 1MB│ direct buffer │
└───────────────────────────────────────────────────────────────┘
```

- ✅ Đặt `-XX:MaxRAMPercentage=70` (JVM tự tính Xmx theo % RAM của container) thay vì hardcode `-Xmx`.
- ⚠️ Heap chưa đầy mà pod vẫn bị `OOMKilled` → thường do **native memory** (thread quá nhiều, direct buffer, metaspace) chứ không phải heap.

### 1.8 Bảng cờ JVM hay gặp

| Cờ | Ý nghĩa |
| --- | --- |
| `-Xms` / `-Xmx` | Heap khởi đầu / tối đa |
| `-Xss` | Kích thước stack mỗi thread |
| `-XX:MaxMetaspaceSize` | Giới hạn metaspace (mặc định không giới hạn) |
| `-XX:MaxRAMPercentage` | Heap tối đa theo % RAM container |
| `-XX:+UseG1GC` / `-XX:+UseZGC` | Chọn GC |
| `-XX:MaxGCPauseMillis` | Mục tiêu pause của G1 |
| `-XX:+HeapDumpOnOutOfMemoryError` | Tự dump heap khi OOM |
| `-XX:HeapDumpPath=/dumps` | Nơi lưu heap dump |
| `-Xlog:gc*` | Ghi log GC (Java 9+) |

### 1.9 Các loại `OutOfMemoryError` và cách nhận biết

| Thông báo | Nghĩa là | Hướng xử lý |
| --- | --- | --- |
| `Java heap space` | Heap đầy | Tìm leak / tăng Xmx |
| `GC overhead limit exceeded` | GC chạy liên tục mà dọn được rất ít | Thường là leak |
| `Metaspace` | Quá nhiều class | Kiểm tra load class động, hot-reload |
| `unable to create native thread` (JDK cũ: `unable to create new native thread`) | Hết quyền/RAM tạo thread OS | Giảm số thread, dùng pool, virtual thread |
| `Direct buffer memory` | Hết bộ nhớ direct (Netty, NIO) | Giới hạn `-XX:MaxDirectMemorySize`, kiểm tra release buffer |

### 1.10 Cập nhật và mở rộng

**Đặt heap trong container.** Không đặt `-Xmx` thì JVM chỉ lấy tối đa **25%** RAM của container (`MaxRAMPercentage` mặc định). Container chỉ chạy một app Java thì thường đặt `-XX:MaxRAMPercentage=70` tới `75`, phần còn lại dành cho vùng ngoài heap.

**Compact object headers.** Header của object trên JVM 64-bit giảm từ 12 byte xuống **8 byte**. Là tính năng chính thức từ Java 25 (bật bằng `-XX:+UseCompactObjectHeaders`) và **bật mặc định từ Java 27**. App có nhiều object nhỏ được giảm heap mà không phải sửa code.

**JRE ngày nay.** Từ JDK 11, Oracle không còn phát hành JRE riêng. Muốn bản chạy gọn thì dùng `jlink` để tự đóng gói runtime chỉ gồm module cần thiết, hoặc dùng image JRE của các bản phân phối như Eclipse Temurin.
