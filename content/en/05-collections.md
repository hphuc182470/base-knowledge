---
number: 5
title: Collections
core: "Choosing a collection means choosing which operation must be fast: access by position, lookup by key, keeping order, or safety across threads."
ideas:
- "**HashMap** is O(1) on average thanks to hashing; an overlong bucket turns into a red-black tree so the worst case is O(log n)."
- "Keys need **consistent** `equals` and `hashCode`, and must not change value once in the map."
- "**ConcurrentHashMap** locks only the bucket being written; reads are almost lock-free. A separate `get` then `put` is still a race, so use `merge`/`compute`."
- "Start with `ArrayList`, `HashMap` and `ArrayDeque` by default; switch when you have a measured reason."
quiz:
- q: "What happens if you change a field used in hashCode after putting the key into a HashMap?"
  a: "The key sits in its old bucket while the new hash points to another, so get returns null even though the object is still in the map. That is a form of leak."
- q: "How do you create a HashMap that holds 1000 entries without resizing?"
  a: "HashMap.newHashMap(1000) since Java 19, or new HashMap<>(1334). The constructor argument is the capacity, not the number of entries."
- q: "Why does ConcurrentHashMap forbid null?"
  a: "A null from get would be ambiguous: is there no key, or a key with a null value? With several threads you cannot safely call containsKey to find out."
- q: "When should you use CopyOnWriteArrayList?"
  a: "When reads are very frequent and writes very rare, such as a listener list. Every write copies the whole array."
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
| Duplicates | allowed | **no** |
| Order | by index / insertion order | depends on the type |
| Access | `get(i)` | `contains()`, iterator |

**Common implementations:**

**ArrayList**: backed by an **array**.

- `get(i)` is **O(1)** (jumps straight to the position).
- Insert/remove in the **middle is O(n)** because the elements after it must be **shifted**.
- Good when you **read a lot**.

**LinkedList**: a **doubly linked list** (each node points to the previous and next node).

- Insert/remove at the **head/tail is O(1)**.
- In the **middle it is still O(n)** because you must **walk** to that position. `get(i)` is O(n) too.
- Rarely needed in practice; **`ArrayDeque`** is usually better for queues and stacks thanks to *cache locality* (the data sits side by side in RAM).

**HashSet**: internally a **`HashMap`** with key = the element and value = `PRESENT` (a shared dummy object).

- `add(x)` returns `true` if `map.put(x, PRESENT)` returns `null` (meaning it was not there).
- O(1) on average; worst case O(n); **O(log n)** since Java 8 thanks to treeification (see 5.2).

**LinkedHashSet:** keeps **insertion order** (uses more RAM for the extra linked list).
**TreeSet:** a **Red-Black Tree** (based on `TreeMap`), **sorted** automatically, O(log n).

⚠️ `List.contains(x)` is **always O(n)** (checks each element). If you test for membership often → use a **Set** (O(1)).

🧪 **A real example, permissions:** a user has 2 roles that both grant `ACCOUNT:VIEW`.

```java
Set<String> perms = new HashSet<>();
perms.addAll(roleA.getPermissions());   // [ACCOUNT:VIEW, ACCOUNT:EDIT]
perms.addAll(roleB.getPermissions());   // [ACCOUNT:VIEW, REPORT:VIEW]
// perms = {ACCOUNT:VIEW, ACCOUNT:EDIT, REPORT:VIEW}  → no duplicates
if (perms.contains("ACCOUNT:VIEW")) {...}   // O(1)
```

With a `List`, `ACCOUNT:VIEW` would appear twice and `contains` would be slow.

### 5.2 How HashMap / HashSet work

**`put(key, value)` step by step:**

