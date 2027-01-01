"""Dựng trang tĩnh Base Knowledge.

    python build.py            dựng vào site/ (tiếng Việt) và site/en/ (tiếng Anh) rồi tự kiểm tra
    python build.py --serve    dựng rồi mở tại http://localhost:8000
    python build.py --private  kèm các chương trong content/private/ (chỉ dùng trên máy bạn)
"""
import html, json, posixpath, re, shutil, sys, unicodedata
from pathlib import Path

import yaml
from markdown_it import MarkdownIt
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name

from lang import EN, VI

ROOT = Path(__file__).parent
CONTENT, STATIC = ROOT / "content", ROOT / "static"
T = VI  # bảng chữ của ngôn ngữ đang dựng, main() đổi giữa VI và EN
# Trang chủ: đường đi của một request. Mỗi số là một chương, tên cột nằm trong lang.py.
BOARD = [[34], [22, 11, 32], [8, 9, 10, 15], [14, 12, 13]]
CALLOUTS = {"🎤": "say", "⚠️": "warn", "💡": "tip", "🧪": "ex"}

esc = html.escape


# ---------- đọc nội dung ----------
def load(private):
    base = CONTENT / T["content"]
    files = sorted(base.glob("*.md")) + (sorted((base / "private").glob("*.md")) if private else [])
    chapters = []
    for path in files:
        _, meta, body = path.read_text(encoding="utf-8").split("---\n", 2)
        ch = yaml.safe_load(meta)
        ch.update(body=body, url=path.stem[3:] + ".html")
        chapters.append(ch)
    return sorted(chapters, key=lambda c: c["number"])


# ---------- markdown → html ----------
def fence(tokens, idx, *_):
    tok, lang = tokens[idx], tokens[idx].info.strip()
    if not lang:  # khối không ghi ngôn ngữ là sơ đồ → vẽ trên bảng xanh
        return f'<pre class="board" tabindex="0"><code>{esc(tok.content, quote=False)}</code></pre>\n'
    code = highlight(tok.content, get_lexer_by_name(lang), HtmlFormatter(nowrap=True))
    return f'<div class="code"><pre tabindex="0"><code>{code}</code></pre></div>\n'


md = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
md.add_render_rule("fence", lambda self, *a: fence(*a))


def anchor(title, used):
    m = re.match(r"(\d+(?:\.\d+[a-z]?)+)", title)
    base = "m" + m[1].replace(".", "-") if m else slug(title)
    name, n = base, 2
    while name in used:
        name, n = f"{base}-{n}", n + 1
    used.add(name)
    return name


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", fold(s)).strip("-")


def fold(s):
    """Bỏ dấu tiếng Việt: 'Bộ nhớ' → 'bo nho'."""
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    return "".join(c for c in s if not unicodedata.combining(c))


def render(ch):
    ch["toc"], used = [], set()
    tokens = md.parse(ch["body"])
    for i, tok in enumerate(tokens):
        if tok.type == "heading_open":
            inline = tokens[i + 1]
            for child in inline.children:
                child.content = child.content.replace("📊 ", "")
            title = "".join(c.content for c in inline.children)
            tok.attrSet("id", anchor(title, used))
            if tok.tag == "h3":
                ch["toc"].append((tok.attrGet("id"), title))
        elif tok.type == "inline" and tok.children and tokens[i - 1].type == "paragraph_open":
            first = tok.children[0]
            for mark, cls in CALLOUTS.items():
                if first.content.startswith(mark) and tokens[i - 1].level == 0:
                    first.content = first.content[len(mark):].lstrip()
                    tokens[i - 1].attrSet("class", cls)
    out = md.renderer.render(tokens, md.options, {})
    return out.replace("<table>", '<div class="table" tabindex="0"><table>').replace("</table>", "</table></div>")


