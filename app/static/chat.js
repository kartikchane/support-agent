const $ = (id) => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";
const still = matchMedia("(prefers-reduced-motion: reduce)");
const pause = (ms) => still.matches ? null : new Promise((done) => setTimeout(done, ms));
let token = "";  // kept in memory only, so closing the page signs you out

// textContent (never innerHTML) so text from users or the AI cannot run as code.
function add(parent, tag, text = "", className = "") {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (className) el.className = className;
  parent.append(el);
  return el;
}

function draw(parent, viewBox, paths, className = "") {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", viewBox);
  if (className) svg.setAttribute("class", className);
  for (const [d, cls, turn, i] of paths) {
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", d);
    if (cls) path.setAttribute("class", cls);
    if (turn) path.setAttribute("transform", `rotate(${turn} 16 16)`);
    if (i !== undefined) path.style.setProperty("--i", i);
    svg.append(path);
  }
  parent.append(svg);
  return svg;
}

const circle = (r) => `M${16 - r} 16a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0z`;
const LEMON = [[circle(15), "peel"], [circle(12.2), "pith"],
  ...Array.from({ length: 8 }, (_, i) => ["M16 14 13.1 6.8a9.9 9.9 0 0 1 5.8 0z", "part", i * 45, i])];

// Small line drawings for the order cards, chosen by a word in the item's name.
const PICTURES = {
  kurta: [["M14 6 6 11l3 7 4-2v18h14V16l4 2 3-7-8-5c-1 3-3 4-6 4s-5-1-6-4z", "fill"], ["M20 10v9"]],
  earphones: [["M8 24v-4a12 12 0 0 1 24 0v4"], ["M6 23h6v10H9a3 3 0 0 1-3-3zM28 23h6v7a3 3 0 0 1-3 3h-3z", "fill"]],
  shoes: [["M5 13v14h30v-3c0-4-5-4-9-6l-7-6-3 3c-4 1-8 0-11-2z", "fill"], ["M5 31h30M18 18l3-3M22 21l3-3"]],
  smartphone: [["M12 5h16a2 2 0 0 1 2 2v26a2 2 0 0 1-2 2H12a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z", "fill"], ["M18 31h4"]],
  backpack: [["M10 17a10 10 0 0 1 20 0v16a2 2 0 0 1-2 2H12a2 2 0 0 1-2-2z", "fill"], ["M16 8V5h8v3M14 24h12v11M14 24v11M16 16h8"]],
  lamp: [["M13 6h14l5 13H8z", "fill"], ["M20 19v13M12 34h16M26 19v5"]],
  other: [["M6 13 20 6l14 7v15l-14 7-14-7z", "fill"], ["M6 13l14 7 14-7M20 20v15"]],
};
const ROUTE = { processing: ["20%", "Being packed"], shipped: ["60%", "On the way"], delivered: ["100%", "Delivered"] };

const time = (ms) => ms < 1 ? "under 1 ms" : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;

async function post(path, body) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch(path, { method: "POST", headers, body: JSON.stringify(body) });
  if (response.ok) return response;
  const data = await response.json().catch(() => ({}));
  if (response.status === 401) showAccount("");
  throw new Error(typeof data.detail === "string" ? data.detail : "The message must be 2 to 500 letters long.");
}

// Reads the reply line by line, so each step shows as soon as the server sends it.
async function* events(response) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    const lines = (waiting + value).split("\n");
    waiting = lines.pop();
    for (const line of lines) if (line) yield JSON.parse(line);
  }
}

// The printed slip
function newSlip(parent, title) {
  const printer = add(parent, "aside", "", "printer");
  add(printer, "div", "", "slot");
  const slip = add(add(printer, "div", "", "tear"), "div", "", "slip");
  add(slip, "h2", title);
  return { printer, slip, steps: add(slip, "ol"), stopped: false, refund: false, orders: [] };
}

