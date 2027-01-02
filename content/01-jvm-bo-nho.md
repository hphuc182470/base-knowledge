---
number: 1
title: JVM, JRE, JDK & bộ nhớ
core: "JVM chạy chương trình và trông coi bộ nhớ cho bạn. Đa số sự cố Java quy về một câu hỏi: phần bộ nhớ nào đang đầy?"
ideas:
- "Bạn viết code bằng **JDK**. Bạn chạy nó bằng **JRE**. **JVM** là động cơ bên trong, chạy bytecode."
- "**Heap** chứa object, mọi thread dùng chung. **Stack** chứa biến cục bộ, mỗi thread có một cái riêng."
- "Heap chỉ là **một phần** của RAM. Metaspace, stack của thread, direct buffer và code cache nằm ngoài nó. Vì vậy pod có thể bị OOMKilled khi heap vẫn còn chỗ."
- "Đọc kỹ **dòng báo lỗi** trước khi thêm RAM. Mỗi dòng chỉ ra một vùng nhớ khác nhau."
quiz:
- q: Pod Java bị OOMKilled nhưng log không có OutOfMemoryError. Vì sao?
  a: "Tổng RAM (heap, metaspace, stack, direct buffer, code cache) vượt giới hạn container nên Linux giết process. Bản thân heap chưa đầy, nên JVM không có lỗi gì để báo."
- q: Biến cục bộ kiểu object nằm ở đâu?
  a: "Tham chiếu nằm trên stack của thread. Object mà nó trỏ tới nằm trên heap."
- q: Vì sao tăng -Xmx không chữa được "unable to create native thread"?
  a: "Lỗi này nói rằng hệ điều hành không cho thêm thread nữa, hoặc bộ nhớ ngoài heap đã hết. Heap càng to thì phần ngoài heap càng ít."
- q: -Xms là gì?
  a: "Cỡ heap lúc app khởi động. Nó cũng là sàn: JVM không bao giờ thu heap nhỏ hơn mức này."
sources:
- title: 'JEP 519: Compact Object Headers'
  url: https://openjdk.org/jeps/519
- title: 'JEP 534: Compact Object Headers by Default'
  url: https://openjdk.org/jeps/534
- title: Lệnh java và các cờ JVM
  url: https://docs.oracle.com/en/java/javase/25/docs/specs/man/java.html
---

### 1.1 Quan hệ JDK ⊃ JRE ⊃ JVM

**Ngắn gọn:** JDK chứa JRE, JRE chứa JVM, như ba con búp bê Nga lồng nhau.

| Thành phần | Là gì | Dùng để làm gì |
| --- | --- | --- |
| **JVM** | Máy ảo chạy bytecode | Chạy chương trình, quản lý bộ nhớ, GC, JIT |
| **JRE** | JVM + thư viện chuẩn | Chỉ để **chạy** ứng dụng |
| **JDK** | JRE + công cụ cho lập trình viên | Để **viết, build, debug** chương trình và tìm lỗi |

**JVM chi tiết:**

- JVM là một máy ảo chạy **bytecode** (file `.class`). Bạn viết file `.java`. `javac` biến nó thành file `.class`. JVM đọc và chạy file `.class` đó.
- Nhờ vậy Java mới có câu "**write once, run anywhere**" (viết một lần, chạy mọi nơi). Cùng một file `.class` chạy được trên Windows, Linux và Mac. Mỗi hệ điều hành có JVM riêng, và JVM đó đổi bytecode thành mã máy phù hợp.
- "JVM" thật ra là tên một **bản đặc tả**: tài liệu nói JVM phải chạy thế nào. Có nhiều sản phẩm làm theo nó:
  - **HotSpot:** mặc định trong Oracle JDK và OpenJDK. Hầu như ai cũng dùng nó.
  - **GraalVM:** có thể biên dịch app **trước khi chạy** (**AOT**) thành chương trình native. Nó khởi động rất nhanh, nên hợp với cloud và serverless.
  - **OpenJ9** (IBM): làm ra để **tốn ít RAM hơn**.

