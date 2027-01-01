---
number: 25
title: "Coding: Longest subarray with sum T"
part: F
core: "The sum of a subarray is the difference of two prefix sums; remember the sums you have seen and each position needs only one lookup."
ideas:
- "`sum(i..j) = prefix[j] − prefix[i−1]`, so look for `prefix[j] − T` in the map."
- "Store only the **first occurrence** of each sum, because you want the longest subarray."
- "Initialise `map(0 → -1)` so that subarrays starting at the beginning count."
- "A **sliding window** is only correct when all numbers are positive (or non-negative)."
quiz:
- q: "Why not overwrite when the sum is already in the map?"
  a: "A smaller index gives a longer subarray. Overwriting loses the answer."
- q: "When does a sliding window fail?"
  a: "With negative numbers. Widening the window no longer guarantees a larger sum, so you cannot tell when to shrink it."
sources:
- title: 'LeetCode 560: Subarray Sum Equals K'
  url: https://leetcode.com/problems/subarray-sum-equals-k/
---

**Problem:** `long[] A`, target `T`, **with negative numbers** → find the **longest contiguous subarray** whose sum = T.

### The idea

- ❌ **No sliding window** (only correct when elements are **non-negative**; with negatives, shrinking the window does not guarantee a smaller sum).
- ✅ **Prefix sum + HashMap.**

**Formula:**

```
sum(start..end) = prefix[end+1] − prefix[start] = T
⇒ prefix[start] = prefix[end+1] − T
```

In other words: at the current position with running sum `cur`, check whether an **earlier** prefix = `cur − T` exists. If so, the stretch between the two points sums to T.

**Map:** key = **prefix sum**, value = the **first index** where it appears (keeping the first index gives the **maximum** length). Initialise `map.put(0L, 0)` (the empty prefix; here index = number of elements taken, which is the same idea as `0 → -1` with element indexes).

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
- `containsKey` is **O(1)** (❌ not `containsValue`, which is O(N) → O(N²) overall).
- **A Set is not enough**, because you need the **index** to compute the length (a Set only answers yes/no).
- ⚠️ **Mistakes made before:** swapping key/value; `maxLength++` instead of computing the distance; `int` instead of `long`.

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

**Variants often asked next**

| Question | Change |
| --- | --- |
| **Count** the subarrays with sum T | The map stores **how many times** each sum appeared, initialised with `0 → 1` |
| The **shortest** subarray with sum T | Store the **last** occurrence |
| Sum divisible by K | Store `((prefix % K) + K) % K` |

The sum can exceed `int`: use `long` for prefixes.
