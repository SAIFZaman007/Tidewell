"""Model providers behind one small interface, so the agent works with Anthropic, OpenAI
or Gemini. The agent loop, tools, rules and prompt are the same for all three.

Choosing a provider (see resolve() at the end of this file):
  LLM_PROVIDER=anthropic|openai|gemini picks one; it must have its key.
  LLM_PROVIDER=auto (default) uses the first key found: ANTHROPIC_API_KEY,
  OPENAI_API_KEY, then GEMINI_API_KEY (or GOOGLE_API_KEY).
  LLM_MODEL overrides the provider's default model.
  LLM_REASONING_EFFORT sets how long reasoning models think (OpenAI and Gemini).

Every call streams: text is passed to `on_text` as it arrives, so the customer sees the
answer being written instead of waiting for all of it.

Each provider keeps the conversation in its own native format during one customer turn,
so provider-specific data (Anthropic content blocks, Gemini thought signatures) goes back
to the model exactly as it came. Stored chat history is plain text for every provider.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from app.core.config import Settings

TIMEOUT_SECONDS = 45
MAX_RETRIES = 2

# Default model per provider: each provider's low-cost tier with tool calling.
DEFAULT_MODELS = {
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-5.6-luna",
    "gemini": "gemini-3.5-flash-lite",
}
# Thinking effort used with a default model when LLM_REASONING_EFFORT is empty.
# gpt-5.6-luna thinks at "medium" by default, which makes replies slow; support answers
# come from documents and tools, so "low" is enough. gemini-3.5-flash-lite already
# defaults to its lightest level, and Claude Haiku does not think unless asked.
DEFAULT_EFFORT = {"openai": "low"}

TextSink = Callable[[str], None]


def _ignore(_: str) -> None:
    pass


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ModelTurn:
    """One model response, whatever the provider."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Prompt:
    """`fixed` is large and identical on every call (rules and documents), so providers can
    cache it. `dynamic` is small and changes (current time, verified order)."""

    fixed: str
    dynamic: str


class ChatSession(Protocol):
    def step(self, on_text: TextSink = _ignore) -> ModelTurn:
        """Send the conversation so far and return the model's next turn.
        Text is also passed to `on_text` piece by piece while it is generated."""

    def add_tool_results(self, results: list[tuple[ToolCall, dict[str, Any]]]) -> None:
        """Give the model the results of the tools it asked for."""


class Provider(Protocol):
    name: str
    model: str

    def open(self, prompt: Prompt, history: list[dict[str, str]], tools: list[dict]) -> ChatSession:
        """Start a turn. `history` is [{"role": "user"|"assistant", "content": str}, ...],
        ending with the new customer message. `tools` use the Anthropic schema shape:
        {"name", "description", "input_schema"}."""


# --- Anthropic ----------------------------------------------------------------------------


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, client: Any, model: str, max_tokens: int = 2048) -> None:
        self.client, self.model, self.max_tokens = client, model, max_tokens

    @classmethod
    def from_key(cls, api_key: str, model: str, effort: str | None) -> "AnthropicProvider":
        import anthropic

        # `effort` is not used: the default Claude model does not think unless asked to.
        return cls(
            anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES),
            model,
        )

    def open(self, prompt: Prompt, history: list[dict[str, str]], tools: list[dict]):
        return _AnthropicSession(self, prompt, list(history), tools)


class _AnthropicSession:
    def __init__(self, provider: AnthropicProvider, prompt: Prompt, messages, tools) -> None:
        self.provider, self.messages, self.tools = provider, messages, tools
        # The fixed block is marked for prompt caching; the dynamic block follows it.
        self.system = [
            {"type": "text", "text": prompt.fixed, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": prompt.dynamic},
        ]

    def step(self, on_text: TextSink = _ignore) -> ModelTurn:
        with self.provider.client.messages.stream(
            model=self.provider.model,
            max_tokens=self.provider.max_tokens,
            system=self.system,
            tools=self.tools,
            messages=self.messages,
        ) as stream:
            for piece in stream.text_stream:
                on_text(piece)
            response = stream.get_final_message()
        usage = response.usage
        turn = ModelTurn(
            text="".join(b.text for b in response.content if b.type == "text").strip(),
            input_tokens=usage.input_tokens
            + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
            + (getattr(usage, "cache_read_input_tokens", 0) or 0),
            output_tokens=usage.output_tokens,
        )
        if response.stop_reason == "tool_use":
            turn.tool_calls = [
                ToolCall(block.id, block.name, dict(block.input or {}))
                for block in response.content
                if block.type == "tool_use"
            ]
            self.messages.append({"role": "assistant", "content": response.content})
        return turn

    def add_tool_results(self, results) -> None:
        self.messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": call.id, "content": json.dumps(result)}
                    for call, result in results
                ],
            }
        )


