"use strict";
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const store = {
  get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* trình duyệt chặn lưu: vẫn đọc được */ } },
};

const T = {
  vi: {
    done: "Đánh dấu đã học", undo: "Đã học. Bấm để bỏ đánh dấu", resume: "Đọc tiếp: ", learned: (n, m) => `. Bạn đã học ${n}/${m} chương.`,
    copy: "Chép", copied: "Đã chép", copyFail: "Không chép được", hash: "Link tới mục này",
    noIndex: "Không tải được dữ liệu tìm kiếm. Tải lại trang rồi thử lại.", noHit: "Không có mục nào khớp. Thử từ ngắn hơn hoặc tên tiếng Anh.",
    left: n => `Còn ${n} thẻ cần ôn hôm nay`, none: "Hết thẻ cần ôn hôm nay", later: "Chọn phần khác ở trên, hoặc quay lại vào ngày mai.",
    show: "Hiện đáp án", yes: "Nhớ rồi", no: "Chưa nhớ",
  },
  en: {
    done: "Mark as learned", undo: "Learned. Click to undo", resume: "Continue reading: ", learned: (n, m) => `. You have learned ${n} of ${m} chapters.`,
    copy: "Copy", copied: "Copied", copyFail: "Could not copy", hash: "Link to this section",
    noIndex: "The search data did not load. Reload the page and try again.", noHit: "Nothing matches. Try a shorter word.",
    left: n => `${n} ${n === 1 ? "card" : "cards"} to review today`, none: "No more cards today", later: "Choose another part above, or come back tomorrow.",
    show: "Show answer", yes: "I remember", no: "Not yet",
  },
}[document.documentElement.lang];

// ---------- đổi ngôn ngữ: giữ nguyên mục đang đọc ----------
$(".lang").onclick = e => { e.currentTarget.hash = $(".toc a.here")?.hash || location.hash; };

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
const done = new Set(store.get("done", []));
const paintDone = () => $$("a[data-ch]").forEach(a => a.classList.toggle("is-done", done.has(a.dataset.ch)));
const button = $("button.done");
if (button) {
  const paint = () => {
    const on = done.has(button.dataset.ch);
    button.setAttribute("aria-pressed", on);
    button.textContent = on ? T.undo : T.done;
  };
  button.onclick = () => {
    const id = button.dataset.ch;
    done.has(id) ? done.delete(id) : done.add(id);
    store.set("done", [...done]);
    paint(); paintDone();
  };
  paint();
  store.set("last", button.dataset.ch);   // số chương, dùng chung cho hai ngôn ngữ
}
paintDone();
const resume = $(".resume"), all = $$(".part a[data-ch]"), last = all.find(a => a.dataset.ch === store.get("last"));
if (resume && last) {
  const a = Object.assign(document.createElement("a"), { href: last.href, textContent: $("b", last).lastChild.textContent });
  resume.append(T.resume, a, T.learned(done.size, all.length));
  resume.hidden = false;
}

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
const tocLinks = new Map($$(".toc a").map(a => [a.hash.slice(1), a]));
if (tocLinks.size) {
  const heads = $$(".body h3[id]");
  const mark = () => {
    const now = heads.findLast(h => h.getBoundingClientRect().top < 140);
    tocLinks.forEach((a, id) => a.classList.toggle("here", id === now?.id));
  };
  let busy = false;
  addEventListener("scroll", () => { if (!busy) { busy = true; requestAnimationFrame(() => { mark(); busy = false; }); } }, { passive: true });
  mark();
}

// ---------- tìm kiếm không dấu ----------
// Bỏ dấu từng ký tự để độ dài không đổi, nhờ vậy tô sáng đúng chỗ trong bản có dấu.
const fold = s => [...s.normalize("NFC")].map(c => c === "đ" || c === "Đ" ? "d" : (c.normalize("NFD")[0].toLowerCase()[0] ?? c)).join("");
const q = $("#q"), hits = $("#hits");
let index, active = -1;
const loadIndex = () => index ??= new Promise((ok, fail) => {
  const s = Object.assign(document.createElement("script"), { src: "search.js", onload: ok, onerror: fail });
  document.head.append(s);
}).then(() => INDEX.map(([u, t, c, x]) => ({ u, c, t: [...t.normalize("NFC")], x: [...x.normalize("NFC")], ft: fold(t), fx: fold(x) })));

function marked(chars, folded, terms) {
  const whole = folded.indexOf(terms.join(" ")), at = terms.map(t => folded.indexOf(t)).filter(i => i >= 0);
  const from = Math.max(0, (whole >= 0 ? whole : at.length ? Math.min(...at) : 0) - 40);
  const on = new Set();
  for (const t of terms) for (let i = folded.indexOf(t, from); i >= 0 && i < from + 160; i = folded.indexOf(t, i + t.length)) for (let k = 0; k < t.length; k++) on.add(i + k);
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
  const found = rows.filter(r => terms.every(t => r.ft.includes(t) || r.fx.includes(t))).map(r => [
    (r.ft.includes(phrase) ? 50 : 0) + (r.fx.includes(phrase) ? 12 : 0)
    + terms.reduce((n, t) => n + (r.ft.includes(t) ? 10 : 0) + Math.min(4, r.fx.split(t).length - 1), 0) + (r.c ? 0 : 3), r,
  ]).sort((a, b) => b[0] - a[0]).slice(0, 12);
  show(found.length ? found.map(([, r]) => {
    const a = Object.assign(document.createElement("a"), { href: r.u, tabIndex: -1 });
    a.append(marked(r.t, r.ft, terms));
    const s = document.createElement("small");
    s.append(marked(r.x, r.fx, terms));
    a.append(s);
    return a;
  }) : [note(T.noHit)]);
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
