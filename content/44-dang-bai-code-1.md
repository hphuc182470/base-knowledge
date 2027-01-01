---
number: 44
title: "Dạng bài code 1: mảng, chuỗi, khoảng thời gian"
part: F
core: "Phần lớn bài về mảng thuộc một trong sáu dạng. Nhận ra dạng trước thì code sẽ ngắn."
ideas:
- "Đầu vào đã sắp xếp gợi ý **tìm kiếm nhị phân** hoặc **hai con trỏ**."
- "\"Đoạn liên tiếp dài nhất / ngắn nhất\" gợi ý **cửa sổ trượt**, hoặc prefix sum khi có số âm (25.1)."
- "\"Top K\" gợi ý **heap** kích thước K."
- "Kích thước đầu vào cho biết Big-O nào là đủ nhanh."
quiz:
- q: "Khi nào dùng được cửa sổ trượt, khi nào phải dùng prefix sum?"
  a: "Cửa sổ trượt dùng được khi nới dài ra chỉ làm điều kiện đổi theo một chiều, ví dụ tổng các số dương. Có số âm thì điều đó không còn đúng, nên dùng prefix sum và `HashMap`."
- q: "Tìm vị trí đầu tiên có giá trị ≥ x trong mảng đã sắp xếp thế nào?"
  a: "Tìm nhị phân trên khoảng nửa mở `[lo, hi)`: nếu `a[mid] < x` thì `lo = mid + 1`, ngược lại `hi = mid`. Kết thúc thì `lo` là đáp án, hoặc bằng `n` nếu không có."
- q: "Vì sao tìm top K dùng min-heap chứ không phải max-heap?"
  a: "Min-heap giữ K phần tử tốt nhất tới lúc này, phần tử yếu nhất nằm trên đỉnh, nên giá trị tốt hơn thay nó trong O(log K). Tổng O(n log K), chỉ giữ K phần tử trong bộ nhớ."
- q: "Vì sao `(lo + hi) / 2` là một lỗi?"
  a: "`lo + hi` có thể tràn `int` khi khoảng rất lớn. Dùng `lo + (hi - lo) / 2`."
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

Mọi lời giải trong chương 44 và 45 đã được biên dịch và chạy thử trên Java 21, kèm các trường hợp biên.

### 44.1 Cách làm một bài trong 30 phút

1. **Nhắc lại đề** và hỏi: Có thể rỗng không? Có số âm không? Có trùng không? Đã sắp xếp chưa? Lớn cỡ nào?
2. **Làm tay một ví dụ**, kèm một ví dụ khó chịu.
3. **Nói cách đơn giản** và Big-O của nó, dù chậm. Đó là lưới an toàn của bạn.
4. **Tìm phần việc bị lặp lại** rồi bỏ nó đi bằng một dạng quen thuộc.
5. **Viết code**, vừa viết vừa nói.
6. **Chạy tay** với ví dụ, rồi với mảng rỗng và mảng một phần tử. Nói thời gian và bộ nhớ.

Lời giải O(n²) chạy đúng vẫn hơn lời giải O(n) dở dang.

| n tối đa | Đủ nhanh | Ý tưởng thường gặp |
| --- | --- | --- |
| 20 | O(2ⁿ) | thử hết, backtracking |
| 500 | O(n³) | DP trên đoạn |
| 5.000 | O(n²) | hai vòng lặp, DP hai chiều |
| 10⁶ | O(n log n) | sắp xếp, heap, tìm nhị phân |
| 10⁸ | O(n) | quét một lượt, hai con trỏ |
| lớn hơn | O(log n), O(1) | tìm nhị phân trên đáp án, công thức |

### 44.2 Hai con trỏ

**Đề:** trong mảng **đã sắp xếp**, tìm hai số có tổng bằng `target`.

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

**Vì sao đúng:** tổng quá nhỏ nghĩa là `a[l]` vẫn quá nhỏ dù đã ghép với số lớn nhất còn lại, nên bỏ được nó. Thời gian O(n), bộ nhớ O(1). Mảng chưa sắp xếp thì dùng `HashMap` với O(n), hoặc sắp xếp trước.

### 44.3 Cửa sổ trượt

**Đề:** đoạn dài nhất của chuỗi mà không có ký tự lặp lại.

```java
static int longestUnique(String s) {
    Map<Character, Integer> last = new HashMap<>();
    int best = 0, start = 0;
    for (int end = 0; end < s.length(); end++) {
        Integer seen = last.put(s.charAt(end), end);
        if (seen != null && seen >= start) start = seen + 1;   // nhảy qua ký tự cũ
        best = Math.max(best, end - start + 1);
    }
    return best;
}
```

