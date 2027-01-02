"use strict";
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const own = {
  get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* trình duyệt chặn lưu: vẫn đọc được */ } },
};
// Chạy bằng app.py trên máy thì có window.SHARED: tiến độ nằm trong một file, mọi trình duyệt và tài khoản dùng chung.
// Chỉ gửi phần vừa đổi, để tab ở tài khoản khác không bị ghi đè.
const shared = window.SHARED;
let sent = Promise.resolve();
const send = async body => {
  for (;;) {
    try {
      const r = await fetch("/progress", { method: "POST", body, keepalive: body.length < 6e4 });
      if (r.ok) { const { rev } = await r.json(); if (rev === shared.rev + 1) shared.rev = rev; return; }
      if (r.status < 500) return;
    } catch { /* máy chủ đang tắt: chờ rồi gửi lại */ }
    await new Promise(ok => setTimeout(ok, 2000));
  }
};
const store = !shared ? own : {
  get: (k, d) => { const v = structuredClone(shared[k]) ?? d; return k === "done" && shared[k] ? Object.keys(v) : v; },
  set: (k, v) => {
    const now = k === "done" ? Object.fromEntries(v.map(x => [x, true])) : structuredClone(v), old = shared[k] ?? {};
    let patch = now;
    if (k !== "last") {
      const changed = Object.keys({ ...old, ...now }).filter(x => JSON.stringify(old[x]) !== JSON.stringify(now[x]));
      if (!changed.length) return;
      patch = Object.fromEntries(changed.map(x => [x, now[x] ?? null]));
    } else if (now === shared.last) return;
    shared[k] = now;
    const body = JSON.stringify({ [k]: patch });
    sent = sent.then(() => send(body));
  },
};
if (shared) {
  // quay lại tab này mà tài khoản khác đã học thêm thì tải lại cho khớp
  const fresh = async () => {
    await sent;
    try { if ((await (await fetch("/progress")).json()).rev !== shared.rev) location.reload(); } catch { /* máy chủ đang tắt */ }
  };
  addEventListener("focus", fresh);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) fresh(); });
}
// Chuyển dấu đã học từ trang trên mạng về máy: mở trang đó với #to-laptop, trang gửi tiến độ qua phần sau dấu #.
if (!shared && location.hash === "#to-laptop") {
  const marks = { done: own.get("done", []), read: own.get("read", {}), cards: own.get("cards", {}) };
  location.replace("http://localhost:8420/en/#marks=" + encodeURIComponent(JSON.stringify(marks)));
}
if (shared && location.hash.startsWith("#marks=")) {
  let m = {};
  try { m = JSON.parse(decodeURIComponent(location.hash.slice(7))) ?? {}; } catch { /* link hỏng: bỏ qua */ }
  history.replaceState(null, "", location.pathname);
  const list = Array.isArray(m.done) ? m.done : [], n = Object.keys(m.read ?? {}).length;
  if ((list.length || n) && confirm(document.documentElement.lang === "vi" ? `Thêm ${list.length} chương đã học và ${n} chương đang đọc từ tài khoản này?` : `Add ${list.length} learned and ${n} started chapters from this account?`)) {
    store.set("done", [...new Set([...store.get("done", []), ...list])]);
    store.set("read", { ...store.get("read", {}), ...m.read });
    store.set("cards", { ...m.cards, ...store.get("cards", {}) });
    sent.then(() => location.reload());
  }
}

