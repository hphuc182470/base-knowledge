"""Vẽ tay: biến mô tả ngắn và sơ đồ gõ bằng ký tự thành hình phác thảo.

big(text, pick)   hình lớn đầu chương, viết bằng vài dòng mô tả (xem content/study/README.md). Ra HTML nên chữ tự xuống dòng, không đè nhau.
board(text)       sơ đồ gõ bằng ký tự trong các chương → SVG nét vẽ tay, mỗi cụm chữ nằm đúng cột của nó.
"""
import html, random, re, zlib

esc = lambda s: html.escape(s, quote=False)

# ---------- biểu tượng: nét đơn trong khung 48x48 ----------
ICONS = {
    "user": "M24 23c-6 0-9-4-9-9s4-9 9-9 9 4 9 9-3 9-9 9zM8 43c1-11 7-16 16-16s15 5 16 16",
    "users": "M17 22c-5 0-7-3-7-7s3-7 7-7 7 3 7 7-2 7-7 7zM4 40c1-9 5-13 13-13s12 4 13 13M31 21c4 0 6-3 6-6s-2-6-6-6M34 27c6 1 9 5 10 12",
    "server": "M8 7h32v14H8zM8 26h32v14H8zM14 14h1M20 14h12M14 33h1M20 33h12",
    "db": "M8 11c0-4 7-6 16-6s16 2 16 6-7 6-16 6-16-2-16-6zM8 11v26c0 4 7 6 16 6s16-2 16-6V11M8 24c0 4 7 6 16 6s16-2 16-6",
    "bolt": "M27 4L11 27h11l-3 17 18-25H25z",
    "queue": "M4 15h40v18H4zM14 15v18M24 15v18M34 15v18",
    "doc": "M11 5h18l9 9v29H11zM29 5v9h9M17 22h14M17 29h14M17 36h8",
    "clock": "M24 6c10 0 18 8 18 18s-8 18-18 18S6 34 6 24 14 6 24 6zM24 13v12l8 5",
    "lock": "M11 22h26v20H11zM16 22v-6c0-5 3-9 8-9s8 4 8 9v6M24 30v5",
    "unlock": "M11 22h26v20H11zM16 22v-8c0-5 3-8 8-8 4 0 7 2 8 6M24 30v5",
    "key": "M15 33c-5 0-9-4-9-9s4-9 9-9 9 4 9 9-4 9-9 9zM24 24h19v8M35 24v6M14 24h1",
    "gear": "M24 31c-4 0-7-3-7-7s3-7 7-7 7 3 7 7-3 7-7 7zM24 5v7M24 36v7M5 24h7M36 24h7M11 11l5 5M32 32l5 5M37 11l-5 5M16 32l-5 5",
    "cloud": "M14 37c-6 0-9-4-9-8s3-8 8-8c1-7 6-11 12-11s11 5 12 11c4 0 7 4 7 8s-3 8-8 8z",
    "phone": "M14 4h20v40H14zM14 11h20M14 36h20M23 40h2",
    "web": "M5 8h38v32H5zM5 16h38M10 12h1M15 12h1M20 12h1",
    "box": "M6 15l18-9 18 9v19l-18 9-18-9zM6 15l18 9 18-9M24 24v19",
    "trash": "M10 13h28M18 13V7h12v6M13 13l2 30h18l2-30M20 20v16M28 20v16",
    "warn": "M24 6l20 36H4zM24 19v11M24 35v1",
    "check": "M7 26l11 12L41 10", "cross": "M10 10l28 28M38 10L10 38",
    "money": "M4 12h40v24H4zM24 31c-4 0-6-3-6-7s2-7 6-7 6 3 6 7-2 7-6 7zM10 18v1M38 30v1",
    "search": "M21 34c-8 0-13-6-13-13S13 8 21 8s13 6 13 13-5 13-13 13zM31 31l11 11",
    "shield": "M24 5l16 6v12c0 10-7 17-16 20C15 40 8 33 8 23V11zM17 24l5 6 9-11",
    "cpu": "M13 13h22v22H13zM19 19h10v10H19zM18 13V6M30 13V6M18 42v-7M30 42v-7M13 18H6M13 30H6M42 18h-7M42 30h-7",
    "plane": "M4 28l40-18-12 30-9-9zM23 31l21-21M23 31v11l6-6",
    "bed": "M5 9v32M5 31h38v10M43 31v-5c0-4-3-6-7-6H20v11M12 26c-2 0-4-1-4-4s2-4 4-4 4 1 4 4-2 4-4 4z",
    "car": "M5 33V24l5-2 5-10h17l6 10 5 2v9zM10 22h28M14 38c-2 0-4-2-4-4s2-4 4-4 4 2 4 4-2 4-4 4zM34 38c-2 0-4-2-4-4s2-4 4-4 4 2 4 4-2 4-4 4z",
    "link": "M20 28l9-9M17 21l-7 7c-3 3-3 7 0 10s7 3 10 0l7-7M31 27l7-7c3-3 3-7 0-10s-7-3-10 0l-7 7",
    "card": "M4 11h40v27H4zM4 19h40M10 31h10",
    "mail": "M5 11h38v27H5zM5 12l19 15 19-15",
    "chart": "M7 6v35h36M14 34v-9M22 34V18M30 34v-7M38 34V11",
    "bug": "M24 42c-7 0-10-5-10-12s3-12 10-12 10 5 10 12-3 12-10 12zM17 18c0-5 3-8 7-8s7 3 7 8M14 26H6M14 34l-7 4M34 26h8M34 34l7 4M15 20l-6-5M33 20l6-5M24 19v22",
    "bulb": "M18 34c0-5-7-8-7-16 0-7 6-13 13-13s13 6 13 13c0 8-7 11-7 16zM18 38h12M20 43h8",
    "brain": "M23 9c-4-4-11-2-11 4-5 1-7 7-4 11-3 5 0 11 5 11 1 6 8 7 10 3zM25 9c4-4 11-2 11 4 5 1 7 7 4 11 3 5 0 11-5 11-1 6-8 7-10 3z",
    "funnel": "M6 8h36L28 26v15l-8-5V26z",
    "scale": "M24 6v36M14 42h20M8 14l32-3M8 14L3 28h11zM40 11l-5 14h11z",
    "hash": "M18 7l-4 34M33 7l-4 34M8 18h33M6 31h33",
    "list": "M8 12h2M8 24h2M8 36h2M17 12h24M17 24h24M17 36h24",
    "tree": "M19 5h10v9H19zM6 33h10v9H6zM32 33h10v9H32zM24 14v9M11 33V23h26v10",
    "rocket": "M24 4c8 6 10 15 8 26H16C14 19 16 10 24 4zM16 24l-7 9 7 1M32 24l7 9-7 1M21 36l3 8 3-8M24 17v1",
    "eye": "M4 24c6-9 13-13 20-13s14 4 20 13c-6 9-13 13-20 13S10 33 4 24zM24 30c-4 0-6-3-6-6s2-6 6-6 6 3 6 6-2 6-6 6z",
    "bell": "M10 35c4-4 4-9 4-15 0-6 4-11 10-11s10 5 10 11c0 6 0 11 4 15zM20 40c1 3 7 3 8 0M24 9V5",
    "globe": "M24 5c11 0 19 8 19 19s-8 19-19 19S5 35 5 24 13 5 24 5zM5 24h38M24 5c-11 11-11 27 0 38M24 5c11 11 11 27 0 38",
    "house": "M5 24L24 7l19 17M11 20v22h26V20M20 42V29h8v13",
    "refresh": "M40 20C37 11 31 7 24 7 14 7 7 15 7 24s7 17 17 17c6 0 11-3 14-7M41 9v12H29",
    "flag": "M11 44V5M11 7h26l-6 9 6 9H11",
    "ticket": "M4 13h40v7c-5 0-5 8 0 8v7H4v-7c5 0 5-8 0-8zM30 13v5M30 22v4M30 30v5",
    "tag": "M6 6h17l19 19-17 17L6 23zM15 15h1",
    "chat": "M5 8h38v25H21L11 42v-9H5zM13 17h22M13 24h14",
    "plug": "M17 5v11M31 5v11M11 16h26v7c0 7-5 11-13 11s-13-4-13-11zM24 34v10",
    "map": "M5 11l12-5 14 5 12-5v31l-12 5-14-5-12 5zM17 6v31M31 11v31",
    "pin": "M24 44C15 32 10 25 10 18 10 10 16 4 24 4s14 6 14 14c0 7-5 14-14 26zM24 24c-4 0-6-3-6-6s2-6 6-6 6 3 6 6-2 6-6 6z",
    "stack": "M24 6l19 9-19 9L5 15zM5 24l19 9 19-9M5 33l19 9 19-9",
    "ring": "M24 6c10 0 18 8 18 18s-8 18-18 18S6 34 6 24 14 6 24 6zM24 3v6M45 24h-6M24 45v-6M3 24h6",
    "play": "M14 7l26 17-26 17z", "stop": "M16 5h16l11 11v16L32 43H16L5 32V16zM15 24h18",
    "pen": "M6 42l3-11L33 7l8 8-24 24zM29 11l8 8", "flask": "M18 5h12M20 5v14L8 39c-1 3 1 4 3 4h26c2 0 4-1 3-4L28 19V5M14 30h20",
    "bucket": "M7 14h34l-5 28H12zM7 14c2-10 32-10 34 0", "shop": "M7 20v22h34V20M4 20l5-13h30l5 13zM19 42V29h10v13",
    "robot": "M10 16h28v24H10zM24 16V8M22 6h4M17 25h2M29 25h2M18 33h12M10 24H5M43 24h-5", "book": "M24 11C18 6 11 6 5 8v30c6-2 13-2 19 3 6-5 13-5 19-3V8c-6-2-13-2-19 3zM24 11v30",
}