# --- OpenAI (Chat Completions) ------------------------------------------------------------


class OpenAIProvider:
    name = "openai"

    def __init__(
        self, client: Any, model: str, effort: str | None = None, max_tokens: int = 4096
    ) -> None:
        # Reasoning models spend part of max_completion_tokens on thinking, hence 4096.
        self.client, self.model, self.effort, self.max_tokens = client, model, effort, max_tokens

    @classmethod
    def from_key(cls, api_key: str, model: str, effort: str | None) -> "OpenAIProvider":
        import openai

        return cls(
            openai.OpenAI(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES),
            model,
            effort,
        )

    def open(self, prompt: Prompt, history: list[dict[str, str]], tools: list[dict]):
        return _OpenAISession(self, prompt, history, tools)


class _OpenAISession:
    def __init__(self, provider: OpenAIProvider, prompt: Prompt, history, tools) -> None:
        self.provider = provider
        # OpenAI caches long identical prefixes automatically, so the fixed text goes first.
        self.messages: list[dict] = [
            {"role": "system", "content": f"{prompt.fixed}\n\n{prompt.dynamic}"},
            *history,
        ]
        self.tools = [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool["input_schema"],
                },
            }
            for tool in tools
        ]

    def step(self, on_text: TextSink = _ignore) -> ModelTurn:
        options = {"reasoning_effort": self.provider.effort} if self.provider.effort else {}
        stream = self.provider.client.chat.completions.create(
            model=self.provider.model,
            messages=self.messages,
            tools=self.tools,
            max_completion_tokens=self.provider.max_tokens,
            stream=True,
            stream_options={"include_usage": True},  # the last chunk carries token counts
            **options,
        )
        turn, text = ModelTurn(), []
        calls: dict[int, dict[str, str]] = {}  # tool calls arrive in pieces, keyed by index
        for chunk in stream:
            if chunk.usage:
                turn.input_tokens = chunk.usage.prompt_tokens
                turn.output_tokens = chunk.usage.completion_tokens
            for choice in chunk.choices:
                delta = choice.delta
                if delta.content:
                    text.append(delta.content)
                    on_text(delta.content)
                for piece in delta.tool_calls or []:
                    slot = calls.setdefault(piece.index, {"id": "", "name": "", "arguments": ""})
                    slot["id"] = piece.id or slot["id"]
                    if piece.function:
                        slot["name"] = piece.function.name or slot["name"]
                        slot["arguments"] += piece.function.arguments or ""
        turn.text = "".join(text).strip()
        ordered = [calls[index] for index in sorted(calls)]
        if ordered:
            turn.tool_calls = [
                ToolCall(c["id"], c["name"], _parse_arguments(c["arguments"])) for c in ordered
            ]
            self.messages.append(
                {
                    "role": "assistant",
                    "content": turn.text or None,
                    "tool_calls": [
                        {
                            "id": c["id"],
                            "type": "function",
                            "function": {"name": c["name"], "arguments": c["arguments"]},
                        }
                        for c in ordered
                    ],
                }
            )
        return turn

    def add_tool_results(self, results) -> None:
        for call, result in results:
            self.messages.append(
                {"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)}
            )


def _parse_arguments(raw: str | None) -> dict[str, Any]:
    """OpenAI sends tool arguments as a JSON string. Bad JSON becomes {}, and the tool then
    answers that details are missing, so the model can ask again."""
    try:
        value = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


# --- Gemini (google-genai, generateContent) -----------------------------------------------


class GeminiProvider:
    name = "gemini"

    def __init__(
        self, client: Any, model: str, effort: str | None = None, max_tokens: int = 4096
    ) -> None:
        self.client, self.model, self.effort, self.max_tokens = client, model, effort, max_tokens

    @classmethod
    def from_key(cls, api_key: str, model: str, effort: str | None) -> "GeminiProvider":
        from google import genai
        from google.genai import types

        # Gemini's free tier allows only a few requests per minute, and a 429 asks the
        # caller to wait about 25 seconds. Unlike the OpenAI and Anthropic SDKs, this SDK
        # does not wait as long as the server asks, so back off for long enough:
        # 2 + 4 + 8 + 16 = 30 seconds over four retries, then give up.
        options = types.HttpOptions(
            timeout=TIMEOUT_SECONDS * 1000,  # milliseconds
            retry_options=types.HttpRetryOptions(
                attempts=5, initial_delay=2.0, max_delay=16.0, exp_base=2.0
            ),
        )
        return cls(genai.Client(api_key=api_key, http_options=options), model, effort)

    def open(self, prompt: Prompt, history: list[dict[str, str]], tools: list[dict]):
        return _GeminiSession(self, prompt, history, tools)


class _GeminiSession:
    def __init__(self, provider: GeminiProvider, prompt: Prompt, history, tools) -> None:
        from google.genai import types

        self.types, self.provider = types, provider
        self.contents = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part.from_text(text=m["content"])],
            )
            for m in history
        ]
        thinking = None
        if provider.effort:
            # Gemini has no "none" level; "minimal" is its lightest.
            level = "MINIMAL" if provider.effort == "none" else provider.effort.upper()
            thinking = types.ThinkingConfig(thinking_level=types.ThinkingLevel(level))
        self.config = types.GenerateContentConfig(
            # Gemini caches long identical prefixes implicitly, so the fixed text goes first.
            system_instruction=f"{prompt.fixed}\n\n{prompt.dynamic}",
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=tool["name"],
                            description=tool["description"],
                            parameters_json_schema=tool["input_schema"],
                        )
                        for tool in tools
                    ]
                )
            ],
            # Our code runs the tools (with every business check), never the SDK.
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            thinking_config=thinking,
            max_output_tokens=provider.max_tokens,
        )

    def step(self, on_text: TextSink = _ignore) -> ModelTurn:
        turn, parts = ModelTurn(), []
        for chunk in self.provider.client.models.generate_content_stream(
            model=self.provider.model, contents=self.contents, config=self.config
        ):
            usage = chunk.usage_metadata  # running totals; the last chunk has the final ones
            if usage:
                turn.input_tokens = usage.prompt_token_count or 0
                # Thinking tokens are billed as output.
                turn.output_tokens = (usage.candidates_token_count or 0) + (
                    usage.thoughts_token_count or 0
                )
            content = chunk.candidates[0].content if chunk.candidates else None
            for part in (content.parts if content else None) or []:
                parts.append(part)
                if part.text and not part.thought:
                    on_text(part.text)
        turn.text = "".join(p.text for p in parts if p.text and not p.thought).strip()
        calls = [p.function_call for p in parts if p.function_call]
        if calls:
            turn.tool_calls = [
                ToolCall(call.id or call.name, call.name, dict(call.args or {})) for call in calls
            ]
            # Return the model's parts unchanged: they carry thought signatures.
            self.contents.append(self.types.Content(role="model", parts=parts))
        return turn

    def add_tool_results(self, results) -> None:
        self.contents.append(
            self.types.Content(
                role="user",
                parts=[
                    self.types.Part.from_function_response(
                        name=call.name,
                        response=result,
                        id=call.id if call.id != call.name else None,
                    )
                    for call, result in results
                ],
            )
        )


