from __future__ import annotations

import json
import os

import streamlit as st
import streamlit.components.v1 as components

try:
    from .agent import PlaceholderAgent
    from .tool import MEMORY_FILE, build_default_tool_registry, load_memory_items
    from .llm import load_env_file
except ImportError:  # pragma: no cover
    from agent import PlaceholderAgent
    from tool import MEMORY_FILE, build_default_tool_registry, load_memory_items
    from llm import load_env_file


APP_TITLE = "极简 Agent"


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, page_icon=":robot_face:", layout="wide")
    init_session_state()
    render_styles()
    user_input = st.chat_input("给 Agent 发一条消息...")
    render_page(user_input)


def init_session_state() -> None:
    load_env_file()
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": "这是一个用于展示最小 Agent 闭环的界面。",
                "kind": "text",
            }
        ]

    if "agent" not in st.session_state:
        st.session_state.agent = PlaceholderAgent()

    st.session_state.setdefault("latest_map_data", None)
    st.session_state.setdefault("latest_weather", None)
    st.session_state.setdefault("latest_tool_events", [])


def render_page(user_input: str | None) -> None:
    render_header()
    left, center = st.columns([1, 2.2], gap="large")

    with left:
        with st.container(border=True):
            render_tools_panel()
        with st.container(border=True):
            render_latest_tool_chain()
        with st.container(border=True):
            render_memory_panel()

    with center:
        with st.container(border=True):
            render_map_panel()
        render_chat_panel(user_input)


