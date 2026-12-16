const $ = id => document.getElementById(id);
const chat = $("chat"), composer = $("composer"), input = $("answer"), sendBtn = $("send"), skipBtn = $("skip");
const finePointer = matchMedia("(pointer: fine)").matches;
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
let sessionId = null, mode = "hidden", totalQ = 0;

const GLYPHS = { dbms: ["SQL", 255], os: ["OS", 170], cn: ["NET", 200], dsa: ["DSA", 330], oop: ["OOP", 25], python_java: ["Py/J", 140] };
const LEVELS = {
  easy: "Core definitions and basics", medium: "How and why things work",
  hard: "Trade-offs and depth", mixed: "Warm-up to deep dive"
};
const STATUS = { correct: "Correct", partial: "Partially correct", incorrect: "Incorrect", skipped: "Skipped", empty: "No answer" };

const sleep = ms => new Promise(r => setTimeout(r, reduceMotion ? 0 : ms));
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
};
const scrollDown = () => requestAnimationFrame(() => { chat.scrollTop = chat.scrollHeight; });

function glyphFor(code, name) {
  if (GLYPHS[code]) return GLYPHS[code];
  let h = 0; for (const c of code) h = (h * 31 + c.charCodeAt(0)) % 360;
  return [name.slice(0, 3).toUpperCase(), h];
}

/* ---------- chat primitives ---------- */
function push(role, content, cls = "") {
  const row = el("div", `row ${role}`);
  if (role === "bot") row.appendChild(el("span", "avatar", "AI"));
  const b = el("div", `msg ${role} ${cls}`.trim());
  if (typeof content === "string") b.textContent = content; else b.appendChild(content);
  row.appendChild(b);
  chat.appendChild(row);
  scrollDown();
  return row;
}

function block(node) {
  node.classList.add("block");
  chat.appendChild(node);
  scrollDown();
  return node;
}

function typing() {
  const dots = el("span", "typing");
  dots.append(el("i"), el("i"), el("i"));
  return push("bot", dots);
}

async function api(url, body) {
  const res = await fetch(url, body ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
  } : undefined);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Something went wrong. Please try again.");
  return data;
}

function setComposer(state) {
  mode = state;
  composer.hidden = state === "hidden";
  const on = state === "ready";
  input.disabled = sendBtn.disabled = skipBtn.disabled = !on;
  input.placeholder = state === "busy" ? "Evaluating your answer..." : "Type your answer in your own words...";
  if (on && finePointer) input.focus();
}

function autosize() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 170) + "px";
}

/* option cards: [{title, desc, glyph:[text,hue], value, disabled}] */
function optionGrid(options, onPick, small = false) {
  const grid = el("div", small ? "grid small" : "grid");
  options.forEach(o => {
    const b = el("button", "opt");
    b.type = "button";
    b.disabled = !!o.disabled;
    if (o.glyph) {
      const g = el("span", "glyph", o.glyph[0]);
      b.style.setProperty("--h", o.glyph[1]);
      b.appendChild(g);
    }
    const t = el("span");
    t.append(el("b", "", o.title), el("small", "", o.desc));
    b.appendChild(t);
    b.onclick = () => {
      grid.querySelectorAll("button").forEach(x => (x.disabled = true));
      b.classList.add("picked");
      push("user", o.title);
      onPick(o.value);
    };
    grid.appendChild(b);
  });
  block(grid);
}

/* ---------- header ---------- */
function resetHeader() {
  ["status", "segments", "restart"].forEach(id => ($(id).hidden = true));
}
function buildSegments(n) {
  $("segments").replaceChildren(...Array.from({ length: n }, () => el("i")));
}
function paintSegments(current) {
  [...$("segments").children].forEach((s, i) => {
    s.className = i < current ? "done" : i === current ? "now" : "";
  });
}
function setScore(got, max) {
  $("score").textContent = got; $("max").textContent = max;
  const pill = $("score-pill");
  pill.classList.remove("pop"); void pill.offsetWidth; pill.classList.add("pop");
}