# viền ô vẽ bằng bốn nét bút rời, hơi lệch và quá góc một chút như vẽ trên bảng; kéo giãn theo ô nhưng nét không dày lên
EDGES = ["M-.6 3C30 0 68 5 100.5 2M99 -3C100 30 98.6 66 99.3 102.5M100.6 97C66 100 34 95 -.5 98M1 102.5C0 68 1.6 32 .6 -2.5",
         "M-.5 2C36 5 64 -1 100.6 4M98.8 -2.5C99.8 36 99 70 100 103M100.4 98C70 95 28 100 -.6 96M.6 102C1.6 64 0 34 1.2 -3",
         "M-.4 4C28 2 74 1 100.6 3M99.6 -3C98.6 34 100 62 99 102.5M100.5 96C62 98 38 99 -.6 97M1.2 103C.4 70 1 28 .3 -2.5"]
DEFS = '<svg class="hid" aria-hidden="true"><defs>' + "".join(f'<path id="e{i}" d="{d}" vector-effect="non-scaling-stroke"/>' for i, d in enumerate(EDGES)) + "</defs></svg>"


def edge(key):
    return f'<svg class="ed" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><use href="#e{zlib.crc32(key.encode()) % 3}"/></svg>'


def icon(name):
    return f'<svg class="ic" viewBox="0 0 48 48" aria-hidden="true"><path d="{ICONS[name]}"/></svg>'


