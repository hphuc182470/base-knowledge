"""Dựng trang tĩnh Base Knowledge.

    python build.py            dựng vào site/ (tiếng Việt) và site/en/ (tiếng Anh) rồi tự kiểm tra
    python build.py --serve    dựng rồi mở tại http://localhost:8420
    python build.py --draft    dựng thử vào draft/, không đụng tới site/
    python build.py --private  kèm các chương trong content/private/ (chỉ dùng trên máy bạn)
"""
import html, json, posixpath, re, shutil, sys, unicodedata
from pathlib import Path

import yaml
from markdown_it import MarkdownIt
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name

import sketch
from lang import EN, VI

ROOT = Path(__file__).parent
CONTENT, STATIC = ROOT / "content", ROOT / "static"
T = VI  # bảng chữ của ngôn ngữ đang dựng, main() đổi giữa VI và EN
# Trang chủ: đường đi của một request. Mỗi số là một chương, tên cột nằm trong lang.py.
BOARD = [[34], [22, 11, 32], [8, 9, 10, 15], [14, 12, 13]]
# Chương nào thuộc phần nào: chỉ sửa ở đây. Tên phần nằm trong lang.py.
PARTS = {"java": [1, 2, 3, 4, 5, 6, 7, 28, 43], "spring": [8, 9, 10, 42], "security": [11, 32], "data": [12, 40, 41],
         "kafka": [13], "redis": [14], "arch": [15, 30, 31, 36], "ops": [33, 34, 49, 50], "team": [35, 51], "ai": [52],
         "design": [16, 17, 18, 19, 20, 21, 22, 23, 46, 47, 48], "code": [24, 25, 26, 44, 45],
         "study": [27, 29, 39, 53, 54], "look": [37, 38]}
ORDER = [n for nums in PARTS.values() for n in nums]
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
        ch.update(body=body, url=path.stem[3:] + ".html", part=next(p for p, nums in PARTS.items() if ch["number"] in nums))
        chapters.append(ch)
    return sorted(chapters, key=lambda c: ORDER.index(c["number"]))


PICK = re.compile(r" ~ ")


def pick(s):
    """'English ~ Tiếng Việt' → chữ của ngôn ngữ đang dựng; không có ~ thì dùng chung."""
    two = PICK.split(s.strip())
    return two[-1 if T is VI else 0].strip()


def load_study(n):
    """content/study/NN.txt: hình lớn, câu chuyện, ý nhớ của từng mục và kịch bản phỏng vấn, hai ngôn ngữ trong một file."""
    path = CONTENT / "study" / f"{n:02d}.txt"
    if not path.exists():
        return {}
    out = {}
    for block in re.split(r"(?m)^@(?=[a-z])", path.read_text(encoding="utf-8"))[1:]:
        head, _, rest = block.partition("\n")
        name, _, title = head.partition(" ")
        out[name] = (title, [x for x in rest.split("\n") if x.strip()])
    return out


def study_errors(c):
    s, n = c["study"], c["number"]
    need = [k for k in ("sketch", "story", "say", "hook")[:1 if c["part"] == "look" else 4] if not s.get(k)]
    errors = [f"study/{n:02d}.txt: thiếu @{k}" for k in need] if n not in (27, 29) else []
    have, real = [x.split(" ")[0] for x in s.get("keys", ("", []))[1]], [a[1:].replace("-", ".") for a, _ in c["toc"] if re.match(r"m\d", a)]
    if s:
        errors += [f"study/{n:02d}.txt: @keys lệch ở mục {k}" for k in sorted(set(have) ^ set(real))]
    for title, rows in s.values():
        errors += [f"study/{n:02d}.txt: dòng này thừa dấu ~: {x[:60]}" for x in rows if x.count(" ~ ") > 1 and not re.search(r" / |->|<-|x>|\||::| \+ |\(", x)]
    return errors