/* ---------- setup flow ---------- */
async function welcome() {
  chat.replaceChildren();
  resetHeader(); setComposer("hidden"); sessionId = null;
  push("bot", "Hi, I'm your interviewer today. I'll ask one question at a time, score each answer, and finish with a personal feedback report.\nWhat would you like to practise?");
  try {
    const subjects = await api("/api/subjects");
    optionGrid(subjects.map(s => ({
      title: s.name, desc: `${s.easy + s.medium + s.hard} questions`,
      glyph: glyphFor(s.code, s.name), value: s
    })), pickDifficulty);
  } catch (e) { push("bot", e.message, "warn"); }
}

function pickDifficulty(subject) {
  push("bot", "Good choice. How hard should I go?");
  const total = subject.easy + subject.medium + subject.hard;
  const opts = ["easy", "medium", "hard"].map(l => ({
    title: l[0].toUpperCase() + l.slice(1), desc: `${LEVELS[l]}. ${subject[l]} questions`,
    value: l, disabled: subject[l] === 0
  }));
  opts.push({ title: "Mixed", desc: `${LEVELS.mixed}. ${total} questions`, value: "mixed" });
  optionGrid(opts, level => startInterview(subject, level), true);
}

async function startInterview(subject, level) {
  const t = typing();
  try {
    const data = await api("/api/start", { subject: subject.code, difficulty: level });
    t.remove();
    sessionId = data.session_id; totalQ = data.total;
    $("subject-label").textContent = data.subject;
    setScore(0, 0);
    $("status").hidden = $("segments").hidden = $("restart").hidden = false;
    buildSegments(totalQ);
    push("bot", `Let's begin: ${totalQ} question${totalQ > 1 ? "s" : ""}. Answer in your own words. Textbook wording is not required.`);
    await sleep(500);
    askQuestion(data.question);
  } catch (e) { t.remove(); push("bot", e.message, "warn"); }
}

/* ---------- interview loop ---------- */
function askQuestion(q) {
  $("progress-label").textContent = `Question ${q.number} of ${q.total}`;
  paintSegments(q.number - 1);
  const wrap = el("div");
  const pills = el("div", "pills");
  pills.append(el("span", "pill", q.topic), el("span", `pill d-${q.difficulty}`, q.difficulty),
               el("span", "pill", `${q.max_marks} marks`));
  wrap.append(pills, el("span", "text", q.text));
  push("bot", wrap, "question");
  setComposer("ready");
}

async function submit(skip) {
  const text = input.value.trim();
  if (!skip && !text) {
    input.classList.remove("nudge"); void input.offsetWidth; input.classList.add("nudge");
    push("bot", "That answer is empty. Type what you know, or press Skip to move on.", "warn");
    input.focus();
    return;
  }
  setComposer("busy");
  push("user", skip && !text ? "Skipped" : text);
  input.value = ""; autosize();
  const t = typing();
  try {
    const data = await api("/api/answer", { session_id: sessionId, answer: text, skip });
    t.remove();
    showEvaluation(data.evaluation);
    setScore(data.score, data.max_so_far);
    if (data.finished) return finish();
    const t2 = typing(); await sleep(800); t2.remove();
    askQuestion(data.next_question);
  } catch (e) {
    t.remove();
    push("bot", e.message, "warn");
    input.value = text; autosize();
    setComposer("ready");
  }
}

function chips(list, cls) {
  const row = el("div", "chips");
  list.forEach(n => row.appendChild(el("span", `chip ${cls}`, (cls === "got" ? "✓ " : "✗ ") + n)));
  return row;
}

function showEvaluation(ev) {
  const box = el("div");
  const head = el("div", "evhead");
  const marks = el("span", "marks", String(ev.marks));
  marks.appendChild(el("small", "", ` / ${ev.max_marks} marks`));
  head.append(el("span", `badge ${ev.status}`, STATUS[ev.status] || ev.status), marks);
  const meter = el("div", "meter"), fill = el("i");
  fill.style.width = "0%"; meter.appendChild(fill);
  box.append(head, meter, el("p", "", ev.comment));
  if (ev.matched.length) box.appendChild(chips(ev.matched, "got"));
  if (ev.missed.length) box.appendChild(chips(ev.missed, "miss"));
  const det = el("details");
  det.append(el("summary", "", "Show model answer"), el("p", "", ev.model_answer));
  box.appendChild(det);
  push("bot", box, `eval ${ev.status}`);
  requestAnimationFrame(() => requestAnimationFrame(() => { fill.style.width = ev.percent + "%"; }));
}

