---
number: 24
title: 'Bài code: Smallest Missing Positive'
core: "Dùng chính con số làm địa chỉ. Có N số thì đáp án luôn nằm từ 1 tới N+1."
ideas:
- "Số ≤ 0 hoặc > N không quan trọng. Bỏ qua."
- "Dùng thêm một mảng: thời gian O(N), bộ nhớ O(N)."
- "Đặt mỗi số vào đúng chỗ của nó: thời gian O(N), thêm bộ nhớ **O(1)**. Nhưng nó làm đổi mảng đầu vào."
quiz:
- q: Vì sao đáp án luôn nằm trong 1…N+1?
  a: "N số thì nhiều nhất là 1, 2, … N. Có đủ hết thì đáp án là N+1."
- q: Vì sao cách hoán đổi vẫn là O(N)?
  a: "Mỗi lần đổi chỗ đưa một số về đúng chỗ, và nó không bao giờ dời đi nữa. Nên nhiều nhất là N lần đổi."
sources:
- title: 'LeetCode 41: First Missing Positive'
  url: https://leetcode.com/problems/first-missing-positive/
---

**Đề bài:** tìm **số nguyên dương nhỏ nhất bị thiếu**. Mảng có thể có số âm, số 0, và số trùng.

🧪 **Ví dụ:** `[3,4,-1,1]` → **2**; `[1,2,0]` → **3**; `[7,8,9]` → **1**.

### Cách 1: sắp xếp (O(N log N), chưa đủ nhanh)

- Dùng `Arrays.sort(int[])`. ❌ Đừng dùng `Collections.sort`: nó biến từng `int` thành `Integer`, tốn thêm RAM.
- Rồi đi từ đầu tới cuối, so hai số cạnh nhau: `a[i+1]` có bằng `a[i]+1` không?

⚠️ **Lỗi dễ mắc, kèm test cho từng lỗi:**

| Lỗi | Test | Đúng phải là |
| --- | --- | --- |
| **Số trùng ở đầu** bị tưởng là khoảng trống | `[1,1,2,3,4,6]` | **5** |
| **Mảng không bắt đầu từ 1** | `[2,3,4]`, `[3,5]`, `[5,6,7]` | **1** |
| **Toàn âm / 0** | `[-1,-3]`, `[0,2,3]` | **1** |
| **Nhảy từ số âm qua mất số 1** (chỉ xét `a[0] > 1` là sót) | `[-3,2]`, `[-1,2,4]` | **1** |
| **Không có gap** | `[1,2,3]` | **4** |
| **Khoảng trống giữa số âm và số dương** chưa chắc là số bị thiếu | `[-1,1,2]` | **3** |
| Đáp án là `a[i]+1`, không phải `a[i+1]-1` | `[1,2,7]` | **3** |

**Bản đúng cuối:**

1. Bỏ qua mọi số ≤ 0. Không còn gì, hoặc số dương đầu tiên khác 1? Đáp án là **1**.
2. Đi tiếp. Chỗ nào `a[i+1] - a[i] > 1` thì đáp án là `a[i] + 1`.
3. Không có khoảng trống? Đáp án là `a[last] + 1`.

**Nghĩ theo thứ tự:** tìm **số dương đầu tiên**. Không phải 1? Trả về 1. Nếu phải, tìm **khoảng trống**. Không có? Lấy **số ngay sau số cuối**.

### Cách 2: O(N) (tốt hơn)

```java
int smallestMissingPositive(int[] a) {
    boolean[] seen = new boolean[a.length + 2];
    for (int x : a) {
        if (x > 0 && x < seen.length) seen[x] = true;   // bỏ qua âm / 0 / số lớn
    }
    for (int i = 1; i < seen.length; i++) {
        if (!seen[i]) return i;
    }
    return seen.length;   // không tới được vì mảng seen luôn có chỗ trống
}
```

- ⚠️ **Đừng** viết `else seen[...] = false`. Gặp `x` âm hoặc quá lớn là `ArrayIndexOutOfBounds`.
- **Vì sao đáp án luôn nằm trong `[1, N+1]`?** Từ 1 tới N+1 có N+1 số, mà mảng chỉ có N chỗ. Nên ít nhất 1 số bị thiếu (`1..N+1`). Đây là **nguyên lý chuồng bồ câu** (pigeonhole).
- Mảng `boolean` mới toàn là `false`. Và **số trùng không sao**: chúng chỉ đặt true lại đúng chỗ cũ.
- ❌ **Đừng viết cứng** kích thước mảng.
- **Big-O:** đi 2 lượt, O(2N), tức là **O(N)**. Bộ nhớ O(N) (mục 24.2 có cách O(1)).

### 24.1 📊 Vết chạy của cách O(N) với `[3, 4, -1, 1]`

```
 a      = [ 3,  4, -1,  1 ]            N = 4  ⇒ seen có kích thước N+2 = 6 (chỉ số 0..5)
 Duyệt a, đánh dấu số dương nằm trong (0, 6):
   3 → seen[3]=T    4 → seen[4]=T    -1 → bỏ qua    1 → seen[1]=T
 seen  = idx:  0   1   2   3   4   5
              F   T   F   T   T   F
 Duyệt i từ 1:  seen[1]=T ✔ → seen[2]=F ✘  ⇒ đáp án = 2
```

```
 [1, 2, 0]:  seen: 1=T 2=T 3=F ⇒ 3        [7, 8, 9]: seen[1]=F ⇒ 1        (đáp án luôn ∈ [1, N+1])
```

### 24.2 Cập nhật và mở rộng

**Với bộ nhớ O(1): đặt mỗi số vào đúng chỗ của nó.** Số `v` thuộc về vị trí `v - 1`.

```java
int firstMissingPositive(int[] a) {
    int n = a.length;
    for (int i = 0; i < n; i++) {
        while (a[i] >= 1 && a[i] <= n && a[a[i] - 1] != a[i]) {
            int j = a[i] - 1;                 // giữ chỉ số trước, rồi mới hoán đổi
            int t = a[j]; a[j] = a[i]; a[i] = t;
        }
    }
    for (int i = 0; i < n; i++) if (a[i] != i + 1) return i + 1;
    return n + 1;
}
```

Có `while` nằm trong `for`. Sao vẫn là O(N)? Mỗi lần đổi đưa một số về chỗ cuối cùng của nó, nên nhiều nhất N lần đổi. Còn `a[a[i]-1] != a[i]` chặn vòng lặp vô tận khi có số trùng.
