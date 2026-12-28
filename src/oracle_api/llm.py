"""Client for the OpenAI API. Only this module talks to OpenAI."""

import json

from openai import OpenAI, OpenAIError

from .config import Settings

# Two attempts of 10 seconds leave time for Notion within the 29-second API Gateway limit.
OPENAI_TIMEOUT_SECONDS = 10
OPENAI_MAX_RETRIES = 1


class AnalysisError(Exception):
    """The AI could not complete an analysis: network error, timeout or no valid answer."""


def ask_openai(messages: list[dict[str, str]], schema: dict, settings: Settings) -> dict:
    """Send the messages to the AI and return its answer, which follows the JSON Schema."""
    client = OpenAI(
        api_key=settings.openai_api_key,
        timeout=OPENAI_TIMEOUT_SECONDS,
        max_retries=OPENAI_MAX_RETRIES,
    )
    try:
        response = client.responses.create(
            model=settings.openai_model,
            input=messages,
            reasoning={"effort": "low"},
            text={
                "format": {"type": "json_schema", "name": "answer", "strict": True, "schema": schema}
            },
            store=False,
        )
    except OpenAIError as error:
        raise AnalysisError(f"The OpenAI request failed: {type(error).__name__}.") from error

    if response.status != "completed" or not response.output_text:
        raise AnalysisError(f"OpenAI sent no valid answer (status {response.status}).")
    return json.loads(response.output_text)