function printStep(view, step) {
  const item = add(add(view.steps, "li", "", "step"), "div");
  const line = add(item, "div", "", "line");
  add(line, "span", step.title);
  add(line, "span", time(step.ms));
  if (step.detail) add(item, "div", step.detail, "detail");
  if (step.checks.length) {
    const list = add(item, "ul", "", "checks");
    step.checks.forEach((check, i) => {
      const row = add(list, "li", check.label, check.ok ? "" : "failed");
      row.style.setProperty("--i", i);
      const mark = draw(row, "0 0 14 14", [[check.ok ? "M2 7.5 5.5 11 12 3" : "M3 3l8 8M11 3l-8 8"]]);
      mark.setAttribute("role", "img");
      mark.setAttribute("aria-label", check.ok ? "Passed" : "Failed");
    });
  }
  const passed = step.checks.every((check) => check.ok);
  if (!passed && step.tool !== "search_policy") view.stopped = true;
  if (step.checks.some((check) => !check.ok && check.label === "Customer is signed in")) view.needsSignIn = true;
  if (passed && step.tool === "request_refund") view.refund = true;
  if (step.orders?.length) view.orders = step.orders;
}

function printTotal(view, label, ms) {
  const total = add(view.slip, "div", "", "total");
  add(total, "span", label);
  add(total, "span", time(ms));
  if (view.stopped) {
    add(view.slip, "div", "Stopped by a check", "stamp stopped");
    view.slip.classList.add("shaken");
  } else if (view.refund) add(view.slip, "div", "Waiting for staff", "stamp");
}

// One question and its answer
function newTurn(message) {
  const turn = add($("turns"), "article", "", "turn");
  const talk = add(turn, "div", "", "talk");
  add(talk, "p", message, "asked");
  const answer = add(talk, "div", "", "answer");
  const lemon = draw(answer, "0 0 32 32", LEMON, "lemon busy");
  const reply = add(answer, "p", "Working on it…", "reply waiting");
  const view = { turn, talk, reply, lemon, ...newSlip(turn, "What the agent did") };
  // Keep the newest line in sight while the slip grows. A long answer is shown from its start.
  view.follow = new ResizeObserver(() => {
    const tall = view.answered && turn.offsetHeight > innerHeight - 170;
    turn.scrollIntoView({ block: tall ? "start" : "end" });
  });
  view.follow.observe(turn);
  return view;
}

function showText(view, text) {
  view.reply.textContent = "";
  view.reply.classList.remove("waiting");
  let i = 0;
  for (const piece of text.replaceAll("**", "").split(/(\[\d+\]|\s+)/)) {
    const cite = piece.match(/^\[(\d+)\]$/);
    if (cite) {
      const button = add(view.reply, "button", cite[1], "cite");
      button.setAttribute("aria-label", `Open source ${cite[1]}`);
      button.addEventListener("click", () => {
        const source = view.talk.querySelectorAll(".sources details")[cite[1] - 1];
        if (source) { source.open = true; source.querySelector("summary").focus(); }
      });
    } else if (piece.trim()) add(view.reply, "span", piece, "word").style.setProperty("--i", Math.min(i++, 45));
    else view.reply.append(piece);
  }
}

function showOrders(view, orders) {
  const box = add(view.talk, "div", "", "orders");
  orders.forEach((order, i) => {
    const card = add(box, "div", "", "order");
    card.style.setProperty("--i", i);
    const name = Object.keys(PICTURES).find((word) => order.item.toLowerCase().includes(word)) || "other";
    draw(add(card, "div", "", "picture"), "0 0 40 40", PICTURES[name]);
    const text = add(card, "div");
    add(text, "strong", order.item);
    add(text, "span", `Order ${order.id}, ₹${order.amount}`, "soft");
    const [done, label] = ROUTE[order.status];
    const route = add(card, "div", "", "route");
    add(add(route, "div"), "i").style.setProperty("--done", done);
    add(route, "span", order.date ? `${label} on ${order.date}` : label);
    if (order.status === "delivered")
      add(card, "button", "Ask for a refund", "plain").addEventListener("click", () => ask(`Refund order ${order.id}`));
  });
}

