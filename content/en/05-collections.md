---
number: 5
title: Collections
core: "To choose a collection, ask: what must be fast? Reading by position, finding by key, keeping an order, or being safe with many threads?"
ideas:
- "A **HashMap** finds a key in O(1) on average. If too many keys land in one bucket, that bucket becomes a red-black tree, so the worst case is O(log n)."
- "A key needs `equals` and `hashCode` that **agree with each other**. Never change a key after you put it in the map."
- "**ConcurrentHashMap** locks only the one bucket you write to. Reading needs almost no lock. But `get` and then `put` are two steps, so another thread can come in between. Use `merge`/`compute`."
- "Start with `ArrayList`, `HashMap` and `ArrayDeque`. Change only when you have measured a problem."
quiz:
- q: "What happens if you change a field used in hashCode after putting the key into a HashMap?"
  a: "The key still sits in its old bucket, but the new hash points to another one. So get returns null, although the object is still in the map. It is also a kind of leak."
- q: "How do you create a HashMap that holds 1000 entries without resizing?"
  a: "Use HashMap.newHashMap(1000) since Java 19, or new HashMap<>(1334). The number in the constructor is the number of buckets, not the number of entries."
- q: "Why does ConcurrentHashMap forbid null?"
  a: "If get returned null, you could not tell what it means: no such key, or a key with the value null? With many threads, asking containsKey does not help, because the map may change in between."
- q: "When should you use CopyOnWriteArrayList?"
  a: "When you read very often and write very rarely, for example a list of listeners. Every write copies the whole array."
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

**ArrayList** keeps its elements in an **array**.

- `get(i)` is **O(1)**: it jumps straight to the place.
- Adding or removing in the **middle is O(n)**, because everything after it must **move**.
- Good when you **read a lot**.

**LinkedList**: a **doubly linked list** (each node points to the previous and next node).

- Insert/remove at the **head/tail is O(1)**.
- In the **middle it is still O(n)**, because you must **walk** there first. `get(i)` is O(n) too.
- You rarely need it. For a queue or a stack, **`ArrayDeque`** is usually faster: its data lies side by side in RAM, and the CPU reads that quickly (*cache locality*).

**HashSet** is a **`HashMap`** inside. Your element is the key. The value is always the same dummy object, `PRESENT`.

- `add(x)` returns `true` when `map.put(x, PRESENT)` returns `null`. That means: it was not there before.
- O(1) on average. The worst case was O(n), and is **O(log n)** since Java 8 because long buckets become trees (see 5.2).

**LinkedHashSet** remembers the **order in which you added things**. It needs a bit more RAM for that.
**TreeSet** is always **sorted**. Inside it is a **Red-Black Tree** (a `TreeMap`), so everything is O(log n).

⚠️ `List.contains(x)` is **always O(n)**: it checks the elements one by one. If you often ask "is it in there?", use a **Set** (O(1)).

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
2. **Mix the bits:** `h ^ (h >>> 16)`. The next step looks only at the **low** bits, so this mixes the **high** bits into them. Without it, many different keys would land in the same bucket.
3. **Choose the bucket:** `index = hash & (capacity - 1)`. It gives the same result as `hash % capacity`, but faster. It works because **the capacity is always a power of 2**.
4. Look at the bucket at `index`:
   - **Empty:** write there.
   - **Not empty:** compare the `hash`, then `equals` on the **KEY** (not the value):
     - Same key: **replace the value**.
     - Different key: **add a new node at the end** of this bucket's list.
5. **Too many in one bucket:** with **>8 nodes** in the bucket and **≥64** buckets in the table, the list becomes a **Red-Black Tree** (O(log n)). This also stops *hash flooding*: an attacker who sends many keys with the same hash to make you slow.
6. **Resize:** when `size > capacity × loadFactor (0.75)`, the table becomes **twice as big** and **every node gets a new place**. This is O(n), so it is slow. (The hash is saved in the node, so `hashCode()` is not called again.) Do you know how many entries you need? Use **`HashMap.newHashMap(n)`** (Java 19+). Do not write `new HashMap<>(n)`: there, n is the number of **buckets**, so the map still has to grow.

🧪 **With numbers:** capacity=16 and loadFactor=0.75. After more than **12** entries the map grows to 32.
You want 1000 entries and no resize: `HashMap.newHashMap(1000)` (Java 19+). On older versions: `new HashMap<>((int) Math.ceil(1000 / 0.75))`, which is `new HashMap<>(1334)`. Java rounds up to a power of 2, so you get **2048** buckets.

**Remember:**

- **Capacity is not size.** Capacity is the number of buckets (16 by default). Size is the number of pairs you stored.
- `loadFactor 0.75` is a compromise. Lower wastes **RAM**. Higher puts **too many keys in one bucket**.
- A bucket is a **singly** linked list (not doubly).

⚠️ **If you write `equals` but forget `hashCode`, the map breaks:**

```java
class Point { int x, y; /* equals compares x,y but there is NO hashCode */ }
Set<Point> s = new HashSet<>();
s.add(new Point(1,2));
s.contains(new Point(1,2));   // false! the default hashCodes differ → a different bucket
```

**The rule:** if two objects are `equals`, their `hashCode`s **must** be the same.

