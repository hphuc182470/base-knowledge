---
number: 41
title: "NoSQL và tìm kiếm thực hành"
part: C
core: "Với SQL, bạn mô hình hoá dữ liệu rồi hỏi gì cũng được. Với NoSQL, bạn liệt kê câu hỏi trước rồi sắp dữ liệu để trả lời chúng."
ideas:
- "MongoDB: **nhúng** thứ đọc cùng nhau và luôn nhỏ; **tham chiếu** thứ tăng không giới hạn."
- "DynamoDB và Cassandra: partition key quyết định cả chỗ nằm của dữ liệu lẫn query nào rẻ."
- "Quorum: `R + W > N` thì nhóm đọc và nhóm ghi luôn có phần chung."
- "Elasticsearch là **bản sao** để tìm kiếm, không bao giờ là nguồn dữ liệu gốc."
quiz:
- q: "Trong MongoDB khi nào nhúng, khi nào tham chiếu?"
  a: "Nhúng khi phần con luôn đọc cùng phần cha và danh sách luôn nhỏ (các dòng của đơn hàng). Tham chiếu khi danh sách tăng không giới hạn hoặc phần con được dùng chung. Một document tối đa 16 MiB."
- q: "Hot partition là gì, sửa thế nào?"
  a: "Phần lớn lưu lượng dồn vào một partition key, ví dụ ngày hôm nay, nên một máy làm hết còn máy khác ngồi chơi. Chọn key có nhiều giá trị và dùng đều, hoặc thêm hậu tố (`2026-01-01#7`) rồi đọc đủ các hậu tố."
- q: "Với N = 3, vì sao hay chọn R = 2 và W = 2?"
  a: "2 + 2 > 3 nên nhóm đọc nào cũng có ít nhất một bản sao nằm trong nhóm ghi thành công gần nhất, và hệ thống vẫn chạy khi một bản sao chết."
- q: "Document vừa index xong mà tìm không thấy. Có phải lỗi không?"
  a: "Thường là không. Elasticsearch tìm kiếm gần thời gian thực: document mới chỉ hiện sau một lần refresh, mặc định mỗi giây với index đang được tìm kiếm."
sources:
- title: 'MongoDB: Data Modeling'
  url: https://www.mongodb.com/docs/manual/data-modeling/
- title: 'MongoDB: Limits and Thresholds'
  url: https://www.mongodb.com/docs/manual/reference/limits/
- title: 'DynamoDB: partition key design'
  url: https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html
- title: 'Elasticsearch: Near real-time search'
  url: https://www.elastic.co/docs/manage-data/data-store/near-real-time-search
- title: 'Cassandra: Data modeling'
  url: https://cassandra.apache.org/doc/latest/cassandra/developing/data-modeling/
---

### 41.1 Có thật sự cần NoSQL không?

Hãy bắt đầu bằng PostgreSQL hoặc MySQL. Một máy chủ có index tốt xử lý được hàng nghìn transaction mỗi giây, và `jsonb` lo được phần lớn nhu cầu "schema linh hoạt". Chỉ chuyển **một phần** dữ liệu khi bạn nêu được lý do:

| Lý do | Có thể chọn |
| --- | --- |
| Lượng ghi không còn vừa một máy, luôn truy cập theo key | DynamoDB, Cassandra |
| Document nhiều hình dạng, đọc và ghi nguyên khối | MongoDB |
| Tìm toàn văn, gõ sai chính tả, xếp hạng, bộ lọc kèm số đếm | Elasticsearch / OpenSearch |
| Dữ liệu tạm cần rất nhanh, bộ đếm, bảng xếp hạng | Redis (chương 14) |
| Câu hỏi về quan hệ của quan hệ | Neo4j, hoặc thử CTE đệ quy trước |

### 41.2 MongoDB: nhúng hay tham chiếu

```json
{
  "_id": "order-10",
  "customerId": "c-1",
  "status": "PAID",
  "lines": [
    { "sku": "SEAT-12A", "price": "150000", "qty": 1 }
  ],
  "customerName": "An"
}
```

- `lines` được **nhúng**: luôn đọc cùng đơn hàng và luôn nhỏ.
- `customerId` là **tham chiếu**: một khách có nhiều đơn và tự thay đổi riêng.
- `customerName` là **bản sao có chủ đích**. Phải quyết định trước: khách đổi tên thì sao? Với hoá đơn, giữ tên cũ mới là đúng.

**Cần nhớ:**

- Ghi **một** document là nguyên tử, gồm mọi thứ nhúng bên trong. Transaction nhiều document có hỗ trợ nhưng tốn hơn, nên hãy thiết kế để hiếm khi cần tới.
- Một document không được vượt **16 MiB**. Mảng tăng mãi (bình luận, sự kiện) rồi sẽ chạm trần, và chậm từ trước đó rất lâu.
- Thứ tự cột trong compound index, quy tắc **ESR**: cột so sánh bằng (**E**quality), rồi cột sắp xếp (**S**ort), rồi cột lọc khoảng (**R**ange).
- Dữ liệu không được phép mất thì ghi với `w: "majority"`.

### 41.3 DynamoDB: thiết kế từ câu hỏi

Liệt kê câu hỏi trước, rồi mới chọn **partition key (PK)** và **sort key (SK)**.

