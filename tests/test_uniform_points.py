import json
from pathlib import Path

from conftest import begin
from game import Game


def previous_game(path):
    archive = Path(__file__).parent / "fixtures/before-uniform-points.json"
    return Game(json.loads(archive.read_text(encoding="utf-8")), path)


def test_all_questions_and_tiebreak_use_uniform_points(questions):
    for question in [*questions["rounds"], questions["tiebreak"]]:
        assert [answer["points"] for answer in question["answers"]] == [30, 25, 20, 15, 10]


def test_open_bank_reprices_without_awarding_points(questions, tmp_path):
    path = tmp_path / "save.json"
    old = previous_game(path)
    begin(old)
    old.act("reveal", {"answer": 0})
    old.act("reveal", {"answer": 1})
    resumed = Game(questions, path)
    assert resumed.state["pot"] == 55
    assert resumed.state["scores"] == old.state["scores"]
    assert resumed.state["revealed"] == [0, 1]
    resumed.act("undo")
    assert resumed.state["pot"] == 30
    assert Game(questions, path).state == resumed.state


def test_awarded_score_is_kept_and_undo_uses_new_bank(questions, tmp_path):
    path = tmp_path / "save.json"
    old = previous_game(path)
    begin(old)
    old.act("reveal", {"answer": 0})
    old.act("reveal", {"answer": 1})
    for _ in range(3):
        old.act("strike")
    old.act("reveal", {"answer": 2})
    old.act("steal_success")
    scores = old.state["scores"][:]
    resumed = Game(questions, path)
    assert resumed.state["scores"] == scores
    assert resumed.state["awarded"] == old.state["awarded"]
    resumed.act("undo")
    assert resumed.state["scores"] == [0, 0]
    assert resumed.state["pot"] == 75
    resumed.act("steal_success")
    assert resumed.state["scores"] == [0, 75]
