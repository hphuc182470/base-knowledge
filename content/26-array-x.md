---
number: 26
title: 'Bài code: Array X xuất hiện X lần'
core: "Với mỗi giá trị X, đếm xem nó có mấy lần. Rồi chọn cách rẻ hơn: bỏ hết, hoặc thêm bớt cho đúng X lần."
ideas:
- Đếm tần suất bằng map, O(N).
- "Thiếu (`count < X`)? So sánh: bỏ hết (`count`), hoặc thêm cho đủ (`X − count`). Lấy số nhỏ hơn."
- "Thừa (`count > X`)? Bỏ `count − X`."
- "Hỏi trước: được **thêm** số, hay chỉ được **bỏ**? Mảng rỗng có được không?"
quiz:
- q: Giá trị 5 xuất hiện 2 lần, cần bao nhiêu thao tác?
  a: min(2 xoá hết, 3 thêm) = 2.
- q: Có cần xét từng cặp giá trị với nhau không?
  a: "Không. Giá trị này không ảnh hưởng gì tới giá trị kia. Nên chỉ cần cộng các cách rẻ nhất lại."
sources: []
---

**Đề bài:** mảng **đã sắp xếp**. Mỗi bước bạn **bỏ 1** số hoặc **thêm 1** số. Cuối cùng, mỗi giá trị X còn lại phải xuất hiện **đúng X lần**. Cần ít nhất bao nhiêu bước?

**Công thức:** với mỗi giá trị X có `count` lần xuất hiện:

```
cost(X) = min(|X − count|, count)
```

- `|X − count|`: cần bao nhiêu bước để **có đúng X** cái.
- `count`: số move để **xoá sạch** giá trị X đó.
- Lấy cách rẻ hơn. Cộng lại cho mọi giá trị.

🧪 **Ví dụ `[1,1,3,4,4,4]`:**

| Giá trị X | count | `\|X−count\|` | count (xoá hết) | cost |
| --- | --- | --- | --- | --- |
| 1 | 2 | 1 | 2 | **1** (xoá 1 số 1) |
| 3 | 1 | 2 | 1 | **1** (xoá số 3) |
| 4 | 3 | 1 | 3 | **1** (chèn thêm 1 số 4) |

**Tổng = 3.**

⚠️ **Lỗi dễ mắc khi đếm các số đứng liền nhau:**

- Gặp giá trị mới lại đặt **`occ = 0`** thay vì `1`. Vậy là mất số đầu tiên của nhóm.
- **Quên nhóm cuối cùng** sau vòng lặp (`put(countingNum, occ)`).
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
