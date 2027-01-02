---
number: 5
title: Collections
core: "Muốn chọn collection, hãy hỏi: việc gì phải nhanh? Đọc theo vị trí, tìm theo key, giữ thứ tự, hay an toàn khi nhiều thread cùng dùng?"
ideas:
- "**HashMap** tìm key trung bình O(1). Nếu quá nhiều key rơi vào một bucket, bucket đó biến thành cây đỏ đen, nên trường hợp xấu nhất là O(log n)."
- "Key cần `equals` và `hashCode` **khớp nhau**. Đã bỏ key vào map thì đừng sửa nó nữa."
- "**ConcurrentHashMap** chỉ khoá đúng bucket đang ghi. Đọc thì gần như không cần khoá. Nhưng `get` rồi `put` là hai bước, thread khác có thể chen vào giữa. Hãy dùng `merge`/`compute`."
- "Cứ bắt đầu với `ArrayList`, `HashMap` và `ArrayDeque`. Chỉ đổi khi đã đo thấy vấn đề."
quiz:
- q: Sửa một field tham gia hashCode sau khi put vào HashMap thì sao?
  a: "Key vẫn nằm ở bucket cũ, nhưng hash mới lại chỉ sang bucket khác. Nên get trả về null dù object vẫn còn trong map. Đây cũng là một kiểu leak."
- q: HashMap chứa 1000 phần tử mà không resize thì khởi tạo thế nào?
  a: "Dùng HashMap.newHashMap(1000) từ Java 19, hoặc new HashMap<>(1334). Con số trong constructor là số bucket, không phải số phần tử."
- q: Vì sao ConcurrentHashMap không cho null?
  a: "Nếu get trả về null, bạn không biết nghĩa là gì: không có key, hay có key mà value là null? Khi nhiều thread cùng chạy, hỏi thêm containsKey cũng vô ích, vì map có thể đổi ở giữa."
- q: Khi nào dùng CopyOnWriteArrayList?
  a: "Khi đọc rất nhiều mà ghi rất ít, ví dụ danh sách listener. Mỗi lần ghi là chép lại cả mảng."
sources:
- title: Javadoc HashMap
  url: https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/HashMap.html
- title: Javadoc ConcurrentHashMap
  url: https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/ConcurrentHashMap.html
- title: 'JEP 431: Sequenced Collections'
  url: https://openjdk.org/jeps/431
---

### 5.1 List vs Set

| | List | Set |
| --- | --- | --- |
| Trùng phần tử | cho phép | **không** |
| Thứ tự | theo index / thứ tự chèn | tuỳ loại |
| Truy cập | `get(i)` | `contains()`, iterator |

**Các cài đặt thường gặp:**

**ArrayList** giữ phần tử trong một **mảng**.

- `get(i)` là **O(1)**: nhảy thẳng tới vị trí.
- Thêm hoặc xoá ở **giữa là O(n)**, vì mọi phần tử phía sau phải **dời chỗ**.
- Hợp khi **đọc nhiều**.

**LinkedList** — **doubly-linked list** (mỗi node trỏ tới node trước và sau).

- Insert/remove ở **đầu/cuối O(1)**.
- Ở **giữa vẫn là O(n)**, vì bạn phải **đi bộ** tới đó trước. `get(i)` cũng là O(n).
- Hiếm khi cần tới. Làm queue hay stack thì **`ArrayDeque`** thường nhanh hơn: dữ liệu nằm cạnh nhau trong RAM, CPU đọc rất nhanh (*cache locality*).

**HashSet** bên trong là một **`HashMap`**. Phần tử của bạn là key. Value luôn là một object giả, `PRESENT`.

- `add(x)` trả về `true` khi `map.put(x, PRESENT)` trả về `null`. Nghĩa là trước đó chưa có.
- Trung bình O(1). Xấu nhất từng là O(n), từ Java 8 là **O(log n)** vì bucket dài biến thành cây (xem 5.2).

