"use strict";

const $ = (id) => document.getElementById(id);
let lastRevision = -1;

// A running local server may still have the original template cached.
// Upgrade its illustration too, so refreshing the board is sufficient.
function updateWelcomeArtwork() {
  const oldBoat = document.querySelector("#welcome .hero-boat");
  if (!oldBoat) return;
  const frame = document.createElement("div");
  frame.className = "hero-art";
  const artwork = document.createElement("img");
  artwork.className = "hero-royalistiq";
  artwork.src = "/static/royalistiq.png";
  artwork.alt = "Royalistiq racing artwork on a hydrofoil hull";
  frame.append(artwork);
  oldBoat.replaceWith(frame);
}

updateWelcomeArtwork();
const welcomeTitle = document.querySelector("#welcome h1");
if (welcomeTitle) {
  const translation = document.createElement("em");
  translation.textContent = "POLAND MOUNTAIN.";
  welcomeTitle.replaceChildren(document.createTextNode("POLSKA GÓRĄ"), document.createElement("br"), translation);
  if (!document.querySelector(".poland-gallery")) {
    const gallery = document.createElement("div");
    gallery.className = "poland-gallery";
    gallery.setAttribute("aria-label", "Polish team spirit");
    for (const [file, alt] of [
      ["pudzian-victory.jpg", "Mariusz Pudzianowski celebrating with his arms raised"],
      ["polish-cutlet.jpeg", "A Poland-shaped cutlet with the caption Najbardziej polski kotlet"],
      ["polska-gora.jpg", "Mariusz Pudzianowski in front of a Polska górą banner"],
    ]) {
      const photo = document.createElement("img");
      photo.src = `/static/${file}`;
      photo.alt = alt;
      gallery.append(photo);
    }
    welcomeTitle.after(gallery);
  }
}

function render(state) {
  const railFooter = document.querySelector(".rail-footer");
  if (railFooter && !railFooter.dataset.updated) {
    const mark = document.createElement("span");
    mark.className = "surge-waves";
    mark.setAttribute("aria-hidden", "true");
    const signature = document.createElement("span");
    signature.className = "surge-signature";
    const name = document.createElement("strong");
    name.textContent = "SURGE";
    const description = document.createElement("span");
    description.textContent = "METHANOL FOILING TEAM";
    signature.append(name, description);
    railFooter.replaceChildren(mark, signature);
    railFooter.dataset.updated = "true";
  }
  const ready = state.phase === "ready";
  document.body.dataset.phase = state.phase;
  const eventLabel = document.querySelector(".event-label");
  if (eventLabel) eventLabel.textContent = "SURGE TWENTE";
  $("round-label").textContent = state.is_tiebreak ? "TIEBREAK" : `ROUND ${String(state.round_number).padStart(2, "0")} / ${String(state.round_count).padStart(2, "0")}`;
  $("welcome").hidden = !ready;
  $("question-zone").hidden = ready;
  $("welcome-copy").textContent = state.round_number === 1
    ? "Two crews. Find the most popular answers."
    : `Take a breath, crews. Round ${state.round_number} is coming up.`;
  $("demo-notice").hidden = !state.demo;
  $("demo-footer").textContent = state.demo ? "DEMO POINTS · NO SURVEY CONDUCTED" : "";
  $("pot").textContent = state.pot;
  $("multiplier").textContent = state.multiplier ? `×${state.multiplier}` : "—";
  $("multiplier").classList.toggle("double", state.multiplier === 2);
  $("pot-caption").textContent = state.is_tiebreak ? "Face-off only · no points awarded" : state.phase === "resolved" || state.phase === "finished"
    ? `${state.awarded} points awarded` : "Points waiting to be won";
  for (let i = 0; i < 2; i++) {
    const active = ["play", "steal"].includes(state.phase) && state.active_team === i;
    const stealing = state.phase === "steal" && state.active_team !== i;
    const winner = ["resolved", "finished"].includes(state.phase) && (state.phase === "finished" ? state.game_winner : state.round_winner) === i;
    $(`team-name-${i}`).textContent = state.teams[i];
    $(`score-${i}`).textContent = state.scores[i];
    $(`team-${i}`).classList.toggle("active", active || stealing || winner);
    $(`team-status-${i}`).textContent = winner ? "WINNING CREW" : stealing ? "STEAL ATTEMPT" : active ? "AT THE HELM" : "Standing by";
  }
  if (!ready) {
    $("question").textContent = state.question;
    $("question-label").textContent = state.is_tiebreak ? "THE DECIDING QUESTION" : "THE QUESTION";
    $("answer-count").textContent = `${state.answers.length} ANSWERS`;
    const fragment = document.createDocumentFragment();
    state.answers.forEach((answer) => {
      const row = document.createElement("div");
      row.className = `answer-row${answer.revealed ? " revealed" : ""}`;
      const rank = document.createElement("span");
      rank.className = "answer-rank";
      rank.textContent = String(answer.number).padStart(2, "0");
      row.append(rank);
      const text = document.createElement("span");
      text.className = answer.revealed ? "answer-text" : "answer-mask";
      text.textContent = answer.revealed ? answer.text : "••••••••••";
      row.append(text);
      if (answer.revealed) {
        const points = document.createElement("strong");
        points.className = "answer-points";
        points.textContent = answer.points;
        row.append(points);
      }
      fragment.append(row);
    });
    $("answers").replaceChildren(fragment);
  }
  $("strikes").setAttribute("aria-label", `${state.strikes} strikes`);
  [...$("strikes").children].forEach((el, i) => el.classList.toggle("hit", i < state.strikes));
  $("message").textContent = state.message;
  $("round-status").classList.toggle("stealing", state.phase === "steal");
  $("round-status").classList.toggle("resolved", ["resolved", "finished"].includes(state.phase));
}

async function poll() {
  try {
    const response = await fetch("/api/board", {cache: "no-store", signal: AbortSignal.timeout(3000)});
    if (!response.ok) throw new Error("Board unavailable");
    const state = await response.json();
    $("connection").hidden = true;
    if (state.revision !== lastRevision) {
      render(state);
      lastRevision = state.revision;
    }
  } catch (_) {
    $("connection").hidden = false;
  } finally {
    setTimeout(poll, 400);
  }
}
poll();
