import json
from pathlib import Path

import pytest

from conftest import begin
from game import Game


def previous_game(path):
    archive = Path(__file__).parent / "fixtures/before-swear-words-round.json"
    return Game(json.loads(archive.read_text(encoding="utf-8")), path)


def finish_empty_round(game):
    begin(game)
    for _ in range(3):
        game.act("strike")
    game.act("steal_fail")


@pytest.mark.parametrize("old_index,new_index", [(9, 9), (10, 11), (11, 12)])
def test_insertion_preserves_current_question_points_and_undo(questions, tmp_path, old_index, new_index):
    path = tmp_path / "save.json"
    old = previous_game(path)
    for _ in range(old_index):
        finish_empty_round(old)
        old.act("next_round")
    begin(old)
    old.act("reveal", {"answer": 0})
    resumed = Game(questions, path)
    assert resumed.state["round_index"] == new_index
    assert resumed.current_round()["question"] == old.current_round()["question"]
    assert resumed.state["scores"] == old.state["scores"]
    assert resumed.state["pot"] == old.state["pot"]
    resumed.act("undo")
    assert resumed.state["round_index"] == new_index
    assert resumed.state["pot"] == 0
    assert Game(questions, path).state == resumed.state


def test_insertion_preserves_tiebreak_and_has_requested_answers(questions, tmp_path):
    path = tmp_path / "save.json"
    old = previous_game(path)
    for index in range(12):
        finish_empty_round(old)
        if index < 11:
            old.act("next_round")
    old.act("start_tiebreak")
    old.act("reveal", {"answer": 0})
    resumed = Game(questions, path)
    assert resumed.state["is_tiebreak"]
    assert resumed.state["round_index"] == 12
    assert resumed.state["revealed"] == [0]
    assert resumed.state["scores"] == [0, 0]
    swear_index = next(i for i, r in enumerate(questions["rounds"]) if "swear word" in r["question"])
    assert "night out" in questions["rounds"][swear_index + 1]["question"]
    assert [a["text"] for a in questions["rounds"][swear_index]["answers"]] == [
        "Chuj", "Ja pierdolę", "Cholera", "Kurwa mać", "Kurwa"
    ]
