"""GPT through the official SDK, mainly so the critic can come from a different vendor than the checker."""

import base64
import time

import openai
from pydantic import ValidationError

from submittal_review.llm.base import ModelError, Reply, Request, Usage, price


class OpenAIProvider:
    def __init__(self, timeout: float, client: openai.AsyncOpenAI | None = None):
        self._client = client or openai.AsyncOpenAI(timeout=timeout)

    async def complete(self, model: str, effort: str, request: Request) -> Reply:
        content: list[dict] = [
            {"type": "input_image", "image_url": f"data:image/png;base64,{base64.b64encode(image.png).decode()}"}
            for image in request.images
        ]
        content.append({"type": "input_text", "text": request.prompt})
        began = time.monotonic()
        try:
            response = await self._client.responses.parse(
                model=model,
                instructions="\n\n".join(filter(None, [request.system, request.shared])),
                input=[{"role": "user", "content": content}],
                reasoning={"effort": effort},
                text_format=request.schema,
            )
        except ValidationError as error:
            raise ModelError("schema", "the answer did not fit the schema") from error
        except openai.APITimeoutError as error:
            raise ModelError("timeout", "no answer in time") from error
        except openai.APIStatusError as error:
            raise ModelError("provider", f"HTTP {error.status_code}: {error.message}") from error
        except openai.APIConnectionError as error:
            raise ModelError("provider", "could not reach the API") from error
        if response.status == "incomplete":
            raise ModelError("cut_off", "the answer was cut off")
        if response.output_parsed is None:
            raise ModelError("refusal", "no answer was given")
        used = response.usage
        cached = used.input_tokens_details.cached_tokens if used and used.input_tokens_details else 0
        usage = Usage(used.input_tokens - cached, used.output_tokens, cached) if used else Usage()
        return Reply(response.output_parsed, model, usage, time.monotonic() - began, price(model, usage))