const T = {
  vi: {
    hide: "Che câu trả lời", unhide: "Hiện câu trả lời", peek: "Bấm để xem", done: "Đánh dấu đã học", undo: "Đã học. Bấm để học lại từ đầu", bar: "Đã đọc chương này", full: "Đã học xong", resume: "Đọc tiếp: ", learned: (n, m) => `. Bạn đã học ${n}/${m} chương.`,
    copy: "Chép", copied: "Đã chép", copyFail: "Không chép được", hash: "Link tới mục này",
    noIndex: "Không tải được dữ liệu tìm kiếm. Tải lại trang rồi thử lại.", topic: n => `Chủ đề: xem cả ${n} mục`, noHit: "Không có mục nào khớp. Thử từ ngắn hơn hoặc tên tiếng Anh.",
    left: n => `Còn ${n} thẻ cần ôn hôm nay`, none: "Hết thẻ cần ôn hôm nay", later: "Chọn phần khác ở trên, hoặc quay lại vào ngày mai.",
    show: "Hiện đáp án", yes: "Nhớ rồi", no: "Chưa nhớ",
  },
  en: {
    hide: "Hide the answers", unhide: "Show the answers", peek: "Click to check", done: "Mark as learned", undo: "Learned. Click to start again", bar: "Read in this chapter", full: "Learned", resume: "Continue reading: ", learned: (n, m) => `. You have learned ${n} of ${m} chapters.`,
    copy: "Copy", copied: "Copied", copyFail: "Could not copy", hash: "Link to this section",
    noIndex: "The search data did not load. Reload the page and try again.", topic: n => `Topic: see all ${n} ${n === 1 ? "entry" : "entries"}`, noHit: "Nothing matches. Try a shorter word.",
    left: n => `${n} ${n === 1 ? "card" : "cards"} to review today`, none: "No more cards today", later: "Choose another part above, or come back tomorrow.",
    show: "Show answer", yes: "I remember", no: "Not yet",
  },
}[document.documentElement.lang];

// ---------- đổi ngôn ngữ: giữ nguyên mục đang đọc ----------
// Chưa tự cuộn thì giữ đúng mục lúc mới tới; đã cuộn thì tính lại ngay lúc bấm, vì máy chậm có thể chưa kịp cập nhật mục lục.
let arrived = location.hash;
const moved = () => { arrived = ""; };
for (const type of ["wheel", "touchmove"]) addEventListener(type, moved, { passive: true });
addEventListener("keydown", e => { if (/^(Arrow|Page|Home|End| )/.test(e.key) && !e.target.closest("input, select, textarea")) moved(); });
addEventListener("mousedown", e => { if (e.target === document.documentElement) moved(); });   // kéo thanh cuộn
addEventListener("hashchange", () => { arrived = location.hash; });
let markHere = () => {};
$(".lang").onclick = e => { markHere(); e.currentTarget.hash = arrived || $(".toc a.here")?.hash || location.hash; };

// ---------- nền sáng / tối, mục lục ----------
$(".theme").onclick = () => {
  const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = t;
  try { localStorage.theme = t; } catch { /* bỏ qua */ }
};
const menu = $(".menu");
const setMenu = open => { document.body.classList.toggle("nav-open", open); menu.setAttribute("aria-expanded", open); };
menu.onclick = () => setMenu(!document.body.classList.contains("nav-open"));
$("#nav [aria-current]")?.scrollIntoView({ block: "center" });

