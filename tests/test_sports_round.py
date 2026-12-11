import copy
import json
from pathlib import Path

import pytest

from conftest import begin, clear_round
from game import Game, GameError


def test_thirteen_round_deck_keeps_double_points_for_last_round(questions):
    game = Game(questions)
    assert game.public_view()["round_count"] == 13
    assert "sportsperson" in questions["rounds"][2]["question"]
    assert [r["multiplier"] for r in questions["rounds"]] == [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2]
    for index in range(13):
        assert game.public_view()["question"] is None
        clear_round(game)
        if index < 12:
            with pytest.raises(GameError):
                game.act("end_game")
            game.act("next_round")
    game.act("end_game")
    assert game.state["scores"] == [1400, 0]


@pytest.mark.parametrize("old_count", [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15])
def test_existing_save_and_undo_migrate(questions, tmp_path, old_count):
    archive = Path(__file__).parent / "fixtures/before-crew-removal.json"
    old_questions = json.loads(archive.read_text(encoding="utf-8"))
    food_archive = Path(__file__).parent / "fixtures/before-first-food-edit.json"
    old_questions["rounds"][0] = json.loads(food_archive.read_text(encoding="utf-8"))
    grandma_archive = Path(__file__).parent / "fixtures/before-grandma-house-round.json"
    old_questions["rounds"][1] = json.loads(grandma_archive.read_text(encoding="utf-8"))
    archived = Path(__file__).parent / "fixtures/removed-christmas-round.json"
    old_questions["rounds"].insert(2, json.loads(archived.read_text(encoding="utf-8")))
    while len(old_questions["rounds"]) > old_count:
        old_questions["rounds"].pop(-2)
    if old_count == 14:
        old_questions["rounds"][12]["answers"][4] = {"text": "Net curtains", "points": 10, "note": "Firanki. Accept lace curtains or sheer curtains."}
    path = tmp_path / "save.json"
    old = Game(old_questions, path)
    begin(old)
    old.act("reveal", {"answer": 0})
    before = copy.deepcopy(old.state)
    resumed = Game(questions, path)
    assert resumed.state["round_index"] == 0
    assert resumed.state["scores"] == before["scores"]
    assert resumed.state["pot"] == sum(resumed.current_round()["answers"][i]["points"] for i in resumed.state["revealed"])
    assert resumed.state["revealed"] == before["revealed"]
    assert "Polish food" in resumed.current_round()["question"]
    resumed.act("undo")
    assert resumed.state["round_index"] == 0
    assert resumed.state["pot"] == 0
    assert path.with_name(path.name + ".before-sports-round.bak").exists()
    assert Game(questions, path).state == resumed.state


@pytest.mark.parametrize("old_index,new_index", [(7, 12), (11, 5)])
def test_swapped_round_save_and_undo_follow_the_question(questions, tmp_path, old_index, new_index):
    archived = Path(__file__).parent / "fixtures/before-wedding-seaside-swap.json"
    old_questions = json.loads(archived.read_text(encoding="utf-8"))
    path = tmp_path / "save.json"
    old = Game(old_questions, path)
    for _ in range(old_index):
        begin(old)
        for _ in range(3):
            old.act("strike")
        old.act("steal_fail")
        old.act("next_round")
    begin(old)
    old.act("reveal", {"answer": 0})
    resumed = Game(questions, path)
    assert resumed.state["round_index"] == new_index
    assert resumed.current_round()["question"] == old_questions["rounds"][old_index]["question"]
    assert resumed.state["scores"] == old.state["scores"]
    assert resumed.state["pot"] == old.state["pot"]
    assert Game(questions, path).state == resumed.state
    resumed.act("undo")
    assert resumed.state["round_index"] == new_index
    assert resumed.state["revealed"] == []


def test_swapping_regular_rounds_does_not_move_tiebreak(questions, tmp_path):
    archived = Path(__file__).parent / "fixtures/before-wedding-seaside-swap.json"
    path = tmp_path / "save.json"
    old = Game(json.loads(archived.read_text(encoding="utf-8")), path)
    for index in range(12):
        begin(old)
        for _ in range(3):
            old.act("strike")
        old.act("steal_fail")
        if index < 11:
            old.act("next_round")
    old.act("start_tiebreak")
    old.act("reveal", {"answer": 0})
    resumed = Game(questions, path)
    assert resumed.state["is_tiebreak"]
    assert resumed.state["round_index"] == 12
    assert resumed.state["revealed"] == [0]
    assert resumed.current_round() == questions["tiebreak"]