### 5.3 ConcurrentHashMap compared with HashMap

**How it locks:**

- **Java 7:** the map is cut into 16 segments, with 1 lock for each (**segment locking**).
- **Java 8+:** no segments. It locks **one bucket at a time**:
  - **The bucket is empty:** it uses **CAS** (compare-and-swap) to put the node there, **without a lock**.
    - 💡 **Why CAS?** First you check "is it empty?", then you write. Between the two, another thread can write, and one of the two writes is lost. This gap is called **TOCTOU** (time-of-check to time-of-use). CAS does both in **1 single CPU instruction** (`CMPXCHG`): it writes only if the value is still what you expect. If not, it **tries again**.
  - **The bucket has nodes:** it uses `synchronized` on the **first node** of that bucket. The other buckets stay free.
  - **Resize:** **several threads can help** to move the buckets.

| | HashMap | ConcurrentHashMap |
| --- | --- | --- |
| Safe with many threads | **no** (on Java 7 a resize could loop for ever or lose data) | yes |
| null key/value | 1 null key, many null values | **forbidden** |
| Changing it during a loop | **fail-fast** (throws `ConcurrentModificationException`) | no error, but you may not see the change (**weakly consistent**) |
| `size()` | exact | about right (many small counters) |

💡 **Why no null?** When `map.get(k)` returns `null`, you **cannot tell** "there is no such key" from "the value is null". Calling `containsKey` first does not help: the map may change before you call `get`. Without null values, `null` always means one thing: "not there".

🧪 **Read and change in one safe step:**

```java
map.merge(word, 1, Integer::sum);          // ✅ atomic word count
// ❌ if (!map.containsKey(k)) map.put(k, v);  → a race between the 2 calls. Use putIfAbsent / computeIfAbsent
```

### 5.4 TreeSet / sorting

- Without a rule, it uses the **natural order** (`Comparable`): small numbers first. Add `3,1,5,2,4` and you read `[1,2,3,4,5]`.
- The other way round: `new TreeSet<>(Comparator.reverseOrder())` gives `[5,4,3,2,1]`.
- ⚠️ Your own class does **not** have `Comparable`, and you gave **no** `Comparator`? You get `ClassCastException` at the first `add`.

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

- **Fail-fast** (ArrayList, HashMap): the iterator remembers a number called `modCount`. If somebody changes the list during the loop, it throws `ConcurrentModificationException`. This is good: you **see the bug early**. But it is **not guaranteed**. If you remove exactly the **second-to-last** element in a for-each, the loop simply ends with no error.

```java
for (String s : list) { if (s.isEmpty()) list.remove(s); }   // ❌ CME
Iterator<String> it = list.iterator();
while (it.hasNext()) { if (it.next().isEmpty()) it.remove(); }   // ✅ remove through the iterator
list.removeIf(String::isEmpty);                                  // ✅ shorter
```

- **Fail-safe / weakly consistent** (ConcurrentHashMap, CopyOnWriteArrayList): the loop goes over a **copy or a live view**. It **never throws**, but it **may not see** new changes.

### 5.6 Vector (legacy)

- It is as old as JDK 1.0. **Every method is `synchronized`**, so you pay for a lock even with one thread.
- ⚠️ It is still **not safe** when you do two things together. `if (!v.contains(x)) v.add(x);` is two calls, and another thread can come in between.
- **`Stack extends Vector`** is a bad design. A stack should only give back the last thing you put in (**LIFO**). But it inherits `add(index, e)`, so you can put things in the middle. This breaks the Liskov rule.
- **Use these instead:**
  - `ArrayList`, when only one thread uses it;
  - `Collections.synchronizedList` or `CopyOnWriteArrayList`, when many threads use it;
  - `ArrayDeque`, for a stack or a queue.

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

💡 The capacity is always a power of 2. So when the table doubles, each node has only **2 possible** new places: the same index, or the same index plus the old capacity. One extra bit decides.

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

🧪 Good for "top K", for schedules and for Dijkstra. `new PriorityQueue<>(Comparator.reverseOrder())` gives you the biggest first (a max-heap).

### 5.13 Going further: immutable collections

|  | How to create | What it really is |
| --- | --- | --- |
| `List.of(1,2,3)` | Java 9+ | **Really cannot change**. No null allowed |
| `Collections.unmodifiableList(l)` |  | Only a **window with no write button**. Change the original list, and you see the change here too |
| `List.copyOf(l)` | Java 10+ | A copy that cannot change |

### 5.14 Updates and further notes

**Sequenced Collections (Java 21).** Now all ordered collections can work at both ends. Lists, deques and sets have `getFirst()`, `getLast()` and `reversed()`. Maps have `firstEntry()`, `lastEntry()` and `reversed()`. This covers `List`, `Deque`, `LinkedHashSet` and `LinkedHashMap`. No more `list.get(list.size() - 1)`.

**The tree needs both things:** the bucket already has 8 nodes and a 9th comes in, **and** the table has at least 64 buckets. If the table is smaller, the HashMap grows first.

**`List.of()` protects the list, not the things in it.** You cannot add, remove or replace. But if an element itself can change, it still can. It also refuses `null`.
