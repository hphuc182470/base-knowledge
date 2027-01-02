---
number: 2
title: Garbage Collection (GC)
core: "GC giữ lại mọi object nó đi tới được từ GC Root, và dọn phần còn lại. Chọn GC là chọn điều quan trọng nhất với bạn: làm được nhiều việc, dừng thật ngắn, hay tốn ít bộ nhớ."
ideas:
- "Đa số object chết sớm. Vì vậy heap chia hai phần: **Young** được dọn thường xuyên và rẻ, **Old** ít khi dọn và tốn kém hơn."
- "**Memory leak trong Java** là object bạn không cần nữa, nhưng GC Root vẫn đi tới được nó."
- "**G1** việc gì cũng khá. **ZGC / Shenandoah** chỉ dừng app trong chốc lát. **Parallel** làm được tổng lượng việc nhiều nhất, nên hợp với batch."
- "Hãy đọc GC log trước khi đổi bất kỳ cờ nào. Đa số \"lỗi GC\" thật ra là **code tạo quá nhiều object**, hoặc leak."
quiz:
- q: GC Root gồm những gì?
  a: "Biến cục bộ trên stack của thread đang chạy, biến static của class đã nạp, tham chiếu JNI, và khoá đang được giữ."
- q: Vì sao hai object tham chiếu vòng vào nhau vẫn bị dọn?
  a: "Java không đếm số tham chiếu. Nó bắt đầu từ GC Root và xem đi tới được đâu. Nếu không root nào dẫn tới hai object đó thì cả hai là rác."
- q: Giai đoạn nào của G1 vẫn dừng app?
  a: "App dừng khi G1 chép object còn sống sang region mới (evacuation), trong Young GC và Mixed GC. App cũng dừng ở Initial Mark, Remark và một phần Cleanup. Chỉ có concurrent marking là chạy song song với app."
- q: Khi nào chọn ZGC?
  a: "Khi app chỉ được dừng dưới 1ms, hoặc heap rất lớn. Cái giá là tốn thêm CPU và cần bộ nhớ dư."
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
2. Eden đầy thì **Minor GC** chạy. Object còn sống chuyển sang vùng **Survivor**. Object chết bị dọn.
3. **S0 và S1 thay phiên nhau** làm *From* và *To*. Mỗi lần Minor GC, object còn sống được chép từ From sang To, và **tuổi tăng thêm 1**.
4. Object đủ tuổi (mặc định **15**, `-XX:MaxTenuringThreshold`) thì **chuyển sang Old Gen**.
5. Khi **Old đầy**, **Major / Full GC** chạy. Nó tốn kém hơn và ít xảy ra hơn.

💡 **Ý tưởng phía sau:** "đa số object chết rất sớm" (generational hypothesis). Một HTTP request tạo ra hàng nghìn object nhỏ rồi vứt hết khi xong. Vì vậy chỉ dọn Young, và dọn thường xuyên, sẽ rẻ hơn dọn cả heap.

🧪 **Ví dụ cụ thể:**

- Một request tạo `List<Dto>` có 1000 phần tử. Request kết thúc và **cả danh sách chết ngay trong Eden**. Minor GC dọn nó gần như không tốn gì.
- Một `Map` dùng làm cache thì sống lâu. Nó qua được nhiều lần Minor GC rồi chuyển sang **Old**.

**Phân biệt:**

- **Minor GC:** chỉ dọn Young. Thường xuyên và nhanh.
- **Major/Full GC:** dọn Old (Full là dọn cả heap). Ít xảy ra, nhưng tốn hơn và có thể làm app dừng lâu.
- G1 còn có **Mixed GC**. Nó dọn Young và vài region Old cùng lúc, nên ranh giới Minor và Major không còn rõ.

### 2.2 Các loại GC

| GC | Đặc điểm | Dùng khi |
| --- | --- | --- |
| **Serial** (`-XX:+UseSerialGC`) | Một thread dọn, app phải dừng trong lúc dọn (**stop-the-world**). Trước JDK 27, JVM **tự chọn Serial** khi máy chỉ có 1 CPU hoặc dưới 1792 MB RAM | App nhỏ, máy một core |
| **Parallel** (`UseParallelGC`, mặc định ở Java 8) | Nhiều thread cùng dọn, app vẫn phải dừng. Tổng lượng việc làm được là nhiều nhất (**throughput**) | Batch, nơi dừng lâu cũng không sao |
| **G1** (`UseG1GC`, mặc định từ Java 9) | Chia heap thành nhiều **region** và dọn **region nhiều rác nhất trước** (*Garbage First*). Nó **đánh dấu** trong lúc app chạy, nhưng app **phải dừng khi nó chép object** (evacuation). Đặt mức dừng mong muốn bằng `MaxGCPauseMillis` | Server thông thường (lựa chọn đầu tiên hợp lý) |
| **ZGC** (production từ Java 15) | Chỉ dừng app **dưới 1ms**, **dù heap lớn cỡ nào**. Nó dùng *colored pointer* và *load barrier*, và tốn thêm CPU. Bản **generational** có từ Java 21, thành mặc định ở 23, và là bản duy nhất từ 24 | Việc cần trả lời thật nhanh (trading, game), heap hàng trăm GB |