# ---------- hình lớn đầu chương ----------
ARROW = {"->": "M3 11c14-4 34 3 50-1M44 3l10 7-9 8", "<-": "M55 11C41 7 21 14 5 10M14 3L4 10l9 8",
         "<->": "M5 10c16-3 32 3 48 0M13 3L4 10l9 8M45 3l9 7-9 8", "x>": "M3 11c8-3 15 1 20-1M35 10c6 2 12 0 18 0M44 3l10 7-9 8M23 3l12 15M35 3L23 18"}
SAY = {"->": "→", "<-": "←", "<->": "↔", "x>": "✖→"}
LINK = re.compile(r"\s+(->|<-|<->|x>|[+=](?=\s+[a-z]+:\S))(?:\((.*?)\))?\s+")   # + và = chỉ nối khi sau nó là một hình


def arrow(kind, label=""):
    return (f'<span class="arr{" bad" if kind == "x>" else ""}"><span>{label}</span><svg viewBox="0 0 58 21" aria-hidden="true"><path d="{ARROW[kind]}"/></svg>'
            f'<i class="hid"> {SAY[kind]} </i></span>')


def big(text, pick, inline):
    """Mỗi dòng là một hàng của hình. pick chọn ngôn ngữ trong 'Anh ~ Việt'."""
    t = lambda s: inline(pick(s.strip()))

    def item(s):
        s, color = s.strip(), ""
        m = re.search(r"\s*\{([ybgrpn])\}$", s)
        if m:
            s, color = s[:m.start()], " c-" + m[1]
        m = re.match(r"([a-z]+):(?=\S)", s)
        pic = ""
        if m:
            s, pic = s[m.end():], icon(m[1])
        en, _, vi = s.partition(" ~ ")
        if s.count(" ~ ") == 1 and " / " in vi:      # "Tên / ghi chú ~ Tên / ghi chú": chọn tiếng trước, tách sau
            s = pick(s)
        name, _, note = s.partition(" / ")
        return f'<span class="bx{color}">{"" if color == " c-n" else edge(name)}{pic}<b>{t(name)}</b>{f"<small>{t(note)}</small>" if note else ""}</span>'

    def row(line):
        bits = LINK.split(line)
        out, side = "", [item(bits[0])]
        flush = lambda: f'<span class="with">{"".join(side)}</span>' if len(side) > 1 else side[0]
        for kind, label, s in zip(bits[1::3], bits[2::3], bits[3::3]):
            if kind == "+":
                side.append(item(s))
            elif kind == "=":
                side.append(f'<i class="eq">{t(label) if label else "="}</i>' + item(s))
            else:
                out += flush() + arrow(kind, t(label) if label else "")
                side[:] = [item(s)]
        many = " many" if len(bits) > 12 else ""   # từ 5 hình trở lên: vẽ nhỏ lại cho vừa một hàng
        return f'<div class="rw{many}">{out}{flush()}</div>'

    out, lanes, opened, cells = [], None, [], []

    def close():
        nonlocal lanes
        if lanes:
            n, rows = len(lanes[0]), lanes[1]
            head = "".join(f'<div class="who" style="grid-column:{2*i+1}/span 2">{h}</div><i class="life" style="grid-column:{2*i+1}/span 2;grid-row:2/span {len(rows)}"></i>' for i, h in enumerate(lanes[0]))
            out.append(f'<div class="lanes" style="--n:{n}">{head}{"".join(rows)}</div>')
            lanes = None

    def strips():
        """Các dải ô liền nhau dùng chung một lưới, để cột nào thẳng cột nấy."""
        if cells:
            n, body = max(map(len, cells)) - 1, ""
            for name, *row_ in cells:
                body += f"<b>{t(name)}</b>" + "".join(
                    f'<i class="{"c-" + c[-2] if re.search(r"{[ybgrp]}$", c) else ""}{" a" if k == 0 else ""}{" z" if k == len(row_) - 1 else ""}">{t(re.sub(r"{.}$", "", c)) or "&nbsp;"}</i>'
                    for k, c in enumerate(row_)) + (f'<u style="grid-column:span {n - len(row_)}"></u>' if len(row_) < n else "")
            out.append(f'<div class="cells" style="--n:{n}">{body}</div>')
            cells.clear()

    for raw in text.strip("\n").split("\n"):
        line = raw.strip()
        if not line:
            continue
        key, _, rest = line.partition(" ")
        if key != "cells:":
            strips()
        if lanes:
            m = re.match(r"(\d)(>|x)(\d) (.+)", line)
            n = re.match(r"@(\d)(?:-(\d))? (.+)", line)
            r = len(lanes[1]) + 2
            if m:
                a, b = int(m[1]) - 1, int(m[3]) - 1
                lo, hi, back = min(a, b), max(a, b), b < a
                lanes[1].append(f'<div class="msg{" back" if back else ""}{" bad" if m[2] == "x" else ""}" style="grid-row:{r};grid-column:{2*lo+2}/{2*hi+2}"><span>{t(m[4])}</span><i></i></div>')
                continue
            if n:
                a, b = int(n[1]) - 1, int(n[2] or n[1]) - 1
                red = re.search(r"\s*\{([ybgrp])\}$", n[3])
                lanes[1].append(f'<div class="does c-{red[1] if red else "y"}" style="grid-row:{r};grid-column:{2*a+1}/{2*b+3}">{t(n[3][:red.start()] if red else n[3])}</div>')
                continue
            close()
        if key == "v":
            out.append(f'<div class="dn">{arrow("->", t(rest) if rest else "")}</div>')
        elif key == "cols":
            opened.append([len(out), 0, 0])   # vị trí, số ô con, đang ở trong mấy khung
            out.append("")
        elif key == "end":
            at, n, _ = opened.pop()
            out[at] = f'<div class="cols{" four" if n == 4 else ""}">'
            out.append("</div>")
        elif key == "[":
            if opened:
                opened[-1][1] += not opened[-1][2]
                opened[-1][2] += 1
            m = re.search(r"\s*\{([ybgrpn])\}$", rest)
            out.append(f'<div class="grp{" c-" + m[1] if m else ""}"><b class="cap">{t(rest[:m.start()] if m else rest)}</b>')
        elif key == "]":
            if opened:
                opened[-1][2] -= 1
            out.append("</div>")
        elif key == "cells:":
            cells.append([c.strip() for c in rest.split("|")])
        elif key == "bars:":
            rows = [re.match(r"(.+?)=(\d+)(?:\s*\((.*)\))?\s*(?:\{([ybgrp])\})?$", c.strip()) for c in rest.split("|")]
            out.append('<div class="bars">' + "".join(f'<b>{t(m[1])}</b><span><i class="c-{m[4] or "b"}" style="width:{m[2]}%"></i><small>{t(m[3] or "")}</small></span>' for m in rows) + "</div>")
        elif key == "lanes:":
            lanes = ([item(c) for c in rest.split("|")], [])
        elif key == "loop":
            out.append(f'<div class="loop"><span>{t(rest)}</span></div>')
        elif key == "note":
            out.append(f'<p class="stick"><mark>{t(rest)}</mark></p>')
        else:
            if opened and not opened[-1][2]:
                opened[-1][1] += 1
            out.append(row(line))
    close()
    strips()
    return "".join(out)


