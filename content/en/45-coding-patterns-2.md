---
number: 45
title: "Coding patterns 2: lists, trees, graphs, DP"
core: "Trees and graphs: go wide (BFS) or go deep (DFS). Dynamic programming: solve small problems once and remember the answers."
ideas:
- "**BFS** (a queue) finds the shortest path when every step costs the same. **DFS** explores everything."
- "\"A must come before B\" is a **topological sort**."
- "For DP you need three things: what you store, how one answer comes from smaller ones, and where you start."
- "An LRU cache is a hash map plus a doubly linked list, and both operations are O(1)."
quiz:
- q: "BFS or DFS for the fewest steps in a maze?"
  a: "BFS. It visits everything at distance 1, then 2, and so on, so the first time it reaches the exit is the shortest way. If steps have different costs, use Dijkstra."
- q: "How do you detect a cycle in a linked list with O(1) memory?"
  a: "Two pointers, one moving 1 step and the other 2 steps. If they meet there is a cycle; if the fast one reaches the end there is none."
- q: "How do you know a problem is dynamic programming?"
  a: "It asks for the best value or for how many ways there are, and the simple recursion solves the same small problem again and again."
- q: "Why does an LRU cache need both a map and a linked list?"
  a: "The map finds an entry in O(1). The doubly linked list keeps the order of use and can move or remove an entry in O(1)."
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

### 45.1 Linked list: reverse, and find a cycle

```java
static class Node { int val; Node next; Node(int v, Node n) { val = v; next = n; } }

static Node reverse(Node head) {
    Node prev = null;
    while (head != null) {
        Node next = head.next;     // remember the rest before cutting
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

💡 A **dummy node** in front of the head removes most special cases when you merge or delete.

### 45.2 Trees: level by level, and checking a search tree

```java
static class Tree { int val; Tree left, right; Tree(int v, Tree l, Tree r) { val = v; left = l; right = r; } }

static List<List<Integer>> levels(Tree root) {
    List<List<Integer>> out = new ArrayList<>();
    Queue<Tree> queue = new ArrayDeque<>();
    if (root != null) queue.add(root);
    while (!queue.isEmpty()) {
        List<Integer> level = new ArrayList<>();
        for (int size = queue.size(); size > 0; size--) {      // exactly one level
            Tree t = queue.poll();
            level.add(t.val);
            if (t.left != null) queue.add(t.left);
            if (t.right != null) queue.add(t.right);
        }
        out.add(level);
    }
    return out;
}

static boolean isSearchTree(Tree t, long min, long max) {      // call with Long.MIN_VALUE, Long.MAX_VALUE
    if (t == null) return true;
    return min < t.val && t.val < max
        && isSearchTree(t.left, min, t.val)
        && isSearchTree(t.right, t.val, max);
}
```

⚠️ Comparing a node only with its two children is wrong. A node deep in the left part must also be smaller than the root, which is why the limits travel down.

### 45.3 Graph: count the islands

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
    g[r][c] = '0';                                   // mark as visited
    sink(g, r + 1, c); sink(g, r - 1, c); sink(g, r, c + 1); sink(g, r, c - 1);
}
```

O(rows × columns). It changes the input: say so, or use a `boolean[][]`. On a very large grid recursion can cause `StackOverflowError`, so use your own stack or queue.

### 45.4 Order with dependencies: topological sort

**Problem:** courses with prerequisites. Return a possible order, or an empty result if there is a cycle.

```java
static int[] order(int n, int[][] needs) {           // {course, prerequisite}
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
    return done == n ? out : new int[0];             // something is left over → a cycle
}
```

The same algorithm orders build tasks, database migrations and Spring beans, and finds circular dependencies.

### 45.5 Groups that join: union-find