**Giải thích thêm về G1:**

- **IHOP** (*Initiating Heap Occupancy Percent*) bắt đầu ở **45%**. Khi **Old** chiếm chừng đó so với cả heap, G1 bắt đầu **đánh dấu trong lúc app chạy**. Nó làm sớm để kịp xong trước khi heap đầy. Từ Java 9, G1 **tự chỉnh** con số này (Adaptive IHOP). 45% chỉ là giá trị ban đầu.
- Bạn đặt mục tiêu bằng `-XX:MaxGCPauseMillis=200`. G1 chỉ dọn số region vừa đủ trong khoảng 200ms. Đây là mục tiêu, không phải cam kết.

💡 **Chọn nhanh:** chưa chắc? G1. Cần dừng cực ngắn? ZGC. Batch chạy đêm? Parallel.

### 2.3 Chẩn đoán memory leak vs GC pressure

Hai bệnh này nhìn ngoài giống nhau, nhưng nguyên nhân khác hẳn:

| | Memory leak | GC pressure |
| --- | --- | --- |
| Bạn thấy gì | Heap **cứ tăng mãi** và **không giảm** sau Full GC | Minor GC chạy **rất dày** và tốn nhiều CPU |
| Vì sao | Có thứ gì đó **vẫn giữ object**, nên không dọn được | Code **tạo object quá nhanh**, đa số chỉ sống chốc lát |
| Biểu đồ | **Bậc thang** đi lên | **Răng cưa**: lên xuống, luôn về lại cùng một mức |

**Tìm nguyên nhân, từng bước:**

1. **CloudWatch Container Insights:** xem bộ nhớ của pod. Nó chỉ tăng, hay lên xuống?
2. **Lưu một bản ghi JFR** (Java Flight Recorder) rồi mở bằng **JMC**. Xem *Allocation by Class*, *Old Object Sample* và *GC pause*.
3. Cùng lúc đó, theo dõi Old / Survivor / Young trong **AppDynamics**.
4. Muốn biết *ai đang giữ object*? Lấy **heap dump** bằng `jmap -dump`, hoặc để JVM tự làm với `-XX:+HeapDumpOnOutOfMemoryError`. Mở bằng **Eclipse MAT** và xem **Dominator Tree**, **Leak Suspects**, **GC roots**.

**Nguyên nhân leak hay gặp, kèm ví dụ:**

1. **Collection static hoặc cache không bao giờ bỏ bớt thứ gì**

```java
public class UserCache {
    private static final Map<Long, User> CACHE = new HashMap<>(); // chỉ thêm, không bao giờ xoá
    public static void put(User u) { CACHE.put(u.getId(), u); }  // → phình mãi
}
```

✅ Cách chữa: dùng cache có giới hạn số lượng và có TTL (Caffeine, Guava).

⚠️ **Đừng** dùng `WeakHashMap` ở đây. Nó giữ **key** rất lỏng (weak). Không ai khác giữ key `Long` đó, nên lần GC sau sẽ dọn nó, và cache gần như luôn trống. `WeakHashMap` chỉ hợp khi muốn gắn thêm dữ liệu sống đúng bằng đời của object làm key.

2. **`ThreadLocal` không gọi `remove()` trong thread pool**

```java
private static final ThreadLocal<UserContext> CTX = new ThreadLocal<>();
// Thread trong pool sống rất lâu → giá trị đặt vào vẫn bị giữ
try { CTX.set(ctx); handle(); }
finally { CTX.remove(); }   // ✅ bắt buộc dọn
```

3. **Connection hoặc stream không ai đóng.** Dùng try-with-resources thay cho tự gọi `close()`.
4. **Listener không bao giờ được gỡ.** Bên phát sự kiện giữ chúng mãi.
5. **Inner class giữ object bên ngoài nó.** Object bên ngoài không bao giờ được dọn.

**Làm sao để GC đỡ việc:**

