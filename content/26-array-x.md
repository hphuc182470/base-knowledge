---
number: 26
title: 'Bài code: Array X xuất hiện X lần'
part: F
core: 'Với mỗi giá trị X, đếm số lần xuất hiện rồi chọn cách rẻ hơn: xoá hết, hoặc thêm bớt cho đúng X lần.'
ideas:
- Đếm tần suất bằng map, O(N).
- 'Nếu `count < X`: so `count` (xoá hết) với `X − count` (thêm), lấy nhỏ hơn.'
- 'Nếu `count > X`: xoá `count − X`.'
- 'Làm rõ đề trước: được **thêm** hay chỉ được **xoá**, và mảng rỗng có hợp lệ không.'
quiz:
- q: Giá trị 5 xuất hiện 2 lần, cần bao nhiêu thao tác?
  a: min(2 xoá hết, 3 thêm) = 2.
- q: Có cần xét từng cặp giá trị với nhau không?
  a: Không. Mỗi giá trị độc lập nên tổng các chi phí nhỏ nhất là đáp án.
sources: []
---

**Đề:** mảng **đã sort**; mỗi move là **xoá 1** hoặc **chèn 1** phần tử. Mục tiêu: mọi giá trị X còn lại phải xuất hiện **đúng X lần**. Tìm số move tối thiểu.

**Công thức:** với mỗi giá trị X có `count` lần xuất hiện:

```
cost(X) = min(|X − count|, count)
```

- `|X − count|`: số move để **sửa cho đủ X lần** (thiếu thì chèn thêm, thừa thì xoá bớt).
- `count`: số move để **xoá sạch** giá trị X đó.
- Chọn cái rẻ hơn. Tổng cost của mọi giá trị = đáp án.

🧪 **Ví dụ `[1,1,3,4,4,4]`:**

| Giá trị X | count | `\|X−count\|` | count (xoá hết) | cost |
| --- | --- | --- | --- | --- |
| 1 | 2 | 1 | 2 | **1** (xoá 1 số 1) |
| 3 | 1 | 2 | 1 | **1** (xoá số 3) |
| 4 | 3 | 1 | 3 | **1** (chèn thêm 1 số 4) |

**Tổng = 3.**

⚠️ **Lỗi hay gặp khi đếm occurrence (mảng sort, đếm theo nhóm liên tiếp):**

- **Reset `occ = 0`** thay vì `1` khi gặp giá trị mới (mất 1 phần tử đầu nhóm).
- **Quên "chốt" nhóm cuối** sau vòng lặp (`put(countingNum, occ)`).
- **Công thức sai ban đầu:** `min(occNum, occTimes)`.

### 26.1 📊 Vết chạy với `[1, 1, 3, 4, 4, 4]`

```
 Nhóm theo giá trị:   1 → count 2     3 → count 1     4 → count 3
 cost(X) = min(|X − count|, count):
   X=1: min(|1−2|=1, 2) = 1   (xoá 1 số "1" ⇒ còn đúng 1 lần)
   X=3: min(|3−1|=2, 1) = 1   (xoá hẳn số "3")
   X=4: min(|4−3|=1, 3) = 1   (chèn thêm 1 số "4" ⇒ đủ 4 lần)
 Tổng = 3 move.
```
