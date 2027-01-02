---
number: 2
title: Garbage Collection (GC)
core: GC giữ lại những gì còn với tới được từ GC Roots và dọn phần còn lại; chọn GC là chọn giữa throughput, thời gian dừng và bộ nhớ.
ideas:
- Đa số object chết trẻ, nên heap chia **Young** (dọn thường xuyên, rẻ) và **Old** (dọn ít, đắt).
- '**Memory leak trong Java** là object không cần nữa nhưng vẫn còn đường tham chiếu từ GC Root.'
- '**G1** là lựa chọn cân bằng; **ZGC / Shenandoah** cho pause rất ngắn; **Parallel** cho batch cần throughput.'
- Đo bằng GC log trước khi chỉnh cờ. Phần lớn vấn đề GC là vấn đề của **code cấp phát quá nhiều** hoặc leak.
quiz:
- q: GC Root gồm những gì?
  a: Biến cục bộ trên stack của thread đang chạy, biến static của class đã nạp, tham chiếu từ JNI, và các monitor đang bị giữ.
- q: Vì sao hai object tham chiếu vòng vào nhau vẫn bị dọn?
  a: GC của Java xét khả năng với tới từ GC Root, không đếm tham chiếu. Không có đường từ root thì cả vòng đều là rác.
- q: Giai đoạn nào của G1 vẫn dừng app?
  a: Evacuation (copy object sống sang region mới) ở Young và Mixed GC, cùng các bước Initial Mark, Remark và một phần Cleanup. Chỉ concurrent marking chạy song song với app.
- q: Khi nào chọn ZGC?
  a: Khi cần pause dưới 1ms hoặc heap rất lớn, và chấp nhận tốn thêm CPU cùng bộ nhớ dự phòng.
sources:
- title: HotSpot GC Tuning Guide
  url: https://docs.oracle.com/en/java/javase/25/gctuning/
- title: 'JEP 439: Generational ZGC'
  url: https://openjdk.org/jeps/439
- title: 'JEP 521: Generational Shenandoah'
  url: https://openjdk.org/jeps/521
- title: 'JEP 523: G1 mặc định ở mọi môi trường'
  url: https://openjdk.org/jeps/523
---

### 2.1 Vòng đời của object

```
Eden → (Minor GC) → Survivor S0/S1 → (đủ tuổi) → Old Gen → (Major/Full GC khi Old đầy)
```

**Từng bước:**

1. Object mới sinh ra ở **Eden**.
2. Khi Eden đầy → **Minor GC**: object còn sống được chuyển sang **Survivor**; object chết bị xoá.
3. **S0 và S1 luân phiên** vai trò *From* / *To*: mỗi lần Minor GC, object sống sót được copy từ From sang To, và **tuổi (age) +1**.
4. Khi tuổi vượt ngưỡng (mặc định **15**, chỉnh bằng `-XX:MaxTenuringThreshold`) → được **thăng cấp lên Old Gen**.
5. Khi **Old đầy** → **Major / Full GC** (tốn hơn, ít xảy ra hơn).

💡 **Giả thuyết nền tảng (generational hypothesis):** "Phần lớn object chết rất trẻ". Ví dụ một request HTTP tạo hàng nghìn object tạm, xong request là bỏ hết. Nên dọn riêng vùng Young thường xuyên (rẻ) hiệu quả hơn dọn cả heap.

🧪 **Ví dụ cụ thể:**

- Request tạo `List<Dto>` 1000 phần tử → xong request, **cả list chết ở Eden** → Minor GC dọn rất rẻ.
- Cache `Map` giữ dữ liệu lâu dài → sống sót nhiều lần Minor GC → lên **Old**.

**Phân biệt:**

- **Minor GC:** chỉ dọn Young; thường xuyên; nhanh.
- **Major/Full GC:** dọn Old (Full = cả heap); ít hơn nhưng tốn hơn, dễ gây pause dài.
- G1 có **Mixed GC** (dọn Young + một số region Old) nên ranh giới Minor/Major mờ hơn.

### 2.2 Các loại GC