def render_styles() -> None:
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2rem;
            max-width: 1400px;
        }
        .app-header {
            position: relative;
            z-index: 10;
            background: #f7f6f2;
            padding: 0.2rem 0 0.8rem 0;
            margin-bottom: 0.4rem;
        }
        .demo-title {
            font-size: 2rem;
            font-weight: 700;
            letter-spacing: -0.03em;
            margin-bottom: 0.25rem;
            color: #1a1f16;
        }
        .demo-subtitle {
            font-size: 0.98rem;
            color: #5c6557;
            margin-bottom: 1.25rem;
        }
        .panel-title {
            font-size: 1.15rem;
            font-weight: 700;
            margin-bottom: 0.85rem;
            color: #1f2a1f;
        }
        .tool-chip {
            display: inline-block;
            font-size: 0.78rem;
            font-weight: 700;
            color: #2e6b45;
            background: #edf7f0;
            border: 1px solid #d7ebdd;
            border-radius: 999px;
            padding: 0.18rem 0.55rem;
            margin-bottom: 0.45rem;
        }
        .tool-desc {
            font-size: 0.92rem;
            color: #566153;
            margin-bottom: 0.9rem;
        }
        .chain-item {
            font-size: 0.9rem;
            color: #283226;
            padding: 0.65rem 0.8rem;
            border-radius: 0.8rem;
            background: #f6f7f3;
            border: 1px solid #eaede4;
            margin-bottom: 0.55rem;
        }
        .tool-call-box {
            font-size: 0.92rem;
            color: #7a5b12;
            background: #fff8e8;
            border: 1px solid #f2e1a8;
            border-radius: 0.8rem;
            padding: 0.7rem 0.9rem;
            margin: 0.1rem 0 0.5rem 0;
        }
        .tool-result-box {
            font-size: 0.92rem;
            color: #24507a;
            background: #eef6ff;
            border: 1px solid #cfe0f5;
            border-radius: 0.8rem;
            padding: 0.7rem 0.9rem;
            margin: 0.1rem 0 0.5rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header() -> None:
    st.markdown("<div class='app-header'>", unsafe_allow_html=True)
    st.markdown(f"<div class='demo-title'>{APP_TITLE}</div>", unsafe_allow_html=True)
    st.markdown(
        (
            "<div class='demo-subtitle'>"
            "一个用于博客演示的 Agent 结构样例：左侧展示能力与调用链，右侧展示地图结果与聊天过程。"
            "</div>"
        ),
        unsafe_allow_html=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)


def render_map_panel() -> None:
    st.markdown("<div class='panel-title'>地图结果</div>", unsafe_allow_html=True)

    weather = st.session_state.get("latest_weather")
    if weather:
        st.caption(
            f"{weather.get('city', '')} | {weather.get('weather', '')} | "
            f"{weather.get('temperature', '')}°C | {weather.get('reporttime', '')}"
        )

    map_data = st.session_state.get("latest_map_data")
    if not map_data:
        st.caption("还没有地图结果。你可以试试搜索地点、查天气或规划路线。")
        return

    if map_data.get("type") == "route":
        render_route_map(map_data)
        return

    if map_data.get("type") == "place_search":
        render_place_map(map_data)
        return

    st.caption("当前结果没有可展示的地图数据。")


def render_tools_panel() -> None:
    st.markdown("<div class='panel-title'>当前 Tools</div>", unsafe_allow_html=True)
    registry = build_default_tool_registry()
    for schema in registry.schemas():
        function = schema.get("function", {})
        name = function.get("name", "")
        description = function.get("description", "")
        st.markdown(f"<div class='tool-chip'>{name}</div>", unsafe_allow_html=True)
        st.markdown(f"<div class='tool-desc'>{description}</div>", unsafe_allow_html=True)


def render_latest_tool_chain() -> None:
    st.markdown("<div class='panel-title'>最近一次 Tool 链</div>", unsafe_allow_html=True)
    events = st.session_state.get("latest_tool_events", [])
    if not events:
        st.caption("当前还没有 tool 调用。")
        return

    for index, event in enumerate(events, start=1):
        if event["type"] == "tool_call":
            st.markdown(
                (
                    "<div class='chain-item'>"
                    f"{index}. call {event['name']}({format_arguments(event.get('arguments', {}))})"
                    "</div>"
                ),
                unsafe_allow_html=True,
            )
        elif event["type"] == "tool_result":
            preview = summarize_tool_result(event.get("name", ""), event.get("content", ""))
            preview = truncate_text(preview, max_length=140)
            st.markdown(
                f"<div class='chain-item'>{index}. result {preview}</div>",
                unsafe_allow_html=True,
            )


def render_memory_panel() -> None:
    st.markdown("<div class='panel-title'>长期记忆</div>", unsafe_allow_html=True)
    memory_items = load_memory_rows()
    if not memory_items:
        st.caption("还没有长期记忆。")
        return

    for item in reversed(memory_items[-12:]):
        st.code(item, language="json")


def load_memory_rows() -> list[str]:
    items = load_memory_items(MEMORY_FILE)
    return [json.dumps(item, ensure_ascii=False) for item in items]


def render_chat_panel(user_input: str | None) -> None:
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            render_message(message)

    if not user_input:
        return

    conversation = build_conversation_for_agent()
    append_message("user", user_input, kind="text")

    with st.chat_message("user"):
        st.write(user_input)

    stream_agent_reply(user_input, conversation)
    st.rerun()


def render_message(message: dict[str, str]) -> None:
    kind = message.get("kind", "text")
    content = message.get("content", "")

    if kind == "tool_call":
        st.markdown(f"<div class='tool-call-box'>{content}</div>", unsafe_allow_html=True)
        return

    if kind == "tool_result":
        st.markdown(f"<div class='tool-result-box'>{content}</div>", unsafe_allow_html=True)
        return

    st.write(content)


def build_conversation_for_agent() -> list[dict[str, str]]:
    conversation: list[dict[str, str]] = []
    for message in st.session_state.messages:
        if message.get("kind") != "text":
            continue
        role = message.get("role")
        content = message.get("content", "")
        if role not in {"user", "assistant"} or not content:
            continue
        conversation.append({"role": role, "content": content})
    return conversation


def append_agent_events(events: list[dict[str, str]]) -> None:
    st.session_state.latest_tool_events = [
        event for event in events if event["type"] in {"tool_call", "tool_result"}
    ]
    for event in events:
        if event["type"] == "tool_call":
            append_message(
                "assistant",
                f"调用工具：{event['name']}({format_arguments(event.get('arguments', {}))})",
                kind="tool_call",
            )
            continue

        if event["type"] == "tool_result":
            update_visual_state(event["name"], event["content"])
            summary = summarize_tool_result(event["name"], event["content"])
            append_message(
                "assistant",
                f"工具返回：{summary}",
                kind="tool_result",
            )
            continue

        append_message("assistant", event["content"], kind="text")


def stream_agent_reply(user_input: str, conversation: list[dict[str, str]]) -> None:
    assistant_text = ""
    collected_events: list[dict[str, str]] = []

    with st.chat_message("assistant"):
        status_placeholder = st.empty()
        text_placeholder = st.empty()

        status_placeholder.caption("思考中...")
        for event in st.session_state.agent.stream(user_input, conversation=conversation):
            if event["type"] == "tool_call":
                collected_events.append(event)
                status_placeholder.caption(
                    f"调用工具：{event['name']}({format_arguments(event.get('arguments', {}))})"
                )
                continue

            if event["type"] == "tool_result":
                collected_events.append(event)
                summary = summarize_tool_result(event["name"], event["content"])
                status_placeholder.info(f"工具返回：{summary}")
                continue

            if event["type"] == "assistant_delta":
                assistant_text += event["content"]
                text_placeholder.write(assistant_text)
                continue

            collected_events.append(event)

        if not assistant_text:
            text_placeholder.write("")

    append_agent_events(collected_events)


def format_arguments(arguments: dict[str, str]) -> str:
    if not arguments:
        return ""
    return ", ".join(f"{key}={value}" for key, value in arguments.items())


def append_message(role: str, content: str, *, kind: str) -> None:
    st.session_state.messages.append({"role": role, "content": content, "kind": kind})


def truncate_text(text: str, *, max_length: int) -> str:
    cleaned = " ".join(str(text).split())
    if len(cleaned) <= max_length:
        return cleaned
    return cleaned[: max_length - 3] + "..."


def summarize_tool_result(tool_name: str, content: str) -> str:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        return content

    if tool_name == "search_place" and payload.get("type") == "place_search":
        results = payload.get("results", [])
        if not isinstance(results, list) or not results:
            return "未找到地点结果。"
        names = [item.get("name", "") for item in results[:3] if isinstance(item, dict)]
        return f"找到 {len(results)} 个候选地点：{', '.join(name for name in names if name)}"

    if tool_name == "get_weather" and payload.get("type") == "weather":
        return (
            f"{payload.get('city', '')}：{payload.get('weather', '')}，"
            f"{payload.get('temperature', '')}°C，"
            f"风向 {payload.get('winddirection', '')}"
        )

    if tool_name == "plan_route" and payload.get("type") == "route":
        origin = payload.get("origin", {}).get("name", "")
        destination = payload.get("destination", {}).get("name", "")
        distance_km = round(float(payload.get("distance_m", 0)) / 1000, 1)
        duration_h = round(float(payload.get("duration_s", 0)) / 3600, 1)
        return f"{origin} -> {destination}，约 {distance_km} 公里，约 {duration_h} 小时"

    return content


def update_visual_state(tool_name: str, content: str) -> None:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        return

    if tool_name == "plan_route" and payload.get("type") == "route":
        st.session_state.latest_map_data = payload
        return

    if tool_name == "search_place" and payload.get("type") == "place_search":
        st.session_state.latest_map_data = payload
        return

    if tool_name == "get_weather" and payload.get("type") == "weather":
        st.session_state.latest_weather = payload
        if payload.get("location"):
            st.session_state.latest_map_data = {
                "type": "place_search",
                "results": [
                    {
                        "name": payload.get("city", ""),
                        "address": payload.get("weather", ""),
                        "location": payload.get("location"),
                    }
                ],
            }


def render_place_map(payload: dict[str, object]) -> None:
    results = payload.get("results", [])
    if not isinstance(results, list) or not results:
        st.caption("没有地点坐标可以展示。")
        return

    points = []
    for item in results:
        if not isinstance(item, dict):
            continue
        location = item.get("location", {})
        if not isinstance(location, dict):
            continue
        points.append(
            {
                "name": item.get("name", ""),
                "address": item.get("address", ""),
                "lon": location.get("lon"),
                "lat": location.get("lat"),
            }
        )
    if not points:
        st.caption("没有地点坐标可以展示。")
        return

    render_amap(
        markers=points,
        center={"lon": points[0]["lon"], "lat": points[0]["lat"]},
        zoom=8,
    )


def render_route_map(payload: dict[str, object]) -> None:
    path = payload.get("path", [])
    if not isinstance(path, list) or not path:
        st.caption("没有路线坐标可以展示。")
        return

    route_points = [
        [point.get("lon"), point.get("lat")]
        for point in path
        if isinstance(point, dict) and point.get("lon") is not None and point.get("lat") is not None
    ]
    if not route_points:
        st.caption("没有路线坐标可以展示。")
        return

    origin = payload.get("origin", {}).get("location", {})
    destination = payload.get("destination", {}).get("location", {})
    markers = []
    if isinstance(origin, dict) and origin.get("lon") is not None and origin.get("lat") is not None:
        markers.append(
            {
                "name": payload.get("origin", {}).get("name", "起点"),
                "address": "起点",
                "lon": origin.get("lon"),
                "lat": origin.get("lat"),
            }
        )
    if (
        isinstance(destination, dict)
        and destination.get("lon") is not None
        and destination.get("lat") is not None
    ):
        markers.append(
            {
                "name": payload.get("destination", {}).get("name", "终点"),
                "address": "终点",
                "lon": destination.get("lon"),
                "lat": destination.get("lat"),
            }
        )
    render_amap(
        markers=markers,
        path=route_points,
        center={"lon": route_points[0][0], "lat": route_points[0][1]},
        zoom=7,
    )
    distance_km = round(float(payload.get("distance_m", 0)) / 1000, 1)
    duration_h = round(float(payload.get("duration_s", 0)) / 3600, 1)
    st.caption(f"路线概览：约 {distance_km} 公里，预计 {duration_h} 小时。")


def render_amap(
    *,
    markers: list[dict[str, object]],
    center: dict[str, float],
    zoom: int,
    path: list[list[float]] | None = None,
) -> None:
    api_key = os.getenv("AMAP_JS_API_KEY") or os.getenv("AMAP_API_KEY")
    if not api_key:
        st.caption("未配置高德前端地图 Key，暂时无法显示高德底图。")
        return

    payload = {
        "markers": markers,
        "path": path or [],
        "center": center,
        "zoom": zoom,
    }
    html = f"""
    <div id="amap-demo" style="width: 100%; height: 360px; border-radius: 14px; overflow: hidden;"></div>
    <script type="text/javascript">
      window._amapPayload = {json.dumps(payload, ensure_ascii=False)};
    </script>
    <script src="https://webapi.amap.com/maps?v=2.0&key={api_key}"></script>
    <script>
      const payload = window._amapPayload;
      const map = new AMap.Map('amap-demo', {{
        zoom: payload.zoom,
        center: [payload.center.lon, payload.center.lat],
        mapStyle: 'amap://styles/normal',
        resizeEnable: true
      }});

      const bounds = [];
      for (const marker of payload.markers) {{
        const position = [marker.lon, marker.lat];
        bounds.push(position);
        const amapMarker = new AMap.Marker({{
          position,
          title: marker.name || ''
        }});
        map.add(amapMarker);
      }}

      if (payload.path && payload.path.length > 0) {{
        const polyline = new AMap.Polyline({{
          path: payload.path,
          strokeColor: '#1677ff',
          strokeWeight: 5,
          strokeOpacity: 0.95,
          lineJoin: 'round',
          lineCap: 'round'
        }});
        map.add(polyline);
        for (const point of payload.path) {{
          bounds.push(point);
        }}
      }}

      if (bounds.length > 1) {{
        map.setFitView();
      }}
    </script>
    """
    components.html(html, height=380)


if __name__ == "__main__":
    main()
