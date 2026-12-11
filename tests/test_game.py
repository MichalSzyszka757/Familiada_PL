import copy
import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest

from conftest import begin, clear_round, final_round, tied_final
from game import Game, GameError, load_questions, validate_questions


def test_faceoff_has_no_strikes_and_answers_join_bank(game):
    game.act("start_round")
    with pytest.raises(GameError):
        game.act("strike")
    game.act("reveal", {"answer": 0})
    assert game.state["pot"] == 12
    assert game.state["scores"] == [0, 0]
    game.act("choose_team", {"team": 1})
    assert game.state["active_team"] == 1
    assert game.state["strikes"] == 0


def test_duplicate_reveal_does_not_add_points_or_history(game):
    begin(game)
    game.act("reveal", {"answer": 0})
    revision, history_size = game.revision, len(game.history)
    assert game.act("reveal", {"answer": 0}) is False
    assert game.state["pot"] == 12
    assert game.revision == revision
    assert len(game.history) == history_size


def test_three_strikes_trigger_steal_and_fourth_is_rejected(game):
    begin(game)
    for count in range(3):
        game.act("strike")
        assert game.state["strikes"] == count + 1
        assert game.state["phase"] == ("steal" if count == 2 else "play")
    assert "Steal attempt" in game.public_view()["message"]
    with pytest.raises(GameError):
        game.act("strike")
    assert game.state["strikes"] == 3


@pytest.mark.parametrize("success, expected", [(True, [0, 19]), (False, [12, 0])])
def test_steal_awards_correct_team_only_after_confirmation(game, success, expected):
    begin(game)
    game.act("reveal", {"answer": 0})
    for _ in range(3):
        game.act("strike")
    if success:
        game.act("reveal", {"answer": 1})
    assert game.state["scores"] == [0, 0]
    game.act("steal_success" if success else "steal_fail")
    assert game.state["scores"] == expected


def test_successful_steal_requires_one_new_answer(game):
    begin(game)
    game.act("reveal", {"answer": 0})
    for _ in range(3):
        game.act("strike")
    with pytest.raises(GameError):
        game.act("steal_success")
    game.act("reveal", {"answer": 0})
    assert game.state["steal_answer"] is None
    game.act("reveal", {"answer": 1})
    with pytest.raises(GameError):
        game.act("reveal", {"answer": 2})
    with pytest.raises(GameError):
        game.act("steal_fail")
    game.act("undo")
    game.act("steal_fail")
    assert game.state["scores"] == [12, 0]


def test_double_points_example_awards_48_to_stealing_team(game):
    final_round(game)
    baseline = game.state["scores"][:]
    begin(game)
    game.act("reveal", {"answer": 0})
    game.act("reveal", {"answer": 1})
    for _ in range(3):
        game.act("strike")
    game.act("reveal", {"answer": 2})
    assert game.state["pot"] == 24
    assert game.state["scores"] == baseline
    game.act("steal_success")
    assert game.state["scores"] == [baseline[0], baseline[1] + 48]
    assert game.state["awarded"] == 48
    assert game.public_view()["multiplier"] == 2


def test_double_points_on_failed_steal_and_clean_sweep(game):
    final_round(game)
    baseline = game.state["scores"][:]
    begin(game)
    game.act("reveal", {"answer": 0})
    for _ in range(3):
        game.act("strike")
    game.act("steal_fail")
    assert game.state["scores"][0] == baseline[0] + 24
    game.act("undo")
    for _ in range(3):
        game.act("undo")
    game.act("reveal", {"answer": 1})
    game.act("reveal", {"answer": 2})
    game.act("award_clear")
    assert game.state["scores"][0] == baseline[0] + 48


def test_cannot_confirm_early_or_add_strikes_after_clearing(game):
    begin(game)
    with pytest.raises(GameError):
        game.act("award_clear")
    for index in range(3):
        game.act("reveal", {"answer": index})
    with pytest.raises(GameError):
        game.act("strike")
    game.act("award_clear")
    assert game.state["scores"] == [24, 0]


