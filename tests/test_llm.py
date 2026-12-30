import json
from functools import partial

import httpx2
import pytest
from openai import OpenAI

from oracle_api.llm import AnalysisError, ask_openai

MESSAGES = [{"role": "user", "content": "test-question"}]
SCHEMA = {
    "type": "object",
    "properties": {"areas": {"type": ["integer", "null"]}},
    "required": ["areas"],
    "additionalProperties": False,
}


def make_response(text: str, status: str = "completed") -> httpx2.Response:
    """An answer as the OpenAI Responses API returns it, with fake data."""
    message = {
        "type": "message",
        "id": "msg-1",
        "role": "assistant",
        "status": status,
        "content": [{"type": "output_text", "text": text, "annotations": []}],
    }
    body = {"id": "resp-1", "object": "response", "status": status, "output": [message]}
    return httpx2.Response(200, json=body)


def make_error(status: int) -> httpx2.Response:
    # retry-after-ms: the SDK waits 1 ms before it tries again, so the test is fast.
    body = {"error": {"message": "test-error-detail"}}
    return httpx2.Response(status, json=body, headers={"retry-after-ms": "1"})


@pytest.fixture
def fake_openai(monkeypatch):
    """Answers the requests of the real SDK without network, in order, and records them."""
    answers = []
    requests = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    http_client = httpx2.Client(transport=httpx2.MockTransport(handle))
    monkeypatch.setattr("oracle_api.llm.OpenAI", partial(OpenAI, http_client=http_client))
    return answers, requests


def test_answer_is_returned_as_a_dict(fake_openai, settings):
    answers, _ = fake_openai
    answers.append(make_response('{"areas": 1}'))

    assert ask_openai(MESSAGES, SCHEMA, settings) == {"areas": 1}


def test_request_has_the_model_the_schema_and_is_not_stored(fake_openai, settings):
    answers, requests = fake_openai
    answers.append(make_response('{"areas": 1}'))

    ask_openai(MESSAGES, SCHEMA, settings)

    body = json.loads(requests[0].content)
    assert requests[0].headers["Authorization"] == "Bearer test_openai_key"
    assert body["model"] == "gpt-6-luna"
    assert body["input"] == MESSAGES
    assert body["store"] is False
    assert body["text"]["format"]["schema"] == SCHEMA
    assert body["text"]["format"]["strict"] is True


def test_temporary_failure_is_retried_once(fake_openai, settings):
    answers, requests = fake_openai
    answers.extend([make_error(503), make_response('{"areas": 1}')])

    assert ask_openai(MESSAGES, SCHEMA, settings) == {"areas": 1}
    assert len(requests) == 2


def test_repeated_failure_raises_analysis_error(fake_openai, settings):
    answers, requests = fake_openai
    answers.extend([make_error(429), make_error(429)])

    with pytest.raises(AnalysisError) as error:
        ask_openai(MESSAGES, SCHEMA, settings)

    assert len(requests) == 2
    assert "test-error-detail" not in str(error.value)


def test_timeout_raises_analysis_error(fake_openai, settings):
    answers, _ = fake_openai
    answers.extend([httpx2.ReadTimeout("slow"), httpx2.ReadTimeout("slow")])

    with pytest.raises(AnalysisError):
        ask_openai(MESSAGES, SCHEMA, settings)


def test_incomplete_answer_raises_analysis_error(fake_openai, settings):
    answers, _ = fake_openai
    answers.append(make_response('{"areas":', status="incomplete"))

    with pytest.raises(AnalysisError, match="incomplete"):
        ask_openai(MESSAGES, SCHEMA, settings)


def test_answer_without_text_raises_analysis_error(fake_openai, settings):
    """OpenAI answers without text when the model refuses."""
    answers, _ = fake_openai
    answers.append(make_response(""))

    with pytest.raises(AnalysisError):
        ask_openai(MESSAGES, SCHEMA, settings)
