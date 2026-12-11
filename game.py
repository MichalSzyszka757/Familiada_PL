"""Pure game rules, question validation and atomic local persistence (no Flask)."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import threading
from pathlib import Path


class GameError(ValueError):
    """An invalid game action or invalid local data."""


def load_questions(path):
    try:
        with Path(path).open(encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise GameError(f"Questions JSON, line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    except (OSError, UnicodeError) as exc:
        raise GameError(f"Cannot read questions: {exc}") from exc
    return validate_questions(data)


def validate_questions(data):
    if not isinstance(data, dict):
        raise GameError("Questions: expected a JSON object")
    if type(data.get("demo", False)) is not bool:
        raise GameError("Questions: demo must be true or false")
    title = data.get("title", "Familiada: Poland Edition")
    if not isinstance(title, str) or not title.strip() or len(title) > 100:
        raise GameError("Questions: title must contain 1–100 characters")
    rounds = data.get("rounds")
    if not isinstance(rounds, list) or not 1 <= len(rounds) <= 20:
        raise GameError("Questions: provide 1–20 regular rounds")

    def validate_round(item, label, multiplier):
        if not isinstance(item, dict):
            raise GameError(f"{label}: expected an object")
        question = item.get("question")
        if not isinstance(question, str) or not question.strip() or len(question) > 240:
            raise GameError(f"{label}: question must contain 1–240 characters")
        if type(item.get("multiplier")) is not int or item["multiplier"] != multiplier:
            raise GameError(f"{label}: multiplier must be {multiplier}")
        answers = item.get("answers")
        if not isinstance(answers, list) or not 3 <= len(answers) <= 5:
            raise GameError(f"{label}: provide 3–5 answers")
        cleaned, seen = [], set()
        for index, answer in enumerate(answers, 1):
            prefix = f"{label}, answer {index}"
            if not isinstance(answer, dict):
                raise GameError(f"{prefix}: expected an object")
            text = answer.get("text")
            if not isinstance(text, str) or not text.strip() or len(text) > 80:
                raise GameError(f"{prefix}: text must contain 1–80 characters")
            if text.strip().casefold() in seen:
                raise GameError(f"{prefix}: answer text must be unique")
            seen.add(text.strip().casefold())
            points = answer.get("points")
            if type(points) is not int or not 0 < points <= 10000:
                raise GameError(f"{prefix}: points must be a positive integer (maximum 10000)")
            if cleaned and points > cleaned[-1]["points"]:
                raise GameError(f"{prefix}: answers must be ordered by points, highest first")
            note = answer.get("note", "")
            if not isinstance(note, str):
                raise GameError(f"{prefix}: note must be text")
            cleaned.append({"text": text.strip(), "points": points, "note": note})
        return {"question": question.strip(), "multiplier": multiplier, "answers": cleaned}

    return {
        "title": title.strip(), "demo": data.get("demo", False),
        "rounds": [validate_round(r, f"Round {i + 1}", 2 if i == len(rounds) - 1 else 1)
                   for i, r in enumerate(rounds)],
        "tiebreak": (validate_round(data["tiebreak"], "Tiebreak", 1)
                     if data.get("tiebreak") is not None else None),
    }


class Game:
    SCHEMA_VERSION = 1
    MAX_UNDO = 200

    def __init__(self, questions, state_path=None):
        self.questions = validate_questions(questions)
        canonical = json.dumps(self.questions, ensure_ascii=False, sort_keys=True)
        self.fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        layout = copy.deepcopy(self.questions)
        for item in [*layout["rounds"], *([layout["tiebreak"]] if layout["tiebreak"] else [])]:
            item["answers"] = [{"points": answer["points"]} for answer in item["answers"]]
        self.layout_fingerprint = hashlib.sha256(json.dumps(
            layout, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        def scoring(item):
            return {"multiplier": item["multiplier"], "points": [a["points"] for a in item["answers"]]}
        score_layout = {"rounds": [scoring(item) for item in self.questions["rounds"]],
                        "tiebreak": scoring(self.questions["tiebreak"]) if self.questions["tiebreak"] else None}
        self.scoring_fingerprint = hashlib.sha256(json.dumps(
            score_layout, sort_keys=True).encode("utf-8")).hexdigest()
        self.state_path = Path(state_path) if state_path is not None else None
        self.lock = threading.RLock()
        self.state = self._new_state()
        self.history = []
        self.revision = 0
        if self.state_path and self.state_path.exists():
            self._load()

    @staticmethod
    def _new_state():
        return {
            "phase": "ready", "round_index": 0, "is_tiebreak": False,
            "teams": ["Team Port", "Team Starboard"], "scores": [0, 0],
            "revealed": [], "strikes": 0, "active_team": None,
            "pot": 0, "steal_answer": None, "round_winner": None,
            "awarded": 0, "result": None, "game_winner": None,
        }

    def current_round(self):
        if self.state["is_tiebreak"]:
            return self.questions["tiebreak"]
        return self.questions["rounds"][self.state["round_index"]]

    def _require(self, condition, message):
        if not condition:
            raise GameError(message)

    def _team(self, value):
        self._require(type(value) is int and value in (0, 1), "Choose a valid team")
        return value

    def act(self, action, payload=None, expected_revision=None):
        """Apply one transaction. A failed disk write rolls the entire action back."""
        payload = payload or {}
        with self.lock:
            if expected_revision is not None:
                self._require(type(expected_revision) is int and expected_revision == self.revision,
                              "The game changed. Review the refreshed panel and try again.")
            previous = copy.deepcopy(self.state)
            old_history, old_revision = self.history[:], self.revision
            try:
                if action == "undo":
                    self._require(bool(self.history), "There is no action to undo")
                    self.state = self.history.pop()
                elif action == "reset":
                    self._require(payload.get("confirm") is True, "Reset requires confirmation")
                    self.state = self._new_state()
                    self.history.append(previous)
                else:
                    self._apply(action, payload)
                    if self.state == previous:
                        return False
                    self.history.append(previous)
                self.history = self.history[-self.MAX_UNDO:]
                self.revision += 1
                self._save()
            except Exception:
                self.state, self.history, self.revision = previous, old_history, old_revision
                raise
            return True

    def _apply(self, action, payload):
        s = self.state
        phase = s["phase"]
        r = self.current_round()
        if action == "rename":
            self._require(phase == "ready" and s["round_index"] == 0, "Rename teams before starting the game")
            names = payload.get("teams")
            self._require(isinstance(names, list) and len(names) == 2 and
                          all(isinstance(n, str) and 1 <= len(n.strip()) <= 24 for n in names),
                          "Each team name must contain 1–24 characters")
            self._require(names[0].strip().casefold() != names[1].strip().casefold(), "Team names must be different")
            s["teams"] = [n.strip() for n in names]
        elif action == "start_round":
            self._require(phase == "ready", "This round has already started")
            s["phase"] = "faceoff"
        elif action == "choose_team":
            self._require(phase == "faceoff" and not s["is_tiebreak"], "Choose the active team during a regular face-off")
            s["active_team"] = self._team(payload.get("team"))
            s["phase"] = "play"
        elif action == "reveal":
            self._require(phase in ("faceoff", "play", "steal", "resolved", "finished"), "Start the round before revealing answers")
            index = payload.get("answer")
            self._require(type(index) is int and 0 <= index < len(r["answers"]), "Choose a valid answer")
            if index in s["revealed"]:
                return
            if phase == "steal":
                self._require(s["steal_answer"] is None, "Only one answer is allowed in a steal attempt. Undo to correct it.")
                s["steal_answer"] = index
            s["revealed"].append(index)
            if phase in ("faceoff", "play", "steal") and not s["is_tiebreak"]:
                s["pot"] += r["answers"][index]["points"]
        elif action == "strike":
            self._require(phase == "play" and len(s["revealed"]) < len(r["answers"]), "Strikes are only available during team play with hidden answers")
            s["strikes"] += 1
            if s["strikes"] == 3:
                s["phase"] = "steal"
        elif action == "award_clear":
            self._require(phase == "play" and len(s["revealed"]) == len(r["answers"]), "Reveal the whole board before confirming a clean sweep")
            self._award(s["active_team"], "clear")
        elif action == "steal_success":
            self._require(phase == "steal" and s["steal_answer"] is not None, "Reveal one new answer before confirming a successful steal")
            self._award(1 - s["active_team"], "steal_success")
        elif action == "steal_fail":
            self._require(phase == "steal" and s["steal_answer"] is None, "Undo the steal answer before marking the steal as failed")
            self._award(s["active_team"], "steal_fail")
        elif action == "next_round":
            self._require(phase == "resolved" and not s["is_tiebreak"] and s["round_index"] < len(self.questions["rounds"]) - 1,
                          "Resolve the current round before moving to the next regular round")
            teams, scores, index = s["teams"], s["scores"], s["round_index"] + 1
            self.state = self._new_state()
            self.state.update(teams=teams, scores=scores, round_index=index)
        elif action == "start_tiebreak":
            self._require(self._can_tiebreak(), "A tiebreak is available after the final round when scores are tied")
            teams, scores = s["teams"], s["scores"]
            self.state = self._new_state()
            self.state.update(teams=teams, scores=scores, round_index=len(self.questions["rounds"]) - 1, is_tiebreak=True, phase="faceoff")
        elif action == "tiebreak_winner":
            self._require(s["is_tiebreak"] and phase == "faceoff" and bool(s["revealed"]), "Reveal at least one tiebreak answer before choosing the winner")
            winner = self._team(payload.get("team"))
            s.update(round_winner=winner, game_winner=winner, result="tiebreak", phase="resolved")
        elif action == "end_game":
            self._require(phase == "resolved" and (s["round_index"] == len(self.questions["rounds"]) - 1 or s["is_tiebreak"]), "Complete all rounds before ending the game")
            if not s["is_tiebreak"]:
                s["game_winner"] = None if s["scores"][0] == s["scores"][1] else int(s["scores"][1] > s["scores"][0])
            s["phase"] = "finished"
        else:
            raise GameError("Unknown action")

    def _award(self, team, result):
        s = self.state
        self._require(s["phase"] in ("play", "steal") and s["round_winner"] is None,
                      "The round has already been awarded")
        amount = s["pot"] * self.current_round()["multiplier"]
        s["scores"][team] += amount
        s.update(round_winner=team, awarded=amount, result=result, phase="resolved")

    def _can_tiebreak(self):
        s = self.state
        return (s["phase"] == "resolved" and s["round_index"] == len(self.questions["rounds"]) - 1 and
                not s["is_tiebreak"] and s["scores"][0] == s["scores"][1] and
                self.questions["tiebreak"] is not None)

    def _message(self):
        s = self.state
        phase = s["phase"]
        if phase == "ready":
            return "Welcome aboard!" if s["round_index"] == 0 else "Next round coming up"
        if phase == "finished":
            return (f"{s['teams'][s['game_winner']]} wins!" if s["game_winner"] is not None else "It’s a draw!")
        if phase == "faceoff":
            return "Tiebreak · highest answer wins · no score change" if s["is_tiebreak"] else "Face-off · one player from each team"
        if phase == "steal":
            return f"Steal attempt · {s['teams'][1 - s['active_team']]}"
        if phase == "resolved":
            name = s["teams"][s["round_winner"]]
            if s["is_tiebreak"]:
                return f"{name} wins the tiebreak!"
            prefix = {"clear": "Board cleared", "steal_success": "Steal successful", "steal_fail": "Steal failed"}[s["result"]]
            return f"{prefix} · {name} +{s['awarded']}"
        if len(s["revealed"]) == len(self.current_round()["answers"]):
            return "Board cleared · awaiting confirmation"
        return f"{s['teams'][s['active_team']]} · your turn"

    def _public(self):
        """An explicit allowlist: never send concealed text, points, notes or future questions."""
        s = self.state
        started = s["phase"] != "ready"
        r = self.current_round() if started else None
        answers = []
        if r:
            for index, answer in enumerate(r["answers"]):
                entry = {"number": index + 1, "revealed": index in s["revealed"]}
                if entry["revealed"]:
                    entry.update(text=answer["text"], points=answer["points"])
                answers.append(entry)
        return {
            "title": self.questions["title"], "demo": self.questions["demo"],
            "revision": self.revision, "phase": s["phase"],
            "round_number": s["round_index"] + 1, "round_count": len(self.questions["rounds"]),
            "is_tiebreak": s["is_tiebreak"], "question": r["question"] if r else None,
            "answers": answers, "teams": s["teams"][:], "scores": s["scores"][:],
            "active_team": s["active_team"], "strikes": s["strikes"],
            "pot": s["pot"], "multiplier": r["multiplier"] if r else None,
            "awarded": s["awarded"], "round_winner": s["round_winner"],
            "game_winner": s["game_winner"], "message": self._message(),
        }

    def public_view(self):
        with self.lock:
            return self._public()

    def host_view(self):
        with self.lock:
            view = self._public()
            r = self.current_round()
            view["host"] = {
                "question": r["question"], "answers": copy.deepcopy(r["answers"]),
                "can_undo": bool(self.history), "can_tiebreak": self._can_tiebreak(),
                "steal_answer": self.state["steal_answer"],
            }
            return view

    def _save(self):
        if self.state_path is None:
            return
        data = {"schema_version": self.SCHEMA_VERSION, "questions_fingerprint": self.fingerprint,
                "questions_scoring_fingerprint": self.scoring_fingerprint,
                "state": self.state, "history": self.history, "revision": self.revision}
        temporary = self.state_path.with_name(self.state_path.name + ".tmp")
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            with temporary.open("w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.state_path)
        except OSError as exc:
            raise GameError(f"Cannot save game; action was not applied: {exc}") from exc

    def _validate_saved_state(self, s):
        """Reject corrupt local state instead of silently starting a new game."""
        if not isinstance(s, dict) or set(s) != set(self._new_state()):
            raise ValueError("invalid state fields")
        if s["phase"] not in ("ready", "faceoff", "play", "steal", "resolved", "finished"):
            raise ValueError("invalid phase")
        if type(s["round_index"]) is not int or not 0 <= s["round_index"] < len(self.questions["rounds"]):
            raise ValueError("invalid round index")
        if type(s["is_tiebreak"]) is not bool or (s["is_tiebreak"] and not self.questions["tiebreak"]):
            raise ValueError("invalid tiebreak")
        for field in ("active_team", "round_winner", "game_winner"):
            if s[field] is not None and (type(s[field]) is not int or s[field] not in (0, 1)):
                raise ValueError(f"invalid {field}")
        if not isinstance(s["teams"], list) or len(s["teams"]) != 2 or not all(isinstance(x, str) and 1 <= len(x) <= 24 for x in s["teams"]):
            raise ValueError("invalid teams")
        if not isinstance(s["scores"], list) or len(s["scores"]) != 2 or not all(type(x) is int and x >= 0 for x in s["scores"]):
            raise ValueError("invalid scores")
        if type(s["strikes"]) is not int or not 0 <= s["strikes"] <= 3:
            raise ValueError("invalid strikes")
        for field in ("pot", "awarded"):
            if type(s[field]) is not int or s[field] < 0:
                raise ValueError(f"invalid {field}")
        r = self.questions["tiebreak"] if s["is_tiebreak"] else self.questions["rounds"][s["round_index"]]
        revealed = s["revealed"]
        if not isinstance(revealed, list) or not all(type(x) is int and 0 <= x < len(r["answers"]) for x in revealed) or len(set(revealed)) != len(revealed):
            raise ValueError("invalid revealed answers")
        if s["steal_answer"] is not None and (type(s["steal_answer"]) is not int or s["steal_answer"] not in revealed):
            raise ValueError("invalid steal answer")
        if s["result"] not in (None, "clear", "steal_success", "steal_fail", "tiebreak"):
            raise ValueError("invalid result")
        if s["phase"] in ("play", "steal") and (s["active_team"] is None or s["is_tiebreak"]):
            raise ValueError("missing active team")
        if s["phase"] == "steal" and s["strikes"] != 3:
            raise ValueError("invalid steal phase")
        if s["phase"] == "resolved" and s["round_winner"] is None:
            raise ValueError("missing round winner")

    def _load(self):
        try:
            with self.state_path.open(encoding="utf-8") as handle:
                saved = json.load(handle)
            if not isinstance(saved, dict) or saved.get("schema_version") != self.SCHEMA_VERSION:
                raise ValueError("unsupported state format")
            migrated = False
            if saved.get("questions_fingerprint") != self.fingerprint:
                # Only explicitly registered, exact deck versions can migrate.
                migration_path = Path(__file__).parent / "migrations/save-migrations.json"
                migrations = json.loads(migration_path.read_text(encoding="utf-8")) if migration_path.exists() else []
                if saved.get("questions_scoring_fingerprint") == self.scoring_fingerprint:
                    # Text edits keep the existing answer slots and their scoring intact.
                    migrations.append({"from": saved["questions_fingerprint"],
                                       "to": self.fingerprint, "insert_at": []})
                for migration in migrations:
                    if (migration["from"] == saved.get("questions_fingerprint") and
                            (migration["to"] == self.fingerprint or
                             migration.get("to_layout") == self.layout_fingerprint or
                             migration.get("to_scoring") == self.scoring_fingerprint)):
                        insertions = migration["insert_at"]
                        if isinstance(insertions, int):
                            insertions = [insertions]
                        removals = migration.get("remove_at", [])
                        post_operations = migration.get("post_operations", [])
                        post_insertions = sum(op["action"] == "insert" for op in post_operations)
                        remaining_round_count = len(self.questions["rounds"]) - len(insertions) + len(removals) - post_insertions
                        for insertion in insertions:
                            remaining_round_count += 1
                            for state in [saved["state"], *saved["history"]]:
                                if state["round_index"] >= insertion:
                                    state["round_index"] += 1
                        for removal in removals:
                            remaining_round_count -= 1
                            # Do not replay actions from the deleted question on its successor.
                            saved["history"] = [state for state in saved["history"]
                                                if state["round_index"] != removal or state["is_tiebreak"]]
                            if saved["state"]["round_index"] == removal:
                                previous = saved["state"]
                                if previous["is_tiebreak"]:
                                    previous["round_index"] = min(removal, remaining_round_count - 1)
                                else:
                                    saved["state"] = self._new_state()
                                    saved["state"].update(teams=previous["teams"], scores=previous["scores"],
                                                          round_index=min(removal, remaining_round_count - 1))
                                    if removal >= remaining_round_count:
                                        scores = previous["scores"]
                                        saved["state"].update(phase="finished", game_winner=(
                                            None if scores[0] == scores[1] else int(scores[1] > scores[0])))
                            for state in [saved["state"], *saved["history"]]:
                                if state["round_index"] > removal:
                                    state["round_index"] -= 1
                                elif state["is_tiebreak"] and state["round_index"] == removal:
                                    state["round_index"] = min(removal, remaining_round_count - 1)
                        for first, second in migration.get("swap_rounds", []):
                            for state in [saved["state"], *saved["history"]]:
                                if not state["is_tiebreak"]:
                                    if state["round_index"] == first:
                                        state["round_index"] = second
                                    elif state["round_index"] == second:
                                        state["round_index"] = first
                        for source, target in migration.get("move_rounds", []):
                            for state in [saved["state"], *saved["history"]]:
                                if not state["is_tiebreak"]:
                                    index = state["round_index"]
                                    if index == source:
                                        state["round_index"] = target
                                    elif target <= index < source:
                                        state["round_index"] += 1
                                    elif source < index <= target:
                                        state["round_index"] -= 1
                        if migration.get("reset_tiebreak"):
                            saved["history"] = [state for state in saved["history"] if not state["is_tiebreak"]]
                            if saved["state"]["is_tiebreak"]:
                                previous = saved["state"]
                                saved["state"] = self._new_state()
                                saved["state"].update(teams=previous["teams"], scores=previous["scores"],
                                                      round_index=remaining_round_count - 1,
                                                      is_tiebreak=True, phase="faceoff")
                        for operation in post_operations:
                            if operation["action"] != "insert":
                                raise ValueError("unsupported migration operation")
                            for state in [saved["state"], *saved["history"]]:
                                if state["round_index"] >= operation["index"]:
                                    state["round_index"] += 1
                        if migration.get("reprice_open_pots"):
                            for state in [saved["state"], *saved["history"]]:
                                if state["is_tiebreak"]:
                                    state["pot"] = 0
                                elif state["phase"] in ("faceoff", "play", "steal"):
                                    answers = self.questions["rounds"][state["round_index"]]["answers"]
                                    state["pot"] = sum(answers[i]["points"] for i in state["revealed"])
                        saved["questions_fingerprint"] = self.fingerprint
                        saved["revision"] += 1
                        migrated = True
                        break
                if not migrated:
                    raise ValueError("questions have changed; restore the original questions or use --state with a new filename")
            if type(saved.get("revision")) is not int or saved["revision"] < 0:
                raise ValueError("invalid revision")
            history = saved.get("history")
            if not isinstance(history, list) or len(history) > self.MAX_UNDO:
                raise ValueError("invalid undo history")
            self._validate_saved_state(saved["state"])
            for state in history:
                self._validate_saved_state(state)
            self.state, self.history, self.revision = saved["state"], history, saved["revision"]
            if migrated:
                shutil.copy2(self.state_path, self.state_path.with_name(
                    self.state_path.name + ".before-question-update.bak"))
                backup = self.state_path.with_name(self.state_path.name + ".before-sports-round.bak")
                if not backup.exists():
                    shutil.copy2(self.state_path, backup)
                self._save()
        except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
            raise GameError(f"Cannot resume saved game ({self.state_path}): {exc}. Keep a backup and use a new --state file to start fresh.") from exc