/* ---------- final report ---------- */
function section(title, items, cls = "") {
  const wrap = el("div");
  wrap.appendChild(el("h3", "", title));
  const ul = el("ul", cls);
  items.forEach(i => ul.appendChild(el("li", "", i)));
  wrap.appendChild(ul);
  return wrap;
}

async function finish() {
  setComposer("hidden");
  paintSegments(totalQ);
  $("progress-label").textContent = "Complete";
  const t = typing(); await sleep(600);
  try {
    const r = await api(`/api/report/${sessionId}`);
    t.remove();
    const box = el("div", "report");

    const hero = el("div", "hero");
    const ring = el("div", "ring");
    ring.style.setProperty("--p", r.percent);
    ring.dataset.band = r.percent >= 65 ? "good" : r.percent >= 40 ? "mid" : "low";
    ring.appendChild(el("b", "", Math.round(r.percent) + "%"));
    const verdict = el("div", "verdict");
    const label = r.percent >= 85 ? "Interview ready" : r.percent >= 65 ? "Solid progress"
                : r.percent >= 40 ? "Getting there" : "Needs more practice";
    verdict.append(el("h2", "", label), el("p", "", `${r.score} of ${r.max_score} marks in ${r.subject}`));
    hero.append(ring, verdict);
    box.appendChild(hero);

    const tiles = el("div", "tiles");
    [["Correct", r.correct, "t-ok"], ["Partial", r.partial, "t-part"],
     ["Incorrect", r.incorrect, "t-bad"], ["Skipped", r.skipped, "t-bad"]].forEach(([k, v, c]) => {
      const tile = el("div", `tile ${c}`);
      tile.append(el("b", "", String(v)), el("span", "", k));
      tiles.appendChild(tile);
    });
    box.appendChild(tiles);
    box.appendChild(el("p", "verdict-sub", `${r.attempted} of ${r.total_questions} questions attempted`));

    box.appendChild(section("Strengths", r.strengths, "s-good"));
    box.appendChild(section("Concepts you missed",
      r.missed_concepts.length ? r.missed_concepts.map(m => `${m.concept} (${m.topic})`)
                              : ["None. You covered every key concept."], "s-bad"));
    box.appendChild(section("Areas to improve", r.improvement_areas, "s-bad"));
    box.appendChild(section("Suggestions", r.suggestions));

    if (r.review.length) {
      const det = el("details", "review");
      det.appendChild(el("summary", "", "Review model answers"));
      r.review.forEach(x => {
        det.appendChild(el("p", "q", `${x.question} (${x.marks}/${x.max_marks})`));
        det.appendChild(el("p", "", x.model_answer));
      });
      box.appendChild(det);
    }
    block(box);
    box.scrollIntoView({ block: "start", behavior: reduceMotion ? "auto" : "smooth" });
  } catch (e) { t.remove(); push("bot", e.message, "warn"); }

  const again = el("button", "primary", "Start a new interview");
  again.type = "button";
  again.onclick = welcome;
  const wrap = el("div"); wrap.appendChild(again);
  block(wrap);
}

/* ---------- events ---------- */
composer.addEventListener("submit", e => { e.preventDefault(); if (mode === "ready") submit(false); });
skipBtn.addEventListener("click", () => { if (mode === "ready") submit(true); });
input.addEventListener("input", autosize);
input.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey && finePointer) { e.preventDefault(); if (mode === "ready") submit(false); }
});
$("restart").addEventListener("click", () => {
  if (confirm("Leave this interview? Your progress will be lost.")) welcome();
});
welcome();
