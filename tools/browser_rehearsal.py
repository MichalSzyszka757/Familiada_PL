r"""Optional real-browser rehearsal. Needs `pip install playwright` and local Edge.

Run from the project root: .venv\Scripts\python.exe tools/browser_rehearsal.py
No browser download is needed. Uses a temporary save, never the real game.
"""

import json
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import WSGIRequestHandler, make_server

from app import ROOT, create_app


class QuietHandler(WSGIRequestHandler):
    def log(self, *args, **kwargs):
        pass


def main():
    artifacts = ROOT / "test-results"
    artifacts.mkdir(exist_ok=True)
    errors = []
    with tempfile.TemporaryDirectory(prefix="rehearsal-", dir=artifacts) as temporary:
        app = create_app(state_path=Path(temporary) / "state.json")
        round_count = len(app.config["GAME"].questions["rounds"])
        opening_answers = app.config["GAME"].questions["rounds"][0]["answers"]
        faceoff_bank = sum(answer["points"] for answer in opening_answers[:2])
        steal_bank = sum(answer["points"] for answer in opening_answers[:3])
        expected_port = sum(sum(a["points"] for a in r["answers"]) * r["multiplier"]
                            for r in app.config["GAME"].questions["rounds"][1:])
        server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=QuietHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="msedge", headless=True, args=[
                    "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                    "--disable-backgrounding-occluded-windows",
                ])
                context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
                host, board = context.new_page(), context.new_page()
                for page in (host, board):
                    page.on("pageerror", lambda error: errors.append(str(error)))
                host.goto(base + "/host")
                board.goto(base + "/board")
                expect(host.locator("#save-status")).to_contain_text("saved")
                expect(board.locator("#welcome")).to_be_visible()
                board.screenshot(path=str(artifacts / "board-welcome.png"))
                host.screenshot(path=str(artifacts / "host-ready.png"), full_page=True)
                host.get_by_role("button", name="Start round 1").click()
                expect(board.locator("#question")).to_contain_text("Polish food")
                expect(board.locator(".answer-row.revealed")).to_have_count(0)
                assert opening_answers[0]["text"] not in board.locator("body").inner_text()
                host.get_by_role("button", name=f"Reveal: {opening_answers[0]['text']}, {opening_answers[0]['points']} points", exact=True).click()
                host.get_by_role("button", name="Team Port starts", exact=True).click()
                host.get_by_role("button", name=f"Reveal: {opening_answers[1]['text']}, {opening_answers[1]['points']} points", exact=True).click()
                expect(board.locator("#pot")).to_have_text(str(faceoff_bank))
                for _ in range(3):
                    host.get_by_role("button", name="Strike", exact=False).click()
                expect(board.locator("#message")).to_contain_text("Steal attempt")
                expect(board.locator(".strikes .hit")).to_have_count(3)
                board.screenshot(path=str(artifacts / "board-steal.png"))
                host.get_by_role("button", name=f"Reveal: {opening_answers[2]['text']}, {opening_answers[2]['points']} points", exact=True).click()
                host.get_by_role("button", name="Steal successful", exact=True).click()
                expect(board.locator("#score-1")).to_have_text(str(steal_bank))
                expect(board.locator("#score-0")).to_have_text("0")
                host.get_by_role("button", name="Undo last action", exact=False).click()
                expect(board.locator("#score-1")).to_have_text("0")
                host.get_by_role("button", name="Steal successful", exact=True).click()
                host.get_by_role("button", name=f"Reveal: {opening_answers[3]['text']}, {opening_answers[3]['points']} points", exact=True).click()
                expect(board.locator("#score-1")).to_have_text(str(steal_bank))
                expect(board.locator("#pot")).to_have_text(str(steal_bank))
                host.reload()
                expect(host.locator("#host-message")).to_contain_text(str(steal_bank))
                board.reload()
                expect(board.locator("#score-1")).to_have_text(str(steal_bank))
                host.get_by_role("button", name="Next round", exact=False).click()
                expect(board.locator("#welcome")).to_be_visible()
                public = context.request.get(base + "/api/board").json()
                assert public["question"] is None and public["answers"] == []

                for number in range(2, round_count + 1):
                    host.get_by_role("button", name=f"Start round {number}").click()
                    host.get_by_role("button", name="Team Port starts", exact=True).click()
                    answer_count = len(app.config["GAME"].current_round()["answers"])
                    for index in range(answer_count):
                        host.locator(".host-answer").nth(index).click()
                    expect(board.locator(".answer-row.revealed")).to_have_count(answer_count)
                    # Check all rows and the status fit without overlap at 1280×720.
                    box = board.locator("#answers").bounding_box()
                    status = board.locator("#round-status").bounding_box()
                    assert box["y"] + box["height"] <= status["y"] + 1
                    assert board.evaluate("document.documentElement.scrollHeight <= innerHeight")
                    for answer, row in zip(board.locator(".answer-text").all(), board.locator(".answer-row").all()):
                        text_box, row_box = answer.bounding_box(), row.bounding_box()
                        assert text_box["y"] >= row_box["y"]
                        assert text_box["y"] + text_box["height"] <= row_box["y"] + row_box["height"]
                    assert host.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    if number == round_count:
                        expect(board.locator("#multiplier")).to_have_text("×2")
                        board.screenshot(path=str(artifacts / "board-final-round.png"))
                        host.screenshot(path=str(artifacts / "host-final-round.png"), full_page=True)
                    host.get_by_role("button", name="Confirm team win", exact=True).click()
                    if number < round_count:
                        host.get_by_role("button", name="Next round", exact=False).click()
                host.get_by_role("button", name="End game", exact=False).click()
                expect(board.locator("#message")).to_have_text("Team Port wins!")
                expect(board.locator("#score-0")).to_have_text(str(expected_port))
                expect(board.locator("#score-1")).to_have_text(str(steal_bank))
                # Exercise the actual tiebreak UI on the same isolated game.
                game = app.config["GAME"]
                game.act("reset", {"confirm": True})
                for index in range(round_count):
                    game.act("start_round")
                    game.act("choose_team", {"team": 0})
                    for _ in range(3):
                        game.act("strike")
                    game.act("steal_fail")
                    if index < round_count - 1:
                        game.act("next_round")
                host.get_by_role("button", name="Start tiebreak", exact=False).click()
                expect(board.locator("#question")).to_have_text(game.questions["tiebreak"]["question"])
                host.locator(".host-answer").nth(0).click()
                host.get_by_role("button", name="Team Port wins tiebreak", exact=True).click()
                host.get_by_role("button", name="End game", exact=False).click()
                expect(board.locator("#message")).to_have_text("Team Port wins!")
                expect(board.locator("#score-0")).to_have_text("0")
                expect(board.locator("#score-1")).to_have_text("0")
                board.screenshot(path=str(artifacts / "board-tiebreak.png"))
                resumed = create_app(state_path=Path(temporary) / "state.json")
                assert resumed.config["GAME"].state == game.state
                assert not errors, errors
                print(json.dumps({"browser": "Microsoft Edge", "viewport": "1280x720",
                                  "rounds": round_count, "scores": [expected_port, steal_bank],
                                  "tiebreak": "passed", "resume": "passed", "javascript_errors": errors,
                                  "screenshots": str(artifacts)}, ensure_ascii=False))
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
