"""Claude through a signed-in Claude Code on this computer, for local work without an API key.

It counts against that person's own plan. Do not put this behind a service that other people use.
"""

import asyncio
import base64
import json
import os
import signal
import tempfile
import time

from pydantic import ValidationError

from submittal_review.llm.base import ModelError, Reply, Request, Usage, price


class ClaudeCliProvider:
    def __init__(self, timeout: float, command: str = "claude"):
        self._timeout, self._command = timeout, command
        # An empty folder, so no project file or setting on this computer reaches the prompt.
        self._folder = tempfile.mkdtemp(prefix="submittal-cli-")

    async def complete(self, model: str, effort: str, request: Request) -> Reply:
        schema = json.dumps(request.schema.model_json_schema())
        system = "\n\n".join(filter(None, [request.system, request.shared]))
        command = [
            self._command, "-p", "--model", model, "--effort", effort, "--no-session-persistence",
            "--system-prompt", system, "--tools", "", "--strict-mcp-config", "--setting-sources", "",
            "--disable-slash-commands", "--json-schema", schema,
            "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
        ]  # fmt: skip
        content: list[dict] = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.b64encode(image.png).decode()}}
            for image in request.images
        ]  # fmt: skip
        content.append({"type": "text", "text": request.prompt})
        line = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
        began = time.monotonic()
        result = await run_claude(command, line.encode(), self._folder, self._timeout)
        value = result.get("structured_output")
        if result.get("is_error") or value is None:
            kind = "schema" if "structured_output" in str(result.get("subtype")) else "provider"
            raise ModelError(kind, str(result.get("result") or result.get("subtype") or "no answer")[:300])
        if model not in result.get("modelUsage", {model: None}):
            raise ModelError("wrong_model", f"asked for {model}, answered by {list(result['modelUsage'])}")
        try:
            parsed = request.schema.model_validate(value)
        except ValidationError as error:
            raise ModelError("schema", "the answer did not fit the schema") from error
        used = result.get("usage", {})
        usage = Usage(
            used.get("input_tokens", 0), used.get("output_tokens", 0),
            used.get("cache_read_input_tokens", 0), used.get("cache_creation_input_tokens", 0),
        )  # fmt: skip
        return Reply(parsed, model, usage, time.monotonic() - began, price(model, usage))


async def run_claude(command: list[str], stdin: bytes, folder: str, timeout: float) -> dict:
    """Run Claude Code once without this computer's settings, and return its final result record."""
    keep = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") or k == "CLAUDE_CONFIG_DIR"}
    with tempfile.TemporaryFile() as question:  # not a pipe: Claude Code gives up when a pipe stays empty for 3 seconds
        question.write(stdin)
        question.seek(0)
        try:
            process = await asyncio.create_subprocess_exec(
                *command, cwd=folder, env=keep, limit=2**26,
                stdin=question, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                start_new_session=True,  # its own group, so a stop reaches its children too
            )  # fmt: skip
        except OSError as error:
            raise ModelError("provider", f"Claude Code could not be started: {error.strerror}") from error
    try:
        out, err = await asyncio.wait_for(process.communicate(), timeout)
    except TimeoutError as error:
        raise ModelError("timeout", "no answer in time") from error
    finally:
        if process.returncode is None:
            os.killpg(process.pid, signal.SIGKILL)
            await process.wait()
    lines = out.decode(errors="replace").splitlines()
    for line in reversed(lines):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict) and record.get("type") == "result":
            return record
    said = [line for line in [*err.decode(errors="replace").splitlines(), *lines[-3:]] if line.strip()]
    why = [line for line in said if not line.startswith(("Warning:", "{"))] or said
    raise ModelError("provider", " ".join(why)[-300:] or f"exit code {process.returncode}")