**JRE chi tiết:** JVM cộng thư viện chuẩn như `java.lang`, `java.util`, `java.io`. Đủ để chạy app, nhưng **không có trình biên dịch**.

**JDK chi tiết:** có thêm các công cụ:

- `javac` để biên dịch, `jar` để đóng gói, `javadoc` để tạo tài liệu, `jdb` để debug.
- `jcmd`, `jconsole` và JMC (**JDK Mission Control**) giúp bạn nhìn vào bên trong một JVM đang chạy.

🧪 **Ví dụ vòng đời một chương trình:**

```bash
javac Hello.java      # JDK: biên dịch ra Hello.class (bytecode)
java Hello            # JVM: nạp Hello.class, chạy
jcmd <pid> Thread.print   # JDK: xem các thread đang chạy của tiến trình
```

**Một số sự thật cần nhớ:**

- Từ **Java 11**, Oracle không phát hành JRE riêng nữa. Muốn bản chạy nhỏ gọn? Dùng `jlink` để tự đóng gói đúng những module bạn cần.
- ✅ **Trên production, người ta thường cài cả JDK**, không chỉ JRE. Khi có sự cố, bạn cần `jcmd` và **JFR** để xem app đang chạy. Image Docker nhỏ kiểu "distroless" hay JRE **không có `jcmd`**, nên rất khó debug (xem mục 28).

🎤 **Câu hỏi hay gặp: "JDK, JRE, JVM khác nhau thế nào?"**

> "JVM chạy bytecode và quản lý bộ nhớ. JRE là JVM cộng thư viện chuẩn, đủ để chạy app. JDK là JRE cộng công cụ cho lập trình viên, như javac và jcmd. Trên production tôi thường cài JDK, vì khi có sự cố tôi cần jcmd và JFR."

### 1.2 Các vùng nhớ (Memory areas)

| Vùng | Chứa gì | Dùng chung hay riêng | Ghi chú |
| --- | --- | --- | --- |
| **Heap** | Mọi **object** (`new ...`) | Mọi thread dùng chung | GC làm việc ở đây. Gồm hai phần: **Young** (Eden + 2 Survivor, S0/S1) và **Old/Tenured** |
| **Stack** | Mỗi lần gọi hàm là một **frame**: tham số và biến cục bộ | **Mỗi thread một cái** | Mặc định khoảng 512KB–1MB (`-Xss`). Hàm trả về là frame của nó biến mất |
| **Metaspace** (Java 8+, thay PermGen) | **Thông tin về class**: tên, hàm, hằng số | Dùng chung | Nằm **ngoài heap** (native memory). Tự to lên khi cần |
| **PC register** | Thread đang chạy tới lệnh nào | Mỗi thread một cái | Rất nhỏ. Gần như không phải nghĩ tới |
| **Native memory** | Mọi thứ khác ngoài heap: direct buffer, stack của thread, code cache của JIT |  | `-Xmx` không giới hạn được phần này |

🧪 **Ví dụ: biến nằm ở đâu?**

```java
void process() {
    int count = 5;                       // count: nằm trong STACK (biến primitive cục bộ)
    User u = new User("An");             // u (tham chiếu): STACK;  object User: HEAP
    String s = "hello";                  // tham chiếu: STACK; chuỗi "hello": String Pool (trong heap)
}   // thoát hàm: frame bị xoá → count, u, s biến mất. Object User còn trên heap
    // cho tới khi không ai tham chiếu nữa và GC dọn.
```

💡 **Hãy nghĩ tới một văn phòng:** stack là **giấy nháp** trên bàn riêng của bạn, làm xong thì vứt. Heap là **nhà kho** cả công ty dùng chung, nên phải có người dọn. Người dọn đó là GC.

⚠️ **Ba lỗi bộ nhớ hay gặp.** Hai lỗi đầu là `OutOfMemoryError`. Lỗi cuối, `StackOverflowError`, là loại khác:

- `OutOfMemoryError: Java heap space`: heap đầy.
- `OutOfMemoryError: Metaspace`: nạp quá nhiều class. Thường do app cứ tạo thêm hoặc nạp lại class mãi.
- `StackOverflowError`: một hàm tự gọi lại chính nó quá nhiều lần, làm đầy stack của một thread.

### 1.3 Thread & OS thread

Một **platform thread** (`new Thread()`) là **một** **thread thật của hệ điều hành**. Chúng đi theo cặp **1–1**:

- Mỗi thread **giữ chỗ** khoảng **1MB địa chỉ** cho stack (Linux x64). RAM thật chỉ bị tốn cho phần stack đã dùng tới.
- Chuyển từ thread này sang thread khác (**context switch**) tốn CPU.
- Tạo hàng chục nghìn thread thì hết RAM, hoặc gặp lỗi `unable to create new native thread`.

🧪 **Ví dụ (đừng làm ở production):**

```java
for (int i = 0; i < 100_000; i++) {
    new Thread(() -> sleep(60_000)).start();   // ~100GB địa chỉ ảo cho stack nếu tạo được → OOM / native thread error
}
```

**Có hai loại thread khác hẳn. Chúng không đi 1–1 với thread của hệ điều hành:**

- **Green thread** (Java 1.0–1.1): JVM tự chạy chúng, nhưng chỉ dùng được một core. Java đã **bỏ** loại này.
- **Virtual thread** (Java 21): xem mục 4.6.

**Vì vậy ta dùng thread pool.** Tạo sẵn một số thread cố định rồi dùng đi dùng lại. Việc nào chưa tới lượt thì chờ trong hàng đợi (xem mục 7.1).

### 1.4 `-Xms` / `-Xmx` (sửa hiểu nhầm hay gặp)

- `-Xms`: cỡ heap JVM **xin ngay lúc khởi động**.
- `-Xmx`: cỡ **lớn nhất** heap được phép đạt tới. Cần nhiều hơn thì gặp `OutOfMemoryError: Java heap space`.

⚠️ **Hiểu lầm hay gặp:** "GC cố đưa phần heap **đang dùng** về lại mức Xms." **Sai.** `-Xms` là cỡ lúc khởi động, và cũng là **sàn**. Sau khi GC, JVM có thể thu heap lại (theo `MinHeapFreeRatio`/`MaxHeapFreeRatio`), nhưng không bao giờ nhỏ hơn `-Xms`.

**GC chạy khi nào?** Chủ yếu khi một vùng **đầy, hoặc gần đầy**:

- **Eden đầy:** Minor GC.
- **Old đầy hoặc gần đầy:** Major / Full GC.
- Có GC khởi động sớm hơn. G1 bắt đầu đánh dấu khi Old chạm mức gọi là IHOP (mục 2.2). ZGC nhìn tốc độ tạo object rồi tự chạy. Còn `System.gc()` là yêu cầu GC trực tiếp.

🧪 **Ví dụ:** bạn đặt `-Xms512m -Xmx2g` và heap đang dùng 1.5GB. Chuyện này **bình thường**. JVM cho heap lớn dần từ 512MB và chưa có lý do để dọn. Dùng 1.5GB không có nghĩa là bị leak.

✅ **Trong container (Docker/K8s):** đặt **`Xms = Xmx`**. Khi đó JVM xin đủ RAM một lần. Xin thêm lúc app đang chạy thì chậm và có thể làm app khựng lại.

⚠️ Trong container, để `Xmx` **nhỏ hơn** giới hạn bộ nhớ. Metaspace, stack của thread và native memory cũng cần chỗ. Quên điều này thì container bị giết dù heap chưa đầy.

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

**Cách đọc:** `A()` gọi `B()`, rồi `B()` gọi `C()`. Lúc này stack có 3 frame, C nằm trên cùng. `C()` xong thì frame của nó biến mất. Nếu một hàm tự gọi mình mãi không dừng, stack đầy và bạn gặp `StackOverflowError`.

