"""The round around the kit's poll."""

import json
from subprocess import CompletedProcess

from remy import run


def a_round(monkeypatch, tmp_path, polled):
    """One round with one accepted request; returns its exit code and the kit commands it ran."""
    (tmp_path / "requests").mkdir()
    (tmp_path / "requests" / "5.json").write_text(json.dumps({"issue": 5}))
    commands = []

    def kit(*args):
        commands.append(args[0])
        return polled if args[0] == "poll" else CompletedProcess(args, 0, "sent", "")

    monkeypatch.setattr(run, "kit", kit)
    monkeypatch.setattr(run, "produce", lambda *args: True)
    return run.one_round(None, tmp_path), commands


def test_an_offer_not_accepted_does_not_stop_the_articles_already_accepted(monkeypatch, tmp_path):
    out = "status: trial\n#4: not accepted: gateway 409 expired\n#5: accepted, request unchanged\n"
    assert a_round(monkeypatch, tmp_path, CompletedProcess([], 3, out, "")) == (0, ["poll", "deliver"])


def test_a_poll_that_did_not_reach_the_gateway_stops_the_round(monkeypatch, tmp_path):
    polled = CompletedProcess([], 3, "", "error: cannot reach the gateway")
    assert a_round(monkeypatch, tmp_path, polled) == (3, ["poll"])