def cross_links(page, chapters, here):
    """Biến 'mục 15.14', 'section 15.14' và '**15.14**' thành link, nếu đích có thật."""
    def target(num):
        ch = chapters.get(int(num.split(".")[0]))
        if not ch:
            return None
        if "." not in num:
            return ch["url"]
        aid = "m" + num.replace(".", "-")
        ids = [a for a, _ in ch["toc"]]
        return (("" if ch is here else ch["url"]) + "#" + aid) if aid in ids else None

    def link(m):
        url = target(m["n"])
        return f'{m["pre"]}<a href="{url}">{m["n"]}</a>{m["post"]}' if url else m[0]

    pieces = re.split(r"(<pre.*?</pre>|<code>.*?</code>|<a .*?</a>|<h\d.*?</h\d>)", page, flags=re.S)
    num = r"(?P<n>\d+(?:\.\d+[a-z]?)*)"
    for i in range(0, len(pieces), 2):
        pieces[i] = re.sub(rf"(?P<pre>{T["ref"]}){num}(?P<post>(?![\d%]))", link, pieces[i])
        pieces[i] = re.sub(rf"(?P<pre><strong>)(?P<n>\d+\.\d+[a-z]?)(?P<post></strong>)", link, pieces[i])
    return "".join(pieces)


def inline(s):
    return md.renderInline(s or "")


# ---------- khung trang ----------
def nav(chapters, here=None):
    out = []
    for p, name in T["parts"].items():
        items = [c for c in chapters if c["part"] == p]
        if not items:
            continue
        rows = "".join(
            f'<li><a href="{c["url"]}" data-ch="{c["number"]}"{" aria-current=page" if c is here else ""}>'
            f'{label(c)}</a></li>' for c in items)
        out.append(f"<h2>{name}</h2><ul>{rows}</ul>")
    return "".join(out)


def label(c):
    return esc(c["title"]) if c["part"] == "H" else f'<span class="n">{c["number"]}</span>{esc(c["title"])}'


def page(title, main, chapters, *, alt, here=None, cls="", desc="", aside=""):
    """alt: cùng trang này ở ngôn ngữ kia."""
    root = "../" if T["dir"] else ""
    other = EN if T is VI else VI
    small = f'<a class="only-small" href="{T["review"]}">{T["nav_review"]}</a><a class="only-small" href="{T["changes"]}">{T["nav_changes"]}</a>'
    return f"""<!doctype html>
<html lang="{T["code"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="icon" href="{root}static/icon.svg">
<link rel="preload" href="{root}static/fonts/bvp-{"vietnamese" if T is VI else "latin"}-400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{root}static/style.css">
<link rel="alternate" hreflang="{other["code"]}" href="{root}{other["dir"]}{alt}">
<script>document.documentElement.dataset.theme=localStorage.theme||(matchMedia("(prefers-color-scheme:dark)").matches?"dark":"light")</script>
<script src="{root}static/app.js" defer></script>
</head>
<body class="{cls}">
<a class="skip" href="#main">{T["skip"]}</a>
<header class="top">
  <button class="menu" aria-controls="nav" aria-expanded="false">{T["menu"]}</button>
  <a class="brand" href="index.html">Base Knowledge</a>
  <div class="search" role="search">
    <input id="q" type="search" placeholder="{T["find"]}" aria-label="{T["find_label"]}" autocomplete="off"
           role="combobox" aria-expanded="false" aria-controls="hits">
    <ul id="hits" role="listbox" hidden></ul>
  </div>
  <nav class="links" aria-label="{T["main_nav"]}"><a href="{T["review"]}">{T["nav_review"]}</a><a href="{T["changes"]}">{T["nav_changes"]}</a></nav>
  <a class="lang" lang="{other["code"]}" hreflang="{other["code"]}" href="{root}{other["dir"]}{alt}" title="{T["switch_label"]}"><span>{T["switch"]}</span><abbr>{other["code"].upper()}</abbr></a>
  <button class="theme" aria-label="{T["theme"]}" title="{T["theme"]}"></button>
</header>
<div class="frame">
<nav id="nav" aria-label="{T["chapters"]}">{small}{nav(chapters, here)}</nav>
<main id="main">{main}</main>
{aside}
</div>
</body>
</html>"""