// ---------- tiến độ học ----------
const tocLinks = new Map($$(".toc ol a").map(a => [a.hash.slice(1), a]));
// read = { số chương: { u: [mục đã đọc], p: phần trăm } }. Mã mục giống nhau ở hai ngôn ngữ nên tiến độ dùng chung.
const done = new Set(store.get("done", [])), read = store.get("read", {});
const paintDone = () => $$("a[data-ch]").forEach(a => {
  const on = done.has(a.dataset.ch), p = read[a.dataset.ch]?.p;
  a.classList.toggle("is-done", on);
  if (!on && p) a.dataset.p = p + "%"; else delete a.dataset.p;
});
const button = $("button.done");
if (button) {
  const paint = () => {
    const on = done.has(button.dataset.ch);
    button.setAttribute("aria-pressed", on);
    button.textContent = on ? T.undo : T.done;
  };
  button.onclick = () => {
    const id = button.dataset.ch;
    if (done.has(id)) { done.delete(id); restart(); jump(); scrollTo({ top: 0 }); } else done.add(id);   // học lại thì quay về đầu chương
    store.set("done", [...done]);
    paint(); paintDone(); paintBar();
  };

  // Thanh tiến độ: một mục được tính khi bạn cuộn qua hết mục đó. Nhảy bằng link hay phím End thì phần bị bỏ qua không tính.
  const id = button.dataset.ch, heads = $$(".body h3[id]"), seen = new Set(read[id]?.u), part = {};
  const names = ["top", ...heads.map((h, i) => /^m\d/.test(h.id) ? h.id : "s" + i), "end"];
  const bar = Object.assign(document.createElement("div"), { className: "progress", role: "progressbar", ariaLabel: T.bar, ariaValueMin: 0, ariaValueMax: 100 });
  const fill = document.createElement("i"), text = document.createElement("span");
  bar.append(fill, text);
  $(".top").append(bar);
  const edges = () => {
    const y = el => el.getBoundingClientRect();
    return [y($("article")).top, ...heads.map(h => y(h).top), y($(".body")).bottom, y($(".finish")).bottom];
  };
  // jumping: đang nhảy tới chỗ khác (link #mục, phím End, tải lại trang), đoạn lướt qua không tính là đã đọc
  let jumping = !!location.hash || performance.getEntriesByType("navigation")[0]?.type !== "navigate";
  let before = innerHeight;   // mép dưới màn hình ở lần đo trước, tính từ đầu trang
  const restart = () => { before = scrollY + innerHeight; seen.clear(); for (const k in part) delete part[k]; delete read[id]; store.set("read", read); };
  const paintBar = () => {
    const e = edges(), size = names.map((_, i) => Math.max(1, e[i + 1] - e[i])), total = size.reduce((a, b) => a + b);
    const got = size.reduce((n, s, i) => n + s * (seen.has(names[i]) ? 1 : part[names[i]] ?? 0), 0);
    const p = done.has(id) ? 100 : Math.min(99, Math.floor(got / total * 100));
    fill.style.width = p + "%";
    text.textContent = p === 100 ? "100% " + T.full : p + "%";
    bar.ariaValueNow = p;
    bar.classList.toggle("full", p === 100);
    tocLinks.forEach((a, h) => a.classList.toggle("read", done.has(id) || seen.has(names[heads.findIndex(x => x.id === h) + 1])));
    return p;
  };
  const measure = () => {
    const e = edges(), low = innerHeight, now = scrollY + low, n = seen.size;
    if (jumping) return;
    const from = Math.min(before, now) - scrollY;
    names.forEach((name, i) => {
      if (seen.has(name) || e[i] > low) return;
      const end = e[i + 1];
      if (end <= low + 2 && end >= from - low) seen.add(name);
      else if (end > low) part[name] = Math.max(part[name] ?? 0, (low - e[i]) / (end - e[i]));
    });
    before = now;
    if (!done.has(id) && names.every(x => seen.has(x))) { done.add(id); store.set("done", [...done]); paint(); }
    const p = paintBar();
    if (seen.size !== n || seen.size && read[id]?.p !== p) { read[id] = { u: [...seen], p }; store.set("read", read); paintDone(); }
  };
  paint();
  let wait = false;
  const later = () => { if (!wait) { wait = true; requestAnimationFrame(() => { wait = false; measure(); }); } };
  addEventListener("scroll", later, { passive: true });
  addEventListener("resize", later);
  let landing;
  const land = () => { clearTimeout(landing); landing = setTimeout(() => { before = scrollY + innerHeight; jumping = false; measure(); }, 150); };
  const jump = () => { jumping = true; land(); };
  addEventListener("scroll", () => { if (jumping) land(); }, { passive: true });   // chờ tới khi đứng yên
  addEventListener("click", e => { if (e.target.closest?.('a[href*="#"]')) jump(); }, true);
  addEventListener("popstate", jump);
  addEventListener("keydown", e => {
    if ((e.key === "End" || e.metaKey && e.key === "ArrowDown") && !e.target.closest("input, select, textarea")) jump();
  });
  addEventListener("load", () => jumping ? land() : later());   // phông chữ đã tải xong, vị trí đã ổn định
  store.set("last", button.dataset.ch);   // số chương, dùng chung cho hai ngôn ngữ
}
paintDone();
const resume = $(".resume"), all = $$(".part a[data-ch]"), last = all.find(a => a.dataset.ch === store.get("last"));
if (resume && last) {
  const a = Object.assign(document.createElement("a"), { href: last.href, textContent: $("b", last).lastChild.textContent });
  resume.append(T.resume, a, T.learned(done.size, all.length));
  resume.hidden = false;
}

