from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol
from urllib import error, request


DEFAULT_MODEL = "qwen3.5-plus"
DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
ENV_FILE = Path(__file__).with_name(".env")


@dataclass
class ToolCall:
    name: str
    call_id: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMResponse:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


@dataclass
class AgentRunResult:
    final_reply: str
    events: list[dict[str, Any]] = field(default_factory=list)


class LLM(Protocol):
    def generate(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse: ...


class OpenAICompatibleLLM:
    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout_seconds: int = 60,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def generate(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
        }
        if tools:
            payload["tools"] = tools

        response_json = self._post_json("/chat/completions", payload)
        message = response_json["choices"][0]["message"]
        return LLMResponse(
            content=message.get("content") or "",
            tool_calls=self._parse_tool_calls(message.get("tool_calls", [])),
        )

    def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url=f"{self.base_url}{path}",
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"LLM request failed with HTTP {exc.code}: {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"LLM request failed: {exc.reason}") from exc

    def _parse_tool_calls(self, raw_tool_calls: list[dict[str, Any]]) -> list[ToolCall]:
        parsed: list[ToolCall] = []
        for item in raw_tool_calls:
            function = item.get("function", {})
            name = function.get("name")
            if not name:
                continue
            arguments = self._parse_arguments(function.get("arguments"))
            parsed.append(
                ToolCall(
                    name=name,
                    call_id=str(item.get("id", "")),
                    arguments=arguments,
                )
            )
        return parsed

    def _parse_arguments(self, raw_arguments: Any) -> dict[str, Any]:
        if raw_arguments is None:
            return {}
        if isinstance(raw_arguments, dict):
            return raw_arguments
        if isinstance(raw_arguments, str):
            text = raw_arguments.strip()
            if not text:
                return {}
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                return {"raw": text}
            return parsed if isinstance(parsed, dict) else {"raw": parsed}
        return {"raw": raw_arguments}


class DemoLLM:
    """Fallback model so the app remains usable without API credentials."""

    def generate(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        del tools
        last_message = messages[-1]

        if last_message.get("role") == "tool":
            return self._reply_after_tool(last_message)

        user_input = str(last_message.get("content", ""))
        lowered = user_input.lower()

        if "几点" in user_input or "时间" in user_input or "time" in lowered:
            return LLMResponse(tool_calls=[ToolCall(name="get_current_time", call_id="call_time")])

        if "记住" in user_input:
            return LLMResponse(
                tool_calls=[
                    ToolCall(
                        name="save_memory",
                        call_id="call_save_memory",
                        arguments={"text": user_input},
                    )
                ]
            )

        if any(token in user_input for token in ["偏好", "记得", "memory"]):
            return LLMResponse(
                tool_calls=[
                    ToolCall(
                        name="search_memory",
                        call_id="call_search_memory",
                        arguments={"query": user_input},
                    )
                ]
            )

        if any(token in user_input for token in ["天气", "气温", "下雨"]):
            return LLMResponse(
                tool_calls=[
                    ToolCall(
                        name="get_weather",
                        call_id="call_weather",
                        arguments={"city": user_input},
                    )
                ]
            )

        if any(token in user_input for token in ["路线", "路书", "怎么走", "骑到", "骑去"]):
            places = self._extract_places_for_route(user_input)
            if places:
                return LLMResponse(
                    tool_calls=[
                        ToolCall(
                            name="plan_route",
                            call_id="call_route",
                            arguments={"origin": places[0], "destination": places[1]},
                        )
                    ]
                )

        if any(token in user_input for token in ["哪里", "景点", "咖啡馆", "地点", "城市"]):
            return LLMResponse(
                tool_calls=[
                    ToolCall(
                        name="search_place",
                        call_id="call_place_search",
                        arguments={"query": user_input},
                    )
                ]
            )

        return LLMResponse(content="这是极简 Agent 骨架。配置好千问 API Key 后，这里会切到真实 LLM 对话。")

    def _reply_after_tool(self, tool_message: dict[str, Any]) -> LLMResponse:
        tool_name = self._tool_name_from_message(tool_message)
        tool_output = str(tool_message.get("content", ""))

        if tool_name == "get_current_time":
            return LLMResponse(content=f"当前时间是：{tool_output}")
        if tool_name == "save_memory":
            if "已写入长期记忆" in tool_output:
                return LLMResponse(content="我先把这条信息记下来了。")
            return LLMResponse(content=tool_output)
        if tool_name == "search_memory":
            return LLMResponse(content=f"我查了一下长期记忆。\n\n{tool_output}")
        if tool_name in {"search_place", "get_weather", "plan_route"}:
            return LLMResponse(content=self._summarize_map_tool_result(tool_name, tool_output))
        return LLMResponse(content=tool_output)

    def _tool_name_from_message(self, tool_message: dict[str, Any]) -> str:
        call_id = str(tool_message.get("tool_call_id", ""))
        if call_id == "call_time":
            return "get_current_time"
        if call_id == "call_save_memory":
            return "save_memory"
        if call_id == "call_search_memory":
            return "search_memory"
        if call_id == "call_weather":
            return "get_weather"
        if call_id == "call_route":
            return "plan_route"
        if call_id == "call_place_search":
            return "search_place"
        return str(tool_message.get("name", ""))

    def _extract_places_for_route(self, user_input: str) -> tuple[str, str] | None:
        separators = ["到", "去", "->", "→"]
        text = user_input.replace("怎么走", "").replace("路线", "").replace("骑", "")
        for separator in separators:
            if separator in text:
                parts = [part.strip(" ，,。") for part in text.split(separator) if part.strip(" ，,。")]
                if len(parts) >= 2:
                    return parts[0], parts[1]
        return None

    def _summarize_map_tool_result(self, tool_name: str, tool_output: str) -> str:
        try:
            payload = json.loads(tool_output)
        except json.JSONDecodeError:
            return tool_output

        if tool_name == "search_place":
            results = payload.get("results", [])
            if not results:
                return "没有找到合适的地点结果。"
            lines = ["我找到这些地点："]
            for item in results[:3]:
                lines.append(
                    f"- {item.get('name', '')}，{item.get('address', '') or item.get('city', '')}"
                )
            return "\n".join(lines)

        if tool_name == "get_weather":
            city = payload.get("city", "")
            weather = payload.get("weather", "")
            temperature = payload.get("temperature", "")
            wind = payload.get("winddirection", "")
            return f"{city}当前天气{weather}，气温{temperature}°C，风向{wind}。"

        if tool_name == "plan_route":
            origin = payload.get("origin", {}).get("name", "")
            destination = payload.get("destination", {}).get("name", "")
            distance_km = round(float(payload.get("distance_m", 0)) / 1000, 1)
            duration_h = round(float(payload.get("duration_s", 0)) / 3600, 1)
            return f"我查到从{origin}到{destination}的骑行路线，全程约{distance_km}公里，预计{duration_h}小时。"

        return tool_output


def create_default_llm() -> LLM:
    load_env_file()
    api_key = os.getenv("SIMPLE_AGENT_API_KEY") or os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        return DemoLLM()

    model = os.getenv("SIMPLE_AGENT_MODEL", DEFAULT_MODEL)
    base_url = os.getenv("SIMPLE_AGENT_BASE_URL", DEFAULT_BASE_URL)
    return OpenAICompatibleLLM(
        api_key=api_key,
        model=model,
        base_url=base_url,
    )


def load_env_file(path: Path = ENV_FILE) -> None:
    if not path.exists():
        return

    for line in path.read_text(encoding="utf-8").splitlines():
        item = line.strip()
        if not item or item.startswith("#") or "=" not in item:
            continue
        key, value = item.split("=", 1)
        os.environ.setdefault(key.strip(), _strip_quotes(value.strip()))


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value
