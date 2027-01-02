---
number: 5
title: Collections
core: 'Chọn collection là chọn thao tác nào cần nhanh: truy cập theo vị trí, tìm theo key, giữ thứ tự, hay an toàn với nhiều thread.'
ideas:
- '**HashMap** O(1) trung bình nhờ hash; bucket quá dài thì chuyển thành cây đỏ-đen để tệ nhất là O(log n).'
- Key phải có `equals` và `hashCode` **nhất quán**, và không đổi giá trị sau khi đưa vào map.
- '**ConcurrentHashMap** chỉ khoá đúng bucket đang ghi; đọc gần như không khoá. `get` rồi `put` rời nhau vẫn là race, dùng `merge`/`compute`.'
- Mặc định hãy bắt đầu với `ArrayList`, `HashMap`, `ArrayDeque`; đổi khi có lý do đo được.
quiz:
- q: Sửa một field tham gia hashCode sau khi put vào HashMap thì sao?
  a: Key nằm ở bucket cũ nhưng hash mới trỏ bucket khác, nên get trả null dù object vẫn trong map. Đó là một dạng leak.
- q: HashMap chứa 1000 phần tử mà không resize thì khởi tạo thế nào?
  a: HashMap.newHashMap(1000) từ Java 19, hoặc new HashMap<>(1334). Tham số constructor là capacity, không phải số phần tử.
- q: Vì sao ConcurrentHashMap không cho null?
  a: 'get trả null sẽ mơ hồ: không có key, hay có key với giá trị null? Với nhiều thread, không thể gọi containsKey để kiểm tra lại một cách an toàn.'
- q: Khi nào dùng CopyOnWriteArrayList?
  a: Đọc rất nhiều, ghi rất hiếm, như danh sách listener. Mỗi lần ghi copy cả mảng.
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

**ArrayList** — dựa trên **mảng**.

- `get(i)` **O(1)** (nhảy thẳng tới vị trí).
- Insert/remove ở **giữa O(n)** vì phải **dời** các phần tử phía sau.
- Hợp khi **đọc nhiều**.

**LinkedList** — **doubly-linked list** (mỗi node trỏ tới node trước và sau).

- Insert/remove ở **đầu/cuối O(1)**.
- Ở **giữa vẫn O(n)** vì phải **duyệt** từ đầu tới vị trí đó. `get(i)` cũng O(n).
- Thực tế hiếm khi cần; **`ArrayDeque`** thường tốt hơn cho queue/stack nhờ *cache locality* (dữ liệu nằm liền nhau trong RAM).

**HashSet** — bên trong là một **`HashMap`**: key = phần tử, value = `PRESENT` (object giả dùng chung).

- `add(x)` trả `true` nếu `map.put(x, PRESENT)` trả `null` (tức chưa có).
- Trung bình O(1); worst case O(n); từ Java 8 là **O(log n)** nhờ treeify (xem 5.2).

**LinkedHashSet:** giữ **thứ tự chèn** (tốn RAM hơn do thêm danh sách liên kết).
**TreeSet:** **Red-Black Tree** (dựa trên `TreeMap`), tự **sort**, O(log n).

⚠️ `List.contains(x)` **luôn O(n)** (duyệt từng phần tử). Nếu cần check tồn tại thường xuyên → dùng **Set** (O(1)).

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
2. **Spread:** `h ^ (h >>> 16)` — trộn các bit **cao** xuống bit **thấp** (vì bước sau chỉ dùng các bit thấp; nếu không trộn thì nhiều key khác nhau dễ rơi vào cùng bucket).
3. `index = hash & (capacity - 1)` — tương đương `hash % capacity` nhưng nhanh hơn. Điều này đúng vì **capacity luôn là lũy thừa của 2**.
4. Xem bucket tại `index`:
   - **Rỗng** → ghi vào.
   - **Đã có node** → so `hash`, rồi so `equals` của **KEY** (không phải value):
     - Trùng key → **cập nhật value**.
     - Khác key → **thêm vào cuối list** của bucket.