# ---------- sơ đồ gõ bằng ký tự → nét vẽ tay ----------
CW, LH = 7.8, 19
ARMS = {"─": "EW", "│": "NS", "┌": "ES", "┐": "WS", "└": "NE", "┘": "NW", "├": "NES", "┤": "NWS", "┬": "EWS", "┴": "EWN", "┼": "NESW",
        "═": "EW", "━": "EW", "┃": "NS", "┗": "NE"}
HEADS = {"▶": (1, 0), "◀": (-1, 0), "▼": (0, 1), "▲": (0, -1)}
BLOCKS = {"▂": .25, "▃": .4, "▇": .85, "█": 1, "▓": 1, "▒": 1, "░": 1}
WIDE = {**dict.fromkeys("iljtfrI.,:;'|!()[] ", .33), **dict.fromkeys("mwMW@%—", .9), **dict.fromkeys("ABCDEFGHKNOPQRSTUVXYZ", .68)}
est = lambda s: sum(WIDE.get(c, .57) for c in s) * 13


def squeeze(rows):
    """Bỏ cột thừa: cột mà dòng nào cũng chỉ là khoảng trắng hoặc nét ngang kéo dài."""
    w = max(map(len, rows))
    rows = [r.ljust(w) for r in rows]
    same = lambda j: all(r[j] == r[j - 1] == r[j - 2] and r[j] in " ─═━" for r in rows)
    keep = [j for j in range(w) if j < 2 or not same(j)]
    return ["".join(r[j] for j in keep).rstrip() for r in rows]


