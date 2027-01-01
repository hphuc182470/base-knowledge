# Base Knowledge

Sổ tay backend Java bằng tiếng Việt: Java, Spring, database, Kafka, Redis, microservice, system design. Trang tĩnh, không server, không tốn phí.

- **Ý chính** ở đầu mỗi chương, **tự kiểm tra** và **nguồn** ở cuối.
- Tìm kiếm không cần gõ dấu (phím `/`), ôn tập bằng thẻ nhớ, đánh dấu chương đã học. Tiến độ chỉ lưu trên trình duyệt.
- Trang **Đã sửa gì** liệt kê từng chỗ khác với bản gốc, kèm lý do và nguồn.

## Chạy trên máy

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # macOS, Linux: .venv/bin/pip
.venv/Scripts/python build.py --serve              # mở http://localhost:8000
```

Thêm `--private` để xem cả các chương trong `content/private/`. Thư mục này không bao giờ được đưa lên GitHub.

## Sửa nội dung

Mỗi chương là một file trong `content/`. Phần đầu file chứa ý chính, thẻ ôn tập và nguồn; phần dưới là Markdown.

- Khối ` ``` ` không ghi ngôn ngữ được vẽ thành sơ đồ trên bảng xanh.
- Đoạn bắt đầu bằng 🎤 hoặc ⚠️ thành khung "Khi phỏng vấn" hoặc "Cẩn thận".
- Viết `mục 15.14` là tự có link.

Push lên `main` thì GitHub tự dựng và cập nhật trang. `build.py` dừng lại nếu có link hỏng.

## Lần đầu bật trang

Trên GitHub: **Settings → Pages → Source → GitHub Actions**.

Font Be Vietnam Pro và JetBrains Mono dùng giấy phép OFL, xem `static/fonts/`.