1. Take the **key**'s `hashCode()`.
2. **Spread:** `h ^ (h >>> 16)` mixes the **high** bits into the **low** bits (the next step uses only the low bits; without mixing, many different keys would land in the same bucket).
3. `index = hash & (capacity - 1)`, equivalent to `hash % capacity` but faster. This works because **the capacity is always a power of 2**.
4. Look at the bucket at `index`:
   - **Empty** → write there.
   - **Has nodes** → compare `hash`, then `equals` on the **KEY** (not the value):
     - Same key → **update the value**.
     - Different key → **append to the end** of the bucket's list.
5. If the bucket has **>8 nodes** and the table has **≥64** buckets → the list becomes a **Red-Black Tree** (O(log n); this defends against *hash flooding*, where an attacker deliberately sends many keys with the same hash).
6. **Resize:** when `size > capacity × loadFactor (0.75)` → the capacity **doubles** and **every node is redistributed** (O(n), costly; the hash is stored in the node, so `hashCode()` is not called again). If you know the number of entries, use **`HashMap.newHashMap(n)`** (Java 19+). Do not write `new HashMap<>(n)`: that argument is the **capacity**, not the number of entries, so storing n entries still triggers a resize.

🧪 **With numbers:** capacity=16, loadFactor=0.75 → resizes after more than **12** entries → capacity becomes 32.
To hold 1000 entries without resizing: `HashMap.newHashMap(1000)` (Java 19+), or on older versions `new HashMap<>((int) Math.ceil(1000 / 0.75))` = `new HashMap<>(1334)` → the JVM rounds up to a power of 2, which is **2048** buckets.

**Remember:**

- **Capacity ≠ size:** capacity = number of buckets (16 by default); size = number of key-value pairs stored.
- `loadFactor 0.75` balances **RAM** (not too sparse) against the **number of collisions** (not too dense).
- A bucket is a **singly** linked list (not doubly).

⚠️ **Overriding `equals` but not `hashCode` breaks the contract:**

```java
class Point { int x, y; /* equals compares x,y but there is NO hashCode */ }
Set<Point> s = new HashSet<>();
s.add(new Point(1,2));
s.contains(new Point(1,2));   // false! the default hashCodes differ → a different bucket
```

**The contract:** if 2 objects are `equals`, their `hashCode`s **must** be equal.

### 5.3 ConcurrentHashMap compared with HashMap

**How locking changed across versions:**

- **Java 7:** **segment locking** (the map is split into 16 segments with 1 lock each).
- **Java 8+:** no segments; locking is **per bucket**:
  - **Empty bucket → uses CAS** (compare-and-swap) to place the node, **no lock**.
    - 💡 **Why CAS?** Between "check that the bucket is empty" and "write to it", another thread can slip in → a **lost update**. This is called **TOCTOU** (time-of-check to time-of-use). CAS merges check + write into **1 atomic CPU instruction** (`CMPXCHG`): it writes only if the value is still the expected one, and **retries on failure**.
  - **Bucket has nodes → `synchronized` on the first node** of that bucket (other buckets carry on in parallel).
  - **Resize:** **several threads may move buckets together**.

| | HashMap | ConcurrentHashMap |
| --- | --- | --- |
| Thread-safe | **no** (on Java 7 a resize could loop forever or lose data) | yes |
| null key/value | 1 null key, many null values | **forbidden** |
| Iterator | **fail-fast** (`ConcurrentModificationException`) | **weakly consistent**, does not throw |
| `size()` | exact | approximate (distributed counter) |

💡 **Why forbid null?** When `map.get(k)` returns `null` in a concurrent setting, you **cannot tell** "no such key" from "the key has a null value" (things may change between `containsKey` and `get`). Forbidding null gives every `null` one single meaning: "not there".

🧪 **Atomic compound action:**

```java
map.merge(word, 1, Integer::sum);          // ✅ atomic word count
// ❌ if (!map.containsKey(k)) map.put(k, v);  → a race between the 2 calls. Use putIfAbsent / computeIfAbsent
```

### 5.4 TreeSet / sorting