# ---------- markdown → html ----------
def fence(tokens, idx, *_):
    tok, lang = tokens[idx], tokens[idx].info.strip()
    if not lang:  # khối không ghi ngôn ngữ là sơ đồ → vẽ trên bảng xanh
        return sketch.board(tok.content)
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


def with_keys(ch):
    """Câu cần nhớ của mỗi mục, tô bút dạ, đặt ngay dưới tiêu đề mục."""
    page = ch["html"]
    for row in ch["study"].get("keys", ("", []))[1]:
        num, _, text = row.partition(" ")
        page = re.sub(rf'(<h3 id="m{num.replace(".", "-")}">.*?</h3>)', lambda m: m[1] + f'<p class="key"><mark>{inline(pick(text))}</mark></p>', page, count=1)
    return page


def sketch_html(ch):
    if "sketch" not in ch["study"]:
        return ""
    title, rows = ch["study"]["sketch"]
    return (f'<figure class="sk" aria-labelledby="sk"><figcaption id="sk"><b>{T["sk"]}</b> {inline(pick(title))}</figcaption>'
            + sketch.DEFS + sketch.big("\n".join(rows), pick, inline) + "</figure>")


def story_html(ch):
    rows = ch["study"].get("story", ("", []))[1]
    return f'<section class="story"><h2>{T["story"]}</h2>' + "".join(f"<p>{inline(pick(r))}</p>" for r in rows) + "</section>" if rows else ""


def script_html(ch, tag="h2", ids=True):
    s = ch["study"]
    if "say" not in s:
        return ""
    rows = ""
    for r in s["say"][1]:
        cue, _, text = r.partition(" :: ")
        rows += f'<li><b>{inline(pick(cue))}</b><span>{inline(pick(text))}</span></li>'
    extra = "".join(f'<p class="{k}"><b>{T[k]}</b> {inline(pick(r))}</p>' for k in ("hook", "trap") for r in s.get(k, ("", []))[1])
    name = ' id="script"' if ids else ""
    return (f'<section class="script"{name}><{tag}>{T["script"]}</{tag}><p>{T["script_hint"]}</p>'
            f'<button class="hide" aria-pressed="false">{T["hide"]}</button><ol>{rows}</ol>{extra}</section>')


def script_page(chapters):
    body = ""
    for p, name in T["parts"].items():
        items = [c for c in chapters if c["part"] == p and "say" in c["study"]]
        if items:
            body += f"<h2>{name}</h2>" + "".join(
                f'<details class="sheet"><summary>{label(c)}</summary><p class="core"><mark>{inline(c["core"])}</mark></p>'
                + script_html(c, "h3", False) + f'<p><a href="{c["url"]}">{T["sheet_open"]}</a></p></details>' for c in items)
    main = f'<article class="sheets"><h1>{T["nav_script"]}</h1><p>{T["sheet_lead"]}</p>{body}</article>'
    return page(f'{T["nav_script"]} | Base Knowledge', main, chapters, alt=(EN if T is VI else VI)["script_url"], cls="chapter", desc=T["sheet_lead"])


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
    return re.sub(r"==(.+?)==", r"<mark>\1</mark>", md.renderInline(s or ""))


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
    return esc(c["title"]) if c["part"] == "look" else f'<span class="n">{c["number"]}</span>{esc(c["title"])}'


def page(title, main, chapters, *, alt, here=None, cls="", desc="", aside=""):
    """alt: cùng trang này ở ngôn ngữ kia."""
    root = "../" if T["dir"] else ""
    other = EN if T is VI else VI
    small = f'<a class="only-small" href="{T["topics"]}">{T["nav_topics"]}</a><a class="only-small" href="{T["script_url"]}">{T["nav_script"]}</a><a class="only-small" href="{T["review"]}">{T["nav_review"]}</a><a class="only-small" href="{T["changes"]}">{T["nav_changes"]}</a>'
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
  <nav class="links" aria-label="{T["main_nav"]}"><a href="{T["topics"]}">{T["nav_topics"]}</a><a href="{T["script_url"]}">{T["nav_script"]}</a><a href="{T["review"]}">{T["nav_review"]}</a><a href="{T["changes"]}">{T["nav_changes"]}</a></nav>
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