# --- Choosing the provider ----------------------------------------------------------------

PROVIDERS = {"anthropic": AnthropicProvider, "openai": OpenAIProvider, "gemini": GeminiProvider}


def resolve(settings: "Settings") -> tuple[str, str, str, str | None] | None:
    """(provider, api_key, model, effort) to use, or None when no key is set.
    Raises ValueError when LLM_PROVIDER names a provider whose key is not set."""
    keys = {
        "anthropic": settings.anthropic_api_key.get_secret_value().strip(),
        "openai": settings.openai_api_key.get_secret_value().strip(),
        "gemini": settings.gemini_api_key.get_secret_value().strip(),
    }
    if settings.llm_provider == "auto":
        name = next((name for name, key in keys.items() if key), None)
        if name is None:
            return None
    else:
        name = settings.llm_provider
        if not keys[name]:
            raise ValueError(f"LLM_PROVIDER={name}, but its API key is not set.")
    model = settings.llm_model.strip() or DEFAULT_MODELS[name]
    # The tuned default effort is only applied to the default model: another model may
    # not accept the setting. LLM_REASONING_EFFORT always wins when it is set.
    effort = settings.llm_reasoning_effort or (
        DEFAULT_EFFORT.get(name) if model == DEFAULT_MODELS[name] else None
    )
    return name, keys[name], model, effort


@lru_cache
def _build(name: str, api_key: str, model: str, effort: str | None) -> Provider:
    """One client per configuration, reused across requests."""
    return PROVIDERS[name].from_key(api_key, model, effort)


def provider_for(settings: "Settings") -> Provider | None:
    """The configured provider, or None when no AI key is set."""
    chosen = resolve(settings)
    return _build(*chosen) if chosen else None