```
s = "abba"
end=0 a  cửa sổ [a]      best 1
end=1 b  cửa sổ [ab]     best 2
end=2 b  gặp ở 1 ≥ start 0 → start=2, cửa sổ [b]
end=3 a  gặp ở 0 < start 2 → bỏ qua, cửa sổ [ba]   best 2
```

⚠️ Điều kiện `seen >= start` là chỗ hay sai. Thiếu nó, `"abba"` kéo `start` lùi lại và ra 3.

### 44.4 Tìm nhị phân, và tìm trên đáp án

```java
static int lowerBound(int[] a, int x) {
    int lo = 0, hi = a.length;              // đáp án nằm trong [lo, hi]
    while (lo < hi) {
        int mid = lo + (hi - lo) / 2;
        if (a[mid] < x) lo = mid + 1; else hi = mid;
    }
    return lo;                              // bằng a.length nếu mọi giá trị đều nhỏ hơn
}
```

Ý tưởng này vẫn dùng được khi không có mảng nào, chỉ có một câu hỏi mà đáp án đổi **đúng một lần** từ không sang có. **Đề:** tải trọng nhỏ nhất của tàu để chở hết hàng trong `days` ngày, theo đúng thứ tự.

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

Cụm "X nhỏ nhất sao cho vẫn làm được" phải khiến bạn nghĩ ngay tới cách này.

### 44.5 Khoảng thời gian

**Đề:** gộp các khoảng chồng nhau. Sắp xếp theo điểm đầu, sau đó mỗi khoảng hoặc chạm khoảng cuối, hoặc mở ra khoảng mới.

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

**Đề:** cần bao nhiêu phòng họp? Giữ giờ kết thúc của các cuộc họp đang diễn ra trong một heap.

```java
static int rooms(int[][] meetings) {
    int[][] a = meetings.clone();
    Arrays.sort(a, Comparator.comparingInt(x -> x[0]));
    PriorityQueue<Integer> ends = new PriorityQueue<>();
    for (int[] m : a) {
        if (!ends.isEmpty() && ends.peek() <= m[0]) ends.poll();   // có phòng trống trở lại
        ends.add(m[1]);
    }
    return ends.size();
}
```

Hãy hỏi `[1,3]` và `[3,5]` có tính là chồng nhau không. Ở đây chúng được gộp, nhưng lại dùng chung được một phòng. Đêm khách sạn giống trường hợp phòng họp (chương 18).

### 44.6 Heap: top K

```java
static List<Integer> topK(int[] nums, int k) {
    Map<Integer, Integer> count = new HashMap<>();
    for (int n : nums) count.merge(n, 1, Integer::sum);
    PriorityQueue<Map.Entry<Integer, Integer>> heap =
        new PriorityQueue<>(Map.Entry.comparingByValue());       // ít gặp nhất nằm trên đỉnh
    for (var e : count.entrySet()) {
        heap.add(e);
        if (heap.size() > k) heap.poll();
    }
    return heap.stream().map(Map.Entry::getKey).toList();
}
```

O(n log k). Cách này cũng trả lời câu "10 sản phẩm bán chạy nhất từ file log lớn hơn bộ nhớ": chỉ bộ đếm và K phần tử nằm trong bộ nhớ.

### 44.7 Stack

**Đề:** các dấu ngoặc có cân bằng không?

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

**Đề:** với mỗi ngày, bao nhiêu ngày nữa thì ấm hơn? Stack giữ những ngày còn đang chờ, nhiệt độ từ đáy lên đỉnh không bao giờ tăng (**monotonic stack**).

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

Có vòng lặp trong vòng lặp, nhưng mỗi ngày chỉ được đưa vào một lần và lấy ra nhiều nhất một lần, nên là **O(n)**. Người phỏng vấn rất hay hỏi vì sao.

### 44.8 Chọn dạng nào?

| Từ trong đề | Hãy thử |
| --- | --- |
| đã sắp xếp, một cặp, sửa tại chỗ | hai con trỏ |
| đoạn liên tiếp dài nhất / ngắn nhất | cửa sổ trượt |
| tổng một đoạn, có số âm | prefix sum + `HashMap` (25.1) |
| giá trị nhỏ nhất mà vẫn làm được | tìm nhị phân trên đáp án |
| các khoảng thời gian chồng nhau | sắp theo điểm đầu, heap giờ kết thúc |
| top K, lớn thứ K, trộn K danh sách | heap |
| phần tử lớn hơn kế tiếp, ghép cặp | stack |
| đã gặp chưa, đếm | `HashMap` / `HashSet` |