def chapter_page(ch, chapters, changes, topics):
    by_num = {c["number"]: c for c in chapters}
    parts = [f'<h1>{esc(ch["title"])}</h1><p class="core"><mark>{inline(ch["core"])}</mark></p>', sketch_html(ch), story_html(ch)]
    if ch["ideas"]:
        parts.append('<section class="ideas" aria-labelledby="ideas"><h2 id="ideas">' + T["ideas"] + '</h2><ul>'
                     + "".join(f"<li>{inline(i)}</li>" for i in ch["ideas"]) + "</ul></section>")
    parts.append('<div class="body">' + with_keys(ch) + "</div>")
    parts.append(script_html(ch))
    if ch["quiz"]:
        cards = "".join(f'<details><summary>{inline(q["q"])}</summary><p>{inline(q["a"])}</p></details>' for q in ch["quiz"])
        parts.append(f'<section class="quiz"><h2>{T["quiz"]}</h2><p>{T["quiz_hint"]}</p>{cards}</section>')
    if ch["sources"]:
        parts.append(f'<section class="sources"><h2>{T["sources"]}</h2><ul>'
                     + "".join(f'<li><a href="{esc(s["url"])}">{esc(s["title"])}</a></li>' for s in ch["sources"]) + "</ul></section>")
    fixed = [c for c in changes["corrections"] if c["chapter"] == ch["number"]]
    if fixed:
        parts.append(f'<details class="redpen"><summary>{T["fixed"].format(n=len(fixed))}</summary>{fix_list(fixed)}</details>')
    here = [t for t in topics if any(c is ch for c, _, _ in t["in"])]
    if here:
        parts.append(f'<section class="near"><h2>{T["tp_here"]}</h2><p>' + " ".join(topic_link(t) for t in here) + "</p></section>")
    parts.append(f'<p class="finish"><button class="done" data-ch="{ch["number"]}" aria-pressed="false">{T["done"]}</button></p>')
    i = chapters.index(ch)
    pager = ""
    if i:
        pager += f'<a rel="prev" href="{chapters[i-1]["url"]}"><small>{T["prev"]}</small>{esc(chapters[i-1]["title"])}</a>'
    if i + 1 < len(chapters):
        pager += f'<a rel="next" href="{chapters[i+1]["url"]}"><small>{T["next"]}</small>{esc(chapters[i+1]["title"])}</a>'
    parts.append(f'<nav class="pager" aria-label="{T["pager"]}">{pager}</nav>')
    toc = "".join(f'<li><a href="#{a}">{esc(t)}</a></li>' for a, t in ch["toc"])
    jump = f'<p class="toscript"><a href="#script">{T["script"]}</a></p>' if "say" in ch["study"] else ""
    aside = f'<aside class="toc"><nav aria-label="{T["toc"]}"><h2>{T["toc"]}</h2><ol>{toc}</ol>{jump}</nav></aside>' if toc else ""
    if toc:  # màn hình hẹp không có cột phải
        parts.insert(1, f'<details class="toc-small"><summary>{T["toc_small"].format(n=len(ch["toc"]))}</summary><ol>{toc}</ol>{jump}</details>')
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
    main = f"""<section class="hero"><div class="cover"><h1>{T["home_h1"]}</h1>
<p class="lead">{T["home_lead"]}</p></div>
<div class="path">{cols}</div>
<div class="ground"><span>{T["ground1"]}</span>{node(33)}<span>{T["ground2"]}</span>{node(28)}</div></section>
<section class="how"><h2>{T["how"]}</h2><ol>{"".join(f"<li>{x}</li>" for x in T["how_steps"])}</ol></section>
<p class="totopics"><a href="{T["topics"]}">{T["tp_home"]}</a></p>
<p class="resume" hidden></p>
<h2 class="all">{T["home_all"]}</h2>{rows}"""
    return page(T["home_title"], main, chapters, alt="index.html", cls="home", desc=T["home_desc"])


