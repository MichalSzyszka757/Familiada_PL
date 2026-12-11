"use strict";

const $ = (id) => document.getElementById(id);
const token = document.querySelector('meta[name="host-token"]').content;
const headers = {"Content-Type": "application/json", "X-Host-Token": token};
let state = null;
let busy = false;
let namesDirty = false;
let connected = false;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function actionButton(label, action, payload = {}, className = "primary", disabled = false) {
  const button = element("button", className, label);
  button.type = "button";
  button.disabled = disabled || busy || !connected;
  button.addEventListener("click", () => act(action, payload));
  return button;
}

function render(next) {
  state = next;
  const h = state.host;
  const phase = state.phase;
  const answerCount = h.answers.length;
  const revealed = new Set(state.answers.filter(a => a.revealed).map(a => a.number - 1));
  $("save-status").textContent = "● All actions saved on this laptop";
  $("save-status").classList.remove("offline");
  $("host-scores").replaceChildren(...state.teams.map((name, i) => {
    const card = element("div", `host-score${state.active_team === i && ["play", "steal"].includes(phase) ? " active" : ""}`);
    card.append(element("span", "", name), element("strong", "", state.scores[i]));
    return card;
  }));
  $("round-track").replaceChildren(...Array.from({length: state.round_count}, (_, i) => {
    const current = i === state.round_number - 1 && !state.is_tiebreak;
    const item = element("div", `round-stop${current ? " current" : ""}${i < state.round_number - 1 || state.is_tiebreak ? " done" : ""}`);
    item.append(element("span", "", String(i + 1).padStart(2, "0")), element("b", "", `Round ${i + 1}${i === state.round_count - 1 ? " · ×2" : ""}`));
    return item;
  }));
  $("team-form").hidden = phase !== "ready" || state.round_number !== 1;
  if (!namesDirty) state.teams.forEach((name, i) => { $(`name-${i}`).value = name; });
  $("host-round-label").textContent = state.is_tiebreak ? "TIEBREAK · NO SCORE CHANGE" : `ROUND ${String(state.round_number).padStart(2, "0")} / ${String(state.round_count).padStart(2, "0")}`;
  $("host-question").textContent = h.question;
  $("host-pot").textContent = state.pot;
  const multiplier = state.is_tiebreak ? 1 : state.round_number === state.round_count ? 2 : 1;
  $("host-multiplier").textContent = `×${multiplier}`;
  $("host-multiplier").classList.toggle("double", multiplier === 2);
  $("phase-chip").textContent = {ready: "READY", faceoff: "FACE-OFF", play: "TEAM PLAY", steal: "STEAL", resolved: "AWARDED", finished: "FINISHED"}[phase];
  $("host-strikes").replaceChildren(...Array.from({length: 3}, (_, i) => element("span", i < state.strikes ? "hit" : "", "×")));
  $("host-answers").replaceChildren(...h.answers.map((answer, i) => {
    const isRevealed = revealed.has(i);
    const button = actionButton("", "reveal", {answer: i}, `host-answer${isRevealed ? " is-revealed" : ""}`,
      isRevealed || phase === "ready" || (phase === "steal" && h.steal_answer !== null));
    button.setAttribute("aria-label", `${isRevealed ? "Revealed" : "Reveal"}: ${answer.text}, ${answer.points} points`);
    const copy = element("span", "host-answer-copy");
    copy.append(element("strong", "", answer.text));
    if (answer.note) copy.append(element("small", "", answer.note));
    const right = element("span", "host-answer-right");
    right.append(element("strong", "", answer.points), element("small", "", isRevealed ? "ON BOARD ✓" : phase === "ready" ? "HIDDEN" : "REVEAL ↗"));
    button.append(element("span", "host-answer-number", String(i + 1).padStart(2, "0")), copy, right);
    return button;
  }));
  const controls = [];
  let instruction = "";
  if (phase === "ready") {
    instruction = "The live board is waiting. Start when both crews are ready. The question stays private until you start.";
    controls.push(actionButton(`Start round ${state.round_number} →`, "start_round"));
  } else if (phase === "faceoff" && !state.is_tiebreak) {
    instruction = "Invite one player from each crew. Use your bell, reveal their answers, then choose who plays. No strikes in the face-off.";
    state.teams.forEach((name, i) => controls.push(actionButton(`${name} starts`, "choose_team", {team: i}, i === 0 ? "primary" : "secondary")));
  } else if (phase === "faceoff") {
    instruction = "Reveal the face-off guesses. Choose the crew with the highest-ranked answer. Equal answers? Use another live guess. Scores stay unchanged.";
    state.teams.forEach((name, i) => controls.push(actionButton(`${name} wins tiebreak`, "tiebreak_winner", {team: i}, "primary", revealed.size === 0)));
  } else if (phase === "play") {
    const clear = revealed.size === answerCount;
    instruction = clear ? "All answers are on the board. Confirm the win to award the bank." : `${state.teams[state.active_team]} is playing. Reveal matching answers or add a strike. The third strike opens the steal.`;
    controls.push(actionButton("Strike  ×", "strike", {}, "strike-button", clear));
    controls.push(actionButton("Confirm team win", "award_clear", {}, "primary", !clear));
  } else if (phase === "steal") {
    instruction = h.steal_answer === null ? `${state.teams[1 - state.active_team]} gets one guess. Reveal a new answer if correct, then confirm. Otherwise choose Steal failed.` : "Steal answer revealed. Its points are in the bank. Confirm the steal, or Undo to correct the answer.";
    controls.push(actionButton("Steal successful", "steal_success", {}, "primary", h.steal_answer === null));
    controls.push(actionButton("Steal failed", "steal_fail", {}, "secondary", h.steal_answer !== null));
  } else if (phase === "resolved") {
    instruction = state.is_tiebreak ? "The deciding face-off is complete. End the game to celebrate the winning crew." : `${state.awarded} points awarded. You can reveal remaining answers for fun; the bank and scores stay fixed.`;
    if (state.round_number < state.round_count) controls.push(actionButton("Next round →", "next_round"));
    if (h.can_tiebreak) controls.push(actionButton("Start tiebreak →", "start_tiebreak"));
    if (state.round_number === state.round_count) controls.push(actionButton(h.can_tiebreak ? "End as a draw" : "End game →", "end_game", {}, h.can_tiebreak ? "secondary" : "primary"));
  } else {
    instruction = "Game complete. Reveal any remaining answers, undo the last action, or reset for a new game.";
  }
  $("control-instruction").textContent = instruction;
  $("controls").replaceChildren(...controls);
  $("host-message").textContent = state.message;
  $("undo").disabled = !h.can_undo || busy || !connected;
  $("reset").disabled = busy || !connected;
  $("team-form").querySelector("button").disabled = busy || !connected;
}