### 1.7 📊 Bộ nhớ của một container Java (hay bị hỏi khi chạy K8s)

```
Giới hạn của container (VD 2 GiB)  ── vượt là bị OOM-Kill bởi Kubernetes
┌───────────────────────────────────────────────────────────────┐
│  Heap (-Xmx)        │ Metaspace │ Thread stacks │ Native/JIT/GC │
│  ~ 60–75% giới hạn  │ ~100–300MB│ N thread × 1MB│ direct buffer │
└───────────────────────────────────────────────────────────────┘
```

- ✅ Dùng `-XX:MaxRAMPercentage=70` thay vì ghi cứng `-Xmx`. JVM sẽ tự tính cỡ heap từ RAM của container.
- ⚠️ Heap chưa đầy mà pod vẫn bị `OOMKilled`? Hãy xem **native memory**: quá nhiều thread, direct buffer, hoặc metaspace.

### 1.8 Bảng cờ JVM hay gặp

| Cờ | Ý nghĩa |
| --- | --- |
| `-Xms` / `-Xmx` | Cỡ heap lúc đầu / cỡ lớn nhất |
| `-Xss` | Cỡ stack của mỗi thread |
| `-XX:MaxMetaspaceSize` | Giới hạn metaspace (mặc định không giới hạn) |
| `-XX:MaxRAMPercentage` | Heap tối đa theo % RAM container |
| `-XX:+UseG1GC` / `-XX:+UseZGC` | Chọn GC |
| `-XX:MaxGCPauseMillis` | Bạn chấp nhận app dừng tối đa bao lâu (G1 cố giữ theo) |
| `-XX:+HeapDumpOnOutOfMemoryError` | Tự chụp lại heap khi hết bộ nhớ |
| `-XX:HeapDumpPath=/dumps` | Nơi lưu heap dump |
| `-Xlog:gc*` | Ghi log GC (Java 9+) |

### 1.9 Các loại `OutOfMemoryError` và cách nhận biết

| Thông báo | Nghĩa là | Hướng xử lý |
| --- | --- | --- |
| `Java heap space` | Heap đầy | Tìm leak, hoặc tăng Xmx |
| `GC overhead limit exceeded` | GC làm việc liên tục mà gần như không dọn được gì | Thường là leak |
| `Metaspace` | Quá nhiều class | Tìm xem cái gì cứ tạo hoặc nạp lại class |
| `unable to create native thread` (JDK cũ: `unable to create new native thread`) | Hệ điều hành không cho thêm thread, hoặc hết RAM cho chúng | Dùng ít thread hơn, dùng pool, hoặc virtual thread |
| `Direct buffer memory` | Hết direct memory (Netty, NIO) | Đặt `-XX:MaxDirectMemorySize` và kiểm tra buffer có được trả lại không |

### 1.10 Cập nhật và mở rộng

**Trong container, heap nên to bao nhiêu?** Nếu không đặt gì, JVM chỉ dùng tối đa **25%** RAM của container (mặc định của `MaxRAMPercentage`). Khi container chỉ chạy một app Java, người ta thường đặt `-XX:MaxRAMPercentage=70` tới `75`. Phần còn lại dành cho bộ nhớ ngoài heap.

**Phần đầu của object nhỏ lại.** Object nào cũng có một phần đầu (header). Trên JVM 64-bit, giờ nó chỉ còn **8 byte** thay vì 12. Java 25 đưa vào chính thức (`-XX:+UseCompactObjectHeaders`), và **từ Java 27 được bật sẵn**. App có nhiều object nhỏ sẽ tốn ít heap hơn mà không phải sửa code.

**JRE ngày nay.** Từ JDK 11, Oracle không phát hành JRE riêng. Bạn có thể dùng `jlink` để đóng gói đúng module cần dùng, hoặc lấy image JRE của nhà khác như Eclipse Temurin.
