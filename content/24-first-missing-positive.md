---
number: 24
title: 'Bài code: Smallest Missing Positive'
core: 'Dùng chính giá trị làm chỉ số: mảng N phần tử thì đáp án chắc chắn nằm trong 1…N+1.'
ideas:
- Giá trị ≤ 0 hoặc > N không ảnh hưởng đáp án, bỏ qua được.
- 'Cách dùng thêm mảng: O(N) thời gian, O(N) bộ nhớ.'
- 'Cách đặt số vào đúng chỗ: O(N) thời gian, **O(1)** bộ nhớ thêm, nhưng sửa mảng đầu vào.'
quiz:
- q: Vì sao đáp án luôn nằm trong 1…N+1?
  a: N phần tử chỉ phủ được tối đa N số dương đầu tiên. Nếu phủ đủ 1…N thì đáp án là N+1.
- q: Vì sao cách hoán đổi vẫn là O(N)?
  a: Mỗi lần hoán đổi đưa một số về đúng ô và số đó không bị dời nữa, nên có tối đa N lần.
sources:
- title: 'LeetCode 41: First Missing Positive'
  url: https://leetcode.com/problems/first-missing-positive/
---

**Đề:** tìm **số nguyên dương nhỏ nhất không có trong mảng** (mảng có số âm, 0, trùng).

🧪 **Ví dụ:** `[3,4,-1,1]` → **2**; `[1,2,0]` → **3**; `[7,8,9]` → **1**.

### Cách 1 – Sort (O(N log N), không đạt target O(N))

- Dùng `Arrays.sort(int[])`. ❌ Không dùng `Collections.sort`: phải **box** (`int`→`Integer`), tốn thêm RAM.
- Sau khi sort, duyệt so sánh phần tử liền kề `a[i+1]` với `a[i]+1`.

⚠️ **Các lỗi hay gặp (mỗi lỗi có 1 test case tương ứng):**

| Lỗi | Test | Đúng phải là |
| --- | --- | --- |
| **Trùng ở đầu** bị coi là có gap | `[1,1,2,3,4,6]` | **5** |
| **Mảng không bắt đầu từ 1** | `[2,3,4]`, `[3,5]`, `[5,6,7]` | **1** |
| **Toàn âm / 0** | `[-1,-3]`, `[0,2,3]` | **1** |
| **Nhảy từ số âm qua số 1** (chỉ xét `a[0] > 1` là sót) | `[-3,2]`, `[-1,2,4]` | **1** |
| **Không có gap** | `[1,2,3]` | **4** |
| **Gap tạo bởi số âm** (khoảng cách giá trị thô ≠ thiếu số dương) | `[-1,1,2]` | **3** |
| Đáp án là `a[i]+1`, không phải `a[i+1]-1` | `[1,2,7]` | **3** |

**Bản đúng cuối:**

1. Bỏ qua mọi số ≤ 0. Không còn số nào, hoặc số dương đầu tiên ≠ 1 → trả **1**.
2. Từ vị trí đó, gặp `a[i+1] - a[i] > 1` → trả `a[i] + 1`.
3. Không có gap → trả `a[last] + 1`.

**Gợi ý đúng thứ tự khi nghĩ:** tìm **phần tử dương đầu tiên** → nếu ≠ 1 thì trả 1 → rồi tìm **gap** → **fallback cuối**.

### Cách 2 – O(N) (nên dùng)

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

- ⚠️ **Không** viết `else seen[...] = false` — sẽ gây `ArrayIndexOutOfBounds` khi `x` âm hoặc quá lớn.
- **Vì sao đáp án luôn trong `[1, N+1]`?** (**nguyên lý chuồng bồ câu — pigeonhole**) Mảng có N phần tử, nhiều nhất phủ được N số dương; nên trong `1..N+1` chắc chắn có ít nhất 1 số thiếu.
- Mảng `boolean` mặc định `false` nên "chưa set" = false; **số trùng tự được xử lý**.
- ❌ **Không hardcode** kích thước mảng theo constraint của đề.
- **Big-O:** 2 lượt duyệt = O(2N) = **O(N)** (bỏ hằng số). Bộ nhớ O(N) (mục 24.2 có cách dùng O(1)).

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

**Cách O(1) bộ nhớ: đưa mỗi số về đúng ô của nó.** Số `v` thuộc về chỉ số `v - 1`.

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

Có `while` lồng trong `for` nhưng vẫn O(N): mỗi lần hoán đổi đặt ít nhất một số vào đúng chỗ, nên tổng số lần hoán đổi không quá N. Điều kiện `a[a[i]-1] != a[i]` cũng chặn lặp vô hạn khi có số trùng.