async function refresh(force = false) {
  const response = await fetch("/api/host", {headers, cache: "no-store", signal: AbortSignal.timeout(3000)});
  if (!response.ok) throw new Error(response.status === 403 ? "Server restarted. Refresh this host page to reconnect." : "Cannot reach the game server.");
  const next = await response.json();
  if ((busy && !force) || (state && next.revision < state.revision)) return;
  const wasConnected = connected;
  connected = true;
  if (force || !wasConnected || !state || state.revision !== next.revision) render(next);
}

async function act(action, payload = {}) {
  if (busy || !state || !connected) return;
  if (action === "reset" && !window.confirm("Reset scores, rounds and team names? You can undo this reset.")) return;
  if (action === "reset") payload.confirm = true;
  if (action === "end_game" && state.host.can_tiebreak && !window.confirm("Scores are tied. End as a draw without a tiebreak?")) return;
  busy = true;
  $("error").hidden = true;
  render(state);
  try {
    const response = await fetch("/api/action", {
      method: "POST", headers, body: JSON.stringify({action, payload, revision: state.revision}),
      signal: AbortSignal.timeout(6000),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "The action could not be applied.");
    if (action === "rename" || action === "reset") namesDirty = false;
    state = result;
  } catch (error) {
    $("error").textContent = error.message + " Review the panel before trying again.";
    $("error").hidden = false;
  } finally {
    busy = false;
    try { await refresh(true); } catch (error) { offline(error); }
  }
}

function offline(error) {
  connected = false;
  $("save-status").textContent = error.message || "Connection lost. Reconnecting…";
  $("save-status").classList.add("offline");
  document.querySelectorAll("button").forEach(button => { button.disabled = true; });
}

$("team-form").addEventListener("input", () => { namesDirty = true; });
$("team-form").addEventListener("submit", event => {
  event.preventDefault();
  act("rename", {teams: [$("name-0").value, $("name-1").value]});
});
$("undo").addEventListener("click", () => act("undo"));
$("reset").addEventListener("click", () => act("reset"));

async function poll() {
  if (!busy) {
    try { await refresh(); } catch (error) { offline(error); }
  }
  setTimeout(poll, 400);
}
poll();
