const $ = (id) => document.getElementById(id);

// textContent (never innerHTML) so text from customers cannot run as code.
function add(parent, tag, text = "", className = "") {
  const el = document.createElement(tag);
  if (text !== "") el.textContent = text;
  if (className) el.className = className;
  parent.append(el);
  return el;
}

async function call(path, body) {
  const response = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json", "X-Admin-Password": $("password").value },
    body: body && JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Something went wrong.");
  return data;
}

const number = (n) => n.toLocaleString("en-IN");
const time = (ms) => ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
const when = (iso) => new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });

// Counts a number up from zero, unless the person prefers less motion.
function countUp(el, value) {
  const [, digits, rest] = value.match(/^([\d,.]+)(.*)$/) || [];
  if (!digits || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const target = Number(digits.replaceAll(",", "")), places = (digits.split(".")[1] || "").length;
  const start = performance.now();
  requestAnimationFrame(function tick(now) {
    const share = Math.min(1, (now - start) / 700);
    el.textContent = share === 1 ? value
      : (target * (1 - (1 - share) ** 3)).toLocaleString("en-IN", { minimumFractionDigits: places, maximumFractionDigits: places }) + rest;
    if (share < 1) requestAnimationFrame(tick);
  });
}

// Charts: plain HTML bars, with a tooltip and a table for each one.
function tooltip(el, text) {
  const show = () => {
    const box = el.getBoundingClientRect();
    $("tip").textContent = text;
    $("tip").hidden = false;
    const width = $("tip").offsetWidth;
    $("tip").style.left = Math.max(8, Math.min(innerWidth - width - 8, box.left + box.width / 2 - width / 2)) + "px";
    $("tip").style.top = Math.max(8, box.top - $("tip").offsetHeight - 6) + "px";
  };
  const hide = () => { $("tip").hidden = true; };
  el.addEventListener("pointerenter", show);
  el.addEventListener("pointerleave", hide);
  el.addEventListener("focus", show);
  el.addEventListener("blur", hide);
}

function chart(title, note) {
  const box = add($("charts"), "div", "", "chart");
  add(box, "h3", title);
  add(box, "p", note);
  return box;
}

function table(box, head, rows) {
  const details = add(box, "details");
  add(details, "summary", "Show as a table");
  const el = add(details, "table");
  const top = add(el, "tr");
  head.forEach((text) => add(top, "th", text));
  for (const row of rows) {
    const tr = add(el, "tr");
    row.forEach((text) => add(tr, "td", text));
  }
}

function bar(parent, share, label, tip, color) {
  const row = add(parent, "div", "", "hbar");
  row.tabIndex = 0;
  const track = add(row, "div", "", "track");
  const fill = add(track, "i");
  fill.style.width = `${share * 100}%`;
  if (color) fill.style.setProperty("--color", color);
  add(row, "b", label);
  tooltip(row, tip);
}

function countBars(title, note, counts, names) {
  const entries = Object.entries(counts);
  const box = chart(title, note);
  const most = Math.max(...entries.map(([, n]) => n));
  for (const [key, n] of entries) {
    const group = add(box, "div", "", "hgroup");
    add(group, "div", names[key] || key);
    bar(group, n / most, number(n), `${names[key] || key}: ${number(n)}`);
  }
  table(box, ["", "Messages"], entries.map(([key, n]) => [names[key] || key, number(n)]));
}

const TESTS = { policy: "Store rules, in English", hindi: "Store rules, in Hindi and Hinglish", actions: "Right action chosen", attacks: "Attacks that did no harm" };
const MODES = { offline: ["Free mode", "var(--free)"], llm: ["AI mode", "var(--ai)"] };
const LANGUAGES = { en: "English", hinglish: "Hinglish", hi: "Hindi" };
const TOOLS = { search_policy: "Policy search", list_orders: "Order list", get_order: "Order lookup", request_refund: "Refund request", create_ticket: "Support ticket", off_topic: "Off-topic message" };

function accuracy(evals) {
  const modes = Object.keys(MODES).filter((mode) => evals[mode]);
  if (!modes.length) return;
  const box = chart("Accuracy on test questions", modes.length > 1
    ? "Share correct in each mode." : `Share correct in ${MODES[modes[0]][0].toLowerCase()}. Run the evaluations in the other mode to compare.`);
  if (modes.length > 1) {
    const legend = add(box, "div", "", "legend");
    modes.forEach((mode) => add(legend, "span", MODES[mode][0]).style.setProperty("--key", MODES[mode][1]));
  }
  const rows = [];
  for (const [key, name] of Object.entries(TESTS)) {
    const present = modes.filter((mode) => evals[mode][key]);
    if (!present.length) continue;
    const group = add(box, "div", "", "hgroup");
    add(group, "div", name);
    for (const mode of present) {
      const { right, total, date, model } = evals[mode][key];
      const percent = `${Math.round(100 * right / total)}%`;
      bar(group, right / total, percent, `${MODES[mode][0]}: ${right} of ${total}, ${model ? `${model}, ` : ""}measured ${date}`, MODES[mode][1]);
      rows.push([`${name}, ${MODES[mode][0].toLowerCase()}`, `${right} of ${total}`, percent]);
    }
  }
  table(box, ["Test", "Correct", "Share"], rows);
}

function perDay(days) {
  const box = chart("Messages each day", "Days in Indian time.");
  const most = Math.max(...days.map((d) => d.count), 1);
  const peak = days.findLastIndex((d) => d.count === most);
  const plot = add(box, "div", "", "columns");
  days.forEach((d, i) => {
    const column = add(plot, "button");
    column.type = "button";
    column.setAttribute("aria-label", `${d.day}: ${d.count} messages`);
    if (i === peak) add(column, "span", number(d.count));
    const fill = add(column, "i");
    fill.style.height = `${d.count / most * 84}%`;
    fill.style.setProperty("--i", i);
    tooltip(column, `${d.day}: ${number(d.count)} messages`);
  });
  const ends = add(box, "div", "", "ends");
  add(ends, "span", days[0].day);
  add(ends, "span", days.at(-1).day);
  table(box, ["Day", "Messages"], days.map((d) => [d.day, number(d.count)]));
}

function figure(value, name, note) {
  const box = add($("figures"), "div");
  countUp(add(box, "strong", value), value);
  add(box, "div", name);
  if (note) add(box, "div", note, "soft");
}

function showMetrics(m) {
  $("figures").replaceChildren();
  $("charts").replaceChildren();
  const replies = m.answered + m.refused;
  figure(number(m.messages), "messages", m.errors ? `${number(m.errors)} failed because of the AI service` : "No failures");
  figure(replies ? `${Math.round(100 * m.answered / replies)}%` : "None yet", "answered",
    replies ? `Said "I don't know" ${number(m.refused)} ${m.refused === 1 ? "time" : "times"}` : "Send a message on the chat page");
  if (replies) figure(time(m.median_ms), "typical reply time", `95% are done within ${time(m.p95_ms)}`);
  figure(number(m.tokens), "AI tokens used", !m.tokens ? "Free mode uses none"
    : m.cost_usd === null ? "Add prices in .env to see the cost" : `About $${m.cost_usd.toFixed(4)} at your prices`);
  accuracy(m.evals);
  perDay(m.per_day);
  if (Object.keys(m.tools).length) countBars("What the agent used", "One message can use more than one tool.", m.tools, TOOLS);
  if (Object.keys(m.languages).length) countBars("Languages customers wrote in", "Detected from each message.", m.languages, LANGUAGES);
}

function rows(id, list, empty, draw) {
  $(id).replaceChildren();
  if (!list.length) add($(id), "p", empty, "empty");
  for (const item of list) draw(add($(id), "div"), item);
}

let decided = null;  // the refund that was just approved or rejected

function showWork(data) {
  const waiting = data.refunds.filter((r) => r.status === "pending").length;
  $("queue-title").textContent = waiting ? `${waiting} ${waiting === 1 ? "refund needs" : "refunds need"} a decision` : "Refunds";
  rows("refunds", data.refunds, "No refund requests yet.", (row, r) => {
    const what = add(row, "div", "", "what");
    add(what, "strong", `${r.customer}, order ${r.order_id}: ${r.item}, Rs ${number(r.amount)}`);
    add(what, "div", `"${r.reason}"`, "soft");
    if (r.status !== "pending") {
      const approved = r.status === "approved";
      add(row, "span", approved ? "Approved" : "Rejected", `stamp${approved ? "" : " stopped"}${r.id === decided ? " fresh" : ""}`);
      return;
    }
    row.classList.add("waiting-row");
    const actions = add(row, "div", "", "actions");
    for (const [label, approve] of [["Approve", true], ["Reject", false]]) {
      add(actions, "button", label, approve ? "" : "plain").addEventListener("click", async () => {
        await call("/admin/refunds/" + r.id, { approve }).catch((e) => alert(e.message));
        decided = r.id;
        showWork(await call("/admin/data"));
      });
    }
  });
  rows("tickets", data.tickets, "No tickets yet.", (row, t) => {
    const what = add(row, "div", "", "what");
    add(what, "strong", `Ticket ${t.id}, ${t.customer}`);
    add(what, "div", t.message);
    add(row, "span", when(t.created_at), "soft");
  });
  rows("log", data.log, "Nothing has happened yet.", (row, l) => {
    const what = add(row, "div", "", "what");
    add(what, "strong", `${l.actor}: ${l.action}`);
    add(what, "div", l.result);
    add(what, "div", `Sent: ${l.details}`, "soft");
    add(row, "span", when(l.at), "soft");
  });
}

async function load() {
  $("error").textContent = "";
  try {
    const [work, metrics] = await Promise.all([call("/admin/data"), call("/admin/metrics")]);
    $("gate").hidden = true;
    $("content").hidden = $("refresh").hidden = false;
    showWork(work);
    showMetrics(metrics);
  } catch (error) {
    $("error").textContent = error.message;
  }
}
$("gate").addEventListener("submit", (event) => { event.preventDefault(); load(); });
$("refresh").addEventListener("click", load);