def board(text):
    rows = text.replace("\ufe0f", "").rstrip("\n").split("\n")
    rows = squeeze(rows)
    while rows and not rows[0]:
        rows.pop(0)
    pad = min((len(r) - len(r.lstrip()) for r in rows if r.strip()), default=0)
    rows = [r[pad:] for r in rows]
    H, W = len(rows), max(map(len, rows))
    at = lambda y, x: rows[y][x] if 0 <= y < H and 0 <= x < len(rows[y]) else " "
    rnd = random.Random(zlib.crc32(text.encode()))
    j = lambda a=.9: rnd.uniform(-a, a)
    X, Y = lambda x: x * CW + 12, lambda y: y * LH + 12
    cx, cy = lambda x: X(x) + CW / 2, lambda y: Y(y) + LH / 2
    fills, lines, texts, heads = [], [], [], []

    # hộp kín không chứa hộp con thì tô bút dạ
    boxes = []
    for y in range(H):
        for x, c in enumerate(rows[y]):
            if c != "┌":
                continue
            r = x + 1
            while at(y, r) not in "┐ " and (at(y, r) in "─┬┴┼" or at(y, r) not in "│└┘├┤▶◀"):
                r += 1
            if at(y, r) != "┐":
                continue
            b = y + 1
            while at(b, x) in "│├┤┼▶◀" and at(b, r) in "│├┤┼▶◀─┬":
                b += 1
            if at(b, x) in "└├" and at(b, r) in "┘┤":
                boxes.append((x, y, r, b))
    for n, (x, y, r, b) in enumerate(boxes):
        if not any(o is not None and o != (x, y, r, b) and x <= o[0] and y <= o[1] and o[2] <= r and o[3] <= b for o in boxes):
            fills.append(f'<path class="f{n % 4}" d="M{cx(x)+j():.1f} {cy(y)+j():.1f}L{cx(r)+j():.1f} {cy(y)+j():.1f}L{cx(r)+j():.1f} {cy(b)+j():.1f}L{cx(x)+j():.1f} {cy(b)+j():.1f}z"/>')

    def stroke(x1, y1, x2, y2, heavy=False):
        mx, my, far = (x1 + x2) / 2, (y1 + y2) / 2, min(2.2, (abs(x2 - x1) + abs(y2 - y1)) / 45)
        lines.append(f'<path{" class=hv" if heavy else ""} d="M{x1+j(.5):.1f} {y1+j(.5):.1f}Q{mx+j(far):.1f} {my+j(far):.1f} {x2+j(.5):.1f} {y2+j(.5):.1f}"/>')

    arm = lambda y, x, d: d in ARMS.get(at(y, x), "")
    head = lambda y, x, axis: HEADS.get(at(y, x), (0, 0))[axis] != 0
    for y in range(H):                                   # nét ngang
        x = 0
        while x < W:
            if not (arm(y, x, "E") or arm(y, x, "W") or head(y, x, 0) and (arm(y, x + 1, "W") or arm(y, x - 1, "E"))):
                x += 1
                continue
            s = x
            while x + 1 < W and (arm(y, x, "E") or head(y, x, 0)) and (arm(y, x + 1, "W") or head(y, x + 1, 0)):
                x += 1
            left = cx(s) if not arm(y, s, "W") else X(s)
            right = cx(x) if not arm(y, x, "E") else X(x + 1)
            if right - left > 1:
                stroke(left, cy(y), right, cy(y), at(y, s) in "═━")
            x += 1
    for x in range(W):                                   # nét dọc
        y = 0
        while y < H:
            if not (arm(y, x, "S") or arm(y, x, "N") or head(y, x, 1) and (arm(y - 1, x, "S") or arm(y + 1, x, "N"))):
                y += 1
                continue
            s = y
            while y + 1 < H and (arm(y, x, "S") or head(y, x, 1)) and (arm(y + 1, x, "N") or head(y + 1, x, 1)):
                y += 1
            top = cy(s) if not arm(s, x, "N") else Y(s)
            low = cy(y) if not arm(y, x, "S") else Y(y + 1)
            if low - top > 1:
                stroke(cx(x), top, cx(x), low, at(s, x) == "┃")
            y += 1
    for y, r in enumerate(rows):
        for x, c in enumerate(r):
            if c in HEADS:
                dx, dy = HEADS[c]
                tx, ty = cx(x) + dx * 4, cy(y) + dy * 6
                if dy and not arm(y - dy, x, "S" if dy > 0 else "N"):   # mũi tên đứng một mình: thêm thân ngắn
                    stroke(cx(x), cy(y) - dy * 8, cx(x), cy(y))
                heads.append(f'<path class="hd" d="M{tx-dx*8-dy*4.5:.1f} {ty-dy*8-dx*4.5:.1f}L{tx:.1f} {ty:.1f}L{tx-dx*8+dy*4.5:.1f} {ty-dy*8+dx*4.5:.1f}z"/>')
            elif c in "╱╲":
                a, b = (Y(y + 1), Y(y)) if c == "╱" else (Y(y), Y(y + 1))
                stroke(X(x), a, X(x + 1), b)
            elif c in BLOCKS:
                h = LH * BLOCKS[c] - 1
                fills.append(f'<rect class="{"bk" if c in "█▇▂▃" else "bl"}" x="{X(x):.1f}" y="{Y(y+1)-h:.1f}" width="{CW+.3:.1f}" height="{h:.1f}"/>')
        shape = set(ARMS) | set(HEADS) | set(BLOCKS) | set("╱╲")
        words = "".join(" " if c in shape else c for c in r)
        for m in re.finditer(r"(?<![\w\])])\[([^\[\]]*)\]", words):   # [a b c] → một ô vẽ tay
            x1, x2, y1, y2 = X(m.start()) + 2, X(m.end()) - 2, Y(y) + 1.5, Y(y + 1) - 1.5
            fills.append(f'<path class="cell" d="M{x1+j(.5):.1f} {y1+j(.5):.1f}L{x2+j(.5):.1f} {y1+j(.5):.1f}L{x2+j(.5):.1f} {y2+j(.5):.1f}L{x1+j(.5):.1f} {y2+j(.5):.1f}z"/>')
            words = words[:m.start()] + " " + m[1] + " " + words[m.end():]
        for m in re.finditer(r"\S+(?: \S+)*", words):
            run = m[0]
            loose = [run] if max(map(len, run.split(" "))) > 2 or " " not in run else run.split(" ")
            x = m.start()
            for s in loose:
                room = len(s) * CW
                fit = f' textLength="{room:.0f}" lengthAdjust="spacingAndGlyphs"' if est(s) > room + 2 else ""
                color = ' class="ok"' if s[0] in "✔✓✅" else ' class="no"' if s[0] in "✖✘❌⚠" else ""
                tx, mid = (X(x) + 1, "") if len(s) > 2 else (X(x) + room / 2, ' text-anchor="middle"')
                texts.append(f'<text x="{tx:.1f}" y="{Y(y)+LH*.71:.1f}"{mid}{fit}{color}>{esc(s)}</text>')
                x += len(s) + 1
    w, h = W * CW + 24, H * LH + 24
    return (f'<div class="board" tabindex="0" role="group"><svg viewBox="0 0 {w:.0f} {h:.0f}" style="width:{w/16:.2f}rem;min-width:{w/19.5:.2f}rem">'
            f'<g class="fl">{"".join(fills)}</g><g class="ln">{"".join(lines)}{"".join(heads)}</g><g class="tx">{"".join(texts)}</g></svg></div>\n')
