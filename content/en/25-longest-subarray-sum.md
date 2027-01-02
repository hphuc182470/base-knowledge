---
number: 25
title: "Coding: Longest subarray with sum T"
core: "The sum of a part = the total up to its end − the total before its start. Remember the totals you have seen, and each step needs only one look."
ideas:
- "`sum(i..j) = prefix[j] − prefix[i−1]`, so look for `prefix[j] − T` in the map."
- "Store only the **first place** of each total, because you want the longest part."
- "Start with `map(0 → -1)`, so that a part from the very beginning counts too."
- "A **sliding window** works only when there are no negative numbers."
quiz:
- q: "Why not overwrite when the sum is already in the map?"
  a: "An earlier start means a longer part. If you write over it, you lose the best answer."
- q: "When does a sliding window fail?"
  a: "With negative numbers. A bigger window can then have a smaller sum, so you do not know when to make it smaller."
sources:
- title: 'LeetCode 560: Subarray Sum Equals K'
  url: https://leetcode.com/problems/subarray-sum-equals-k/
---

**The task:** you have `long[] A` and a target `T`, **also with negative numbers**. Find the **longest part (numbers next to each other)** with the sum T.

### The idea

- ❌ **No sliding window.** It works only **without negative numbers**. With them, a smaller window does not always have a smaller sum.
- ✅ **Prefix sum + HashMap.**

**Formula:**

```
sum(start..end) = prefix[end+1] − prefix[start] = T
⇒ prefix[start] = prefix[end+1] − T
```

In words: the total is now `cur`. Did I see the total `cur − T` **before**? Then the part in between has the sum T.

**The map:** total → **the first place** where you saw it. Start with `map.put(0L, 0)`: the total is 0 before the first number. (Here we count how many numbers were taken. With the index of the element it would be `0 → -1`. Same idea.)

```java
int longest(long[] a, long T) {
    Map<Long,Integer> first = new HashMap<>();
    first.put(0L, 0);
    long cur = 0; int max = 0;
    for (int i = 0; i < a.length; i++) {
        cur += a[i];
        if (first.containsKey(cur - T)) {
            max = Math.max(max, (i + 1) - first.get(cur - T));
        }
        first.putIfAbsent(cur, i + 1);       // keep only the first index
    }
    return max;
}
```

🧪 **Example:** `[1,-1,5,-2,3]`, `T=3` → **4** (the subarray `[1,-1,5,-2]` sums to 3).
Prefixes: 0,1,0,5,3,6. At i=3 (cur=3): look for `3−3=0` → the first index of 0 is 0 → length `4−0 = 4`.

**Notes:**

- Use **`long`** (avoids overflow).
- `containsKey` is **O(1)**. ❌ `containsValue` is O(N), and then everything is O(N²).
- **A Set is not enough.** It says only yes or no, but you need the **place** to know the length.
- ⚠️ **Easy mistakes:** mixing up key and value, `maxLength++` instead of the distance, `int` instead of `long`.

### 25.1 📊 A prefix-sum trace with `[1, -1, 5, -2, 3]`, T = 3

```
 i  a[i]  cur(prefix)  look for (cur − T)  in the map?       length = (i+1) − index   max
 -   -      0           -                   {0:0}              -                         0
 0   1      1          1−3 = -2             no                  -                         0     put(1 → 1)
 1  -1      0          0−3 = -3             no                  -                         0     (0 exists, keep first index)
 2   5      5          5−3 =  2             no                  -                         0     put(5 → 3)
 3  -2      3          3−3 =  0             yes: map[0]=0      (3+1) − 0 = 4              4     put(3 → 4)
 4   3      6          6−3 =  3             yes: map[3]=4      (4+1) − 4 = 1              4
 Result: 4       (subarray a[0..3] = [1,-1,5,-2], sum = 3)
```

```
 Picture it:  prefix:  0   1   0   5   3   6        The stretch (start..end) sums to T when
              index:   0   1   2   3   4   5        prefix[end+1] − prefix[start] = T
                       └─────────┘ at cur=3 (index 4) we see prefix 0 at index 0  ⇒ length 4
```

### 25.2 Updates and further notes

**What they may ask next**

| Question | Change |
| --- | --- |
| **How many** parts have the sum T? | The map stores **how often** you saw each total. Start with `0 → 1` |
| The **shortest** subarray with sum T | Store the **last** occurrence |
| Sum divisible by K | Store `((prefix % K) + K) % K` |

The sum can exceed `int`: use `long` for prefixes.