def chapter_page(ch, chapters, changes):
    by_num = {c["number"]: c for c in chapters}
    parts = [f'<h1>{esc(ch["title"])}</h1><p class="core">{inline(ch["core"])}</p>']
    if ch["ideas"]:
        parts.append('<section class="ideas" aria-labelledby="ideas"><h2 id="ideas">' + T["ideas"] + '</h2><ul>'
                     + "".join(f"<li>{inline(i)}</li>" for i in ch["ideas"]) + "</ul></section>")
    fixed = [c for c in changes["corrections"] if c["chapter"] == ch["number"]]
    if fixed:
        parts.append(f'<details class="redpen"><summary>{T["fixed"].format(n=len(fixed))}</summary>{fix_list(fixed)}</details>')
    parts.append('<div class="body">' + ch["html"] + "</div>")
    if ch["quiz"]:
        cards = "".join(f'<details><summary>{inline(q["q"])}</summary><p>{inline(q["a"])}</p></details>' for q in ch["quiz"])
        parts.append(f'<section class="quiz"><h2>{T["quiz"]}</h2><p>{T["quiz_hint"]}</p>{cards}</section>')
    if ch["sources"]:
        parts.append(f'<section class="sources"><h2>{T["sources"]}</h2><ul>'
                     + "".join(f'<li><a href="{esc(s["url"])}">{esc(s["title"])}</a></li>' for s in ch["sources"]) + "</ul></section>")
    parts.append(f'<p class="finish"><button class="done" data-ch="{ch["number"]}" aria-pressed="false">{T["done"]}</button></p>')
    i = chapters.index(ch)
    pager = ""
    if i:
        pager += f'<a rel="prev" href="{chapters[i-1]["url"]}"><small>{T["prev"]}</small>{esc(chapters[i-1]["title"])}</a>'
    if i + 1 < len(chapters):
        pager += f'<a rel="next" href="{chapters[i+1]["url"]}"><small>{T["next"]}</small>{esc(chapters[i+1]["title"])}</a>'
    parts.append(f'<nav class="pager" aria-label="{T["pager"]}">{pager}</nav>')
    toc = "".join(f'<li><a href="#{a}">{esc(t)}</a></li>' for a, t in ch["toc"])
    aside = f'<aside class="toc"><nav aria-label="{T["toc"]}"><h2>{T["toc"]}</h2><ol>{toc}</ol></nav></aside>' if toc else ""
    if toc:  # màn hình hẹp không có cột phải
        parts.insert(1, f'<details class="toc-small"><summary>{T["toc_small"].format(n=len(ch["toc"]))}</summary><ol>{toc}</ol></details>')
    main = cross_links("<article>" + "".join(parts) + "</article>", by_num, ch)
    return page(f'{ch["title"]} | Base Knowledge', main, chapters, alt=ch["alt"], here=ch, cls="chapter", desc=plain(inline(ch["core"])), aside=aside)


def fix_list(items):
    rows = ""
    for c in items:
        src = c["source"] or ""
        src = f'<a href="{esc(src)}">{T["source"]}</a>' if src.startswith("http") else f"<span>{esc(src)}</span>"
        rows += f'<li><strong>{inline(c["title"])}</strong><p>{inline(c["why"])} {src}</p></li>'
    return f"<ul>{rows}</ul>"


def home(chapters):
    by = {c["number"]: c for c in chapters}
    node = lambda n: f'<a class="node" href="{by[n]["url"]}" data-ch="{n}">{esc(T["short"][n])}</a>'
    cols = ""
    for i, ((name, hint), nums) in enumerate(zip(T["board"], BOARD)):
        jvm = ""
        if 8 in nums:  # ứng dụng Spring
            jvm = f'<div class="jvm"><h3>{T["jvm"]}</h3><div>' + "".join(node(n) for n in range(1, 8)) + "</div></div>"
        cols += f'<section style="--i:{i}"><h2>{name}</h2><p>{hint}</p><div class="nodes">{"".join(node(n) for n in nums)}</div>{jvm}</section>'
    rows = ""
    for p, name in T["parts"].items():
        items = [c for c in chapters if c["part"] == p]
        rows += f'<section class="part"><h2>{name}</h2><ul>' + "".join(
            f'<li><a href="{c["url"]}" data-ch="{c["number"]}"><b>{label(c)}</b><span>{inline(c["core"])}</span></a></li>' for c in items) + "</ul></section>"
    main = f"""<section class="hero"><h1>{T["home_h1"]}</h1>
<p class="lead">{T["home_lead"]}</p>
<div class="path">{cols}</div>
<div class="ground"><span>{T["ground1"]}</span>{node(33)}<span>{T["ground2"]}</span>{node(28)}</div></section>
<p class="resume" hidden></p>
<h2 class="all">{T["home_all"]}</h2>{rows}"""
    return page(T["home_title"], main, chapters, alt="index.html", cls="home", desc=T["home_desc"])


