---
number: 44
title: "Coding patterns 1: arrays, strings, intervals"
core: "Most array problems are one of six patterns. First see which pattern it is. Then the code is short."
ideas:
- "Sorted input suggests **binary search** or **two pointers**."
- "\"The longest or shortest part (numbers next to each other)\"? A **sliding window**. With negative numbers: prefix sums (25.1)."
- "\"Top K\" suggests a **heap** of size K."
- "The size of the input tells you which Big-O is fast enough."
quiz:
- q: "When does a sliding window work, and when do you need prefix sums?"
  a: "A window works when making it longer always pushes the sum the same way, for example with positive numbers. With negative numbers that is not true. Then use prefix sums and a `HashMap`."
- q: "How do you find the first position with a value ≥ x in a sorted array?"
  a: "Binary search on the half-open range `[lo, hi)`: if `a[mid] < x` then `lo = mid + 1`, otherwise `hi = mid`. At the end `lo` is the answer, or `n` if there is none."
- q: "Why does finding the top K use a min-heap, not a max-heap?"
  a: "The heap holds the best K so far, and the weakest of them is on top. A better value simply replaces it, in O(log K). Total: O(n log K), with only K items in memory."
- q: "Why is `(lo + hi) / 2` a bug?"
  a: "`lo + hi` can overflow `int` for very large ranges. Use `lo + (hi - lo) / 2`."
sources:
- title: 'LeetCode 3: Longest Substring Without Repeating Characters'
  url: https://leetcode.com/problems/longest-substring-without-repeating-characters/
- title: 'LeetCode 56: Merge Intervals'
  url: https://leetcode.com/problems/merge-intervals/
- title: 'LeetCode 347: Top K Frequent Elements'
  url: https://leetcode.com/problems/top-k-frequent-elements/
- title: 'LeetCode 739: Daily Temperatures'
  url: https://leetcode.com/problems/daily-temperatures/
- title: 'LeetCode 1011: Capacity To Ship Packages Within D Days'
  url: https://leetcode.com/problems/capacity-to-ship-packages-within-d-days/
---

Every solution in chapters 44 and 45 was compiled and run on Java 21, with edge cases.

### 44.1 How to work through a problem in 30 minutes

1. **Repeat the problem** and ask: Can it be empty? Negative? Duplicated? Sorted? How large?
2. **Work an example by hand**, including an ugly one.
3. **Say the simple solution** and its Big-O, even if it is slow. It is your safety net.
4. **Look for the repeated work** and remove it with a pattern.
5. **Write the code** and talk while you write.
6. **Trace it** with your example, then with the empty and one-element cases. Say time and memory.

A working O(n²) solution is better than an unfinished O(n) one.

| n up to | Fast enough | Typical idea |
| --- | --- | --- |
| 20 | O(2ⁿ) | try everything, backtracking |
| 500 | O(n³) | DP over ranges |
| 5,000 | O(n²) | two loops, 2D DP |
| 10⁶ | O(n log n) | sort, heap, binary search |
| 10⁸ | O(n) | one pass, two pointers |
| larger | O(log n), O(1) | binary search on the answer, a formula |

### 44.2 Two pointers

**Problem:** in a **sorted** array, find two numbers that add up to `target`.

```java
static int[] pairWithSum(int[] a, int target) {
    int l = 0, r = a.length - 1;
    while (l < r) {
        long sum = (long) a[l] + a[r];
        if (sum == target) return new int[]{l, r};
        if (sum < target) l++; else r--;
    }
    return new int[0];
}
```

**Why it is right:** the sum is too small? Then `a[l]` is too small even with the biggest number that is left, so we can forget it. O(n) time, O(1) memory. If the array is not sorted, use a `HashMap` in O(n), or sort first.

### 44.3 Sliding window

**Problem:** the longest part of a string without a repeated character.

```java
static int longestUnique(String s) {
    Map<Character, Integer> last = new HashMap<>();
    int best = 0, start = 0;
    for (int end = 0; end < s.length(); end++) {
        Integer seen = last.put(s.charAt(end), end);
        if (seen != null && seen >= start) start = seen + 1;   // jump past the old one
        best = Math.max(best, end - start + 1);
    }
    return best;
}
```

```
s = "abba"
end=0 a  window [a]      best 1
end=1 b  window [ab]     best 2
end=2 b  seen at 1 ≥ start 0 → start=2, window [b]
end=3 a  seen at 0 < start 2 → ignore it, window [ba]   best 2
```

⚠️ The check `seen >= start` is the usual mistake. Without it, `"abba"` moves `start` backwards and gives 3.

### 44.4 Binary search, and searching for the answer