```
Câu hỏi                               Key trả lời được
lấy một khách                         PK = CUST#1          SK = PROFILE
đơn của một khách, mới trước          PK = CUST#1          SK begins_with ORDER#   (đọc ngược)
một đơn theo id                       GSI1: PK = ORDER#10

 PK        SK                    thuộc tính
 CUST#1    PROFILE               name=An
 CUST#1    ORDER#2026-01-05#11   total=250  GSI1PK=ORDER#11
 CUST#1    ORDER#2026-01-01#10   total=100  GSI1PK=ORDER#10
```

- `Query` đọc một partition nên rẻ. `Scan` đọc cả bảng: làm một lần thì được, dùng cho API thì không.
- Mỗi partition phục vụ tối đa **3.000 đơn vị đọc và 1.000 đơn vị ghi mỗi giây**, mỗi item tối đa **400 KB**.
- **GSI** là bản sao theo key khác. Nó được cập nhật sau, nên đọc từ GSI luôn là **eventually consistent**.
- Chống bán quá số lượng bằng **điều kiện** khi ghi, cùng ý tưởng với `UPDATE` có điều kiện ở mục 15.4c:

```
UpdateItem  Key = { PK: "SEAT#A1", SK: "STATE" }
  UpdateExpression    SET holder = :saga, #s = :reserved
  ConditionExpression #s = :available          → không đạt thì báo ConditionalCheckFailedException
```

### 41.4 Cassandra: mỗi câu hỏi một bảng

```sql
CREATE TABLE messages_by_conversation (
  conversation_id uuid,
  bucket          text,        -- tháng, ví dụ 2026-01
  message_id      timeuuid,
  sender_id       uuid,
  body            text,
  PRIMARY KEY ((conversation_id, bucket), message_id)
) WITH CLUSTERING ORDER BY (message_id DESC);
```

- `(conversation_id, bucket)` là **partition key**: chọn máy chứa dữ liệu. `message_id` là **clustering key**: sắp xếp bên trong partition.
- `bucket` giữ cho một cuộc trò chuyện sôi nổi không làm một partition to mãi.
- Không có JOIN. Có hai câu hỏi thì ghi dữ liệu vào hai bảng.

**Quorum.** Có N bản sao, ghi chờ W bản, đọc hỏi R bản. `R + W > N` nghĩa là hai nhóm có ít nhất một bản chung.

| N = 3 | Ý nghĩa |
| --- | --- |
| W = 1, R = 1 | Nhanh nhất, có thể đọc dữ liệu cũ |
| W = 2, R = 2 | Mức `QUORUM` thường dùng; một bản chết vẫn chạy |
| W = 3, R = 1 | Đọc nhanh, nhưng một bản chết là ghi lỗi |

⚠️ Có phần chung không có nghĩa là có transaction. Hai người ghi cùng lúc thì **ai ghi sau thắng**, một bên mất dữ liệu. Lệnh xoá ghi lại một dấu mộ (**tombstone**); bảng dùng làm hàng đợi sẽ đầy tombstone và chậm dần.

### 41.5 Elasticsearch: tìm kiếm hoạt động ra sao

```
documents                          inverted index
 1: "Cheap flights to Hanoi"        cheap   → 1
 2: "Hanoi hotels"                  flight  → 1, 3
 3: "Flight to Da Nang"             hanoi   → 1, 2
                                    hotel   → 2
tìm "flights hanoi" → tách thành [flight, hanoi] → 1 khớp cả hai → điểm cao nhất
```

- Document và chữ người dùng gõ phải qua cùng một **analyzer** (chữ thường, dấu, đuôi từ).
- `text` để tìm theo từ, `keyword` để lọc chính xác, sắp xếp và đếm (15.7).
- Document mới hiện ra sau một lần **refresh**, mặc định khoảng một giây. Vì vậy mới gọi là *gần* thời gian thực.
- Không đổi được kiểu của field đã có. Tạo index mới, reindex, rồi chuyển **alias**. Ứng dụng luôn gọi qua alias.
- Dữ liệu thật nằm ở database, thay đổi được đẩy sang qua CDC hoặc outbox (15.17, 15.22). Lúc nào cũng phải dựng lại được index từ đầu.

### 41.6 Lỗi hay gặp

| Lỗi | Hậu quả | Nên làm |
| --- | --- | --- |
| Chọn NoSQL "vì nó scale" | Phải tự viết lại JOIN và ràng buộc trong code | Chỉ ra query nào SQL không đáp ứng được |
| Lấy ngày làm partition key | Mọi lượt ghi hôm nay dồn vào một partition | Key có nhiều giá trị, kèm ngày |
| Mảng không giới hạn trong document | Cập nhật chậm, rồi chạm trần 16 MiB | Tách collection riêng, hoặc chia bucket |
| Đọc Elasticsearch để quyết định về tiền hay tồn kho | Dữ liệu cũ, quyết định sai | Hỏi database chính |

🎤 **"Sao không dùng MongoDB cho đặt vé?"** "Đặt vé cần luật trên nhiều dòng: một ghế một chủ, thanh toán phải khớp. Database quan hệ cho em ràng buộc và transaction để làm việc đó. Em sẽ dùng document store cho danh mục sản phẩm, nơi mỗi món có thuộc tính khác nhau và luôn được đọc nguyên khối."