| GC | Đặc điểm | Dùng khi |
| --- | --- | --- |
| **Serial** (`-XX:+UseSerialGC`) | 1 luồng, **stop-the-world** (dừng app khi dọn). Trước JDK 27, JVM **tự chọn Serial** nếu máy/container chỉ có 1 CPU hoặc dưới 1792 MB RAM | App nhỏ, máy single-core |
| **Parallel** (`UseParallelGC`, default Java 8) | Nhiều luồng dọn, vẫn stop-the-world, ưu tiên **throughput** (tổng công việc/giây) | Batch job — không quan tâm pause lâu |
| **G1** (`UseG1GC`, default Java 9+) | Chia heap thành nhiều **region**; dọn **region nhiều rác nhất trước** (*Garbage First*); **đánh dấu** chạy concurrent cùng app, còn **bước copy object (evacuation) vẫn stop-the-world**; chỉnh pause bằng `MaxGCPauseMillis` | Server tổng quát (lựa chọn mặc định hợp lý) |
| **ZGC** (production từ Java 15) | Pause **dưới 1ms** **bất kể heap to cỡ nào**; dùng *colored pointers* + *load barrier*; tốn CPU hơn. Bản **generational** có từ Java 21, mặc định từ 23, và là chế độ duy nhất từ 24 | Latency-critical (trading, game), heap hàng trăm GB |

**Giải thích thêm về G1:**

- **IHOP** (*Initiating Heap Occupancy Percent*, khởi điểm **45%**): khi **vùng Old** chiếm tới ngưỡng này (tính trên tổng heap), G1 bắt đầu chu kỳ **concurrent marking** sớm để kịp dọn trước khi hết chỗ. Từ Java 9, G1 **tự điều chỉnh** ngưỡng (Adaptive IHOP), 45% chỉ là giá trị ban đầu.
- Bạn đặt mục tiêu `-XX:MaxGCPauseMillis=200`, G1 sẽ cố chọn số region vừa đủ để pause ≤ 200ms (là mục tiêu, không phải cam kết).

💡 **Chọn nhanh:** không biết chọn gì → G1. Cần pause cực thấp → ZGC. Chạy batch đêm → Parallel.

### 2.3 Chẩn đoán memory leak vs GC pressure

Hai bệnh có triệu chứng na ná nhau nhưng nguyên nhân khác hẳn:

| | Memory leak | GC pressure |
| --- | --- | --- |
| Biểu hiện | Heap **tăng dần**, **không giảm** sau Full GC | Minor GC **dày đặc**, CPU cho GC cao |
| Nguyên nhân | Object **còn được tham chiếu** (không dọn được) | **Allocation rate cao**: tạo quá nhiều object ngắn hạn |
| Đồ thị heap | Hình **cầu thang đi lên** | Hình **răng cưa** dày nhưng quay về mức cũ |

**Quy trình chẩn đoán thực tế (từng bước):**

1. **CloudWatch Container Insights**: xem trend memory của pod (tăng đều hay dao động).
2. **Xuất JFR** (Java Flight Recorder) → mở bằng **JMC** xem: *Allocation by Class*, *Old Object Sample*, *GC pause*.
3. Song song dùng **AppDynamics** xem usage của Old / Survivor / Young.
4. Cần xác định *ai giữ object*: lấy **heap dump** (`jmap -dump`, hoặc tự động bằng `-XX:+HeapDumpOnOutOfMemoryError`) rồi mở bằng **Eclipse MAT** (xem **Dominator Tree**, **Leak Suspects**, **GC roots**).

**Nguyên nhân leak hay gặp (kèm ví dụ):**

1. **static collection / cache không có eviction**

```java
public class UserCache {
    private static final Map<Long, User> CACHE = new HashMap<>(); // chỉ thêm, không bao giờ xoá
    public static void put(User u) { CACHE.put(u.getId(), u); }  // → phình mãi
}
```

✅ Sửa: dùng cache có giới hạn + TTL (Caffeine, Guava).

⚠️ **Không** thay bằng `WeakHashMap` cho ví dụ này: nó giữ **key** bằng weak reference, nên key `Long` không còn ai tham chiếu sẽ biến mất ở lần GC kế tiếp và cache gần như luôn trống. `WeakHashMap` chỉ hợp khi muốn gắn dữ liệu phụ theo vòng đời của chính object key.

2. **`ThreadLocal` không `remove()` trong thread pool**

```java
private static final ThreadLocal<UserContext> CTX = new ThreadLocal<>();
// Thread trong pool sống rất lâu → giá trị đặt vào vẫn bị giữ
try { CTX.set(ctx); handle(); }
finally { CTX.remove(); }   // ✅ bắt buộc dọn
```