```java
static int lowerBound(int[] a, int x) {
    int lo = 0, hi = a.length;              // the answer is in [lo, hi]
    while (lo < hi) {
        int mid = lo + (hi - lo) / 2;
        if (a[mid] < x) lo = mid + 1; else hi = mid;
    }
    return lo;                              // a.length if every value is smaller
}
```

The same idea works when there is no array, only a question whose answer changes **once** from no to yes. **Problem:** the smallest ship capacity that delivers all packages in `days` days, in order.

```java
static int shipCapacity(int[] weights, int days) {
    int lo = 0, hi = 0;
    for (int w : weights) { lo = Math.max(lo, w); hi += w; }
    while (lo < hi) {
        int mid = lo + (hi - lo) / 2;
        if (daysNeeded(weights, mid) <= days) hi = mid; else lo = mid + 1;
    }
    return lo;
}
static int daysNeeded(int[] weights, int capacity) {
    int days = 1, load = 0;
    for (int w : weights) {
        if (load + w > capacity) { days++; load = 0; }
        load += w;
    }
    return days;
}
```

"Smallest X such that it is possible" is the phrase that should make you think of this.

### 44.5 Intervals

**Problem:** merge overlapping intervals. Sort by start, then each interval either touches the last one or begins a new one.

```java
static int[][] merge(int[][] in) {
    int[][] a = in.clone();
    Arrays.sort(a, Comparator.comparingInt(x -> x[0]));
    List<int[]> out = new ArrayList<>();
    for (int[] cur : a) {
        if (out.isEmpty() || out.getLast()[1] < cur[0]) out.add(cur.clone());
        else out.getLast()[1] = Math.max(out.getLast()[1], cur[1]);
    }
    return out.toArray(int[][]::new);
}
```

**Problem:** how many meeting rooms are needed? Keep the end times of running meetings in a heap.

```java
static int rooms(int[][] meetings) {
    int[][] a = meetings.clone();
    Arrays.sort(a, Comparator.comparingInt(x -> x[0]));
    PriorityQueue<Integer> ends = new PriorityQueue<>();
    for (int[] m : a) {
        if (!ends.isEmpty() && ends.peek() <= m[0]) ends.poll();   // a room is free again
        ends.add(m[1]);
    }
    return ends.size();
}
```

Ask whether `[1,3]` and `[3,5]` overlap. Here they merge, but they can share one room. Hotel nights behave like the rooms case (chapter 18).

### 44.6 Heap: top K

```java
static List<Integer> topK(int[] nums, int k) {
    Map<Integer, Integer> count = new HashMap<>();
    for (int n : nums) count.merge(n, 1, Integer::sum);
    PriorityQueue<Map.Entry<Integer, Integer>> heap =
        new PriorityQueue<>(Map.Entry.comparingByValue());       // the rarest on top
    for (var e : count.entrySet()) {
        heap.add(e);
        if (heap.size() > k) heap.poll();
    }
    return heap.stream().map(Map.Entry::getKey).toList();
}
```

O(n log k). This also answers "the 10 best-selling products from a log file too large for memory": only the counters and K items stay in memory.

### 44.7 Stack

**Problem:** are the brackets balanced?

```java
static boolean balanced(String s) {
    Deque<Character> open = new ArrayDeque<>();
    for (char c : s.toCharArray()) {
        switch (c) {
            case '(' -> open.push(')');
            case '[' -> open.push(']');
            case '{' -> open.push('}');
            default  -> { if (open.isEmpty() || open.pop() != c) return false; }
        }
    }
    return open.isEmpty();
}
```

**Problem:** for each day, how many days until a warmer one? The stack holds the days still waiting, and their temperatures never go up from bottom to top (a **monotonic stack**).

```java
static int[] daysUntilWarmer(int[] t) {
    int[] answer = new int[t.length];
    Deque<Integer> waiting = new ArrayDeque<>();
    for (int i = 0; i < t.length; i++) {
        while (!waiting.isEmpty() && t[waiting.peek()] < t[i]) {
            int day = waiting.pop();
            answer[day] = i - day;
        }
        waiting.push(i);
    }
    return answer;
}
```

There is a loop inside a loop, but each day is pushed once and popped at most once, so it is **O(n)**. Expect to be asked why.

### 44.8 Which pattern?

| Words in the problem | Try |
| --- | --- |
| sorted, pair, in place | two pointers |
| longest / shortest contiguous part | sliding window |
| sum of a part, with negative numbers | prefix sum + `HashMap` (25.1) |
| smallest value that still works | binary search on the answer |
| overlapping times | sort by start, heap of ends |
| top K, K-th largest, merge K lists | heap |
| next greater, matching pairs | stack |
| seen before, count | `HashMap` / `HashSet` |