@pytest.mark.parametrize("repeat", ["award_clear", "steal_success", "steal_fail"])
def test_round_can_be_awarded_only_once(game, repeat):
    clear_round(game)
    with pytest.raises(GameError):
        game.act(repeat)
    assert game.state["scores"] == [24, 0]


def test_reveal_after_resolution_keeps_bank_and_scores_fixed(game):
    begin(game)
    game.act("reveal", {"answer": 0})
    for _ in range(3):
        game.act("strike")
    game.act("steal_fail")
    game.act("reveal", {"answer": 1})
    game.act("reveal", {"answer": 2})
    assert game.state["scores"] == [12, 0]
    assert game.state["pot"] == 12
    assert game.state["awarded"] == 12
    assert len(game.state["revealed"]) == 3


def test_undo_awarded_points_and_reconfirm(game):
    clear_round(game)
    game.act("undo")
    assert game.state["scores"] == [0, 0]
    assert game.state["phase"] == "play"
    assert game.state["pot"] == 24
    game.act("award_clear")
    assert game.state["scores"] == [24, 0]


def test_resume_preserves_awarded_points_and_undo(game, small_questions):
    clear_round(game, team=1)
    resumed = Game(small_questions, game.state_path)
    assert resumed.host_view() == game.host_view()
    resumed.act("undo")
    assert resumed.state["scores"] == [0, 0]
    again = Game(small_questions, game.state_path)
    assert again.state["scores"] == [0, 0]
    again.act("award_clear")
    assert again.state["scores"] == [0, 24]


def test_save_failure_rolls_back_action_history_and_revision(game):
    begin(game)
    before, history, revision = copy.deepcopy(game.state), copy.deepcopy(game.history), game.revision
    with patch("game.os.replace", side_effect=OSError("disk is full")):
        with pytest.raises(GameError, match="action was not applied"):
            game.act("reveal", {"answer": 0})
    assert game.state == before
    assert game.history == history
    assert game.revision == revision


def test_undo_after_restarting_steal(game, small_questions):
    begin(game)
    for _ in range(3):
        game.act("strike")
    game.act("reveal", {"answer": 1})
    resumed = Game(small_questions, game.state_path)
    assert resumed.state["steal_answer"] == 1
    resumed.act("undo")
    resumed.act("steal_fail")
    assert resumed.state["scores"] == [0, 0]


def test_reset_requires_confirmation_and_can_be_undone(game):
    clear_round(game)
    with pytest.raises(GameError):
        game.act("reset")
    game.act("reset", {"confirm": True})
    assert game.state == game._new_state()
    game.act("undo")
    assert game.state["scores"] == [24, 0]


def test_next_round_hides_upcoming_question_and_undo_restores(game):
    with pytest.raises(GameError):
        game.act("next_round")
    clear_round(game)
    before = copy.deepcopy(game.state)
    game.act("next_round")
    view = game.public_view()
    assert view["phase"] == "ready"
    assert view["question"] is None
    assert view["answers"] == []
    assert view["scores"] == [24, 0]
    game.act("undo")
    assert game.state == before


def test_tiebreak_does_not_change_scores(game):
    with pytest.raises(GameError):
        game.act("start_tiebreak")
    tied_final(game)
    assert game.host_view()["host"]["can_tiebreak"]
    game.act("start_tiebreak")
    with pytest.raises(GameError):
        game.act("strike")
    game.act("reveal", {"answer": 0})
    game.act("reveal", {"answer": 2})
    game.act("tiebreak_winner", {"team": 1})
    assert game.state["scores"] == [0, 0]
    game.act("end_game")
    assert game.state["game_winner"] == 1
    assert game.state["scores"] == [0, 0]
    assert "Team Starboard wins" in game.public_view()["message"]
    game.act("undo")
    game.act("undo")
    assert game.state["game_winner"] is None
    assert game.state["phase"] == "faceoff"


def test_tie_can_end_as_draw(game):
    tied_final(game)
    game.act("end_game")
    assert game.state["game_winner"] is None
    assert "draw" in game.public_view()["message"]