- By default it uses **natural ordering** (`Comparable`): Integers ascending. Insert `3,1,5,2,4` → iterates as `[1,2,3,4,5]` (a self-balancing BST walked **in order**).
- To reverse it: `new TreeSet<>(Comparator.reverseOrder())` → `[5,4,3,2,1]`.
- ⚠️ A custom object that does **not** implement `Comparable`, with **no** `Comparator` supplied → `ClassCastException` right at `add`.

**Comparable vs Comparator:**

| | Comparable | Comparator |
| --- | --- | --- |
| Method | `compareTo(other)` | `compare(a, b)` |
| Where it lives | **Inside** the class | **Outside** the class |
| Number of orderings | **Only 1** (the natural order) | **Many** |
| Works for classes you cannot modify | no | **yes** |

🧪 **Example:**

```java
class User implements Comparable<User> {
    public int compareTo(User o) { return this.name.compareTo(o.name); }   // default: by name
}
users.sort(Comparator.comparingInt(User::getAge));                         // another way: by age
users.sort(Comparator.comparing(User::getAge).thenComparing(User::getName)); // several criteria
```

### 5.5 Fail-fast vs Fail-safe

- **Fail-fast** (ArrayList, HashMap): the iterator remembers `modCount`; if the structure changes during iteration → it throws `ConcurrentModificationException` (which **exposes bugs early**). This is only **best effort**, not guaranteed: if a for-each over an ArrayList removes exactly the **second-to-last** element, the loop ends quietly without an error.

```java
for (String s : list) { if (s.isEmpty()) list.remove(s); }   // ❌ CME
Iterator<String> it = list.iterator();
while (it.hasNext()) { if (it.next().isEmpty()) it.remove(); }   // ✅ remove through the iterator
list.removeIf(String::isEmpty);                                  // ✅ shorter
```

- **Fail-safe / weakly consistent** (ConcurrentHashMap, CopyOnWriteArrayList): iterates over a **snapshot/view**; it **never crashes**, but **may miss** new changes.

### 5.6 Vector (legacy)

- Around since JDK 1.0; **every method is `synchronized`** → overhead even with a single thread.
- ⚠️ Still **not safe** for a *compound action* (check-then-act): `if (!v.contains(x)) v.add(x);` is two separate calls and can still race.
- **`Stack extends Vector`** is an example of bad design: by inheriting, Stack also gets `add(index, e)`, which breaks **LIFO** and violates Liskov.
- **Replacements:**
  - ArrayList (no thread safety needed);
  - `Collections.synchronizedList` or `CopyOnWriteArrayList` (thread safety needed);
  - `ArrayDeque` (stack/queue needed).

### 5.7 📊 The Collections hierarchy

```
Iterable
  └─ Collection
        ├─ List ──── ArrayList, LinkedList, Vector(legacy), CopyOnWriteArrayList
        ├─ Set  ──── HashSet ─▶ LinkedHashSet ;  SortedSet ─▶ TreeSet
        └─ Queue ─── PriorityQueue ; Deque ─▶ ArrayDeque, LinkedList
Map (does NOT extend Collection)
  ├─ HashMap ─▶ LinkedHashMap
  ├─ TreeMap (sorted)
  └─ ConcurrentHashMap (thread-safe)
```

### 5.8 📊 Memory layout: ArrayList vs LinkedList

```
ArrayList (one contiguous array)        LinkedList (scattered nodes, pointing to each other)
┌───┬───┬───┬───┬───┬───┐               ┌─────────┐   ┌─────────┐   ┌─────────┐
│ A │ B │ C │ D │   │   │               │ A       │◀─▶│ B       │◀─▶│ C       │
└───┴───┴───┴───┴───┴───┘               │prev/next│   │prev/next│   │prev/next│
get(2) = jump to slot 2: O(1)           └─────────┘   └─────────┘   └─────────┘
insert in the middle: shift slots: O(n) get(2): walk from the head via A,B,C: O(n)
(adjacent data → CPU cache friendly)    (pointers cost RAM, poor caching)
```

