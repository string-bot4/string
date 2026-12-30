import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from remy.openrouter import MODEL, ModelError, provider_of
from remy.run import expired
from remy.steps import (NO_REASONING, REASONING, Spend, ask_for_delivery, dedupe, find_sources, loads_object, problems_of, read_sources,
                        response_text_and_citations, with_fixed_fields, write)

REQUEST = {"issue": 5, "title": "Chips", "topic_id": "2026-12-21-chips", "subcategory": "tech/hardware",
           "languages": "en, it", "trial": True}
SKELETON = {"schema_version": "2.2", "topic_id": "2026-12-21-chips", "versions": {"en": {}, "it": {}},
            "generation": {"provider": "deepseek", "model": "deepseek-v4.1-flash-1214", "generated_at": "x"},
            "ai_disclosure": {"generated_by_ai": True}}


def responses_reply(text, urls):
    return {"output": [{"type": "web_search_call"},
                       {"type": "message", "content": [{"type": "output_text", "text": text, "annotations": [
                           {"type": "url_citation", "url": u, "title": "t"} for u in urls]}]}],
            "usage": {"cost": 0.01}}


def test_sources_are_the_listed_then_the_cited_addresses_without_repeats():
    calls = []

    def post(path, body):
        calls.append((path, body))
        return responses_reply('{"sources": [{"url": "https://a.example/1"}, {"url": "https://b.example/2"}]}',
                               ["https://b.example/2", "https://c.example/3"])

    spend = Spend()
    assert find_sources(post, REQUEST, spend, "2026-12-21") == [
        "https://a.example/1", "https://b.example/2", "https://c.example/3"]
    path, body = calls[0]
    assert path == "/responses" and body["model"] == MODEL
    assert body["provider"] == {"data_collection": "deny"}
    assert body["tools"][0]["type"] == "openrouter:web_search"
    assert body["max_tool_calls"] == 4
    assert spend.dollars == 0.01


def test_citations_also_in_the_nested_form():
    reply = {"output": [{"type": "message", "content": [{"type": "output_text", "text": "x", "annotations": [
        {"type": "url_citation", "url_citation": {"url": "https://n.example/"}}]}]}]}
    assert response_text_and_citations(reply) == ("x", ["https://n.example/"])


def test_dedupe_keeps_web_addresses_only():
    assert dedupe(["https://a.example/x.", "ftp://b", "https://a.example/x", "http://c.example"]) == [
        "https://a.example/x", "http://c.example"]


def test_unread_pages_are_dropped_with_their_reason():
    def reader(url):
        if "bad" in url:
            return SimpleNamespace(problem="http-error", text="", final_url=url), False
        return SimpleNamespace(problem=None, text="body", final_url=url, published="2026-12-20"), False

    read, unread = read_sources(["https://ok.example", "https://bad.example"], reader)
    assert [s.url for s in read] == ["https://ok.example"]
    assert unread == ["https://bad.example: http-error"]


def test_written_delivery_gets_the_fixed_fields_back():
    def post(path, body):
        assert path == "/chat/completions" and body["response_format"] == {"type": "json_object"}
        assert body["reasoning"]["max_tokens"] < body["max_tokens"]
        payload = json.loads(body["messages"][1]["content"])
        assert payload["sources"][0]["text"] == "page text"
        wrong = {**SKELETON, "schema_version": "1.0", "topic_id": "other", "generation": {"model": "gpt"}}
        return {"choices": [{"message": {"content": "```json\n" + json.dumps(wrong) + "\n```"}}]}

    from remy.steps import Source
    delivery, messages = write(post, {"guide_version": "1.10"}, REQUEST, SKELETON,
                               [Source("https://s.example", "https://s.example", "page text")], Spend())
    assert delivery["schema_version"] == "2.2" and delivery["topic_id"] == "2026-12-21-chips"
    assert delivery["generation"]["model"] == "deepseek-v4.1-flash-1214"
    assert messages[-1]["role"] == "assistant"


def test_fixed_fields_keep_the_rest():
    out = with_fixed_fields({"versions": {"en": {"title": "T"}}}, SKELETON)
    assert out["versions"] == {"en": {"title": "T"}} and out["ai_disclosure"] == {"generated_by_ai": True}


def test_loads_object():
    assert loads_object('noise {"a": 1} noise') == {"a": 1}
    assert loads_object("[1]") is None
    assert loads_object("nothing") is None


def test_problems_of_a_check():
    assert problems_of({"exit": 0}) is None
    found = problems_of({"exit": 1, "format": {"ok": True, "problems": []},
                         "sources": {"ok": False, "notes": ["claim c1: excerpt not found in its sources"],
                                     "reasons": [], "results": [{"url": "u", "state": "read"},
                                                                {"url": "v", "state": "not-read"}]}})
    assert found["sources"]["notes"] == ["claim c1: excerpt not found in its sources"]
    assert found["sources"]["not_read"] == [{"url": "v", "state": "not-read"}]