def test_normal_game_finish_and_optional_missing_tiebreak(small_questions):
    small_questions["tiebreak"] = None
    game = Game(small_questions)
    final_round(game)
    clear_round(game)
    game.act("end_game")
    assert game.state["game_winner"] == 0
    assert game.state["scores"] == [96, 48]
    with pytest.raises(GameError):
        game.act("next_round")


@pytest.mark.parametrize("action,payload", [
    ("choose_team", {"team": -1}), ("reveal", {"answer": -1}),
    ("reveal", {"answer": True}), ("reveal", {"answer": 9}),
    ("choose_team", {"team": True}), ("end_game", {}), ("unknown", {}),
])
def test_invalid_actions_leave_state_unchanged(game, action, payload):
    game.act("start_round")
    previous = copy.deepcopy(game.state)
    with pytest.raises(GameError):
        game.act(action, payload)
    assert game.state == previous


def test_team_names_only_before_game(game):
    game.act("rename", {"teams": ["Łódź crew", "Pierogi patrol"]})
    assert game.state["teams"][0] == "Łódź crew"
    game.act("start_round")
    with pytest.raises(GameError):
        game.act("rename", {"teams": ["Another", "Name"]})


def test_stale_actions_cannot_double_strike(game):
    begin(game)
    revision = game.revision
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(game.act, "strike", expected_revision=revision) for _ in range(2)]
    results = []
    for future in futures:
        try:
            results.append(future.result())
        except GameError:
            results.append(False)
    assert results.count(True) == 1
    assert game.state["strikes"] == 1


def test_changed_points_cannot_overwrite_saved_game(game, small_questions):
    begin(game)
    small_questions["rounds"][0]["answers"][0]["points"] += 1
    with pytest.raises(GameError, match="questions have changed"):
        Game(small_questions, game.state_path)


def test_text_edits_resume_without_changing_scores_or_undo(game, small_questions):
    clear_round(game)
    before = copy.deepcopy(game.state)
    history = copy.deepcopy(game.history)
    small_questions["rounds"][0]["question"] = "An edited question?"
    small_questions["rounds"][0]["answers"][0]["text"] = "An edited answer"
    resumed = Game(small_questions, game.state_path)
    assert resumed.state == before
    assert resumed.history == history
    resumed.act("undo")
    assert resumed.state["scores"] == [0, 0]


@pytest.mark.parametrize("content", ["not JSON", "[]", '{"schema_version": 99}'])
def test_bad_save_is_reported_without_overwriting(tmp_path, small_questions, content):
    path = tmp_path / "corrupt.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(GameError, match="Cannot resume saved game"):
        Game(small_questions, path)
    assert path.read_text(encoding="utf-8") == content


def test_corrupt_state_fields_rejected(game, small_questions):
    begin(game)
    saved = json.loads(game.state_path.read_text(encoding="utf-8"))
    saved["state"]["revealed"] = [99]
    game.state_path.write_text(json.dumps(saved), encoding="utf-8")
    with pytest.raises(GameError, match="invalid revealed answers"):
        Game(small_questions, game.state_path)


@pytest.mark.parametrize("value", [0, -1, True, 2.5, "30", None])
def test_question_points_error_has_exact_location(questions, value):
    questions["rounds"][2]["answers"][1]["points"] = value
    with pytest.raises(GameError, match="Round 3, answer 2: points must be a positive integer"):
        validate_questions(questions)


def test_questions_reject_unsorted_answers(questions):
    questions["rounds"][0]["answers"][1]["points"] = 100
    with pytest.raises(GameError, match="ordered by points"):
        validate_questions(questions)


def test_demo_false_is_respected(questions):
    questions["demo"] = False
    assert not Game(questions).public_view()["demo"]


def test_json_syntax_error_and_unicode(tmp_path, questions):
    path = tmp_path / "questions.json"
    path.write_text('{"rounds": [}', encoding="utf-8")
    with pytest.raises(GameError, match="line 1, column"):
        load_questions(path)
    path.write_text(json.dumps(questions, ensure_ascii=False), encoding="utf-8-sig")
    assert load_questions(path)["rounds"][0]["answers"][1]["text"] == "Gołąbki"
