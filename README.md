# Base Knowledge

A Java backend handbook in **English** and **Vietnamese**: Java, Spring, databases, Kafka, Redis, microservices, system design. A static site: no server, no cost.

*Bản tiếng Việt của trang này ở [phía dưới](#tiếng-việt).*

- **The big picture**: every chapter opens with a sketch that explains most of the topic, then a short example. The details come after it.
- **One highlighted line per section**, and an **interview script** at the end of the chapter: read the cue, hide the answer, say it aloud. One page holds all the scripts for the last evening.
- **Main ideas** at the top of every chapter, **check yourself** questions and **sources** at the end.
- **Topics**: every section about one technology in one place (locks, idempotency, Redis, ...).
- Search (press `/`), flashcards, and a progress bar: scroll through a chapter and it reaches 100% and is marked as learned. Progress stays in your browser and is shared by both languages. Run it with `app.py` and progress is shared by every browser and account on the computer (kept in `progress.json`, never on GitHub).
- The **Corrections** page lists every point that differs from the original handbook, with the reason and a source.

## Run it on your computer

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # macOS, Linux: .venv/bin/pip
.venv/Scripts/python build.py --serve              # open http://localhost:8420
```

Add `--private` to include the chapters in `content/private/` and `content/en/private/`. Those folders never go to GitHub.

## Edit the content

Each chapter is one file: Vietnamese in `content/`, English in `content/en/`, matched by chapter number. The top of the file holds the main ideas, flashcards and sources; the rest is Markdown.

- The sketch, the example, the highlighted lines and the interview script are in `content/study/NN.txt`, both languages in one file. How to write one: [content/study/README.md](content/study/README.md).
- A ` ``` ` block with no language (boxes made of `┌─┐│▶`) is redrawn as a hand-drawn sketch.
- A paragraph that starts with 🎤 or ⚠️ becomes an "In the interview" or "Watch out" box.
- `section 15.14` (or `mục 15.14`) turns into a link by itself.
- Interface text is in `lang.py`. Which chapter belongs to which part: `PARTS` in `build.py`.
- Topics and their search words (`k8s`, `oom`) are in `content/topics.yaml`. The build stops if a numbered section belongs to no topic.

`python build.py --draft` builds into `draft/` while some study files are still missing.

Push to `main` and GitHub rebuilds the site. `build.py` stops if a link is broken or if the two languages no longer have the same sections, cards, tables and diagrams.

## First time on GitHub

**Settings → Pages → Source → GitHub Actions**.

The Be Vietnam Pro and JetBrains Mono fonts use the OFL licence, see `static/fonts/`.

---

## Tiếng Việt

Sổ tay backend Java, tiếng Việt ở trang chính, tiếng Anh ở `/en/`. Mỗi trang đều có nút đổi ngôn ngữ.

- Nội dung tiếng Việt nằm trong `content/`, tiếng Anh trong `content/en/`, ghép với nhau theo số chương.
- Sửa một bên thì sửa cả bên kia: `build.py` dừng lại nếu hai bản lệch mục, thẻ ôn tập, bảng hoặc sơ đồ.
- Hình lớn đầu chương, ví dụ, dòng tô vàng của từng mục và kịch bản phỏng vấn nằm trong `content/study/NN.txt`, hai ngôn ngữ chung một file. Cách viết: [content/study/README.md](content/study/README.md).
- Chủ đề và các từ khoá để tìm nằm trong `content/topics.yaml`. Mục mới phải thuộc ít nhất một chủ đề, nếu không `build.py` sẽ dừng.
- Chạy trên máy: xem các lệnh ở phần trên. Thêm `--private` để xem cả chương riêng tư.