3. **Resource không `close()`** (connection, stream) → dùng try-with-resources.
4. **Listener không unsubscribe** → publisher giữ reference tới listener mãi.
5. **Inner class giữ reference tới outer class** → outer không được giải phóng.

**Cách giảm GC pressure:**

- Tune `-Xmx`. Với Parallel/Serial có thể chỉnh thêm `-XX:NewRatio` (tỷ lệ Old:Young). Với **G1 thì đừng** cố định `-Xmn`/`NewRatio`: G1 tự co giãn Young để giữ mục tiêu pause, cố định là mất khả năng đó.
- Dùng `StringBuilder` thay vì nối `String` trong vòng lặp.
- Tránh **boxing** (`Integer` ↔ `int`) trong vòng lặp nóng.
- **Tái sử dụng object** chỉ với thứ **đắt để tạo** (buffer lớn, connection, thread). Object nhỏ ngắn hạn thì cứ tạo mới: chúng chết ở Eden nên rất rẻ, còn object pool tự viết lại dễ gây leak và bug.

**JFR vs heap dump:**

- **JFR:** như "camera hành trình" — ghi **theo thời gian** (thấy allocation pattern), overhead thấp (~1–2%).
- **Heap dump:** như "ảnh chụp" **một thời điểm** — cho biết *ai đang giữ bộ nhớ lúc đó* nhưng không cho biết diễn biến.

🎤 **Câu trả lời mẫu:** "Em phân biệt leak và pressure bằng đồ thị heap sau Full GC: nếu mức đáy tăng dần là leak, em lấy heap dump và xem Dominator Tree trong MAT. Nếu mức đáy ổn định nhưng Minor GC dày thì là allocation pressure, em dùng JFR xem Allocation by Class để tìm chỗ tạo object nhiều."

### 2.4 📊 Sơ đồ di chuyển của object qua Young / Old

```
Bước 1: object mới vào Eden
   Eden [a b c d e ......]   S0 [      ]   S1 [      ]   Old [         ]

Bước 2: Eden đầy → Minor GC. Sống: a, c.  Chết: b, d, e. Copy sống sang S0, tuổi=1
   Eden [..............]     S0 [a1 c1 ]   S1 [      ]   Old [         ]

Bước 3: Eden đầy lần nữa → Minor GC. Sống: c, f (a đã chết). Copy từ Eden+S0 sang S1, tuổi+1
   Eden [..............]     S0 [      ]   S1 [c2 f1 ]   Old [         ]

Bước N: c đủ tuổi (15) → lên Old
   Eden [..............]     S0 [      ]   S1 [ ...  ]   Old [c  ...   ]

Old đầy → Major/Full GC (chậm, có thể pause lâu)
```

💡 Trong mỗi lần Minor GC, **một trong S0/S1 luôn trống** (đóng vai "To" để nhận object sống sót).

### 2.5 📊 Sơ đồ G1: heap chia thành region

```
┌────┬────┬────┬────┬────┬────┬────┬────┐
│ E  │ E  │ S  │ O  │ O  │ E  │ H  │ H  │   E = Eden   S = Survivor
├────┼────┼────┼────┼────┼────┼────┼────┤   O = Old    H = Humongous (object rất to)
│ O  │ E  │ O  │ ·  │ O  │ S  │ ·  │ E  │   · = region trống
└────┴────┴────┴────┴────┴────┴────┴────┘
G1 không dọn cả heap một lần. Nó chấm điểm từng region (cái nào nhiều rác nhất)
và chỉ dọn một số region sao cho pause ≤ MaxGCPauseMillis.
```

**Chu kỳ của G1:** Young GC (thường xuyên) → khi Old đạt IHOP (45% heap lúc đầu) → **concurrent marking** (chạy cùng app) → **Mixed GC** (dọn Young + vài region Old nhiều rác) → lặp lại.

### 2.6 📊 Nhận dạng leak và pressure qua đồ thị heap

```
LEAK (mức đáy sau mỗi lần GC cứ nâng lên → cuối cùng OOM)
heap
 ▲                                          /\    ← OOM
 │                              /\    /\   /  \
 │                  /\    /\   /  \  /  \_/
 │      /\    /\   /  \  /  \_/    \/
 │ /\  /  \  /  \_/    \/
 │/  \/    \/
 └───────────────────────────────────────────▶ thời gian
   (đáy các răng cưa tăng dần)

PRESSURE (đáy ổn định, răng cưa dày → Minor GC nhiều, tốn CPU)
heap
 ▲ /\/\/\/\/\/\/\/\/\/\/\/\/\/\/\/\/\/\/\/\
 │/                                          (đáy luôn quay về mức cũ)
 └───────────────────────────────────────────▶ thời gian
```

