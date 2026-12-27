import asyncio
import json
from types import SimpleNamespace

import pytest

from submittal_review.config import Settings
from submittal_review.llm import (
    Answer,
    BudgetExceeded,
    Image,
    ModelError,
    Models,
    NotRecorded,
    Recorder,
    Reply,
    Request,
    Usage,
)
from submittal_review.llm.anthropic_api import AnthropicProvider
from submittal_review.llm.base import price
from submittal_review.llm.claude_cli import ClaudeCliProvider
from submittal_review.llm.openai_api import OpenAIProvider


class Verdict(Answer):
    status: str


ASK = Request("check", "You check.", "Is it met?", Verdict, shared="long text", images=(Image(b"png", "abc:1"),))


def settings(**changes) -> Settings:
    return Settings(_env_file=None, **changes)


def anthropic_client(**changes):
    """A stand-in for the SDK client that remembers what it was sent."""
    reply = {
        "stop_reason": "end_turn", "parsed_output": Verdict(status="MET"), "model": "claude-sonnet-5-6",
        "usage": SimpleNamespace(input_tokens=100, output_tokens=10, cache_read_input_tokens=1000,
                                 cache_creation_input_tokens=0),
    } | changes  # fmt: skip
    sent = {}

    async def parse(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(**reply)

    return SimpleNamespace(messages=SimpleNamespace(parse=parse), sent=sent)


async def test_claude_answers_are_typed_priced_and_cached():
    client = anthropic_client()
    reply = await AnthropicProvider(10, client).complete("claude-sonnet-5-6", "low", ASK)
    assert reply.value == Verdict(status="MET")
    assert reply.cost == pytest.approx((100 * 2 + 10 * 10 + 1000 * 0.10) / 1e6)
    assert client.sent["system"][-1] == {"type": "text", "text": "long text", "cache_control": {"type": "ephemeral"}}
    assert [c["type"] for c in client.sent["messages"][0]["content"]] == ["image", "text"]
    assert client.sent["output_config"] == {"effort": "low"}
    assert not {"temperature", "tool_choice", "thinking"} & set(client.sent)  # new models refuse these


@pytest.mark.parametrize(
    ("changes", "kind"),
    [
        ({"stop_reason": "refusal"}, "refusal"),
        ({"stop_reason": "max_tokens"}, "cut_off"),
        ({"stop_reason": "schema_enforcement_failed"}, "schema"),
        ({"parsed_output": None}, "schema"),
        ({"model": "claude-haiku-5-5"}, "wrong_model"),
    ],
)
async def test_an_unusable_answer_is_an_error_never_a_result(changes, kind):
    with pytest.raises(ModelError) as caught:
        await AnthropicProvider(10, anthropic_client(**changes)).complete("claude-sonnet-5-6", "low", ASK)
    assert caught.value.kind == kind


async def test_gpt_answers_are_read_the_same_way():
    used = SimpleNamespace(input_tokens=50, output_tokens=5, input_tokens_details=SimpleNamespace(cached_tokens=20))
    answers = [
        SimpleNamespace(status="completed", output_parsed=Verdict(status="MET"), usage=used),
        SimpleNamespace(status="incomplete", output_parsed=None, usage=used),
    ]

    async def parse(**_):
        return answers.pop(0)

    provider = OpenAIProvider(10, SimpleNamespace(responses=SimpleNamespace(parse=parse)))
    reply = await provider.complete("some-gpt", "low", ASK)
    assert (reply.value.status, reply.usage, reply.cost) == ("MET", Usage(30, 5, 20), None)  # price not known
    with pytest.raises(ModelError, match="cut_off"):
        await provider.complete("some-gpt", "low", ASK)


def fake_cli(tmp_path, result: dict | None, extra: str = ""):
    script = tmp_path / "claude"
    line = json.dumps(result) if result else ""
    script.write_text(f"#!/bin/sh\ncat > '{tmp_path}/stdin'\n{extra}\necho 'noise'\necho '{line}'\n")
    script.chmod(0o755)
    return ClaudeCliProvider(1, str(script))


async def test_the_command_line_route(tmp_path):
    good = {"type": "result", "structured_output": {"status": "MET"}, "modelUsage": {"claude-haiku-5-5": {}},
            "usage": {"input_tokens": 7, "output_tokens": 3}}  # fmt: skip
    reply = await fake_cli(tmp_path, good).complete("claude-haiku-5-5", "low", ASK)
    assert (reply.value.status, reply.usage) == ("MET", Usage(7, 3))
    sent = json.loads((tmp_path / "stdin").read_text())
    assert [c["type"] for c in sent["message"]["content"]] == ["image", "text"]


@pytest.mark.parametrize(
    ("result", "extra", "kind"),
    [
        ({"type": "result", "is_error": True, "result": "usage limit reached"}, "", "provider"),
        ({"type": "result", "structured_output": {"wrong": 1}, "modelUsage": {"claude-haiku-5-5": {}}}, "", "schema"),
        (None, "", "provider"),
        (None, "sleep 30", "timeout"),
    ],
)
async def test_command_line_failures(tmp_path, result, extra, kind):
    with pytest.raises(ModelError) as caught:
        await fake_cli(tmp_path, result, extra).complete("claude-haiku-5-5", "low", ASK)
    assert caught.value.kind == kind


class Script:
    """A provider that gives prepared answers, or raises prepared errors, in order."""

    def __init__(self, *answers, cost=0.01):
        self.answers, self.cost, self.asked = list(answers), cost, []

    async def complete(self, model, effort, request):
        self.asked.append((model, effort, request.role))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Reply(answer, model, Usage(1, 1), 0.1, self.cost)


async def test_each_step_gets_its_own_model():
    script = Script(*[Verdict(status="x")] * 3)
    models = Models(settings(model_critic="openai:some-gpt/high"), provider=script)
    for role in ("requirements", "check", "critique"):
        await models.ask(Request(role, "s", "p", Verdict))
    assert script.asked == [
        ("claude-haiku-5-5", "low", "requirements"), ("claude-sonnet-5-6", "low", "check"),
        ("some-gpt", "high", "critique"),
    ]  # fmt: skip


async def test_a_bad_answer_is_asked_for_once_more_and_a_refusal_is_not():
    models = Models(settings(), provider=Script(ModelError("schema", "x"), Verdict(status="ok")))
    assert (await models.ask(ASK)).value.status == "ok"
    models = Models(settings(), provider=Script(ModelError("schema", "x"), ModelError("schema", "y")))
    with pytest.raises(ModelError):
        await models.ask(ASK)
    script = Script(ModelError("refusal", "x"), Verdict(status="ok"))
    with pytest.raises(ModelError):
        await Models(settings(), provider=script).ask(ASK)
    assert len(script.asked) == 1


async def test_the_first_call_fills_the_cache_before_its_siblings_start():
    order = []

    class Slow:
        async def complete(self, model, effort, request):
            order.append(("start", request.prompt))
            await asyncio.sleep(0.01)
            order.append(("end", request.prompt))
            return Reply(Verdict(status="x"), model)

    models = Models(settings(), provider=Slow())
    calls = [Request("check", "s", str(n), Verdict, shared="x" * 5000) for n in range(3)]
    await asyncio.gather(*map(models.ask, calls))
    assert order[:2] == [("start", "0"), ("end", "0")]
    assert {what for what, _ in order[2:4]} == {"start"}  # then the others together


async def test_spending_stops_at_the_cap_and_calls_are_written_down(tmp_path):
    log = tmp_path / "calls.jsonl"
    models = Models(settings(max_cost_per_review=0.02), provider=Script(*[Verdict(status="x")] * 5), log=log)
    await models.ask(ASK)
    await models.ask(ASK)
    with pytest.raises(BudgetExceeded):
        await models.ask(ASK)
    assert models.spent == pytest.approx(0.02)
    assert [json.loads(line)["role"] for line in log.read_text().splitlines()] == ["check", "check"]


async def test_answers_can_be_recorded_and_replayed(tmp_path):
    path = tmp_path / "answers.jsonl"
    recorder = Recorder(path, Script(Verdict(status="MET")))
    await Models(settings(), wrap=None, provider=recorder).ask(ASK)
    recorder.save()

    replayed = await Models(settings(), provider=Recorder(path)).ask(ASK)
    assert replayed.value == Verdict(status="MET")
    changed = Request("check", "You check. Be lenient.", ASK.prompt, Verdict, ASK.shared, ASK.images)
    with pytest.raises(NotRecorded, match="submittal gate --record"):
        await Models(settings(), provider=Recorder(path)).ask(changed)


async def test_a_picture_is_known_by_its_source_not_its_bytes(tmp_path):
    other_bytes = Request(ASK.role, ASK.system, ASK.prompt, Verdict, ASK.shared, (Image(b"drawn elsewhere", "abc:1"),))
    assert ASK.key("m") == other_bytes.key("m") != ASK.key("n")


def test_long_haiku_prompts_cost_more():
    assert price("claude-haiku-5-5", Usage(100_000, 0)) == pytest.approx(0.01)
    assert price("claude-haiku-5-5", Usage(100_001, 0)) == pytest.approx(0.05, rel=1e-3)
    assert price("unknown", Usage(1, 1)) is None


async def test_a_model_without_a_known_price_still_runs_into_the_cap():
    """Its cost is unknown, so the dearest price we know stands in. Otherwise the cap would never be reached."""

    class Unpriced(Script):
        async def complete(self, model, effort, request):
            return Reply(self.answers.pop(0), model, Usage(1_000_000, 0), 0.1, None)

    models = Models(settings(max_cost_per_review=3.0), provider=Unpriced(*[Verdict(status="x")] * 3))
    await models.ask(ASK)
    assert models.spent == pytest.approx(4.0)
    with pytest.raises(BudgetExceeded):
        await models.ask(ASK)


async def test_a_command_that_cannot_start_is_an_ordinary_failure():
    with pytest.raises(ModelError) as caught:
        await ClaudeCliProvider(1, "/nowhere/claude").complete("claude-haiku-5-5", "low", ASK)
    assert caught.value.kind == "provider"


async def test_the_real_reason_is_shown_and_not_a_warning_before_it(tmp_path):
    warn = "echo 'Warning: no stdin data received in 3s, proceeding without it.' >&2"
    broken = fake_cli(tmp_path, None, f"{warn}\necho '{{not json'\necho 'You have hit your limit'\nexit 1")
    with pytest.raises(ModelError, match="You have hit your limit"):
        await broken.complete("claude-haiku-5-5", "low", ASK)


async def test_the_question_is_there_before_the_command_starts(tmp_path):
    """Handed over as a file. Through a pipe, a busy computer could be too late and the question was lost."""
    fake = fake_cli(tmp_path, None, f"[ -f /dev/stdin ] && echo file > '{tmp_path}/kind'")
    with pytest.raises(ModelError):
        await fake.complete("claude-haiku-5-5", "low", ASK)
    assert (tmp_path / "kind").read_text() == "file\n"
