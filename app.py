"""Local Flask server. Run one instance; all game rules live in game.py."""

import argparse
import secrets
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from game import Game, GameError, load_questions

ROOT = Path(__file__).resolve().parent


def create_app(questions_path=None, state_path=None, *, game=None):
    app = Flask(__name__)
    # Local servers often stay open while the event's visuals are adjusted.
    # Reload changed templates so new CSS cannot be paired with cached old HTML.
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.json.ensure_ascii = False
    game = game or Game(load_questions(questions_path or ROOT / "questions/main_questions.json"),
                        state_path if state_path is not None else ROOT / "data/game-state.json")
    app.config["GAME"] = game
    # This token prevents arbitrary web pages from posting game actions to localhost.
    # It is only embedded in /host; /board has no host credentials or hidden content.
    action_token = secrets.token_urlsafe(32)
    app.config["MAX_CONTENT_LENGTH"] = 4096

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    @app.get("/")
    @app.get("/host")
    def host():
        return render_template("host.html", action_token=action_token)

    @app.get("/board")
    def board():
        return render_template("board.html")

    @app.get("/api/board")
    def board_state():
        return jsonify(game.public_view())

    @app.get("/api/host")
    def host_state():
        if not secrets.compare_digest(request.headers.get("X-Host-Token", ""), action_token):
            return jsonify(error="Open /host to access the host panel."), 403
        return jsonify(game.host_view())

    @app.post("/api/action")
    def action():
        if not secrets.compare_digest(request.headers.get("X-Host-Token", ""), action_token):
            return jsonify(error="Host token missing or expired. Refresh /host."), 403
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or not isinstance(body.get("action"), str):
            return jsonify(error="Send an action as a JSON object."), 400
        if type(body.get("revision")) is not int:
            return jsonify(error="A valid game revision is required."), 400
        payload = body.get("payload", {})
        if not isinstance(payload, dict):
            return jsonify(error="Action payload must be an object."), 400
        try:
            game.act(body["action"], payload, expected_revision=body["revision"])
        except GameError as exc:
            return jsonify(error=str(exc)), 409
        return jsonify(game.host_view())

    return app


def main():
    parser = argparse.ArgumentParser(description="Familiada: Poland Edition — offline host panel and board")
    parser.add_argument("--questions", type=Path, default=ROOT / "questions/main_questions.json")
    parser.add_argument("--state", type=Path, default=ROOT / "data/game-state.json",
                        help="Local save file; use a different file for a separate game")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    try:
        app = create_app(args.questions, args.state)
    except GameError as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(f"Host:  http://127.0.0.1:{args.port}/host")
    print(f"Board: http://127.0.0.1:{args.port}/board")
    print(f"Save:  {args.state.resolve()}")
    app.run(host="127.0.0.1", port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