# ---------- chủ đề: gom mọi mục cùng một công nghệ ----------
def load_topics(chapters):
    """Mỗi mục thành (chương, id, tiêu đề); số không có dấu chấm là cả chương."""
    by, out, seen, errors = {c["number"]: c for c in chapters}, [], set(), []
    for group, rows in yaml.load((CONTENT / "topics.yaml").read_text(encoding="utf-8"), yaml.BaseLoader).items():
        for en, vi, words, nums in rows:
            places = []
            for num in nums.split():
                ch = by.get(int(num.split(".")[0]))
                aid = "m" + num.replace(".", "-") if "." in num else ""
                title = dict(ch["toc"]).get(aid) if ch and aid else ch and ch["title"]
                if not title:
                    errors.append(f"topics.yaml: {en}: không có mục {num}")
                    continue
                places.append((ch, aid, title))
                seen |= {(ch["number"], aid)} if aid else {(ch["number"], a) for a, _ in ch["toc"]}
            out.append({"group": group, "id": "t-" + slug(en), "name": vi if T is VI else en,
                        "words": list(dict.fromkeys(fold(w.strip()) for w in [en, vi, *words.split(","), *re.split(r", or |, and |, | and | và | or | hay |: ", f"{en}, {vi}")])), "in": places})
    for c in chapters:
        if c["part"] not in ("study", "look"):
            errors += [f"topics.yaml: mục {t} chưa thuộc chủ đề nào" for a, t in c["toc"]
                       if re.match(r"m\d", a) and (c["number"], a) not in seen and not re.search(r"Updates and further notes|Cập nhật", t)]
    if errors:
        sys.exit("\n".join(errors))
    for t in out:  # chủ đề gần: có nhiều mục chung nhất
        mine = {(c["url"], a) for c, a, _ in t["in"]}
        common = lambda o: len(mine & {(c["url"], a) for c, a, _ in o["in"]})
        t["near"] = sorted((o for o in out if o is not t and common(o)), key=lambda o: -common(o))[:5]
    return out


def topic_link(t):
    return f'<a href="{T["topics"]}#{t["id"]}">{esc(t["name"])}</a>'


def topics_page(chapters, topics):
    names, body = {**T["parts"], "lock": T["lock"]}, ""
    for group in dict.fromkeys(t["group"] for t in topics):
        rows = ""
        for t in (t for t in topics if t["group"] == group):
            places = "".join(f'<li><a href="{c["url"]}{"#" + a if a else ""}" data-c="{c["number"]}" data-u="{a}">{esc(title)}</a>{f" <small>{esc(c['title'])}</small>" if a else ""}</li>' for c, a, title in t["in"])
            near = f'<p>{T["tp_near"]} ' + " ".join(topic_link(o) for o in t["near"]) + "</p>" if t["near"] else ""
            rows += f'<details id="{t["id"]}" data-words="{esc("|".join(t["words"]))}"><summary>{esc(t["name"])} <small class="got">{len(t["in"])}</small></summary><ul>{places}</ul>{near}</details>'
        body += f'<section><h2>{names[group]}</h2><div>{rows}</div></section>'
    main = f"""<article class="topics"><h1>{T["tp_h1"]}</h1><p>{T["tp_lead"]}</p>
<p><input id="tq" type="search" placeholder="{T["tp_find"]}" aria-label="{T["tp_h1"]}" autocomplete="off"></p>
<p id="tnone" role="status" hidden>{T["tp_none"]}</p>{body}</article>"""
    return page(f'{T["tp_h1"]} | Base Knowledge', main, chapters, alt=(EN if T is VI else VI)["topics"], cls="chapter", desc=T["tp_desc"])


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
    h = re.sub(r"</?(?:strong|em|code|a|span|mark)\b[^>]*>", "", h)           # thẻ trong dòng: không chèn khoảng trắng
    h = html.unescape(re.sub(r"<[^>]+>", " ", h))
    return re.sub(r"\s+", " ", re.sub(r"[\u2500-\u25ff]+", " ", h)).strip()   # bỏ nét vẽ sơ đồ