// ---------- kịch bản phỏng vấn: che câu trả lời, bấm từng dòng để kiểm tra ----------
$$(".script").forEach(box => {
  const b = $(".hide", box), rows = $$("li", box);
  const set = (li, hidden) => {
    li.classList.toggle("covered", hidden);
    const s = $("span", li);
    if (hidden) { s.tabIndex = 0; s.role = "button"; s.ariaLabel = T.peek; } else { s.removeAttribute("tabindex"); s.removeAttribute("role"); s.removeAttribute("aria-label"); }
  };
  b.onclick = () => {
    const on = b.getAttribute("aria-pressed") !== "true";
    b.setAttribute("aria-pressed", on);
    b.textContent = on ? T.unhide : T.hide;
    rows.forEach(li => set(li, on));
  };
  const peek = e => { const li = e.target.closest("li.covered"); if (li && (e.type === "click" || e.key === "Enter" || e.key === " ")) { e.preventDefault(); set(li, false); } };
  box.addEventListener("click", peek);
  box.addEventListener("keydown", peek);
});

// ---------- chép code, link tới mục, mục đang đọc ----------
$$(".code").forEach(box => {
  const b = Object.assign(document.createElement("button"), { className: "copy", type: "button", textContent: T.copy });
  b.onclick = () => navigator.clipboard.writeText($("pre", box).textContent)
    .then(() => T.copied, () => T.copyFail).then(t => { b.textContent = t; setTimeout(() => b.textContent = T.copy, 1500); });
  box.append(b);
});
$$(".body h3[id]").forEach(h => {
  const a = Object.assign(document.createElement("a"), { className: "hash", href: "#" + h.id, textContent: "#" });
  a.setAttribute("aria-label", T.hash);
  h.append(a);
});
if (tocLinks.size) {
  const heads = $$(".body h3[id]");
  const mark = () => {
    const now = heads.findLast(h => h.getBoundingClientRect().top < 140);
    tocLinks.forEach((a, id) => a.classList.toggle("here", id === now?.id));
  };
  let busy = false;
  addEventListener("scroll", () => { if (!busy) { busy = true; requestAnimationFrame(() => { mark(); busy = false; }); } }, { passive: true });
  mark();
  markHere = mark;
}

// ---------- tìm kiếm không dấu ----------
// Bỏ dấu từng ký tự để độ dài không đổi, nhờ vậy tô sáng đúng chỗ trong bản có dấu.
const fold = s => [...s.normalize("NFC")].map(c => c === "đ" || c === "Đ" ? "d" : (c.normalize("NFD")[0].toLowerCase()[0] ?? c)).join("");
const q = $("#q"), hits = $("#hits");
let index, topics, active = -1;
// Từ ngắn chỉ khớp ở đầu từ: "oom" không được tìm ra "room". Từ dài hơn khớp cả giữa từ: "map" trong "hashmap".
const esc = t => t.replace(/[^a-z0-9\s]/g, "\\$&");
const finder = t => {
  const edge = /^[a-z0-9]/.test(t) ? "(?<![a-z0-9])" : "", tail = /[a-z0-9]$/.test(t) ? "(?:e?s)?(?![a-z0-9])" : "";
  return { t, whole: new RegExp(edge + esc(t) + tail, "g"), start: new RegExp(edge + esc(t), "g"), any: new RegExp(t.length > 3 ? esc(t) : edge + esc(t), "g") };
};
const count = (s, re) => s.match(re)?.length ?? 0;
const near = (s, f) => count(s, f.whole) ? 3 : count(s, f.start) ? 2 : count(s, f.any) ? 1 : 0;   // nguyên từ, đầu từ, giữa từ
const loadIndex = () => index ??= new Promise((ok, fail) => {
  const s = Object.assign(document.createElement("script"), { src: "search.js", onload: ok, onerror: fail });
  document.head.append(s);
}).then(() => { topics = TOPICS.map(([u, t, k, s]) => ({ u, t, k, s })); }).then(() => INDEX.map(([u, t, c, x]) => ({ u, c, t: [...t.normalize("NFC")], x: [...x.normalize("NFC")], ft: fold(t), fx: fold(x) })));