### 2.7 Mở rộng: GC làm sao biết object nào "chết"? (GC Roots)

```
GC Roots (điểm xuất phát)             Heap
┌──────────────────────┐
│ biến cục bộ trên stack│──▶ A ──▶ B ──▶ C        ← còn đường đi từ root = SỐNG
│ biến static           │──▶ D
│ thread đang chạy      │
│ JNI references        │          E ──▶ F        ← không có đường từ root = CHẾT
└──────────────────────┘                           (dù E, F tham chiếu lẫn nhau)
```

- Java **không đếm tham chiếu**; nó đi từ root và **đánh dấu** mọi thứ với tới được (*mark*), phần còn lại bị dọn. Vì vậy **vòng tham chiếu** (E ↔ F) **không gây leak** nếu không còn root nào dẫn tới.
- **Leak trong Java = object vẫn còn đường từ root nhưng app không dùng nữa** (VD nằm trong static `Map`).

**Ba bước của một số GC:** *Mark* (đánh dấu sống) → *Sweep* (xoá chết) → *Compact* (dồn object sống lại cho liền, chống phân mảnh). Copying GC (như Young) gộp sweep+compact bằng cách **copy object sống sang vùng mới**.

### 2.8 Mở rộng: 4 loại reference

| Loại | Bị GC khi nào | Dùng cho |
| --- | --- | --- |
| **Strong** (`A a = new A()`) | Không bao giờ nếu còn tham chiếu | Mặc định |
| **Soft** | Chỉ khi **sắp thiếu RAM** | Cache nhạy bộ nhớ |
| **Weak** | **Lần GC kế tiếp** nếu không còn strong ref | `WeakHashMap`, tránh leak listener |
| **Phantom** | Không giữ object lại; được đưa vào `ReferenceQueue` khi object không còn với tới được (để làm cleanup) | Cleaner, giải phóng tài nguyên native |

### 2.9 Mở rộng: đọc nhanh một dòng GC log (G1)

```
[2.345s][info][gc] GC(12) Pause Young (Normal) (G1 Evacuation Pause) 512M->96M(1024M) 8.123ms
                            │     │                                   │     │   │      └ thời gian pause
                            │     │                                   │     │   └ tổng heap hiện có
                            │     │                                   │     └ dùng SAU GC
                            │     │                                   └ dùng TRƯỚC GC
                            │     └ loại pause   └ lý do
                            └ số thứ tự lần GC
```

- Mức dùng **sau GC** cứ tăng qua các lần → nghi **leak**. Pause dài bất thường → xem lại IHOP/`MaxGCPauseMillis`, hoặc cân nhắc ZGC.

### 2.10 📊 Sơ đồ chọn GC

```
Cần pause cực thấp (<1ms) hoặc heap rất lớn?
├─ Có ─▶ ZGC
└─ Không
     ├─ Job batch, chỉ cần throughput cao? ─▶ Parallel GC
     ├─ App rất nhỏ / 1 core? ───────────────▶ Serial GC
     └─ Còn lại (server web thông thường) ──▶ G1 (mặc định)
```

### 2.11 Cập nhật và mở rộng

**Shenandoah** là GC pause thấp thứ hai bên cạnh ZGC. Bản **generational** của nó là tính năng chính thức từ Java 25 (JEP 521). Một số bản dựng, trong đó có Oracle JDK, không kèm Shenandoah.

**G1 là mặc định ở mọi môi trường từ Java 27** (JEP 523). Trước đó, container 1 CPU hoặc dưới 1792 MB RAM âm thầm dùng Serial GC. Muốn biết chắc đang chạy GC nào:

```bash
java -XX:+PrintFlagsFinal -version | grep -E "Use(Serial|Parallel|G1|Z)GC"
jcmd <pid> VM.flags
```

**Object lên Old có thể sớm hơn 15 lần GC.** 15 là trần của `MaxTenuringThreshold`. JVM tự hạ ngưỡng khi Survivor đầy, và nếu Survivor không đủ chỗ thì object được đẩy thẳng lên Old (premature promotion).
