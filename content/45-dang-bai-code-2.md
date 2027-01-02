---
number: 45
title: "Dạng bài code 2: danh sách, cây, đồ thị, DP"
core: "Cây và đồ thị: đi rộng (BFS) hoặc đi sâu (DFS). Quy hoạch động: giải bài nhỏ một lần rồi nhớ kết quả."
ideas:
- "**BFS** (dùng queue) tìm đường ngắn nhất khi mọi bước có giá như nhau. **DFS** đi hết mọi ngả."
- "\"A phải xong trước B\" là **topological sort**."
- "Quy hoạch động cần ba thứ: lưu cái gì, một đáp án suy ra từ đáp án nhỏ hơn thế nào, và bắt đầu từ đâu."
- "LRU cache là hash map cộng danh sách liên kết đôi, cả hai thao tác đều O(1)."
quiz:
- q: "Tìm ít bước nhất trong mê cung thì dùng BFS hay DFS?"
  a: "BFS. Nó thăm hết các ô cách 1 bước, rồi 2 bước, cứ thế, nên lần đầu tới cửa ra là đường ngắn nhất. Nếu các bước có giá khác nhau thì dùng Dijkstra."
- q: "Phát hiện vòng lặp trong linked list với bộ nhớ O(1) thế nào?"
  a: "Hai con trỏ, một đi 1 bước, một đi 2 bước. Chúng gặp nhau là có vòng; con nhanh đi tới cuối là không có."
- q: "Làm sao biết một bài là quy hoạch động?"
  a: "Bài hỏi giá trị tốt nhất hoặc có bao nhiêu cách, và cách đệ quy đơn giản cứ giải đi giải lại cùng một bài nhỏ."
- q: "Vì sao LRU cache cần cả map lẫn danh sách liên kết?"
  a: "Map tìm phần tử trong O(1). Danh sách liên kết đôi giữ thứ tự sử dụng và chuyển chỗ hay xoá phần tử trong O(1)."
sources:
- title: 'LeetCode 200: Number of Islands'
  url: https://leetcode.com/problems/number-of-islands/
- title: 'LeetCode 207: Course Schedule'
  url: https://leetcode.com/problems/course-schedule/
- title: 'LeetCode 322: Coin Change'
  url: https://leetcode.com/problems/coin-change/
- title: 'LeetCode 146: LRU Cache'
  url: https://leetcode.com/problems/lru-cache/
---

### 45.1 Linked list: đảo ngược và tìm vòng lặp

```java
static class Node { int val; Node next; Node(int v, Node n) { val = v; next = n; } }

static Node reverse(Node head) {
    Node prev = null;
    while (head != null) {
        Node next = head.next;     // nhớ phần còn lại trước khi cắt
        head.next = prev;
        prev = head;
        head = next;
    }
    return prev;
}

static boolean hasCycle(Node head) {
    Node slow = head, fast = head;
    while (fast != null && fast.next != null) {
        slow = slow.next;
        fast = fast.next.next;
        if (slow == fast) return true;
    }
    return false;
}
```

💡 Một **node giả** đặt trước head giúp bỏ phần lớn trường hợp đặc biệt khi trộn hoặc xoá.

### 45.2 Cây: duyệt từng tầng và kiểm tra cây tìm kiếm

```java
static class Tree { int val; Tree left, right; Tree(int v, Tree l, Tree r) { val = v; left = l; right = r; } }

static List<List<Integer>> levels(Tree root) {
    List<List<Integer>> out = new ArrayList<>();
    Queue<Tree> queue = new ArrayDeque<>();
    if (root != null) queue.add(root);
    while (!queue.isEmpty()) {
        List<Integer> level = new ArrayList<>();
        for (int size = queue.size(); size > 0; size--) {      // đúng một tầng
            Tree t = queue.poll();
            level.add(t.val);
            if (t.left != null) queue.add(t.left);
            if (t.right != null) queue.add(t.right);
        }
        out.add(level);
    }
    return out;
}

static boolean isSearchTree(Tree t, long min, long max) {      // gọi với Long.MIN_VALUE, Long.MAX_VALUE
    if (t == null) return true;
    return min < t.val && t.val < max
        && isSearchTree(t.left, min, t.val)
        && isSearchTree(t.right, t.val, max);
}
```

