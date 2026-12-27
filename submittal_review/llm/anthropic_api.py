"""Claude through the official SDK. Credentials come from the environment or an `ant auth login` profile."""

import base64
import time

import anthropic
from pydantic import ValidationError

from submittal_review.llm.base import ModelError, Reply, Request, Usage, price

MAX_TOKENS = 16_000


class AnthropicProvider:
    def __init__(self, timeout: float, client: anthropic.AsyncAnthropic | None = None):
        self._client = client or anthropic.AsyncAnthropic(timeout=timeout)

    async def complete(self, model: str, effort: str, request: Request) -> Reply:
        system = [{"type": "text", "text": request.system}]
        if request.shared:
            system.append({"type": "text", "text": request.shared})
        system[-1]["cache_control"] = {"type": "ephemeral"}
        content: list[dict] = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.b64encode(image.png).decode()}}
            for image in request.images
        ]  # fmt: skip
        content.append({"type": "text", "text": request.prompt})
        began = time.monotonic()
        try:
            response = await self._client.messages.parse(
                model=model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": content}],
                output_config={"effort": effort},
                output_format=request.schema,
            )
        except ValidationError as error:
            raise ModelError("schema", "the answer did not fit the schema") from error
        except anthropic.APITimeoutError as error:
            raise ModelError("timeout", "no answer in time") from error
        except anthropic.APIStatusError as error:
            raise ModelError("provider", f"HTTP {error.status_code}: {error.message}") from error
        except anthropic.APIConnectionError as error:
            raise ModelError("provider", "could not reach the API") from error
        if response.stop_reason != "end_turn":
            kind = {"refusal": "refusal", "max_tokens": "cut_off", "schema_enforcement_failed": "schema"}
            raise ModelError(kind.get(response.stop_reason, "provider"), f"stopped: {response.stop_reason}")
        if response.parsed_output is None:
            raise ModelError("schema", "the answer was empty")
        if not response.model.startswith(model):
            raise ModelError("wrong_model", f"asked for {model}, answered by {response.model}")
        used = response.usage
        cached, written = used.cache_read_input_tokens or 0, used.cache_creation_input_tokens or 0
        usage = Usage(used.input_tokens, used.output_tokens, cached, written)
        return Reply(response.parsed_output, model, usage, time.monotonic() - began, price(model, usage))