@pytest.mark.parametrize("phase", ["play", "resolved", "finished"])
def test_deleted_final_round_finishes_without_replaying_previous_round(questions, tmp_path, phase):
    archive = Path(__file__).parent / "fixtures/before-crew-removal.json"
    path = tmp_path / "save.json"
    old = Game(json.loads(archive.read_text(encoding="utf-8")), path)
    for _ in range(13):
        begin(old)
        for _ in range(3):
            old.act("strike")
        old.act("steal_fail")
        old.act("next_round")
    begin(old)
    old.act("reveal", {"answer": 0})
    if phase != "play":
        for index in range(1, 5):
            old.act("reveal", {"answer": index})
        old.act("award_clear")
    if phase == "finished":
        old.act("end_game")
    scores = old.state["scores"][:]
    resumed = Game(questions, path)
    assert resumed.state["phase"] == "finished"
    assert resumed.state["round_index"] == 5
    assert resumed.state["scores"] == scores
    assert resumed.state["revealed"] == []
    assert resumed.state["pot"] == 0
    assert "seaside" in resumed.current_round()["question"]
    assert Game(questions, path).state == resumed.state


@pytest.mark.parametrize("resolved", [False, True])
def test_tiebreak_save_survives_deleted_final_round(questions, tmp_path, resolved):
    archive = Path(__file__).parent / "fixtures/before-crew-removal.json"
    path = tmp_path / "save.json"
    old = Game(json.loads(archive.read_text(encoding="utf-8")), path)
    for index in range(14):
        begin(old)
        for _ in range(3):
            old.act("strike")
        old.act("steal_fail")
        if index < 13:
            old.act("next_round")
    old.act("start_tiebreak")
    old.act("reveal", {"answer": 0})
    if resolved:
        old.act("tiebreak_winner", {"team": 1})
    resumed = Game(questions, path)
    assert resumed.state["is_tiebreak"]
    assert resumed.state["round_index"] == 12
    assert resumed.state["phase"] == "faceoff"
    assert resumed.state["scores"] == [0, 0]
    assert resumed.state["revealed"] == []
    assert Game(questions, path).state == resumed.state


def test_tiebreak_available_only_after_thirteenth_round(questions):
    game = Game(questions)
    for index in range(13):
        begin(game)
        for _ in range(3):
            game.act("strike")
        game.act("steal_fail")
        assert game.host_view()["host"]["can_tiebreak"] == (index == 12)
        if index < 12:
            game.act("next_round")
    game.act("start_tiebreak")
    game.act("reveal", {"answer": 0})
    game.act("tiebreak_winner", {"team": 1})
    game.act("end_game")
    assert game.state["scores"] == [0, 0]
    assert game.state["game_winner"] == 1


@pytest.mark.parametrize("awarded", [False, True])
def test_removed_current_round_moves_to_next_question_safely(questions, tmp_path, awarded):
    archive = Path(__file__).parent / "fixtures/before-crew-removal.json"
    old_questions = json.loads(archive.read_text(encoding="utf-8"))
    food_archive = Path(__file__).parent / "fixtures/before-first-food-edit.json"
    old_questions["rounds"][0] = json.loads(food_archive.read_text(encoding="utf-8"))
    grandma_archive = Path(__file__).parent / "fixtures/before-grandma-house-round.json"
    old_questions["rounds"][1] = json.loads(grandma_archive.read_text(encoding="utf-8"))
    archived = Path(__file__).parent / "fixtures/removed-christmas-round.json"
    old_questions["rounds"].insert(2, json.loads(archived.read_text(encoding="utf-8")))
    path = tmp_path / "save.json"
    old = Game(old_questions, path)
    for _ in range(2):
        clear_round(old)
        old.act("next_round")
    begin(old)
    old.act("reveal", {"answer": 0})
    if awarded:
        for index in range(1, 5):
            old.act("reveal", {"answer": index})
        old.act("award_clear")
    scores = old.state["scores"][:]
    resumed = Game(questions, path)
    assert resumed.state["phase"] == "ready"
    assert resumed.state["round_index"] == 2
    assert resumed.state["scores"] == scores
    assert resumed.state["pot"] == 0
    assert resumed.state["revealed"] == []
    assert resumed.state["strikes"] == 0
    assert "sportsperson" in resumed.current_round()["question"]
    assert all(state["round_index"] < 2 for state in resumed.history)
    assert Game(questions, path).state == resumed.state


def test_grandma_answer_update_preserves_current_round_and_undo(questions, tmp_path):
    archive = Path(__file__).parent / "fixtures/before-crew-removal.json"
    old_questions = json.loads(archive.read_text(encoding="utf-8"))
    food_archive = Path(__file__).parent / "fixtures/before-first-food-edit.json"
    old_questions["rounds"][0] = json.loads(food_archive.read_text(encoding="utf-8"))
    archived = Path(__file__).parent / "fixtures/before-grandma-house-round.json"
    old_questions["rounds"][1] = json.loads(archived.read_text(encoding="utf-8"))
    path = tmp_path / "save.json"
    old = Game(old_questions, path)
    clear_round(old)
    old.act("next_round")
    begin(old)
    old.act("reveal", {"answer": 0})
    before = copy.deepcopy(old.state)
    resumed = Game(questions, path)
    assert resumed.state == {**before, "pot": 30}
    assert resumed.public_view()["answers"][0]["text"] == questions["rounds"][1]["answers"][0]["text"]
    assert resumed.public_view()["pot"] == 30
    resumed.act("undo")
    assert resumed.state["revealed"] == []
    assert resumed.state["pot"] == 0
    assert resumed.state["scores"] == before["scores"]