**LinkedHashSet** nhớ **thứ tự bạn thêm vào**. Đổi lại tốn thêm chút RAM.
**TreeSet** luôn **được sắp xếp**. Bên trong là **cây đỏ đen** (một `TreeMap`), nên mọi thao tác là O(log n).

⚠️ `List.contains(x)` **luôn là O(n)**: nó xem từng phần tử một. Nếu hay phải hỏi "có trong đó không?", hãy dùng **Set** (O(1)).

🧪 **Ví dụ thực tế — permission:** user có 2 role đều cấp quyền `ACCOUNT:VIEW`.

```java
Set<String> perms = new HashSet<>();
perms.addAll(roleA.getPermissions());   // [ACCOUNT:VIEW, ACCOUNT:EDIT]
perms.addAll(roleB.getPermissions());   // [ACCOUNT:VIEW, REPORT:VIEW]
// perms = {ACCOUNT:VIEW, ACCOUNT:EDIT, REPORT:VIEW}  → không bị trùng
if (perms.contains("ACCOUNT:VIEW")) {...}   // O(1)
```

Nếu dùng `List` thì `ACCOUNT:VIEW` bị lặp 2 lần và `contains` chậm.

### 5.2 Cách HashMap / HashSet hoạt động

**Quy trình `put(key, value)` từng bước:**

1. Lấy `hashCode()` của **key**.
2. **Trộn bit:** `h ^ (h >>> 16)`. Bước sau chỉ nhìn các bit **thấp**, nên bước này trộn bit **cao** vào. Không trộn thì nhiều key khác nhau sẽ rơi vào cùng một bucket.
3. **Chọn bucket:** `index = hash & (capacity - 1)`. Kết quả giống `hash % capacity` nhưng nhanh hơn. Làm được vậy vì **capacity luôn là luỹ thừa của 2**.
4. Xem bucket tại `index`:
   - **Trống:** ghi vào đó.
   - **Có node rồi:** so `hash`, rồi so `equals` trên **KEY** (không phải value):
     - Trùng key: **thay value**.
     - Khác key: **thêm node mới vào cuối** danh sách của bucket.
5. **Một bucket quá đông:** khi bucket có **>8 node** và bảng có **≥64** bucket, danh sách biến thành **cây đỏ đen** (O(log n)). Cách này cũng chặn *hash flooding*: kẻ tấn công gửi thật nhiều key cùng hash để làm bạn chậm.
6. **Resize:** khi `size > capacity × loadFactor (0.75)`, bảng **to gấp đôi** và **mọi node được xếp lại chỗ**. Việc này là O(n), nên chậm. (Hash đã lưu sẵn trong node, nên `hashCode()` không bị gọi lại.) Biết trước số phần tử? Dùng **`HashMap.newHashMap(n)`** (Java 19+). Đừng viết `new HashMap<>(n)`: ở đó n là số **bucket**, nên map vẫn phải nới ra.

🧪 **Thử với số:** capacity=16, loadFactor=0.75. Quá **12** phần tử thì map nới lên 32.
Muốn chứa 1000 phần tử mà không phải nới: `HashMap.newHashMap(1000)` (Java 19+). Bản cũ hơn: `new HashMap<>((int) Math.ceil(1000 / 0.75))`, tức là `new HashMap<>(1334)`. Java làm tròn lên luỹ thừa của 2, nên được **2048** bucket.

**Ghi nhớ:**

- **Capacity không phải size.** Capacity là số bucket (mặc định 16). Size là số cặp key-value đã lưu.
- `loadFactor 0.75` là mức thoả hiệp. Thấp hơn thì phí **RAM**. Cao hơn thì **nhiều key chen vào một bucket**.
- Bucket là **singly** linked list (không phải doubly).

⚠️ **Viết `equals` mà quên `hashCode` thì map hỏng:**

```java
class Point { int x, y; /* equals so sánh x,y nhưng KHÔNG có hashCode */ }
Set<Point> s = new HashSet<>();
s.add(new Point(1,2));
s.contains(new Point(1,2));   // false! hashCode mặc định khác nhau → rơi vào bucket khác
```

