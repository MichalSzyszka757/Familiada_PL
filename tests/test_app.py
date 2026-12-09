import json

import pytest

from app import create_app
from conftest import clear_round


def post(client, headers, game, action, payload=None):
    return client.post("/api/action", headers=headers, json={
        "action": action, "payload": payload or {}, "revision": game.revision,
    })


def test_pages_and_local_assets_work(client_and_headers):
    client, _ = client_and_headers
    for path in ("/", "/host", "/board", "/static/style.css", "/static/host.js", "/static/board.js", "/static/boat.svg"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
    board = client.get("/board").get_data(as_text=True)
    assert "host-token" not in board
    assert "host.js" not in board
    assert "Undo last action" not in board
    assert "https://" not in board


def test_public_view_has_no_hidden_data_or_future_question(client_and_headers, game):
    client, headers = client_and_headers
    welcome = client.get("/api/board").get_json()
    assert welcome["question"] is None
    assert welcome["answers"] == []
    post(client, headers, game, "start_round")
    view = client.get("/api/board").get_json()
    assert all(set(answer) == {"number", "revealed"} for answer in view["answers"])
    raw = json.dumps(view)
    assert "First" not in raw and "A private host note" not in raw
    assert game.questions["rounds"][1]["question"] not in raw
    host = client.get("/api/host", headers=headers).get_json()
    assert host["host"]["answers"][0]["note"] == "A private host note"
    post(client, headers, game, "reveal", {"answer": 0})
    public = client.get("/api/board").get_json()
    assert public["answers"][0] == {"number": 1, "revealed": True, "text": "First", "points": 12}
    assert "Second" not in json.dumps(public)
    assert "note" not in json.dumps(public)


def test_host_credentials_and_invalid_requests(client_and_headers, game):
    client, headers = client_and_headers
    assert client.get("/api/host").status_code == 403
    assert client.post("/api/action", json={"action": "start_round"}).status_code == 403
    for body in ([], {}, {"action": "strike"}, {"action": "strike", "revision": True},
                 {"action": "strike", "revision": 0, "payload": []}):
        assert client.post("/api/action", headers=headers, json=body).status_code == 400
    response = post(client, headers, game, "strike")
    assert response.status_code == 409
    assert game.state["strikes"] == 0


def test_double_submit_rejected_by_revision(client_and_headers, game):
    client, headers = client_and_headers
    post(client, headers, game, "start_round")
    post(client, headers, game, "choose_team", {"team": 0})
    body = {"action": "strike", "revision": game.revision}
    assert client.post("/api/action", headers=headers, json=body).status_code == 200
    assert client.post("/api/action", headers=headers, json=body).status_code == 409
    assert game.state["strikes"] == 1


def test_full_five_round_rehearsal_via_flask(client_and_headers, game, small_questions):
    client, headers = client_and_headers
    assert post(client, headers, game, "rename", {"teams": ["Hydrofoils", "Pierogi"]}).status_code == 200
    for round_index in range(5):
        assert client.get("/host").status_code == 200
        assert client.get("/board").status_code == 200
        assert post(client, headers, game, "start_round").status_code == 200
        # A face-off reveal, followed by a failed steal in the first round and successful steals later.
        post(client, headers, game, "reveal", {"answer": 0})
        post(client, headers, game, "choose_team", {"team": 0})
        for _ in range(3):
            assert post(client, headers, game, "strike").status_code == 200
        if round_index == 0:
            assert post(client, headers, game, "steal_fail").status_code == 200
        else:
            post(client, headers, game, "reveal", {"answer": 1})
            assert post(client, headers, game, "steal_success").status_code == 200
        awarded = client.get("/api/board").get_json()
        post(client, headers, game, "reveal", {"answer": 2})
        assert client.get("/api/board").get_json()["scores"] == awarded["scores"]
        if round_index < 4:
            assert post(client, headers, game, "next_round").status_code == 200
            assert client.get("/api/board").get_json()["question"] is None
    assert post(client, headers, game, "end_game").status_code == 200
    assert game.state["scores"] == [12, 95]
    assert "Pierogi wins!" == client.get("/api/board").get_json()["message"]
    # A fresh Flask server resumes the same state and keeps the undo history.
    restarted = create_app(game.state_path.parent / "unused.json", game.state_path,
                           game=type(game)(small_questions, game.state_path))
    assert restarted.test_client().get("/api/board").get_json()["scores"] == [12, 95]


def test_all_rounds_and_tiebreak_stay_private_until_started(client_and_headers, game):
    client, headers = client_and_headers
    for round_index in range(5):
        assert client.get("/api/board").get_json()["question"] is None
        clear_round(game, team=round_index % 2)
        raw = client.get("/api/board").get_data(as_text=True)
        assert game.questions["tiebreak"]["question"] not in raw
        if round_index < 4:
            assert game.questions["rounds"][round_index + 1]["question"] not in raw
            post(client, headers, game, "next_round")