5. Nếu bucket có **>8 node** và table **≥64** bucket → chuyển từ list sang **Red-Black Tree** (O(log n); chống tấn công *hash flooding* — kẻ xấu cố tình gửi nhiều key cùng hash).
6. **Resize:** khi `size > capacity × loadFactor (0.75)` → capacity **×2** và **phân bổ lại mọi node** (O(n), tốn; hash đã lưu sẵn trong node nên không gọi lại `hashCode()`). Nếu biết trước số phần tử, dùng **`HashMap.newHashMap(n)`** (Java 19+). Đừng viết `new HashMap<>(n)`: tham số đó là **capacity**, không phải số phần tử, nên chứa đủ n phần tử vẫn bị resize.

🧪 **Ví dụ số:** capacity=16, loadFactor=0.75 → resize khi vượt **12** phần tử → capacity lên 32.
Muốn chứa 1000 phần tử không resize: `HashMap.newHashMap(1000)` (Java 19+), hoặc bản cũ hơn `new HashMap<>((int) Math.ceil(1000 / 0.75))` = `new HashMap<>(1334)` → JVM làm tròn lên lũy thừa 2 là **2048** bucket.

**Ghi nhớ:**

- **Capacity ≠ size:** capacity = số bucket (mặc định 16); size = số cặp key-value đang có.
- `loadFactor 0.75` là điểm cân bằng giữa **RAM** (đừng quá thưa) và **số lần collision** (đừng quá dày).
- Bucket là **singly** linked list (không phải doubly).

⚠️ **Override `equals` mà không override `hashCode` → vi phạm contract:**

```java
class Point { int x, y; /* equals so sánh x,y nhưng KHÔNG có hashCode */ }
Set<Point> s = new HashSet<>();
s.add(new Point(1,2));
s.contains(new Point(1,2));   // false! hashCode mặc định khác nhau → rơi vào bucket khác
```

**Contract:** 2 object `equals` nhau thì **bắt buộc** `hashCode` bằng nhau.

### 5.3 ConcurrentHashMap & so sánh với HashMap

**Cách khoá qua các phiên bản:**

- **Java 7:** **segment locking** (chia map thành 16 segment, mỗi segment 1 lock).
- **Java 8+:** bỏ segment, khoá ở mức **từng bucket**:
  - **Bucket rỗng → dùng CAS** (compare-and-swap) để đặt node, **không lock**.
    - 💡 **Vì sao cần CAS?** Giữa bước "kiểm tra bucket rỗng" và "ghi vào", thread khác có thể chen vào → **mất update**. Hiện tượng này gọi là **TOCTOU** (time-of-check to time-of-use). CAS gộp "kiểm tra + ghi" thành **1 lệnh CPU atomic** (`CMPXCHG`): chỉ ghi nếu giá trị vẫn như mong đợi; **thua thì retry**.
  - **Bucket đã có node → `synchronized` trên node đầu** của bucket đó (các bucket khác vẫn chạy song song).
  - **Resize:** cho phép **nhiều thread cùng chuyển bucket**.

| | HashMap | ConcurrentHashMap |
| --- | --- | --- |
| Thread-safe | **không** (Java 7 có thể infinite loop khi resize, mất dữ liệu) | có |
| null key/value | 1 null key, nhiều null value | **cấm** |
| Iterator | **fail-fast** (`ConcurrentModificationException`) | **weakly consistent**, không throw |
| `size()` | chính xác | gần đúng (counter phân tán) |

💡 **Vì sao cấm null?** Khi `map.get(k)` trả `null`, trong môi trường concurrent bạn **không thể phân biệt** "không có key" với "key có value là null" (vì giữa `containsKey` và `get` có thể bị đổi). Cấm null để mọi `null` đều có nghĩa duy nhất: "không có".

🧪 **Atomic compound action:**