### 5.9 📊 Inside a HashMap

```
table (array of buckets, capacity = 16)
 index
  0 │ null
  1 │ [k1=v1] ──▶ [k17=v17] ──▶ null                    ← 2 keys in the same bucket (collision) → linked list
  2 │ null
  3 │ [k3=v3] ──▶ [..] ──▶ ... (>8 nodes and table ≥64) ──────────▶ becomes a RED-BLACK TREE
  ...
 15 │ [k15=v15]

put("abc", v):
  h = "abc".hashCode()   ─▶  spread: h ^ (h >>> 16)  ───▶  index = h & (16-1)
  bucket empty? write. Has nodes? compare hash, then equals(key):    same  → overwrite value; different → append
```

**Resize (size > 12 with capacity 16):**

```
capacity 16 ─▶ 32.  Each node's index is recomputed:  it either stays where it was, or moves to (old + 16)
```

💡 Because the capacity is always a power of 2, doubling leaves each node only **2 possible** new positions (decided by 1 extra bit).

### 5.10 📊 ConcurrentHashMap (Java 8+)

```
put(k, v):
   bucket empty? ──Yes──▶ CAS places the node (no lock). If the CAS loses ─▶ retry
        │
        No
        ▼
   synchronized(first node of the bucket)           ← locks only this bucket; the other 15 still run in parallel
        ▼
   walk the list/tree, insert or update
```

### 5.11 Complexity table (Big-O) to memorise

| Structure | get/contains | add | remove | Notes |
| --- | --- | --- | --- | --- |
| ArrayList | O(1) by index / O(n) contains | O(1) at the end (amortized), O(n) in the middle | O(n) |  |
| LinkedList | O(n) | O(1) at head/tail | O(1) if you hold the node |  |
| HashMap/HashSet | O(1) avg | O(1) avg | O(1) avg | Worst O(log n) (treeify) |
| TreeMap/TreeSet | O(log n) | O(log n) | O(log n) | Sorted |
| PriorityQueue | peek O(1) / contains **O(n)** | O(log n) | `poll()` O(log n) / `remove(Object)` **O(n)** | Binary heap |
| ArrayDeque | – | O(1) at both ends | O(1) at both ends | Replaces Stack/Queue |

### 5.12 Going further: PriorityQueue is a min-heap

```
Min-heap (parent always ≤ child)       Stored in an array:                      [1, 3, 2, 7, 4]
        1                               left child of i = 2i+1,                         right child = 2i+2
      /   \                                                     parent of i = (i-1)/2
     3     2
    / \
   7   4
poll() takes 1 (the root), moves the last element to the root, then "sifts down" → O(log n)
```

🧪 Used for "top K", scheduling and Dijkstra: `new PriorityQueue<>(Comparator.reverseOrder())` is a max-heap.

### 5.13 Going further: immutable collections

|  | How to create | What it really is |
| --- | --- | --- |
| `List.of(1,2,3)` | Java 9+ | **Truly immutable**, forbids null |
| `Collections.unmodifiableList(l)` |  | Only a **view that blocks writes**; change the original list and the view changes too |
| `List.copyOf(l)` | Java 10+ | An immutable copy |

### 5.14 Updates and further notes

**Sequenced Collections (Java 21).** `List`, `Deque`, `LinkedHashSet` and `LinkedHashMap` share the idea of working at both ends: lists, deques and sets have `getFirst()`, `getLast()`, `reversed()`, while maps use `firstEntry()`, `lastEntry()`, `reversed()`. No more `list.get(list.size() - 1)`.

**The red-black tree appears only when both conditions hold:** the bucket already has 8 nodes and a 9th is added, **and** the table has at least 64 buckets. With a smaller table, the HashMap resizes first.

**`List.of()` is shallowly immutable.** You cannot add, remove or replace elements, but a mutable element can still be changed itself. It also rejects `null`.