function marked(chars, folded, words) {
  const all = words.map(f => [f, [...folded.matchAll(f.any)].map(m => m.index)]);
  const phrase = folded.indexOf(words.map(f => f.t).join(" ")), first = all.flatMap(([, a]) => a.slice(0, 1));
  const from = Math.max(0, (words.length > 1 && phrase >= 0 ? phrase : first.length ? Math.min(...first) : 0) - 40);
  const on = new Set();
  for (const [f, a] of all) for (const i of a) if (i >= from && i < from + 160) for (let k = 0; k < f.t.length; k++) on.add(i + k);
  const out = document.createDocumentFragment();
  if (from) out.append("…");
  let run = "", lit = false;
  const flush = () => { if (run) out.append(lit ? Object.assign(document.createElement("mark"), { textContent: run }) : run); run = ""; };
  chars.slice(from, from + 160).forEach((c, i) => { if (on.has(from + i) !== lit) { flush(); lit = !lit; } run += c; });
  flush();
  return out;
}
async function search() {
  const phrase = fold(q.value.trim()), terms = phrase.split(/\s+/).filter(Boolean);
  if (!terms.length) return close();
  let rows;
  try { rows = await loadIndex(); } catch { index = null; return show([note(T.noIndex)]); }
  if (phrase !== fold(q.value.trim())) return;   // người dùng đã gõ tiếp
  const words = terms.map(finder), full = finder(phrase);
  // chủ đề: gõ đúng tên hoặc tên gọi khác thì đứng đầu, và các mục của nó được đẩy lên
  const same = k => k === phrase || k === phrase + "s" || k + "s" === phrase;
  const rank = o => Math.max(...o.k.map((k, i) => same(k) ? (i < 2 ? 9 : 8) : count(k, full.start) ? (i < 2 ? 4 : 3) : 0))
    || (terms.length > 1 && words.every(f => o.k.some(k => count(k, f.start))) ? 2 : 0);
  const themes = topics.map(o => [rank(o), o]).filter(([n]) => n).sort((a, b) => b[0] - a[0]);
  const exact = themes.filter(([n]) => n >= 8), push = new Map();
  for (const [n, o] of exact) o.s.forEach((u, i) => push.set(u, Math.max(push.get(u) ?? 0, (n === 9 ? 70 : 60) - 6 * i)));
  const found = rows.map(r => {
    if (!words.every(f => near(r.ft, f) || near(r.fx, f)) && !push.has(r.u)) return [0, r];
    return [(push.get(r.u) ?? 0) + near(r.ft, full) * 15 + (terms.length > 1 ? near(r.fx, full) * 4 : 0)
      + words.reduce((n, f) => n + near(r.ft, f) * 5 + near(r.fx, f) + Math.min(5, count(r.fx, f.whole)), 0) + (r.c ? 0 : 3), r];
  }).filter(([n]) => n).sort((a, b) => b[0] - a[0]).slice(0, 12);
  const items = (exact.length ? exact : themes).slice(0, 3).map(([, o]) => {
    const a = Object.assign(document.createElement("a"), { href: o.u, tabIndex: -1, className: "theme-hit" });
    a.append(o.t, Object.assign(document.createElement("small"), { textContent: T.topic(o.s.length) }));
    return a;
  }).concat(found.map(([, r]) => {
    const a = Object.assign(document.createElement("a"), { href: r.u, tabIndex: -1 });
    a.append(marked(r.t, r.ft, words));
    const s = document.createElement("small");
    if (r.c) s.append(Object.assign(document.createElement("i"), { textContent: r.c }));
    s.append(marked(r.x, r.fx, words));
    a.append(s);
    return a;
  }));
  show(items.length ? items : [note(T.noHit)]);
}
const note = t => Object.assign(document.createElement("p"), { textContent: t });
function show(items) {
  hits.replaceChildren(...items.map((el, i) => {
    const li = document.createElement("li");
    li.role = "option"; li.id = "hit" + i; li.append(el);
    return li;
  }));
  hits.hidden = false; q.setAttribute("aria-expanded", true);
  select($("a", hits) ? 0 : -1);
}
function close() { hits.hidden = true; q.setAttribute("aria-expanded", false); q.removeAttribute("aria-activedescendant"); }
function select(i) {
  const all = $$("#hits li");
  active = i;
  all.forEach((li, k) => li.setAttribute("aria-selected", k === i));
  if (i >= 0) { q.setAttribute("aria-activedescendant", "hit" + i); all[i].scrollIntoView({ block: "nearest" }); }
}
q.onfocus = () => { loadIndex().catch(() => { index = null; }); if (q.value) search(); };
q.oninput = search;
q.onkeydown = e => {
  const n = $$("#hits a").length;
  if (e.key === "Escape") { close(); q.blur(); }
  else if (!hits.hidden && n && (e.key === "ArrowDown" || e.key === "ArrowUp")) { e.preventDefault(); select((active + (e.key === "ArrowDown" ? 1 : n - 1)) % n); }
  else if (e.key === "Enter" && !hits.hidden && active >= 0) { location.href = $$("#hits a")[active].href; close(); }
};
document.addEventListener("click", e => { if (!e.target.closest(".search") || e.target.closest("#hits a")) close(); });
document.addEventListener("keydown", e => {
  if (e.key === "/" && !e.target.closest("input, select, textarea")) { e.preventDefault(); setMenu(false); q.focus(); }
  if (e.key === "Escape") setMenu(false);
});