def changes_page(chapters, changes):
    by = {c["number"]: c for c in chapters}
    out = f"""<article><h1>{T["ch_h1"]}</h1>
<p class="core">{T["ch_lead"].format(n=len(changes["corrections"]))}</p>"""
    for c in chapters:
        items = [x for x in changes["corrections"] if x["chapter"] == c["number"]]
        if items:
            out += f'<section class="redpen open"><h2><a href="{c["url"]}">{label(c)}</a></h2>{fix_list(items)}</section>'
    gone = "".join(f'<li><strong>{inline(r["title"])}</strong> ({T["ch_of"].format(n=r["chapter"])})<p>{inline(r["why"])}</p></li>' for r in changes["removed"])
    out += f'<section class="redpen open"><h2>{T["ch_gone"]}</h2><ul>{gone}</ul></section></article>'
    return page(f'{T["nav_changes"]} | Base Knowledge', out, chapters, alt=(EN if T is VI else VI)["changes"], cls="chapter", desc=T["ch_desc"])


def review_page(chapters):
    opts = "".join(f'<option value="{p}">{n}</option>' for p, n in T["parts"].items() if any(c["part"] == p and c["quiz"] for c in chapters))
    main = f"""<article class="review"><h1>{T["nav_review"]}</h1>
<p>{T["rv_lead"]}</p>
<p class="filter"><label for="part">{T["rv_part"]}</label> <select id="part"><option value="">{T["rv_all"]}</option>{opts}</select> <span id="count" aria-live="polite"></span></p>
<div id="card" class="card" aria-live="polite"></div>
<noscript>{T["rv_nojs"]}</noscript></article>"""
    return page(f'{T["nav_review"]} | Base Knowledge', main, chapters, alt=(EN if T is VI else VI)["review"], cls="chapter", desc=T["rv_desc"]).replace(
        '<link rel="alternate"', '<script src="cards.js" defer></script>\n<link rel="alternate"')  # phải chạy trước app.js


def plain(h):
    h = re.sub(r"</?(?:strong|em|code|a|span)\b[^>]*>", "", h)           # thẻ trong dòng: không chèn khoảng trắng
    h = html.unescape(re.sub(r"<[^>]+>", " ", h))
    return re.sub(r"\s+", " ", re.sub(r"[\u2500-\u25ff]+", " ", h)).strip()   # bỏ nét vẽ sơ đồ


def search_index(chapters):
    rows = []
    for c in chapters:
        intro = " ".join([c["core"], *c["ideas"]])
        rows.append([c["url"], c["title"], "", plain(inline(intro))])
        for m in re.finditer(r'<h3 id="([^"]+)">(.*?)</h3>(.*?)(?=<h3 |\Z)', c["html"], re.S):
            rows.append([f'{c["url"]}#{m[1]}', plain(m[2]), c["title"], plain(m[3])[:6000]])
    return rows


