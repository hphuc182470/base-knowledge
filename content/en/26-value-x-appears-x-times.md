---
number: 26
title: "Coding: Value X appears X times"
core: "For each value X, count how often it is there. Then choose the cheaper way: throw all of them away, or make it exactly X of them."
ideas:
- "Count frequencies with a map, O(N)."
- "Too few (`count < X`)? Compare: remove all (`count`), or add the missing ones (`X − count`). Take the smaller."
- "Too many (`count > X`)? Remove `count − X`."
- "Ask first: may I **add** numbers, or only **remove** them? Is an empty array fine?"
quiz:
- q: "The value 5 appears 2 times. How many operations are needed?"
  a: "min(2 to remove all, 3 to add) = 2."
- q: "Do you need to consider pairs of values together?"
  a: "No. One value does not change anything for another value. So you just add up the cheapest ways."
sources: []
---

**The task:** the array is **sorted**. In one move you **remove 1** number or **add 1** number. At the end, each value X that is left must be there **exactly X times**. How few moves do you need?

**Formula:** for each value X that appears `count` times:

```
cost(X) = min(|X − count|, count)
```

- `|X − count|`: how many moves to **get exactly X** of them.
- `count`: moves to **remove every** X.
- Take the cheaper one. Add it up over all values.

🧪 **Example `[1,1,3,4,4,4]`:**

| Value X | count | `\|X−count\|` | count (remove all) | cost |
| --- | --- | --- | --- | --- |
| 1 | 2 | 1 | 2 | **1** (remove one 1) |
| 3 | 1 | 2 | 1 | **1** (remove the 3) |
| 4 | 3 | 1 | 3 | **1** (insert one 4) |

**Total = 3.**

⚠️ **Easy mistakes when you count numbers that stand together:**

- At a new value you start again with **`occ = 0`** instead of `1`. Then the first number of the group is lost.
- You **forget the last group** after the loop (`put(countingNum, occ)`).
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