function showAnswer(view, data) {
  view.lemon.classList.remove("busy");
  view.answered = true;
  const cards = view.orders.length && !view.refund && !view.stopped;
  // In free mode the text repeats what the cards show, so its first line is enough.
  const listed = cards && data.mode === "offline" && data.text.includes("\n");
  showText(view, listed ? data.text.split("\n")[0] : data.text);
  if (cards) showOrders(view, view.orders);
  if (view.needsSignIn && !token)
    add(view.talk, "button", "Sign in", "sign-in").addEventListener("click", () => $("login").showModal());
  if (data.sources.length) {
    const box = add(view.talk, "div", "", "sources");
    data.sources.forEach((source, i) => {
      const details = add(box, "details");
      add(details, "summary", `Source ${i + 1}: ${source.title}`);
      add(details, "p", source.text);
    });
  }
  const tokens = data.usage.input + data.usage.output;
  printTotal(view, data.mode === "llm" ? `Total, ${tokens.toLocaleString("en-IN")} tokens` : "Total, free mode", data.ms);
}

function setChatting(on) {
  $("welcome").hidden = on;
  (on ? $("tray") : $("welcome").firstElementChild).append($("examples"));
}

async function ask(message) {
  if (message.length < 2 || $("send").disabled) return;
  $("send").disabled = true;
  $("message").value = "";
  setChatting(true);
  const view = newTurn(message);
  let finished = false;
  try {
    for await (const item of events(await post("/chat/stream", { message }))) {
      if (item.type === "step") { printStep(view, item.step); await pause(220); }
      if (item.type === "error") throw new Error(item.detail);
      if (item.type === "answer") { showAnswer(view, item); finished = true; }
    }
    if (!finished) throw new Error("The connection was lost. Please send it again.");
  } catch (error) {
    view.lemon.classList.remove("busy");
    view.reply.textContent = error.message;
    view.reply.classList.replace("waiting", "error");
    if (!view.steps.children.length) view.printer.remove();
    $("message").value = message;  // so it can be sent again
  } finally {
    $("send").disabled = false;
    $("message").focus({ preventScroll: true });
    setTimeout(() => view.follow.disconnect(), 1500);
  }
}

function showAccount(name) {
  if (!name) token = "";
  $("name").textContent = name ? `Signed in as ${name}` : "";
  $("sign-in").hidden = Boolean(name);
  $("sign-out").hidden = !name;
}

async function signIn(email, pin) {
  $("login-error").textContent = "";
  try {
    const data = await (await post("/login", { email, pin })).json();
    token = data.token;
    $("turns").replaceChildren();
    setChatting(false);
    $("login-form").reset();
    $("login").close();
    showAccount(data.name);
    $("message").focus();
  } catch (error) {
    $("login-error").textContent = error.message;
  }
}

$("sign-in").addEventListener("click", () => $("login").showModal());
$("login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  signIn($("email").value, $("pin").value);
});
document.querySelectorAll(".demo button").forEach((button) =>
  button.addEventListener("click", () => signIn(button.dataset.email, button.dataset.pin)));
$("sign-out").addEventListener("click", async () => {
  await post("/logout", {}).catch(() => {});
  $("turns").replaceChildren();
  setChatting(false);
  showAccount("");
});
$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  ask($("message").value.trim());
});
$("examples").querySelectorAll("button").forEach((button) =>
  button.addEventListener("click", () => ask(button.textContent)));

// The example slip on the first screen
(async () => {
  await pause(700);
  const view = newSlip($("sample"), "Example slip");
  const yes = (label) => ({ label, ok: true });
  for (const step of [
    { title: "Message read", ms: 1, detail: "Language: Hinglish", checks: [] },
    { title: "Refund request, order 101", ms: 16, checks: [yes("Customer is signed in"),
      yes("Order is in this customer's account"), yes("Inside the 10-day return window"), yes("No other refund for this order")] },
  ]) { await pause(450); printStep(view, { tool: "", ...step }); }
  await pause(900);
  view.refund = true;
  printTotal(view, "Total", 17);
})();