# ---------- kiểm tra ----------
def check(out, private):
    pages = {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8") for p in out.rglob("*.html")}
    ids = {n: re.findall(r'\bid="([^"]+)"', t) for n, t in pages.items()}
    errors = []
    for name, text in pages.items():
        errors += [f"{name}: id trùng {i}" for i in set(ids[name]) if ids[name].count(i) > 1]
        for href in re.findall(r'(?:href|src)="([^"]+)"', text):
            if re.match(r"https?:", href):
                continue
            path, _, frag = html.unescape(href).partition("#")
            path = posixpath.normpath(posixpath.join(posixpath.dirname(name), path)) if path else name
            if not (out / path).exists():
                errors.append(f"{name}: link hỏng {href}")
            elif frag and frag not in ids.get(path, []):
                errors.append(f"{name}: không có mục {href}")
        prose = re.sub(r"<(pre|code)\b.*?</\1>|<script.*?</script>", "", text, flags=re.S)
        errors += [f"{name}: còn dấu ** chưa dựng: …{m}…" for m in re.findall(r".{0,30}\*\*.{0,30}", prose)]
        errors += [f"{name}: còn chữ nháp {m}" for m in re.findall(r"DUPLICATE_START|PLACEHOLDER_\w+|TODO", text)]
        if name.startswith("en/"):
            rest = re.sub(r'<a class="lang".*?</a>', "", text, flags=re.S)
            errors += [f"{name}: còn tiếng Việt: …{m}…" for m in re.findall(r"[^\n<>]{0,30}[ăđơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ][^\n<>]{0,30}", rest, re.I)]
    if not private:
        names = [p.stem[3:] + ".html" for p in CONTENT.rglob("private/*.md")]
        errors += [f"nội dung riêng tư lọt ra: {n}" for n in pages if posixpath.basename(n) in names]
    return errors


def same_shape(vi, en):
    """Hai bản phải có cùng chương, cùng mục, cùng số thẻ, bảng, sơ đồ: sửa một bên thì nhớ sửa bên kia."""
    shape = lambda c: {"mục": [re.match(r"m[\d-]+[a-z]?|", a)[0] for a, _ in c["toc"]], "thẻ": len(c["quiz"]), "ý chính": len(c["ideas"]),
                       "nguồn": [s["url"] for s in c["sources"]], "dòng bảng": c["html"].count("<tr>"), "khối code, sơ đồ": c["html"].count("<pre")}
    if [c["number"] for c in vi] != [c["number"] for c in en]:
        return ["hai ngôn ngữ không cùng danh sách chương"]
    return [f"chương {v['number']}: {k} khác nhau giữa hai ngôn ngữ" for v, e in zip(vi, en) for k, x in shape(v).items() if x != shape(e)[k]]


def main():
    global T
    private, out = "--private" in sys.argv, ROOT / "site"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(exist_ok=True)  # Windows giữ thư mục khi --serve đang chạy
    shutil.copytree(STATIC, out / "static", dirs_exist_ok=True)
    books = {}
    for T in (VI, EN):
        books[T["code"]] = load(private)
        for c in books[T["code"]]:
            c["html"] = render(c)
    vi, en = books["vi"], books["en"]
    errors = same_shape(vi, en)
    if errors:
        sys.exit("\n".join(errors))
    for v, e in zip(vi, en):
        v["alt"], e["alt"] = e["url"], v["url"]
        for q, r in zip(v["quiz"], e["quiz"]):  # cùng mã thẻ để tiến độ ôn tập dùng chung
            q["id"] = r["id"] = f'{v["number"]}-{slug(q["q"])[:40]}'
    dump = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    for T in (VI, EN):
        chapters, folder = books[T["code"]], out / T["dir"]
        folder.mkdir(exist_ok=True)
        write = lambda name, text: (folder / name).write_text(text, encoding="utf-8", newline="\n")
        changes = yaml.safe_load((CONTENT / T["content"] / "changes.yaml").read_text(encoding="utf-8"))
        for c in chapters:
            write(c["url"], chapter_page(c, chapters, changes))
        write("index.html", home(chapters))
        write(T["changes"], changes_page(chapters, changes))
        write(T["review"], review_page(chapters))
        write("search.js", "window.INDEX=" + dump(search_index(chapters)))
        write("cards.js", "window.CARDS=" + dump(
            [{"id": q["id"], "p": c["part"], "u": c["url"], "t": c["title"], "q": inline(q["q"]), "a": inline(q["a"])}
             for c in chapters for q in c["quiz"]]))
    errors = check(out, private)
    print(f"{len(vi)} chương, {sum(len(c['toc']) for c in vi)} mục, {sum(len(c['quiz']) for c in vi)} thẻ ôn tập, hai ngôn ngữ")
    if errors:
        sys.exit("\n".join(errors) + f"\n{len(errors)} lỗi")
    print("Kiểm tra: không có link hỏng, không có nội dung nháp, hai bản khớp nhau")
    if "--serve" in sys.argv:
        import functools, http.server
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(out))
        print("Mở http://localhost:8000 (Ctrl+C để dừng)")
        http.server.ThreadingHTTPServer(("127.0.0.1", 8000), handler).serve_forever()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    main()