```java
static class Groups {
    final int[] parent; int count;
    Groups(int n) { parent = new int[n]; count = n; for (int i = 0; i < n; i++) parent[i] = i; }
    int find(int x) {
        while (parent[x] != x) { parent[x] = parent[parent[x]]; x = parent[x]; }   // shorten the path
        return x;
    }
    boolean union(int a, int b) {
        int x = find(a), y = find(b);
        if (x == y) return false;                    // already together
        parent[x] = y; count--;
        return true;
    }
}
```

Use it when connections arrive one by one and you must answer "are these two connected?" or "how many groups are there?".

### 45.6 Backtracking: try, go deeper, undo

**Problem:** every set of numbers that adds up to `target`; a number may be used again.

```java
static List<List<Integer>> combinations(int[] nums, int target) {
    List<List<Integer>> out = new ArrayList<>();
    search(nums, 0, target, new ArrayList<>(), out);
    return out;
}
static void search(int[] nums, int from, int left, List<Integer> path, List<List<Integer>> out) {
    if (left == 0) { out.add(new ArrayList<>(path)); return; }   // copy it: path keeps changing
    for (int i = from; i < nums.length; i++) {
        if (nums[i] > left) continue;
        path.add(nums[i]);
        search(nums, i, left - nums[i], path, out);
        path.removeLast();                                       // undo
    }
}
```

The numbers must be positive, or the search never ends. Starting at `from` prevents `[2,3]` and `[3,2]` from both appearing.

### 45.7 Dynamic programming

**Problem:** the fewest coins that make `amount`.

1. **State:** `best[x]` = the fewest coins for the amount `x`.
2. **Rule:** `best[x] = 1 + min(best[x - coin])` over all coins.
3. **Start:** `best[0] = 0`, everything else "impossible".

```java
static int fewestCoins(int[] coins, int amount) {
    int[] best = new int[amount + 1];
    Arrays.fill(best, amount + 1);                   // larger than any real answer
    best[0] = 0;
    for (int x = 1; x <= amount; x++)
        for (int coin : coins)
            if (coin <= x) best[x] = Math.min(best[x], best[x - coin] + 1);
    return best[amount] > amount ? -1 : best[amount];
}
```

```
coins 1, 3, 4   amount 6
x      0  1  2  3  4  5  6
best   0  1  2  1  1  2  2      → 3 + 3
taking the largest coin first gives 4 + 1 + 1 = 3 coins, which is not the best
```

If you are stuck, write the plain recursion, then store results in a `Map`. That is already DP (top-down) and is accepted in an interview.

### 45.8 LRU cache

Short version, using what Java already has:

```java
static class LruShort<K, V> extends LinkedHashMap<K, V> {
    private final int capacity;
    LruShort(int capacity) { super(16, 0.75f, true); this.capacity = capacity; }   // true = order of use
    @Override protected boolean removeEldestEntry(Map.Entry<K, V> e) { return size() > capacity; }
}
```

Interviewers often ask for the inside:

```java
static class Lru {
    private static class Entry { int key, value; Entry prev, next; }
    private final Map<Integer, Entry> map = new HashMap<>();
    private final Entry head = new Entry(), tail = new Entry();   // dummies: newest after head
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

**Next questions:** Is it thread-safe? No: even `get` changes the list, so a read lock is not enough. In production use **Caffeine**. Why does the entry store its key? To remove it from the map when it is evicted.

### 45.9 A practice plan

| Week | Do | Problems |
| --- | --- | --- |
| 1 | Arrays, strings, hash map | Two Sum, 3Sum, Group Anagrams, 3, 560 |
| 2 | Binary search, intervals, heap, stack | 704, 33, 56, 253, 347, 739, 23 |
| 3 | Lists, trees, graphs | 206, 141, 102, 98, 236, 200, 207, 994 |
| 4 | Backtracking, DP, LRU | 39, 46, 70, 198, 322, 300, 1143, 146 |

Two problems a day, 30 minutes each. Stuck after 20 minutes: read the idea, close the page, write it yourself. Do it again three days later. The numbers are LeetCode problem numbers.
