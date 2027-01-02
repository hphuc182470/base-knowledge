---
number: 24
title: "Coding: Smallest Missing Positive"
core: "Use the values themselves as indexes: with N elements, the answer is certainly in 1…N+1."
ideas:
- "Values ≤ 0 or > N do not affect the answer and can be skipped."
- "With an extra array: O(N) time, O(N) memory."
- "By putting each number in its place: O(N) time, **O(1)** extra memory, but it modifies the input array."
quiz:
- q: "Why is the answer always in 1…N+1?"
  a: "N elements can cover at most the first N positive numbers. If they cover all of 1…N, the answer is N+1."
- q: "Why is the swapping version still O(N)?"
  a: "Each swap puts a number in its correct cell, and that number never moves again, so there are at most N swaps."
sources:
- title: 'LeetCode 41: First Missing Positive'
  url: https://leetcode.com/problems/first-missing-positive/
---

**Problem:** find the **smallest positive integer that is not in the array** (which may contain negatives, 0 and duplicates).

🧪 **Examples:** `[3,4,-1,1]` → **2**; `[1,2,0]` → **3**; `[7,8,9]` → **1**.

### Way 1 – Sort (O(N log N), misses the O(N) target)

- Use `Arrays.sort(int[])`. ❌ Not `Collections.sort`: it must **box** (`int`→`Integer`), costing extra RAM.
- After sorting, walk through comparing neighbours `a[i+1]` with `a[i]+1`.

⚠️ **Common mistakes (each with its own test case):**

| Mistake | Test | Should be |
| --- | --- | --- |
| **Duplicates at the start** treated as a gap | `[1,1,2,3,4,6]` | **5** |
| **Array does not start at 1** | `[2,3,4]`, `[3,5]`, `[5,6,7]` | **1** |
| **All negative / 0** | `[-1,-3]`, `[0,2,3]` | **1** |
| **A jump from negatives past 1** (checking only `a[0] > 1` misses it) | `[-3,2]`, `[-1,2,4]` | **1** |
| **No gap** | `[1,2,3]` | **4** |
| **A gap created by negatives** (a raw difference in value ≠ a missing positive) | `[-1,1,2]` | **3** |
| The answer is `a[i]+1`, not `a[i+1]-1` | `[1,2,7]` | **3** |

**The final correct version:**

1. Skip every number ≤ 0. If nothing is left, or the first positive is ≠ 1 → return **1**.
2. From there on, when `a[i+1] - a[i] > 1` → return `a[i] + 1`.
3. No gap → return `a[last] + 1`.

**A good order of thinking:** find the **first positive element** → if it ≠ 1, return 1 → then look for a **gap** → **final fallback**.

### Way 2 – O(N) (preferred)

```java
int smallestMissingPositive(int[] a) {
    boolean[] seen = new boolean[a.length + 2];
    for (int x : a) {
        if (x > 0 && x < seen.length) seen[x] = true;   // skip negatives / 0 / large numbers
    }
    for (int i = 1; i < seen.length; i++) {
        if (!seen[i]) return i;
    }
    return seen.length;   // unreachable, because seen always has an empty cell
}
```

- ⚠️ Do **not** write `else seen[...] = false`; it causes `ArrayIndexOutOfBounds` when `x` is negative or too large.
- **Why is the answer always in `[1, N+1]`?** (the **pigeonhole principle**) An array of N elements covers at most N positive numbers, so at least 1 number in `1..N+1` must be missing.
- A `boolean` array defaults to `false`, so "not set" = false; **duplicates take care of themselves**.
- ❌ **Do not hardcode** the array size from the problem's constraints.
- **Big-O:** 2 passes = O(2N) = **O(N)** (constants dropped). Memory O(N) (section 24.2 has an O(1) way).

### 24.1 📊 A trace of the O(N) way with `[3, 4, -1, 1]`

```
 a      = [ 3,   4, -1,  1 ]            N = 4  ⇒ seen has size N+2 = 6 (indexes 0..5)
 Walk a, marking positives in (0, 6):
   3 → seen[3]=T     4 → seen[4]=T    -1 → skip      1 → seen[1]=T
 seen  = idx:   0   1   2   3   4   5
               F   T   F   T   T   F
 Walk i from 1:  seen[1]=T ✔ → seen[2]=F ✘  ⇒ answer = 2
```

```
 [1, 2, 0]:  seen: 1=T 2=T 3=F ⇒ 3        [7, 8, 9]: seen[1]=F ⇒ 1        (the answer is always ∈ [1, N+1])
```

### 24.2 Updates and further notes

**The O(1) memory way: put each number in its own cell.** The number `v` belongs at index `v - 1`.

```java
int firstMissingPositive(int[] a) {
    int n = a.length;
    for (int i = 0; i < n; i++) {
        while (a[i] >= 1 && a[i] <= n && a[a[i] - 1] != a[i]) {
            int j = a[i] - 1;                 // save the index first, then swap
            int t = a[j]; a[j] = a[i]; a[i] = t;
        }
    }
    for (int i = 0; i < n; i++) if (a[i] != i + 1) return i + 1;
    return n + 1;
}
```

There is a `while` inside a `for`, yet it is still O(N): each swap puts at least one number in its correct place, so there are at most N swaps in total. The condition `a[a[i]-1] != a[i]` also prevents an endless loop with duplicates.
