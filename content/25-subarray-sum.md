---
number: 25
title: 'Bài code: Longest subarray sum = T'
core: "Tổng của một đoạn = tổng tới cuối đoạn − tổng trước khi vào đoạn. Nhớ các tổng đã gặp, thì mỗi bước chỉ cần tra một lần."
ideas:
- '`sum(i..j) = prefix[j] − prefix[i−1]`, nên tìm `prefix[j] − T` trong map.'
- "Chỉ lưu **chỗ đầu tiên** của mỗi tổng, vì bạn muốn đoạn dài nhất."
- "Khởi tạo `map(0 → -1)`, để đoạn bắt đầu ngay từ đầu cũng được tính."
- "**Sliding window** chỉ đúng khi không có số âm."
quiz:
- q: Vì sao không ghi đè khi tổng đã có trong map?
  a: "Bắt đầu sớm hơn nghĩa là đoạn dài hơn. Ghi đè là mất đáp án tốt nhất."
- q: Khi nào sliding window sai?
  a: "Khi có số âm. Lúc đó cửa sổ rộng hơn có thể có tổng nhỏ hơn, nên bạn không biết khi nào phải thu lại."
sources:
- title: 'LeetCode 560: Subarray Sum Equals K'
  url: https://leetcode.com/problems/subarray-sum-equals-k/
---

**Đề bài:** cho `long[] A` và đích `T`, **có cả số âm**. Tìm **đoạn dài nhất (các số đứng liền nhau)** có tổng bằng T.

### Ý tưởng

- ❌ **Không dùng sliding window.** Nó chỉ đúng khi **không có số âm**. Có số âm thì cửa sổ hẹp hơn chưa chắc tổng nhỏ hơn.
- ✅ **Prefix sum + HashMap.**

**Công thức:**

```
sum(start..end) = prefix[end+1] − prefix[start] = T
⇒ prefix[start] = prefix[end+1] − T
```

Nói bằng lời: tổng hiện tại là `cur`. Tôi đã từng gặp tổng `cur − T` **trước đây** chưa? Có thì đoạn ở giữa có tổng T.

**Map:** tổng → **chỗ đầu tiên** gặp nó. Khởi tạo `map.put(0L, 0)`: trước số đầu tiên thì tổng là 0. (Ở đây ta đếm số phần tử đã lấy. Nếu dùng vị trí phần tử thì là `0 → -1`. Cùng một ý.)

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
        first.putIfAbsent(cur, i + 1);       // chỉ giữ index đầu tiên
    }
    return max;
}
```

🧪 **Ví dụ:** `[1,-1,5,-2,3]`, `T=3` → **4** (đoạn `[1,-1,5,-2]` có tổng 3).
Prefix: 0,1,0,5,3,6. Tại i=3 (cur=3): tìm `3−3=0` → index đầu của 0 là 0 → độ dài `4−0 = 4`.

**Lưu ý:**

- Dùng **`long`** (tránh overflow).
- `containsKey` là **O(1)**. ❌ `containsValue` là O(N), thế là cả bài thành O(N²).
- **Set là chưa đủ.** Nó chỉ trả lời có hay không, mà bạn cần **vị trí** để tính độ dài.
- ⚠️ **Lỗi dễ mắc:** lẫn key với value, viết `maxLength++` thay vì tính khoảng cách, dùng `int` thay vì `long`.

### 25.1 📊 Vết chạy prefix-sum với `[1, -1, 5, -2, 3]`, T = 3

```
 i  a[i]  cur(prefix)  tìm (cur − T)   map đã có?        độ dài = (i+1) − index   max
 -   -      0           -               {0:0}              -                         0
 0   1      1          1−3 = -2         không               -                         0     put(1 → 1)
 1  -1      0          0−3 = -3         không               -                         0     (0 đã có, giữ index đầu)
 2   5      5          5−3 =  2         không               -                         0     put(5 → 3)
 3  -2      3          3−3 =  0         có: map[0]=0       (3+1) − 0 = 4              4     put(3 → 4)
 4   3      6          6−3 =  3         có: map[3]=4       (4+1) − 4 = 1              4
 Kết quả: 4  (đoạn a[0..3] = [1,-1,5,-2], tổng = 3)
```

```
 Hình dung:  prefix:  0   1   0   5   3   6        Đoạn (start..end) có tổng T khi
             index:   0   1   2   3   4   5        prefix[end+1] − prefix[start] = T
                      └─────────┘ tại cur=3 (index 4) ta thấy prefix 0 ở index 0 ⇒ đoạn dài 4
```

### 25.2 Cập nhật và mở rộng

**Họ có thể hỏi tiếp**

| Câu hỏi | Thay đổi |
| --- | --- |
| **Có bao nhiêu** đoạn có tổng T? | Map lưu **đã gặp mấy lần** mỗi tổng. Khởi tạo `0 → 1` |
| Đoạn **ngắn nhất** có tổng T | Lưu lần xuất hiện **cuối cùng** |
| Tổng chia hết cho K | Lưu `((prefix % K) + K) % K` |

Tổng có thể vượt `int`: dùng `long` cho prefix.