```java
map.merge(word, 1, Integer::sum);          // ✅ atomic đếm từ
// ❌ if (!map.containsKey(k)) map.put(k, v);  → race giữa 2 lệnh. Dùng putIfAbsent / computeIfAbsent
```

### 5.4 TreeSet / sorting

- Mặc định dùng **natural ordering** (`Comparable`): Integer tăng dần. Chèn `3,1,5,2,4` → duyệt ra `[1,2,3,4,5]` (BST tự cân bằng, duyệt **in-order**).
- Muốn đảo: `new TreeSet<>(Comparator.reverseOrder())` → `[5,4,3,2,1]`.
- ⚠️ Custom object **không** implement `Comparable` và **không** truyền `Comparator` → `ClassCastException` ngay lúc `add`.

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

- **Fail-fast** (ArrayList, HashMap): iterator ghi nhớ `modCount`; nếu cấu trúc bị đổi trong lúc duyệt → ném `ConcurrentModificationException` (giúp **lộ bug sớm**). Đây chỉ là **best-effort**, không được đảm bảo: xoá đúng phần tử **áp chót** của ArrayList trong for-each thì vòng lặp kết thúc êm, không ném lỗi.

```java
for (String s : list) { if (s.isEmpty()) list.remove(s); }   // ❌ CME
Iterator<String> it = list.iterator();
while (it.hasNext()) { if (it.next().isEmpty()) it.remove(); }   // ✅ xoá qua iterator
list.removeIf(String::isEmpty);                                  // ✅ gọn hơn
```

- **Fail-safe / weakly consistent** (ConcurrentHashMap, CopyOnWriteArrayList): duyệt trên **snapshot/view**, **không crash**, nhưng có thể **không thấy** thay đổi mới.

### 5.6 Vector (legacy)

- Có từ JDK 1.0, **mọi method đều `synchronized`** → tốn overhead dù chỉ 1 thread.
- ⚠️ Vẫn **không an toàn** cho *compound action* (check-then-act): `if (!v.contains(x)) v.add(x);` hai lệnh riêng lẻ vẫn bị race.
- **`Stack extends Vector`** là ví dụ thiết kế tệ: vì kế thừa, Stack có cả `add(index, e)` phá tính **LIFO**; vi phạm Liskov.
- **Thay thế:**
  - ArrayList (không cần thread-safe);
  - `Collections.synchronizedList` hoặc `CopyOnWriteArrayList` (cần thread-safe);
  - `ArrayDeque` (cần stack/queue).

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

💡 Vì capacity luôn là lũy thừa 2 nên khi nhân đôi, mỗi node chỉ có **2 khả năng** vị trí mới (xét 1 bit mới).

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

🧪 Dùng cho "top K", lập lịch, Dijkstra: `new PriorityQueue<>(Comparator.reverseOrder())` là max-heap.

### 5.13 Mở rộng: collection bất biến

| | Cách tạo | Bản chất |
| --- | --- | --- |
| `List.of(1,2,3)` | Java 9+ | **Thật sự bất biến**, cấm null |
| `Collections.unmodifiableList(l)` | | Chỉ là **"view" chặn ghi**; sửa list gốc thì view đổi theo |
| `List.copyOf(l)` | Java 10+ | Bản sao bất biến |

### 5.14 Cập nhật và mở rộng

**Sequenced Collections (Java 21).** `List`, `Deque`, `LinkedHashSet` có chung bộ method cho hai đầu: `getFirst()`, `getLast()`, `reversed()`. Với `LinkedHashMap` là `firstEntry()`, `lastEntry()`, `reversed()`. Không cần `list.get(list.size() - 1)` nữa.

**Cây đỏ-đen chỉ xuất hiện khi đủ hai điều kiện:** bucket đã có 8 node và thêm node thứ 9, **và** bảng có từ 64 bucket. Bảng nhỏ hơn thì HashMap resize trước.

**`List.of()` bất biến nông.** Không thêm, xoá, thay được phần tử, nhưng bản thân phần tử nếu mutable thì vẫn đổi được. Nó cũng không nhận `null`.