⚠️ Chỉ so một node với hai con của nó là sai. Node nằm sâu bên trái vẫn phải nhỏ hơn gốc, vì vậy hai giới hạn phải được truyền xuống dưới.

### 45.3 Đồ thị: đếm số hòn đảo

```java
static int islands(char[][] g) {
    int count = 0;
    for (int r = 0; r < g.length; r++)
        for (int c = 0; c < g[0].length; c++)
            if (g[r][c] == '1') { count++; sink(g, r, c); }
    return count;
}
static void sink(char[][] g, int r, int c) {
    if (r < 0 || c < 0 || r == g.length || c == g[0].length || g[r][c] != '1') return;
    g[r][c] = '0';                                   // đánh dấu đã thăm
    sink(g, r + 1, c); sink(g, r - 1, c); sink(g, r, c + 1); sink(g, r, c - 1);
}
```

O(số hàng × số cột). Cách này sửa đầu vào: hãy nói ra, hoặc dùng `boolean[][]`. Lưới rất lớn thì đệ quy có thể gây `StackOverflowError`, khi đó tự dùng stack hoặc queue.

### 45.4 Thứ tự có phụ thuộc: topological sort

**Đề:** các môn học có môn tiên quyết. Trả về một thứ tự học được, hoặc kết quả rỗng nếu bị vòng.

```java
static int[] order(int n, int[][] needs) {           // {môn học, môn tiên quyết}
    List<List<Integer>> next = new ArrayList<>();
    for (int i = 0; i < n; i++) next.add(new ArrayList<>());
    int[] waitingFor = new int[n];
    for (int[] p : needs) { next.get(p[1]).add(p[0]); waitingFor[p[0]]++; }

    Queue<Integer> ready = new ArrayDeque<>();
    for (int i = 0; i < n; i++) if (waitingFor[i] == 0) ready.add(i);

    int[] out = new int[n];
    int done = 0;
    while (!ready.isEmpty()) {
        int course = ready.poll();
        out[done++] = course;
        for (int c : next.get(course)) if (--waitingFor[c] == 0) ready.add(c);
    }
    return done == n ? out : new int[0];             // còn sót môn → có vòng
}
```

Thuật toán này cũng dùng để xếp thứ tự task khi build, migration của database, bean của Spring, và để tìm phụ thuộc vòng.

### 45.5 Các nhóm nhập lại với nhau: union-find

```java
static class Groups {
    final int[] parent; int count;
    Groups(int n) { parent = new int[n]; count = n; for (int i = 0; i < n; i++) parent[i] = i; }
    int find(int x) {
        while (parent[x] != x) { parent[x] = parent[parent[x]]; x = parent[x]; }   // rút ngắn đường đi
        return x;
    }
    boolean union(int a, int b) {
        int x = find(a), y = find(b);
        if (x == y) return false;                    // đã chung nhóm
        parent[x] = y; count--;
        return true;
    }
}
```

Dùng khi các kết nối đến lần lượt và phải trả lời "hai cái này có nối với nhau không?" hoặc "có bao nhiêu nhóm?".

### 45.6 Backtracking: thử, đi sâu, hoàn lại

**Đề:** mọi bộ số có tổng bằng `target`; một số được dùng nhiều lần.

```java
static List<List<Integer>> combinations(int[] nums, int target) {
    List<List<Integer>> out = new ArrayList<>();
    search(nums, 0, target, new ArrayList<>(), out);
    return out;
}
static void search(int[] nums, int from, int left, List<Integer> path, List<List<Integer>> out) {
    if (left == 0) { out.add(new ArrayList<>(path)); return; }   // phải chép ra: path còn thay đổi
    for (int i = from; i < nums.length; i++) {
        if (nums[i] > left) continue;
        path.add(nums[i]);
        search(nums, i, left - nums[i], path, out);
        path.removeLast();                                       // hoàn lại
    }
}
```