// ---------- trang chủ đề: lọc theo tên, mở đúng chủ đề khi vào bằng link ----------
const tq = $("#tq");
if (tq) {
  const all = $$(".topics details");
  // mỗi chủ đề: đã đọc bao nhiêu mục, đủ hết thì đánh dấu xong
  for (const d of all) {
    const links = $$("li a", d), got = links.filter(a => {
      const on = done.has(a.dataset.c) || !!a.dataset.u && !!read[a.dataset.c]?.u.includes(a.dataset.u);
      a.classList.toggle("read", on);
      return on;
    }).length;
    d.classList.toggle("is-done", got === links.length);
    $(".got", d).textContent = got ? `${got}/${links.length}` : links.length;
    d.style.setProperty("--got", got / links.length * 100 + "%");
  }
  tq.oninput = () => {
    const words = fold(tq.value.trim()).split(/\s+/).filter(Boolean).map(finder);
    const keep = all.filter(d => words.every(f => d.dataset.words.split("|").some(k => near(k, f) > 1)));
    all.forEach(d => { d.hidden = !keep.includes(d); d.open = words.length > 0 && keep.length <= 4 && keep.includes(d); });
    $$(".topics section").forEach(s => { s.hidden = !$("details:not([hidden])", s); });
    $("#tnone").hidden = keep.length > 0;
  };
  const openHash = () => {
    const d = all.find(d => d.id === location.hash.slice(1));
    if (!d) return;
    if (d.hidden) { tq.value = ""; tq.oninput(); }
    d.open = true;
    d.scrollIntoView({ block: "start" });
  };
  addEventListener("hashchange", openHash);
  openHash();
}

// ---------- thẻ ôn tập: nhớ thì giãn ra, quên thì về đầu ----------
const box = $("#card");
if (box) {
  const DAY = 864e5, WAIT = [0, 1, 3, 7, 21, 60];
  const state = store.get("cards", {}), pick = $("#part");
  const due = () => CARDS.filter(c => (!pick.value || c.p === pick.value) && (state[c.id]?.at ?? 0) <= Date.now());
  const el = (tag, props = {}, ...kids) => { const x = Object.assign(document.createElement(tag), props); x.append(...kids); return x; };
  let card;
  const next = () => {
    const list = due();
    $("#count").textContent = list.length ? T.left(list.length) : "";
    // thẻ đã từng học ưu tiên trước, sau đó tới thẻ mới theo thứ tự chương
    card = list.sort((a, b) => (state[a.id]?.at ?? Infinity) - (state[b.id]?.at ?? Infinity))[0];
    if (!card) return box.replaceChildren(el("h2", { textContent: T.none }), el("p", { textContent: T.later }));
    const open = el("button", { textContent: T.show, onclick: reveal });
    box.replaceChildren(el("p", { className: "from" }, el("a", { href: card.u, textContent: card.t })),
      el("h2", { innerHTML: card.q }), el("div", { className: "row" }, open));
  };
  const reveal = () => {
    const grade = ok => () => {
      const n = ok ? Math.min((state[card.id]?.n ?? 0) + 1, WAIT.length - 1) : 0;
      state[card.id] = { n, at: Date.now() + (ok ? WAIT[n] * DAY : 6e4) };   // quên: một phút sau hỏi lại
      store.set("cards", state);
      next(); $("button", box)?.focus();
    };
    const yes = el("button", { textContent: T.yes, onclick: grade(true) });
    $(".row", box).replaceWith(el("p", { className: "answer", innerHTML: card.a }),
      el("div", { className: "row" }, yes, el("button", { className: "quiet", textContent: T.no, onclick: grade(false) })));
    yes.focus();
  };
  pick.onchange = next;
  next();
}
