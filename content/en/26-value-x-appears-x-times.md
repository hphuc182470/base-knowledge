---
number: 26
title: "Coding: Value X appears X times"
part: F
core: "For each value X, count how often it appears and choose the cheaper option: remove them all, or add/remove until there are exactly X."
ideas:
- "Count frequencies with a map, O(N)."
- "If `count < X`: compare `count` (remove all) with `X − count` (add) and take the smaller."
- "If `count > X`: remove `count − X`."
- "Clarify the question first: may you **add**, or only **remove**, and is an empty array valid?"
quiz:
- q: "The value 5 appears 2 times. How many operations are needed?"
  a: "min(2 to remove all, 3 to add) = 2."
- q: "Do you need to consider pairs of values together?"
  a: "No. Each value is independent, so the sum of the minimum costs is the answer."
sources: []
---

**Problem:** the array is **sorted**; each move **removes 1** or **inserts 1** element. Goal: every remaining value X must appear **exactly X times**. Find the minimum number of moves.

**Formula:** for each value X that appears `count` times:

```
cost(X) = min(|X − count|, count)
```

- `|X − count|`: moves to **bring it to exactly X** (insert if too few, remove if too many).
- `count`: moves to **remove every** X.
- Take the cheaper. The sum of the costs over all values = the answer.

🧪 **Example `[1,1,3,4,4,4]`:**

| Value X | count | `\|X−count\|` | count (remove all) | cost |
| --- | --- | --- | --- | --- |
| 1 | 2 | 1 | 2 | **1** (remove one 1) |
| 3 | 1 | 2 | 1 | **1** (remove the 3) |
| 4 | 3 | 1 | 3 | **1** (insert one 4) |

**Total = 3.**

⚠️ **Common mistakes when counting occurrences (sorted array, counting consecutive groups):**

- **Resetting `occ = 0`** instead of `1` on a new value (loses the first element of the group).
- **Forgetting to "close" the last group** after the loop (`put(countingNum, occ)`).
- **A wrong first formula:** `min(occNum, occTimes)`.

### 26.1 📊 A trace with `[1, 1, 3, 4, 4, 4]`

```
 Group by value:      1 → count 2       3 → count 1     4 → count 3
 cost(X) = min(|X − count|, count):
   X=1: min(|1−2|=1, 2) = 1   (remove one "1" ⇒ exactly 1 left)
   X=3: min(|3−1|=2, 1) = 1     (remove the "3")
   X=4: min(|4−3|=1, 3) = 1     (insert one "4"     ⇒ makes 4)
 Total = 3 moves.
```