def search_index(chapters):
    rows = []
    for c in chapters:
        s = c["study"]
        intro = " ".join([c["core"], *c["ideas"], *(pick(x.partition(" :: ")[2]) for x in s.get("say", ("", []))[1]), *(pick(x) for k in ("story", "hook", "trap") for x in s.get(k, ("", []))[1])])
        rows.append([c["url"], c["title"], "", plain(inline(intro.replace("==", "")))[:6000]])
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
        prose = re.sub(r"<(pre|code|svg)\b.*?</\1>|<script.*?</script>", "", text, flags=re.S)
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
                       "nguồn": [s["url"] for s in c["sources"]], "dòng bảng": c["html"].count("<tr>"), "khối code, sơ đồ": [c["html"].count(x) for x in ("<pre", 'class="board"')]}
    if [c["number"] for c in vi] != [c["number"] for c in en]:
        return ["hai ngôn ngữ không cùng danh sách chương"]
    return [f"chương {v['number']}: {k} khác nhau giữa hai ngôn ngữ" for v, e in zip(vi, en) for k, x in shape(v).items() if x != shape(e)[k]]


def main():
    global T
    draft = "--draft" in sys.argv   # dựng thử vào draft/, chưa cần đủ content/study
    private, out = "--private" in sys.argv, ROOT / ("draft" if draft else "site")
    books = {}
    for T in (VI, EN):
        books[T["code"]] = load(private)
        for c in books[T["code"]]:
            c["html"], c["study"] = render(c), load_study(c["number"])
    vi, en = books["vi"], books["en"]
    errors = same_shape(vi, en) + [e for c in en for e in study_errors(c) if not draft or c["study"]]
    if errors:
        sys.exit("\n".join(errors))
    shutil.rmtree(out, ignore_errors=True)   # nội dung đã hợp lệ mới xoá bản cũ, vì app.py có thể đang hiển thị nó
    out.mkdir(exist_ok=True)
    shutil.copytree(STATIC, out / "static", dirs_exist_ok=True)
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
        topics = load_topics(chapters)
        for c in chapters:
            write(c["url"], chapter_page(c, chapters, changes, topics))
        write(T["topics"], topics_page(chapters, topics))
        write("index.html", home(chapters))
        write(T["changes"], changes_page(chapters, changes))
        write(T["review"], review_page(chapters))
        write(T["script_url"], script_page(chapters))
        write("search.js", "window.INDEX=" + dump(search_index(chapters)) + ";window.TOPICS=" + dump(
            [[f'{T["topics"]}#{t["id"]}', t["name"], t["words"], [c["url"] + ("#" + a if a else "") for c, a, _ in t["in"]]] for t in topics]))
        write("cards.js", "window.CARDS=" + dump(
            [{"id": q["id"], "p": c["part"], "u": c["url"], "t": c["title"], "q": inline(q["q"]), "a": inline(q["a"])}
             for c in chapters for q in c["quiz"]]))
    errors = check(out, private)
    print(f"{len(vi)} chương, {sum(len(c['toc']) for c in vi)} mục, {sum(len(c['quiz']) for c in vi)} thẻ ôn tập, hai ngôn ngữ")
    if errors:
        sys.exit("\n".join(errors) + f"\n{len(errors)} lỗi")
    print("Kiểm tra: không có link hỏng, không có nội dung nháp, hai bản khớp nhau")
    if "--serve" in sys.argv:
        import app
        app.run(site=out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    main()