**Luật:** hai object `equals` nhau thì `hashCode` **bắt buộc** bằng nhau.

### 5.3 ConcurrentHashMap & so sánh với HashMap

**Nó khoá thế nào:**

- **Java 7:** map chia thành 16 segment, mỗi segment 1 khoá (**segment locking**).
- **Java 8+:** không còn segment. Nó khoá **từng bucket một**:
  - **Bucket trống:** dùng **CAS** (compare-and-swap) để đặt node vào, **không cần khoá**.
    - 💡 **Vì sao cần CAS?** Bạn kiểm tra "có trống không?" rồi mới ghi. Ở giữa hai bước, thread khác có thể ghi vào, và một trong hai lần ghi bị mất. Khe hở này gọi là **TOCTOU** (time-of-check to time-of-use). CAS gộp cả hai thành **1 lệnh CPU duy nhất** (`CMPXCHG`): chỉ ghi nếu giá trị vẫn đúng như bạn nghĩ. Không đúng thì **thử lại**.
  - **Bucket đã có node:** dùng `synchronized` trên **node đầu tiên** của bucket đó. Các bucket khác vẫn rảnh.
  - **Resize:** **nhiều thread có thể cùng giúp** chuyển bucket.

| | HashMap | ConcurrentHashMap |
| --- | --- | --- |
| An toàn khi nhiều thread | **không** (Java 7 resize có thể lặp vô hạn hoặc mất dữ liệu) | có |
| null key/value | 1 null key, nhiều null value | **cấm** |
| Sửa trong lúc duyệt | **fail-fast** (ném `ConcurrentModificationException`) | không báo lỗi, nhưng có thể không thấy thay đổi (**weakly consistent**) |
| `size()` | chính xác | gần đúng (nhiều bộ đếm nhỏ) |

💡 **Vì sao cấm null?** Khi `map.get(k)` trả về `null`, bạn **không phân biệt được** "không có key" với "value là null". Gọi `containsKey` trước cũng vô ích: map có thể đổi trước khi bạn gọi `get`. Cấm null thì `null` luôn chỉ có một nghĩa: "không có".

🧪 **Đọc và sửa trong một bước an toàn:**

```java
map.merge(word, 1, Integer::sum);          // ✅ atomic đếm từ
// ❌ if (!map.containsKey(k)) map.put(k, v);  → race giữa 2 lệnh. Dùng putIfAbsent / computeIfAbsent
```

### 5.4 TreeSet / sorting

- Không nói gì thì nó dùng **thứ tự tự nhiên** (`Comparable`): số nhỏ trước. Thêm `3,1,5,2,4` thì đọc ra `[1,2,3,4,5]`.
- Muốn ngược lại: `new TreeSet<>(Comparator.reverseOrder())` cho ra `[5,4,3,2,1]`.
- ⚠️ Class của bạn **không** có `Comparable`, và bạn **không** đưa `Comparator`? Bạn gặp `ClassCastException` ngay lần `add` đầu tiên.

**Comparable vs Comparator:**

| | Comparable | Comparator |
| --- | --- | --- |
| Method | `compareTo(other)` | `compare(a, b)` |
| Nằm ở đâu | **Trong** class | **Ngoài** class |
| Số cách sắp xếp | **Chỉ 1** (thứ tự tự nhiên) | **Nhiều** cách |
| Dùng cho class không sửa được | không | **được** |

🧪 **Ví dụ:**

```java
class User implements Comparable<User> {
    public int compareTo(User o) { return this.name.compareTo(o.name); }   // mặc định: theo tên
}
users.sort(Comparator.comparingInt(User::getAge));                         // thêm cách: theo tuổi
users.sort(Comparator.comparing(User::getAge).thenComparing(User::getName)); // nhiều tiêu chí
```

### 5.5 Fail-fast vs Fail-safe