- Chọn `-Xmx` hợp lý. Với Parallel hoặc Serial, có thể chỉnh thêm `-XX:NewRatio` (Old lớn gấp mấy lần Young). Với **G1 thì đừng** đặt cứng `-Xmn` hay `NewRatio`: G1 tự đổi cỡ Young để giữ thời gian dừng ngắn.
- Trong vòng lặp, dùng `StringBuilder`. Đừng cộng `String` bằng `+`.
- Trong vòng lặp chạy rất nhiều lần, dùng `int`, đừng dùng `Integer` (**boxing** tạo thêm object).
- Chỉ **dùng lại object** khi nó **tốn kém để tạo**: buffer lớn, connection, thread. Object nhỏ thì cứ tạo: chúng chết trong Eden, gần như không tốn gì. Object pool tự viết hay gây leak và bug.

**JFR vs heap dump:**

- **JFR** là **đoạn phim** (camera hành trình). Nó ghi **theo thời gian**, nên bạn thấy object được tạo ra thế nào. Tốn rất ít (~1–2%).
- **Heap dump** là **tấm ảnh** chụp **một thời điểm**. Nó cho biết *ai đang giữ bộ nhớ lúc đó*, không cho biết vì sao ra nông nỗi ấy.

🎤 **Trả lời mẫu:** "Tôi nhìn biểu đồ heap sau Full GC. Nếu đáy cứ cao dần thì là leak. Tôi lấy heap dump và mở Dominator Tree trong MAT. Nếu đáy không đổi nhưng Minor GC chạy rất dày thì code tạo quá nhiều object. Khi đó tôi dùng Allocation by Class trong JFR để tìm ra chỗ nào."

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

💡 Sau mỗi lần Minor GC, **S0 hoặc S1 luôn có một cái trống**. Nó sẽ là vùng "To" cho lần sau.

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

**Một vòng của G1:** Young GC chạy thường xuyên. Old chạm IHOP (ban đầu là 45% heap). G1 **đánh dấu trong lúc app chạy**. Sau đó **Mixed GC** dọn Young và vài region Old nhiều rác. Rồi lặp lại.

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

- Java **không đếm tham chiếu**. Nó bắt đầu từ root và **đánh dấu** mọi thứ đi tới được. Phần còn lại bị dọn. Vì vậy hai object trỏ vào nhau (E ↔ F) **không phải leak** nếu không có root nào dẫn tới.
- **Leak trong Java** là object app không dùng nữa, nhưng vẫn có root dẫn tới. Ví dụ nó nằm trong một `Map` static.

**Ba bước của một số GC:** *Mark* đánh dấu object sống, *Sweep* quét object chết, *Compact* dồn object sống lại cho hết lỗ hổng. Ở Young, GC làm hai bước cuối cùng lúc: nó **chép object sống sang vùng mới**.

### 2.8 Mở rộng: 4 loại reference

| Loại | Bị GC khi nào | Dùng cho |
| --- | --- | --- |
| **Strong** (`A a = new A()`) | Không bao giờ, chừng nào còn thứ trỏ tới | Loại bình thường |
| **Soft** | Chỉ khi **RAM sắp hết** | Cache được phép co lại |
| **Weak** | Ở **lần GC kế tiếp**, nếu không có gì giữ chặt | `WeakHashMap`, listener không bị leak |
| **Phantom** | Không giữ object sống. Khi không còn ai tới được object, tham chiếu này vào `ReferenceQueue` để bạn dọn dẹp | Trả lại native memory (Cleaner) |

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

- Bộ nhớ dùng **sau GC** lần nào cũng cao hơn? Nghi **leak**. App dừng lâu hơn hẳn bình thường? Xem lại IHOP và `MaxGCPauseMillis`, hoặc nghĩ tới ZGC.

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

**Shenandoah** là GC thứ hai có thời gian dừng rất ngắn, bên cạnh ZGC. Bản **generational** của nó chính thức từ Java 25 (JEP 521). Một số bản JDK, như Oracle JDK, không có Shenandoah.

**Từ Java 27, G1 là mặc định ở mọi nơi** (JEP 523). Trước đó, container có 1 CPU hoặc dưới 1792 MB RAM dùng Serial GC mà không báo gì. Muốn biết chắc GC nào đang chạy:

```bash
java -XX:+PrintFlagsFinal -version | grep -E "Use(Serial|Parallel|G1|Z)GC"
jcmd <pid> VM.flags
```

**Object có thể vào Old trước khi qua 15 lần GC.** 15 là mức cao nhất của `MaxTenuringThreshold`. Khi Survivor đầy dần, JVM tự hạ con số này. Khi Survivor hết chỗ, object đi thẳng vào Old (premature promotion).
