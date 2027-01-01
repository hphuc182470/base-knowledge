---
number: 25
title: 'Bài code: Longest subarray sum = T'
part: F
core: Tổng đoạn con bằng hiệu hai tổng tiền tố; nhớ lại tổng đã gặp thì mỗi vị trí chỉ cần một lần tra.
ideas:
- '`sum(i..j) = prefix[j] − prefix[i−1]`, nên tìm `prefix[j] − T` trong map.'
- Chỉ lưu **lần xuất hiện đầu tiên** của mỗi tổng, vì cần đoạn dài nhất.
- Khởi tạo `map(0 → -1)` để tính được đoạn bắt đầu từ đầu mảng.
- '**Sliding window** chỉ đúng khi mọi số đều dương (hoặc không âm).'
quiz:
- q: Vì sao không ghi đè khi tổng đã có trong map?
  a: Chỉ số nhỏ hơn cho đoạn dài hơn. Ghi đè là làm mất đáp án.
- q: Khi nào sliding window sai?
  a: Khi có số âm. Mở rộng cửa sổ không còn chắc chắn làm tổng tăng, nên không biết khi nào nên thu lại.
sources:
- title: 'LeetCode 560: Subarray Sum Equals K'
  url: https://leetcode.com/problems/subarray-sum-equals-k/
---

**Đề:** `long[] A`, target `T`, **có số âm** → tìm **subarray liên tiếp dài nhất** có tổng = T.

### Ý tưởng

- ❌ **Không dùng sliding window** (chỉ đúng khi phần tử **không âm**; có số âm thì thu hẹp cửa sổ không đảm bảo giảm tổng).
- ✅ **Prefix sum + HashMap.**

**Công thức:**

```
sum(start..end) = prefix[end+1] − prefix[start] = T
⇒ prefix[start] = prefix[end+1] − T
```

Tức là: đứng tại vị trí hiện tại với tổng tích luỹ `cur`, tìm xem **trước đó** có prefix = `cur − T` không. Nếu có, đoạn giữa hai điểm đó có tổng = T.

**Map:** key = **prefix sum**, value = **index đầu tiên** xuất hiện (giữ index đầu để độ dài **tối đa**). Khởi tạo `map.put(0L, 0)` (prefix rỗng; ở đây index là số phần tử đã lấy, cùng ý với `0 → -1` khi dùng chỉ số phần tử).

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
- `containsKey` là **O(1)** (❌ không dùng `containsValue` O(N) → thành O(N²)).
- **Set không đủ** vì cần **index** để tính độ dài (Set chỉ trả có/không).
- ⚠️ **Lỗi đã gặp:** đảo key/value; `maxLength++` thay vì tính khoảng cách; dùng `int` thay `long`.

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

**Biến thể hay hỏi tiếp**

| Câu hỏi | Thay đổi |
| --- | --- |
| **Đếm** số đoạn có tổng T | Map lưu **số lần** xuất hiện của mỗi tổng, khởi tạo `0 → 1` |
| Đoạn **ngắn nhất** có tổng T | Lưu lần xuất hiện **cuối cùng** |
| Tổng chia hết cho K | Lưu `((prefix % K) + K) % K` |

Tổng có thể vượt `int`: dùng `long` cho prefix.
