"""How the model is called. Two interchangeable backends (README "AI backend"):

- ClaudeCLI: `claude -p` signed in with CLAUDE_CODE_OAUTH_TOKEN, paid from the owner's Claude plan.
- AnthropicAPI: the Messages API with ANTHROPIC_API_KEY, paid per token.

Both take a system prompt, a user message and a JSON schema, and return the parsed JSON plus usage.
They never decide what is valid; the caller validates with Pydantic and verifies against the source.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import httpx

from .. import config


class BackendUnavailable(Exception):
    """The backend cannot be used right now (sign-in, usage limit, network, missing CLI). Stop the run."""


class OutputInvalid(Exception):
    """The model answered, but not with usable JSON. Counts as a failed attempt for this item only."""


@dataclass
class AIResult:
    data: dict
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


def inline_refs(schema: dict) -> dict:
    """Replace "$ref": "#/$defs/X" with the definition itself, so every consumer sees a flat schema."""
    defs = schema.get("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/$defs/"):
                return walk(defs[ref.split("/")[-1]])
            return {k: walk(v) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def _json_from_text(text: str) -> dict:
    text = _FENCE.sub("", (text or "").strip())
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise OutputInvalid("no JSON object in the answer")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        raise OutputInvalid(f"answer is not valid JSON: {e}") from None


class ClaudeCLI:
    name = "claude-cli"

    def __init__(self, binary: str | None = None, run=subprocess.run, timeout: float = config.AI_CALL_TIMEOUT_SECONDS):
        self.binary = binary or os.environ.get("CLAUDE_BIN") or shutil.which("claude") or "claude"
        self._run, self._timeout = run, timeout

    def command(self, model: str, schema: dict, system_prompt_file: str) -> list[str]:
        return [
            self.binary, "-p",
            "--output-format", "json",
            "--json-schema", json.dumps(schema),
            "--system-prompt-file", system_prompt_file,   # replaces Claude Code's own instructions
            "--model", model,
            "--tools", "",                                # no file, shell or web access: text in, JSON out
            "--strict-mcp-config",                        # no MCP servers
            "--disable-slash-commands",
            "--no-session-persistence",
            "--max-turns", "5",
        ]  # fmt: skip

    def complete(self, *, system: str, user: str, schema: dict, model: str) -> AIResult:
        schema = inline_refs(schema)
        # An empty working folder, so no CLAUDE.md or project settings are picked up.
        with tempfile.TemporaryDirectory(prefix="povideas-ai-") as tmp:
            prompt_file = Path(tmp) / "system.md"
            prompt_file.write_text(system, encoding="utf-8")
            try:
                proc = self._run(
                    self.command(model, schema, str(prompt_file)),
                    input=user, capture_output=True, text=True, cwd=tmp, timeout=self._timeout,
                )  # fmt: skip
            except FileNotFoundError:
                raise BackendUnavailable("the claude CLI is not installed") from None
            except subprocess.TimeoutExpired:
                raise OutputInvalid(f"no answer within {self._timeout:.0f}s") from None

        try:
            out = json.loads(proc.stdout)
        except (json.JSONDecodeError, TypeError):
            tail = (proc.stderr or proc.stdout or "").strip()[-400:]
            raise BackendUnavailable(f"claude exited {proc.returncode}: {tail or 'no output'}") from None

        if out.get("is_error") or out.get("subtype") != "success":
            subtype, detail = out.get("subtype", "?"), str(out.get("result") or out.get("errors") or "")[:400]
            if subtype in ("error_max_structured_output_retries", "error_max_turns"):
                raise OutputInvalid(f"{subtype}: {detail}")
            raise BackendUnavailable(f"claude reported {subtype}: {detail}")

        data = out.get("structured_output")
        if not isinstance(data, dict):
            data = _json_from_text(out.get("result", ""))
        usage = out.get("usage") or {}
        used_models = list((out.get("modelUsage") or {}).keys())
        return AIResult(
            data=data,
            model=used_models[0] if len(used_models) == 1 else model,
            input_tokens=sum(
                int(usage.get(k) or 0)
                for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
            ),
            output_tokens=int(usage.get("output_tokens") or 0),
        )


class AnthropicAPI:
    name = "api"
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self._client = client or httpx.Client(timeout=config.AI_CALL_TIMEOUT_SECONDS)

    def complete(self, *, system: str, user: str, schema: dict, model: str) -> AIResult:
        if not self.api_key:
            raise BackendUnavailable("ANTHROPIC_API_KEY is not set")
        body = {
            "model": model,
            "max_tokens": 8000,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "tools": [{"name": "submit", "description": "Submit the answer.", "input_schema": inline_refs(schema)}],
            "tool_choice": {"type": "tool", "name": "submit"},
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        try:
            r = self._client.post(self.URL, json=body, headers=headers)
        except httpx.HTTPError as e:
            raise BackendUnavailable(f"network error ({type(e).__name__})") from None
        if r.status_code != 200:
            raise BackendUnavailable(f"API HTTP {r.status_code}: {r.text[:300]}")
        out = r.json()
        block = next((b for b in out.get("content", []) if b.get("type") == "tool_use"), None)
        if block is None or not isinstance(block.get("input"), dict):
            raise OutputInvalid(f"no tool call in the answer (stop_reason {out.get('stop_reason')})")
        usage = out.get("usage") or {}
        return AIResult(
            data=block["input"],
            model=out.get("model", model),
            input_tokens=sum(
                int(usage.get(k) or 0)
                for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
            ),
            output_tokens=int(usage.get("output_tokens") or 0),
        )


def get_backend(name: str | None = None):
    name = name or config.ai_backend()
    if name == "claude-cli":
        return ClaudeCLI()
    if name == "api":
        return AnthropicAPI()
    raise SystemExit(f"unknown AI_BACKEND {name!r}: use claude-cli or api")
