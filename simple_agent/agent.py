from __future__ import annotations

import json
from typing import Any, Iterator

try:
    from .llm import AgentRunResult, LLM, ToolCall, create_default_llm
    from .prompt import build_system_prompt
    from .tool import ToolRegistry, build_default_tool_registry
except ImportError:  # pragma: no cover
    from llm import AgentRunResult, LLM, ToolCall, create_default_llm
    from prompt import build_system_prompt
    from tool import ToolRegistry, build_default_tool_registry


class SimpleAgent:
    """Minimal while-loop agent for the blog demo."""

    def __init__(
        self,
        llm: LLM,
        tool_registry: ToolRegistry,
        *,
        system_prompt: str = "",
        max_steps: int = 6,
    ) -> None:
        self.llm = llm
        self.tool_registry = tool_registry
        self.system_prompt = system_prompt
        self.max_steps = max_steps

    def run(
        self,
        user_input: str,
        *,
        conversation: list[dict[str, Any]] | None = None,
    ) -> AgentRunResult:
        events: list[dict[str, Any]] = []
        final_reply = ""
        for event in self.stream(user_input, conversation=conversation):
            if event["type"] == "assistant_delta":
                continue
            events.append(event)
            if event["type"] == "assistant":
                final_reply = event["content"]
        return AgentRunResult(final_reply=final_reply, events=events)

    def stream(
        self,
        user_input: str,
        *,
        conversation: list[dict[str, Any]] | None = None,
    ) -> Iterator[dict[str, Any]]:
        messages = self._build_messages(user_input, conversation or [])

        for _ in range(self.max_steps):
            try:
                response = self.llm.generate(messages, self.tool_registry.schemas())
            except Exception as exc:
                final_reply = f"LLM 调用失败：{exc}"
                yield from self._emit_final_reply(final_reply)
                return

            if not response.tool_calls:
                final_reply = response.content or "Agent 已结束，但没有生成最终回复。"
                yield from self._emit_final_reply(final_reply)
                return

            messages.append(self._assistant_tool_message(response.tool_calls))
            for tool_call in response.tool_calls:
                yield {
                    "type": "tool_call",
                    "name": tool_call.name,
                    "call_id": tool_call.call_id,
                    "arguments": tool_call.arguments,
                }
                tool_output = self._run_tool(tool_call)
                yield {
                    "type": "tool_result",
                    "name": tool_call.name,
                    "call_id": tool_call.call_id,
                    "content": tool_output,
                }
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.call_id,
                        "content": tool_output,
                    }
                )
        yield from self._emit_final_reply("Agent 因达到最大循环次数而停止。")

    def _build_messages(
        self,
        user_input: str,
        conversation: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        messages.extend(conversation)
        messages.append({"role": "user", "content": user_input})
        return messages

    def _assistant_tool_message(self, tool_calls: list[ToolCall]) -> dict[str, Any]:
        return {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": tool_call.call_id or f"call_{index}",
                    "type": "function",
                    "function": {
                        "name": tool_call.name,
                        "arguments": json.dumps(tool_call.arguments, ensure_ascii=False),
                    },
                }
                for index, tool_call in enumerate(tool_calls, start=1)
            ],
        }

    def _run_tool(self, tool_call: ToolCall) -> str:
        tool = self.tool_registry.get(tool_call.name)
        if tool is None:
            return f"Tool '{tool_call.name}' is not registered."
        try:
            return tool.run(tool_call.arguments)
        except Exception as exc:  # pragma: no cover
            return f"Tool '{tool_call.name}' failed: {exc}"

    def _emit_final_reply(self, final_reply: str) -> Iterator[dict[str, Any]]:
        for chunk in self._chunk_text(final_reply):
            yield {"type": "assistant_delta", "content": chunk}
        yield {"type": "assistant", "content": final_reply}

    def _chunk_text(self, text: str, chunk_size: int = 24) -> Iterator[str]:
        if not text:
            return
        for index in range(0, len(text), chunk_size):
            yield text[index : index + chunk_size]


def build_agent() -> SimpleAgent:
    return SimpleAgent(
        llm=create_default_llm(),
        tool_registry=build_default_tool_registry(),
        system_prompt=build_system_prompt(),
    )


class PlaceholderAgent:
    def __init__(self) -> None:
        self._agent = build_agent()

    def run(
        self,
        user_input: str,
        *,
        conversation: list[dict[str, Any]] | None = None,
    ) -> AgentRunResult:
        return self._agent.run(user_input, conversation=conversation)

    def stream(
        self,
        user_input: str,
        *,
        conversation: list[dict[str, Any]] | None = None,
    ) -> Iterator[dict[str, Any]]:
        return self._agent.stream(user_input, conversation=conversation)