- **Fail-fast** (ArrayList, HashMap): iterator nhớ một con số tên là `modCount`. Nếu có ai sửa danh sách trong lúc duyệt, nó ném `ConcurrentModificationException`. Vậy là tốt: bạn **thấy bug sớm**. Nhưng **không đảm bảo** lúc nào cũng báo. Nếu xoá đúng phần tử **áp chót** trong for-each, vòng lặp kết thúc luôn mà không báo lỗi.

```java
for (String s : list) { if (s.isEmpty()) list.remove(s); }   // ❌ CME
Iterator<String> it = list.iterator();
while (it.hasNext()) { if (it.next().isEmpty()) it.remove(); }   // ✅ xoá qua iterator
list.removeIf(String::isEmpty);                                  // ✅ gọn hơn
```

- **Fail-safe / weakly consistent** (ConcurrentHashMap, CopyOnWriteArrayList): vòng lặp chạy trên **bản sao hoặc bản đang sống**. Nó **không bao giờ ném lỗi**, nhưng **có thể không thấy** thay đổi mới.

### 5.6 Vector (legacy)

- Có từ JDK 1.0. **Hàm nào cũng `synchronized`**, nên một thread cũng phải trả giá cho khoá.
- ⚠️ Vẫn **không an toàn** khi bạn làm hai việc liền nhau. `if (!v.contains(x)) v.add(x);` là hai lời gọi, thread khác có thể chen vào giữa.
- **`Stack extends Vector`** là thiết kế dở. Stack chỉ nên trả lại thứ vào sau cùng (**LIFO**). Nhưng nó thừa hưởng `add(index, e)`, nên bạn nhét được vào giữa. Vậy là vi phạm nguyên tắc Liskov.
- **Dùng thay thế:**
  - `ArrayList`, khi chỉ một thread dùng;
  - `Collections.synchronizedList` hoặc `CopyOnWriteArrayList`, khi nhiều thread dùng;
  - `ArrayDeque`, khi cần stack hoặc queue.

### 5.7 📊 Cây phân cấp Collections

```
Iterable
  └─ Collection
        ├─ List ──── ArrayList, LinkedList, Vector(legacy), CopyOnWriteArrayList
        ├─ Set  ──── HashSet ─▶ LinkedHashSet ;  SortedSet ─▶ TreeSet
        └─ Queue ─── PriorityQueue ; Deque ─▶ ArrayDeque, LinkedList
Map (KHÔNG kế thừa Collection)
  ├─ HashMap ─▶ LinkedHashMap
  ├─ TreeMap (sorted)
  └─ ConcurrentHashMap (thread-safe)
```

### 5.8 📊 Sơ đồ bộ nhớ: ArrayList vs LinkedList

```
ArrayList (mảng liền khối)           LinkedList (các node rải rác, trỏ nhau)
┌───┬───┬───┬───┬───┬───┐            ┌──────┐   ┌──────┐   ┌──────┐
│ A │ B │ C │ D │   │   │            │ A    │◀─▶│ B    │◀─▶│ C    │
└───┴───┴───┴───┴───┴───┘            │prev/next│ │      │   │      │
get(2) = nhảy thẳng ô 2: O(1)        └──────┘   └──────┘   └──────┘
chèn giữa: dời các ô sau: O(n)        get(2): đi từ đầu qua A,B,C: O(n)
(dữ liệu liền kề → CPU cache tốt)     (con trỏ tốn RAM, cache kém)
```

### 5.9 📊 Sơ đồ bên trong HashMap

```
table (mảng bucket, capacity = 16)
 index
  0 │ null
  1 │ [k1=v1] ──▶ [k17=v17] ──▶ null          ← 2 key cùng bucket (collision) → nối list
  2 │ null
  3 │ [k3=v3] ──▶ [..] ──▶ ... (>8 node và table ≥64) ──▶ chuyển thành CÂY ĐỎ-ĐEN
  ...
 15 │ [k15=v15]

put("abc", v):
  h = "abc".hashCode()   ─▶  spread: h ^ (h >>> 16)  ─▶  index = h & (16-1)
  bucket rỗng? ghi vào. Có node? so hash rồi equals(key):  trùng → ghi đè value; khác → nối cuối
```

