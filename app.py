"""Chạy sổ tay trên máy, dấu "đã học" dùng chung cho mọi trình duyệt và mọi tài khoản trên máy này.

    python app.py            chạy tại http://localhost:8420
    python app.py --open     chạy (nếu chưa chạy) rồi mở trình duyệt

Dấu đã học nằm trong progress.json cạnh file này. Trang trên GitHub Pages không dùng tới file này.
"""
import functools, http.server, json, os, re, sys, threading, webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = 8420
EMPTY = {"rev": 0, "done": {}, "read": {}, "cards": {}, "last": None}


def number(x, low, high):
    return type(x) in (int, float) and low <= x <= high


def valid(patch):
    """Chỉ nhận đúng dạng mà app.js gửi; None nghĩa là xoá."""
    chapter = lambda k: re.fullmatch(r"\d{1,3}", k)
    ok = {
        "done": lambda k, v: chapter(k) and v in (True, None),
        "read": lambda k, v: chapter(k) and (v is None or isinstance(v, dict) and set(v) == {"u", "p"} and number(v["p"], 0, 100)
                                             and isinstance(v["u"], list) and len(v["u"]) < 200
                                             and all(isinstance(x, str) and len(x) < 40 for x in v["u"])),
        "cards": lambda k, v: len(k) < 80 and (v is None or isinstance(v, dict) and set(v) == {"n", "at"}
                                               and number(v["n"], 0, 99) and number(v["at"], 0, 1e15)),
    }
    if not isinstance(patch, dict) or not set(patch) <= {*ok, "last"}:
        return False
    if "last" in patch and not (isinstance(patch["last"], str) and chapter(patch["last"])):
        return False
    return all(isinstance(patch.get(f, {}), dict) and all(test(k, v) for k, v in patch.get(f, {}).items()) for f, test in ok.items())


class Progress:
    def __init__(self, path):
        self.path, self.lock = Path(path), threading.Lock()
        self.data = json.loads(json.dumps(EMPTY))
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text("utf-8")))
            except (ValueError, TypeError):   # file hỏng: giữ lại để xem, không ghi đè
                self.path.replace(self.path.with_name(self.path.name + ".bad"))

    def merge(self, patch):
        """Gộp từng mục, để hai tab ở hai tài khoản không ghi đè lên nhau."""
        with self.lock:
            new = json.loads(json.dumps(self.data))
            for field in ("done", "read", "cards"):
                for k, v in patch.get(field, {}).items():
                    old = new[field].get(k)
                    if v is None:
                        new[field].pop(k, None)
                    elif field == "read" and old:
                        new[field][k] = {"u": list(dict.fromkeys(old["u"] + v["u"])), "p": max(old["p"], v["p"])}
                    else:
                        new[field][k] = v
            new["last"] = patch.get("last", new["last"])
            new["rev"] += 1
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps(new, ensure_ascii=False, indent=1), "utf-8")
            os.replace(tmp, self.path)
            self.data = new
            return new["rev"]


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, progress, **k):
        self.progress = progress
        super().__init__(*a, **k)

    def log_message(self, *a):   # pythonw không có cửa sổ để in
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def local(self):
        """Chặn trang web khác giả tên miền để đọc hoặc sửa tiến độ."""
        port = self.server.server_address[1]
        if self.headers.get("Host") in (f"localhost:{port}", f"127.0.0.1:{port}"):
            return True
        self.send_error(403)

    def reply(self, body, kind):
        body = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.local():
            return
        if self.path == "/progress":
            return self.reply(json.dumps({"rev": self.progress.data["rev"]}), "application/json")
        path = Path(self.translate_path(self.path))
        if path.is_dir() and self.path.split("?")[0].endswith("/"):
            path /= "index.html"
        if path.suffix != ".html" or not path.is_file():
            return super().do_GET()
        data = json.dumps(self.progress.data).replace("<", "\\u003c")
        self.reply(path.read_text("utf-8").replace("</head>", f"<script>window.SHARED={data}</script></head>", 1), "text/html")

    def do_POST(self):
        if not self.local():
            return
        size = self.headers.get("Content-Length", "")
        if self.path != "/progress" or self.headers.get("Origin") != "http://" + self.headers["Host"]:
            return self.send_error(403)
        if not size.isdigit() or int(size) > 1_000_000:
            return self.send_error(413)
        try:
            patch = json.loads(self.rfile.read(int(size)))
        except ValueError:
            patch = None
        if not valid(patch):
            return self.send_error(400)
        self.reply(json.dumps({"rev": self.progress.merge(patch)}), "application/json")


class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = False   # trên Windows, True cho phép hai bản cùng chạy một cổng


def run(port=PORT, data=ROOT / "progress.json", site=ROOT / "site", show=False):
    url = f"http://localhost:{port}/en/"
    try:
        server = Server(("127.0.0.1", port), functools.partial(Handler, directory=str(site), progress=Progress(data)))
    except OSError:
        server = None   # đã chạy sẵn
    if show:
        webbrowser.open(url)
    if sys.stdout:
        print(f"{url}  " + ("(Ctrl+C để dừng)" if server else "đã chạy sẵn"))
    if server:
        server.serve_forever()


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8")
    run(show="--open" in sys.argv)