def test_expired_requests():
    now = datetime(2026, 12, 21, 12, tzinfo=UTC)
    assert expired({"deliver_by": "2026-12-21T11:00:00+00:00"}, now)
    assert not expired({"deliver_by_estimate": "2026-12-21T18:00:00+00:00"}, now)
    assert expired({"deliver_by": "2026-12-21T18:00:00+00:00", "correction": {"by": "2026-12-21T11:00:00Z"}}, now)
    assert not expired({}, now)


def test_commentary_is_asked_only_when_the_skeleton_has_it():
    systems = []

    def post(path, body):
        systems.append(body["messages"][0]["content"])
        return {"choices": [{"message": {"content": json.dumps(SKELETON)}}]}

    from remy.steps import Source
    source = [Source("https://s.example", "https://s.example", "t")]
    write(post, {}, REQUEST, SKELETON, source, Spend())
    write(post, {}, {**REQUEST, "trial": False}, {**SKELETON, "commentary": {"en": "", "it": ""}}, source, Spend())
    assert "commentary" not in systems[0] and "`commentary` field" in systems[1]


def chat_reply(content, finish="stop", cost=0.01, provider="Some Provider"):
    return {"choices": [{"finish_reason": finish, "message": {"content": content}}],
            "usage": {"cost": cost, "completion_tokens": 32000, "completion_tokens_details": {"reasoning_tokens": 32000}},
            "openrouter_metadata": {"endpoints": {"available": [{"provider": "Other", "selected": False},
                                                                {"provider": provider, "selected": True}]}}}


def model(*replies):
    """A fake model that gives these answers in turn, and the bodies it was asked with."""
    left, asked = list(replies), []

    def post(path, body):
        asked.append(body)
        return left.pop(0)

    return post, asked


GOOD = json.dumps(SKELETON)
MESSAGES = [{"role": "user", "content": "x"}]


@pytest.mark.parametrize("cut", ["", '{"schema_version": "2.2", "versions": {"en": {"title": "secret words'])
def test_an_answer_cut_by_the_tokens_is_asked_once_more_without_reasoning(cut, capsys):
    """Before (2026-12-25, 2026-12-29) the run stopped here, and the article waited for the next one."""
    post, asked = model(chat_reply(cut, "length"), chat_reply(GOOD, provider="Second"))
    spend = Spend(limit=0.5)
    delivery, messages = ask_for_delivery(post, MESSAGES, SKELETON, spend, "write")
    assert delivery["topic_id"] == SKELETON["topic_id"]
    assert [body["reasoning"] for body in asked] == [REASONING, NO_REASONING]
    assert {k: v for k, v in asked[0].items() if k != "reasoning"} == {k: v for k, v in asked[1].items() if k != "reasoning"}
    assert messages == MESSAGES + [{"role": "assistant", "content": GOOD}]  # the cut answer is not in the conversation
    assert spend.calls == ["write by Some Provider", "write again by Second"] and spend.dollars == pytest.approx(0.02)
    log = capsys.readouterr().out
    assert "Some Provider" in log and "reasoning tokens 32000" in log and "secret" not in log


def test_two_cut_answers_stop_the_run():
    post, asked = model(chat_reply("", "length"), chat_reply("", "length"))
    with pytest.raises(ModelError, match="write again, Some Provider.*finish_reason length"):
        ask_for_delivery(post, MESSAGES, SKELETON, Spend(), "write")
    assert len(asked) == 2


def test_one_retry_in_a_run_not_one_for_each_call():
    post, asked = model(chat_reply("", "length"), chat_reply(GOOD), chat_reply("", "length"))
    spend = Spend()
    ask_for_delivery(post, MESSAGES, SKELETON, spend, "write")
    with pytest.raises(ModelError):
        ask_for_delivery(post, MESSAGES, SKELETON, spend, "fix")
    assert len(asked) == 3


def test_no_retry_over_the_limit_of_the_run():
    post, asked = model(chat_reply("", "length", cost=0.6))
    with pytest.raises(ModelError):
        ask_for_delivery(post, MESSAGES, SKELETON, Spend(limit=0.5), "write")
    assert len(asked) == 1


def test_an_answer_wrong_for_another_reason_is_not_asked_again():
    post, asked = model(chat_reply("no JSON here", "stop"))
    with pytest.raises(ModelError):
        ask_for_delivery(post, MESSAGES, SKELETON, Spend(), "write")
    assert len(asked) == 1


def test_the_provider_is_logged_only_as_a_short_name():
    assert provider_of(chat_reply("", provider="Fireworks")) == "Fireworks"
    assert provider_of({"provider": "DeepSeek"}) == "DeepSeek"
    for odd in ({}, {"openrouter_metadata": None}, {"openrouter_metadata": {"endpoints": []}}, {"provider": "a\n::error::b"},
                {"provider": "x" * 41}, {"provider": 3}):
        assert provider_of(odd) == "unknown provider"
