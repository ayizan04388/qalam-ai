const $ = (id) => document.getElementById(id);
const quiet = { setStage() {} };
let scene = quiet;

// 3D na chale (purana phone, WebGL band) to bhi page poora kaam karta hai
import("./scene.js")
  .then(({ createScene }) => {
    scene = createScene($("scene"), { still: matchMedia("(prefers-reduced-motion: reduce)").matches });
    if (run.stage) scene.setStage(run.stage, { devanagari: run.hindi });
  })
  .catch(() => $("scene").remove());

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text; // hamesha textContent: AI ka likha HTML nahi ban sakta
  if (className) node.className = className;
  return node;
}

const fresh = () => ({ drafts: [], reviews: [], final: 0, post: null, id: null, stage: "", hindi: false, topic: "" });
let run = fresh();
let shown = 0;

// ---------- 3D aur steps ----------
function working(stage, text) {
  run.stage = stage;
  scene.setStage(stage, { devanagari: run.hindi });
  $("now").textContent = text;
}

function logStep(title, detail, className) {
  const li = el("li", null, className);
  li.append(el("strong", title), el("span", detail));
  $("steps").append(li);
}

const SCORES = { hook: "Hook", clarity: "Clarity", usefulness: "Usefulness", honesty: "Honesty" };

const onStep = {
  plan(data) {
    logStep("Plan", data.angle);
    working("write", "Writing draft 1");
  },
  script(data) {
    run.drafts.push(data);
    logStep(`Draft ${run.drafts.length}`, data.hook);
    working("review", `The editor is reading draft ${run.drafts.length}`);
    showDraft(run.drafts.length - 1);
  },
  review(data) {
    run.reviews.push(data);
    const marks = Object.entries(SCORES).map(([key, name]) => `${name} ${data[key]}`).join(", ");
    const again = !data.passed && run.reviews.length < 3;
    logStep(data.passed ? "Editor: ready to publish" : again ? "Editor: sent back" : "Editor: still has notes", marks, data.passed ? "" : "sent-back");
    if (again) working("write", `Writing draft ${run.drafts.length + 1}`);
    else working("plan", "Writing the title and caption");
    showDraft(run.drafts.length - 1);
  },
  final(data) {
    const same = JSON.stringify(data);
    run.final = Math.max(0, run.drafts.findIndex((d) => JSON.stringify(d) === same));
    working("plan", "Writing the title and caption");
    showDraft(run.final);
  },
  post(data) {
    run.post = data;
    logStep("Title and caption", data.title);
    showPost();
  },
  notice(data) {
    $("notice").textContent = data.message;
    $("notice").hidden = false;
  },
  done(data) {
    run.id = data.id;
    finish();
  },
  error(data) {
    if (run.drafts.length) {
      onStep.notice(data);
      finish();
    } else fail(data.message);
  },
};
onStep.rewrite = onStep.script;

function finish() {
  working("done", "");
  $("after").hidden = $("actions").hidden = false;
  $("copy-link").hidden = !run.id;
  if (run.id) history.replaceState(null, "", `/s/${run.id}`);
}

function fail(message) {
  reset();
  $("problem").textContent = message;
  $("problem").hidden = false;
}

function reset() {
  run = fresh();
  for (const id of ["work", "after", "actions", "notebook", "notice", "problem", "post", "copy-link"]) $(id).hidden = true;
  for (const id of ["steps", "drafts", "sheet", "marks", "post", "now"]) $(id).replaceChildren();
  $("ask").hidden = false;
  scene.setStage("idle");
  if (location.pathname !== "/") history.replaceState(null, "", "/");
  loadLeft();
}

// ---------- copy ----------
function part(margin, ...body) {
  const row = el("div", null, "part"), text = el("div");
  text.append(...body);
  row.append(el("h3", margin), text);
  return row;
}

function showDraft(index) {
  shown = index;
  const draft = run.drafts[index], review = run.reviews[index];
  $("notebook").hidden = false;

  $("drafts").replaceChildren(...run.drafts.map((_, i) => {
    const button = el("button", `Draft ${i + 1}${run.post && i === run.final ? ", final" : ""}`);
    button.type = "button";
    button.setAttribute("aria-pressed", i === index);
    button.onclick = () => showDraft(i);
    return button;
  }));

  $("sheet").lang = run.hindi ? "hi" : "en-IN";
  $("sheet").replaceChildren(
    part("Hook", el("p", draft.hook)),
    ...draft.sections.map((s, i) => part(`Part ${i + 1}`, el("h4", s.heading), el("p", s.voiceover), el("p", `On screen: ${s.visual}`, "screen"))),
    part("Ending", el("p", draft.call_to_action)),
    part("Length", el("p", `${draft.words} spoken words`, "screen")),
  );

  const marks = [el("h3", review ? (review.passed ? "Ready to publish" : "Needs work") : "Not reviewed yet")];
  if (review) {
    const list = el("dl", null, "scores");
    for (const [key, name] of Object.entries(SCORES)) list.append(el("dt", name), el("dd", `${review[key]}/10`, review[key] < 7 ? "low" : ""));
    marks.push(list);
    for (const [title, items] of [["Must fix", review.must_fix], ["Suggestions", review.suggestions]]) {
      if (!items.length) continue;
      const ul = el("ul");
      ul.append(...items.map((text) => el("li", text)));
      marks.push(el("h4", title), ul);
    }
  }
  $("marks").replaceChildren(...marks);
}

