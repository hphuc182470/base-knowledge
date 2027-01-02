---
number: 24
title: "Coding: Smallest Missing Positive"
core: "Use each number as an address. With N numbers, the answer is always between 1 and N+1."
ideas:
- "Numbers ≤ 0 or > N do not matter. Skip them."
- "With one more array: O(N) time and O(N) memory."
- "Put each number into its own place: O(N) time and **O(1)** extra memory. But it changes the input."
quiz:
- q: "Why is the answer always in 1…N+1?"
  a: "N numbers can be at most 1, 2, … N. If all of these are there, the answer is N+1."
- q: "Why is the swapping version still O(N)?"
  a: "Each swap brings a number to its place, and it never moves again. So there are at most N swaps."
sources:
- title: 'LeetCode 41: First Missing Positive'
  url: https://leetcode.com/problems/first-missing-positive/
---

**The task:** find the **smallest positive whole number that is missing**. The array can have negative numbers, 0, and doubles.

🧪 **Examples:** `[3,4,-1,1]` → **2**; `[1,2,0]` → **3**; `[7,8,9]` → **1**.

### Way 1: sort (O(N log N), not fast enough)

- Use `Arrays.sort(int[])`. ❌ Not `Collections.sort`: it turns each `int` into an `Integer` and needs more RAM.
- Then walk through it and compare neighbours: is `a[i+1]` equal to `a[i]+1`?

⚠️ **Easy mistakes, with a test for each:**

| Mistake | Test | Should be |
| --- | --- | --- |
| **Doubles at the start** look like a gap | `[1,1,2,3,4,6]` | **5** |
| **Array does not start at 1** | `[2,3,4]`, `[3,5]`, `[5,6,7]` | **1** |
| **All negative / 0** | `[-1,-3]`, `[0,2,3]` | **1** |
| **It jumps from negative over the 1** (`a[0] > 1` does not see this) | `[-3,2]`, `[-1,2,4]` | **1** |
| **No gap** | `[1,2,3]` | **4** |
| **A gap between negative and positive** is not always a missing number | `[-1,1,2]` | **3** |
| The answer is `a[i]+1`, not `a[i+1]-1` | `[1,2,7]` | **3** |

**The final correct version:**

1. Skip all numbers ≤ 0. Nothing left, or the first positive number is not 1? Then the answer is **1**.
2. Go on. Where `a[i+1] - a[i] > 1`, the answer is `a[i] + 1`.
3. No gap? The answer is `a[last] + 1`.

**Think in this order:** find the **first positive number**. Is it not 1? Return 1. If it is, look for a **gap**. No gap? Take the **number after the last one**.

### Way 2: O(N) (the better one)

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

- ⚠️ Do **not** write `else seen[...] = false`. With a negative or very big `x` you get `ArrayIndexOutOfBounds`.
- **Why is the answer always in `[1, N+1]`?** There are N+1 numbers from 1 to N+1, but the array has only N places. So at least 1 of them is missing (`1..N+1`). This is the **pigeonhole principle**.
- A new `boolean` array is full of `false`. And **doubles are no problem**: they set the same place to true again.
- ❌ **Do not write a fixed size** for the array.
- **Big-O:** you walk 2 times, O(2N), and that is **O(N)**. Memory O(N) (section 24.2 has a way with O(1)).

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

**With O(1) memory: put each number into its own place.** The number `v` belongs to index `v - 1`.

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

There is a `while` inside a `for`. Why is it still O(N)? Each swap brings one number to its final place, so there are at most N swaps. And `a[a[i]-1] != a[i]` stops an endless loop when there are doubles.
