import copy
import re

import pytest

from app import ROOT, create_app
from game import Game, load_questions


@pytest.fixture
def questions():
    return load_questions(ROOT / "questions/main_questions.json")


@pytest.fixture
def small_questions(questions):
    """The scoring example from the brief, with three answers per round."""
    data = copy.deepcopy(questions)
    data["rounds"] = data["rounds"][:4] + data["rounds"][-1:]
    for r in data["rounds"]:
        r["answers"] = [
            {"text": "First", "points": 12, "note": "A private host note"},
            {"text": "Second", "points": 7},
            {"text": "Third", "points": 5},
        ]
    return data


@pytest.fixture
def game(small_questions, tmp_path):
    return Game(small_questions, tmp_path / "save.json")


@pytest.fixture
def client_and_headers(game):
    app = create_app(game=game)
    app.config["TESTING"] = True
    client = app.test_client()
    html = client.get("/host").get_data(as_text=True)
    token = re.search(r'name="host-token" content="([^"]+)"', html)[1]
    return client, {"X-Host-Token": token}


def begin(game, team=0):
    game.act("start_round")
    game.act("choose_team", {"team": team})


def clear_round(game, team=0):
    begin(game, team)
    for index in range(len(game.current_round()["answers"])):
        game.act("reveal", {"answer": index})
    game.act("award_clear")


def final_round(game):
    for i in range(4):
        clear_round(game, team=i % 2)
        game.act("next_round")


def tied_final(game):
    # Four empty banks, then a final empty bank: a legitimate zero-point tie.
    for index in range(5):
        begin(game)
        for _ in range(3):
            game.act("strike")
        game.act("steal_fail")
        if index < 4:
            game.act("next_round")