function showPost() {
  const list = el("dl");
  const rows = { Title: run.post.title, Caption: run.post.caption, Hashtags: run.post.hashtags.join(" ") };
  for (const [name, text] of Object.entries(rows)) {
    const dt = el("dt", name), button = el("button", "Copy", "copy");
    button.type = "button";
    button.setAttribute("aria-label", `Copy ${name.toLowerCase()}`);
    button.onclick = () => copy(button, text);
    dt.append(button);
    list.append(dt, el("dd", text));
  }
  $("post").replaceChildren(el("h2", "To publish it"), list);
  $("post").hidden = false;
  showDraft(run.final);
}

async function copy(button, text) {
  const label = button.textContent;
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = "Copied";
  } catch {
    button.textContent = "Could not copy";
  }
  setTimeout(() => (button.textContent = label), 1600);
}

function scriptText({ hook, sections, call_to_action }) {
  return [hook, ...sections.map((s) => `${s.heading}\n${s.voiceover}\n[${s.visual}]`), call_to_action].join("\n\n");
}

// ---------- server se baat ----------
function begin(topic, hindi) {
  run = fresh();
  run.topic = topic;
  run.hindi = hindi;
  $("problem").hidden = true;
  $("ask").hidden = true;
  $("work").hidden = false;
  $("work-topic").textContent = topic;
}

async function problemText(response) {
  if (response.status === 422) return "Write the topic in 3 to 200 characters.";
  const body = await response.json().catch(() => null);
  return typeof body?.detail === "string" ? body.detail : "The server did not answer. Try again in a minute.";
}

async function write(event) {
  event.preventDefault();
  const body = Object.fromEntries(new FormData($("form")));
  begin(body.topic.trim(), body.language === "Hindi");
  working("plan", "Planning");
  scrollTo({ top: 0 });
  try {
    const response = await fetch("/scripts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.ok) return fail(await problemText(response));
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let text = "", ended = false;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      text += value;
      const lines = text.split("\n");
      text = lines.pop(); // aakhri line abhi adhoori ho sakti hai
      for (const { step, data } of lines.map((l) => JSON.parse(l))) {
        ended ||= step === "done" || step === "error";
        onStep[step]?.(data);
      }
    }
    if (!ended) throw new Error("stream cut");
  } catch {
    onStep.error({ message: "The connection dropped. Check your internet and try again." });
  }
}

async function openShared(id) {
  try {
    // example limit khatam hone par bhi dikhta hai; wo live site par asli Gemini se bana tha
    const response = await fetch(id === "example" ? "/static/example.json" : `/scripts/${encodeURIComponent(id)}`);
    if (!response.ok) return fail(await problemText(response));
    const saved = await response.json();
    const hindi = /[\u0900-\u097F]/.test(saved.steps.find((s) => s.step === "script")?.data.hook ?? "");
    begin(saved.topic, hindi);
    for (const { step, data } of saved.steps) onStep[step]?.(data);
    onStep.done({ id });
  } catch {
    fail("Could not open this script. Check your internet and reload.");
  }
}

async function loadLeft() {
  try {
    const { left, per_day } = await (await fetch("/left")).json();
    $("left").textContent = left ? `${left} of ${per_day} left today` : "Today's scripts are used up. Come back tomorrow.";
    $("form").querySelector("button").disabled = left === 0;
  } catch { /* ginti na dikhe to bhi form chalta hai */ }
}

$("form").addEventListener("submit", write);
$("copy-script").onclick = (e) => copy(e.target, scriptText(run.drafts[shown]));
$("copy-link").onclick = (e) => copy(e.target, location.href);
document.querySelectorAll("[data-again]").forEach((button) => (button.onclick = () => {
  reset();
  scrollTo({ top: 0 });
  $("topic").focus({ preventScroll: true });
}));

const shared = location.pathname.match(/^\/s\/([\w-]+)$/);
if (shared) openShared(shared[1]);
loadLeft();