**Resize (size > 12 với capacity 16):**

```
capacity 16 ─▶ 32.  Mỗi node tính lại index mới:  hoặc ở nguyên vị trí cũ, hoặc dời sang (cũ + 16)
```

💡 Capacity luôn là luỹ thừa của 2. Vì vậy khi bảng to gấp đôi, mỗi node chỉ có **2 chỗ** có thể tới: chỗ cũ, hoặc chỗ cũ cộng capacity cũ. Một bit thêm vào sẽ quyết định.

### 5.10 📊 Sơ đồ ConcurrentHashMap (Java 8+)

```
put(k, v):
   bucket rỗng? ──Có──▶ CAS đặt node (không lock). Thua CAS ─▶ thử lại
        │
        Không
        ▼
   synchronized(node đầu của bucket)  ← chỉ khoá bucket này, 15 bucket còn lại vẫn chạy song song
        ▼
   duyệt list/cây, chèn hoặc cập nhật
```

### 5.11 Bảng độ phức tạp (Big-O) cần thuộc

| Cấu trúc | get/contains | add | remove | Ghi chú |
| --- | --- | --- | --- | --- |
| ArrayList | O(1) theo index / O(n) contains | O(1) cuối (amortized), O(n) giữa | O(n) | |
| LinkedList | O(n) | O(1) đầu/cuối | O(1) nếu có node | |
| HashMap/HashSet | O(1) TB | O(1) TB | O(1) TB | Worst O(log n) (treeify) |
| TreeMap/TreeSet | O(log n) | O(log n) | O(log n) | Có thứ tự |
| PriorityQueue | peek O(1) / contains **O(n)** | O(log n) | `poll()` O(log n) / `remove(Object)` **O(n)** | Heap nhị phân |
| ArrayDeque | – | O(1) hai đầu | O(1) hai đầu | Thay Stack/Queue |

### 5.12 Mở rộng: PriorityQueue là Min-Heap

```
Min-heap (cha luôn ≤ con)              Lưu trong mảng:  [1, 3, 2, 7, 4]
        1                               con trái của i = 2i+1,  con phải = 2i+2
      /   \                             cha của i = (i-1)/2
     3     2
    / \
   7   4
poll() lấy 1 (gốc), đưa phần tử cuối lên gốc rồi "sift down" → O(log n)
```

🧪 Hợp với "top K", xếp lịch và Dijkstra. `new PriorityQueue<>(Comparator.reverseOrder())` cho số lớn nhất ra trước (max-heap).

### 5.13 Mở rộng: collection bất biến

| | Cách tạo | Bản chất |
| --- | --- | --- |
| `List.of(1,2,3)` | Java 9+ | **Thật sự không sửa được**. Không nhận null |
| `Collections.unmodifiableList(l)` |  | Chỉ là **cửa kính để nhìn, không cho ghi**. Sửa danh sách gốc thì ở đây cũng thấy đổi |
| `List.copyOf(l)` | Java 10+ | Bản sao không sửa được |

### 5.14 Cập nhật và mở rộng

**Sequenced Collections (Java 21).** Giờ mọi collection có thứ tự đều làm việc được ở hai đầu. List, deque và set có `getFirst()`, `getLast()`, `reversed()`. Map có `firstEntry()`, `lastEntry()`, `reversed()`. Áp dụng cho `List`, `Deque`, `LinkedHashSet` và `LinkedHashMap`. Không cần `list.get(list.size() - 1)` nữa.

**Muốn thành cây phải đủ cả hai:** bucket đã có 8 node và node thứ 9 tới, **và** bảng có ít nhất 64 bucket. Bảng nhỏ hơn thì HashMap nới ra trước.

**`List.of()` bảo vệ danh sách, không bảo vệ thứ bên trong.** Bạn không thêm, xoá hay thay được. Nhưng nếu bản thân phần tử sửa được thì nó vẫn sửa được. Nó cũng không nhận `null`.