Các số phải dương, nếu không việc tìm kiếm không bao giờ dừng. Bắt đầu từ `from` giúp `[2,3]` và `[3,2]` không cùng xuất hiện.

### 45.7 Quy hoạch động

**Đề:** số đồng xu ít nhất để được đúng `amount`.

1. **Trạng thái:** `best[x]` = số đồng xu ít nhất cho số tiền `x`.
2. **Quy tắc:** `best[x] = 1 + min(best[x - coin])` trên mọi loại xu.
3. **Ban đầu:** `best[0] = 0`, còn lại là "không làm được".

```java
static int fewestCoins(int[] coins, int amount) {
    int[] best = new int[amount + 1];
    Arrays.fill(best, amount + 1);                   // lớn hơn mọi đáp án thật
    best[0] = 0;
    for (int x = 1; x <= amount; x++)
        for (int coin : coins)
            if (coin <= x) best[x] = Math.min(best[x], best[x - coin] + 1);
    return best[amount] > amount ? -1 : best[amount];
}
```

```
xu 1, 3, 4   số tiền 6
x      0  1  2  3  4  5  6
best   0  1  2  1  1  2  2      → 3 + 3
lấy xu lớn nhất trước ra 4 + 1 + 1 = 3 đồng, không phải tốt nhất
```

Bí thì viết đệ quy bình thường, rồi lưu kết quả vào một `Map`. Đó đã là DP (từ trên xuống) và được chấp nhận khi phỏng vấn.

### 45.8 LRU cache

Bản ngắn, dùng thứ Java có sẵn:

```java
static class LruShort<K, V> extends LinkedHashMap<K, V> {
    private final int capacity;
    LruShort(int capacity) { super(16, 0.75f, true); this.capacity = capacity; }   // true = theo thứ tự sử dụng
    @Override protected boolean removeEldestEntry(Map.Entry<K, V> e) { return size() > capacity; }
}
```

Người phỏng vấn thường muốn xem phần bên trong:

```java
static class Lru {
    private static class Entry { int key, value; Entry prev, next; }
    private final Map<Integer, Entry> map = new HashMap<>();
    private final Entry head = new Entry(), tail = new Entry();   // node giả: mới nhất nằm sau head
    private final int capacity;

    Lru(int capacity) { this.capacity = capacity; head.next = tail; tail.prev = head; }

    int get(int key) {
        Entry e = map.get(key);
        if (e == null) return -1;
        unlink(e); addFirst(e);
        return e.value;
    }
    void put(int key, int value) {
        Entry e = map.get(key);
        if (e != null) { e.value = value; unlink(e); addFirst(e); return; }
        if (map.size() == capacity) { Entry old = tail.prev; unlink(old); map.remove(old.key); }
        e = new Entry(); e.key = key; e.value = value;
        map.put(key, e); addFirst(e);
    }
    private void unlink(Entry e) { e.prev.next = e.next; e.next.prev = e.prev; }
    private void addFirst(Entry e) { e.next = head.next; e.prev = head; head.next.prev = e; head.next = e; }
}
```

**Câu hỏi tiếp theo:** Có thread-safe không? Không: ngay cả `get` cũng sửa danh sách, nên read lock là chưa đủ. Production thì dùng **Caffeine**. Vì sao entry phải lưu cả key? Để xoá nó khỏi map khi bị đẩy ra.

### 45.9 Kế hoạch luyện tập

| Tuần | Nội dung | Bài |
| --- | --- | --- |
| 1 | Mảng, chuỗi, hash map | Two Sum, 3Sum, Group Anagrams, 3, 560 |
| 2 | Tìm nhị phân, khoảng thời gian, heap, stack | 704, 33, 56, 253, 347, 739, 23 |
| 3 | Danh sách, cây, đồ thị | 206, 141, 102, 98, 236, 200, 207, 994 |
| 4 | Backtracking, DP, LRU | 39, 46, 70, 198, 322, 300, 1143, 146 |

Mỗi ngày hai bài, mỗi bài 30 phút. Bí quá 20 phút thì đọc ý tưởng, đóng trang lại rồi tự viết. Ba ngày sau làm lại. Các con số là số bài trên LeetCode.
