from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import error, parse, request


MEMORY_FILE = Path(__file__).with_name("memory.jsonl")
AMAP_BASE_URL = "https://restapi.amap.com"


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]

    def schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def run(self, arguments: dict[str, Any]) -> str:
        raise NotImplementedError


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def schemas(self) -> list[dict[str, Any]]:
        return [tool.schema() for tool in self._tools.values()]


class AMapTool(Tool):
    def __init__(self, name: str, description: str, parameters: dict[str, Any]) -> None:
        super().__init__(name=name, description=description, parameters=parameters)
        self.api_key = os.getenv("AMAP_API_KEY", "").strip()

    def ensure_api_key(self) -> str:
        if not self.api_key:
            raise RuntimeError("未配置 AMAP_API_KEY，无法调用高德地图 API。")
        return self.api_key

    def get_json(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        query = dict(params)
        query["key"] = self.ensure_api_key()
        url = f"{AMAP_BASE_URL}{path}?{parse.urlencode(query)}"
        req = request.Request(url=url, method="GET")

        try:
            with request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"高德 API 请求失败，HTTP {exc.code}: {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"高德 API 请求失败: {exc.reason}") from exc

        if "status" in data:
            if str(data.get("status")) != "1":
                info = data.get("info") or "未知错误"
                detail = data.get("infocode") or ""
                raise RuntimeError(f"高德 API 返回错误: {info} {detail}".strip())
            return data

        if "errcode" in data:
            raw_errcode = data.get("errcode", -1)
            errcode = int(raw_errcode) if raw_errcode is not None else -1
            if errcode not in {0, 10000}:
                info = data.get("errmsg") or "未知错误"
                detail = data.get("errdetail") or ""
                raise RuntimeError(f"高德 API 返回错误: {info} {detail}".strip())
            return data

        return data


class CurrentTimeTool(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="get_current_time",
            description="获取当前本地时间。",
            parameters={
                "type": "object",
                "properties": {},
                "required": [],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        del arguments
        return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class SearchPlaceTool(AMapTool):
    def __init__(self) -> None:
        super().__init__(
            name="search_place",
            description="搜索地点，返回候选地点名称、地址和坐标。",
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "要搜索的地点关键词，例如“康定”“新都桥咖啡馆”。",
                    },
                    "city": {
                        "type": "string",
                        "description": "可选的城市或地区范围，例如“成都”“甘孜”。",
                    },
                },
                "required": ["query"],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        query = str(arguments.get("query", "")).strip()
        city = str(arguments.get("city", "")).strip()
        if not query:
            return "没有提供地点查询内容。"

        data = self.get_json(
            "/v3/place/text",
            {
                "keywords": query,
                "city": city,
                "offset": 5,
                "page": 1,
                "extensions": "base",
            },
        )

        results = []
        for poi in data.get("pois", [])[:5]:
            location = parse_location(poi.get("location", ""))
            if not location:
                continue
            results.append(
                {
                    "name": poi.get("name", ""),
                    "address": poi.get("address", ""),
                    "city": poi.get("cityname", ""),
                    "adcode": poi.get("adcode", ""),
                    "location": location,
                }
            )

        payload = {
            "type": "place_search",
            "query": query,
            "city": city,
            "results": results,
        }
        return json.dumps(payload, ensure_ascii=False)


class SearchWeatherTool(AMapTool):
    def __init__(self) -> None:
        super().__init__(
            name="get_weather",
            description="查询某个城市或地点的当前天气。",
            parameters={
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "要查询天气的城市或地点名称，例如“康定”“成都”。",
                    },
                },
                "required": ["city"],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        city = str(arguments.get("city", "")).strip()
        if not city:
            return "没有提供天气查询地点。"

        place = resolve_place(city, api_key=self.ensure_api_key())
        adcode = place.get("adcode", "")
        if not adcode:
            raise RuntimeError("无法解析天气查询地点的 adcode。")

        data = self.get_json(
            "/v3/weather/weatherInfo",
            {
                "city": adcode,
                "extensions": "base",
            },
        )
        lives = data.get("lives", [])
        if not lives:
            return "没有查询到天气信息。"

        live = lives[0]
        payload = {
            "type": "weather",
            "city": live.get("city", place.get("name", city)),
            "province": live.get("province", ""),
            "weather": live.get("weather", ""),
            "temperature": live.get("temperature", ""),
            "winddirection": live.get("winddirection", ""),
            "windpower": live.get("windpower", ""),
            "reporttime": live.get("reporttime", ""),
            "location": place.get("location"),
        }
        return json.dumps(payload, ensure_ascii=False)


class PlanRouteTool(AMapTool):
    def __init__(self) -> None:
        super().__init__(
            name="plan_route",
            description="规划两地之间的骑行路线，返回距离、时长和路线坐标。",
            parameters={
                "type": "object",
                "properties": {
                    "origin": {
                        "type": "string",
                        "description": "起点名称，例如“成都”或“成都天府广场”。",
                    },
                    "destination": {
                        "type": "string",
                        "description": "终点名称，例如“康定”或“新都桥”。",
                    },
                },
                "required": ["origin", "destination"],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        origin_name = str(arguments.get("origin", "")).strip()
        destination_name = str(arguments.get("destination", "")).strip()
        if not origin_name or not destination_name:
            return "路线规划需要同时提供起点和终点。"

        api_key = self.ensure_api_key()
        origin = resolve_place(origin_name, api_key=api_key)
        destination = resolve_place(destination_name, api_key=api_key)
        origin_location = origin.get("location")
        destination_location = destination.get("location")
        if not origin_location or not destination_location:
            raise RuntimeError("无法解析路线规划的起点或终点坐标。")

        data = self.get_json(
            "/v4/direction/bicycling",
            {
                "origin": f"{origin_location['lon']},{origin_location['lat']}",
                "destination": f"{destination_location['lon']},{destination_location['lat']}",
            },
        )

        route_data = data.get("data", {})
        paths = route_data.get("paths", [])
        if not paths:
            return "没有查询到可用的骑行路线。"

        path = paths[0]
        steps = path.get("steps", [])
        polyline = []
        for step in steps:
            for item in str(step.get("polyline", "")).split(";"):
                location = parse_location(item)
                if location:
                    polyline.append(location)

        payload = {
            "type": "route",
            "mode": "riding",
            "origin": {
                "name": origin.get("name", origin_name),
                "location": origin_location,
            },
            "destination": {
                "name": destination.get("name", destination_name),
                "location": destination_location,
            },
            "distance_m": int(float(path.get("distance", 0) or 0)),
            "duration_s": int(float(path.get("duration", 0) or 0)),
            "steps": [
                {
                    "instruction": step.get("instruction", ""),
                    "distance_m": int(float(step.get("distance", 0) or 0)),
                    "duration_s": int(float(step.get("duration", 0) or 0)),
                }
                for step in steps[:8]
            ],
            "path": polyline,
        }
        return json.dumps(payload, ensure_ascii=False)


class SaveMemoryTool(Tool):
    def __init__(self, memory_file: Path = MEMORY_FILE) -> None:
        super().__init__(
            name="save_memory",
            description="把稳定的用户偏好或事实写入长期记忆。",
            parameters={
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "要写入长期记忆的文本。",
                    },
                },
                "required": ["text"],
            },
        )
        self.memory_file = memory_file

    def run(self, arguments: dict[str, Any]) -> str:
        text = str(arguments.get("text", ""))
        text = normalize_memory_text(text)
        if not text:
            return "没有提供要写入的记忆内容。"

        item = {
            "text": text,
            "ts": dt.datetime.now().isoformat(timespec="seconds"),
        }
        with self.memory_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
        return f"已写入长期记忆: {text}"


class SearchMemoryTool(Tool):
    def __init__(self, memory_file: Path = MEMORY_FILE) -> None:
        super().__init__(
            name="search_memory",
            description="检索已经保存的长期记忆。",
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "用来检索长期记忆的查询文本。",
                    },
                },
                "required": ["query"],
            },
        )
        self.memory_file = memory_file

    def run(self, arguments: dict[str, Any]) -> str:
        query = normalize_query(str(arguments.get("query", "")))
        if not self.memory_file.exists():
            return "当前还没有长期记忆。"

        items = load_memory_items(self.memory_file)
        if not items:
            return "当前还没有长期记忆。"

        terms = extract_query_terms(query)
        scored_items = []
        for item in items:
            text = str(item.get("text", ""))
            score = score_memory_item(text, query, terms)
            if score > 0:
                scored_items.append((score, item))

        if scored_items:
            scored_items.sort(
                key=lambda pair: (
                    pair[0],
                    pair[1].get("ts", ""),
                ),
                reverse=True,
            )
            matches = [item for _, item in scored_items[:5]]
        else:
            matches = list(reversed(items))[:3]

        lines = [f"- {item.get('text', '')}" for item in matches[:5]]
        return "\n".join(lines)


def build_default_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(CurrentTimeTool())
    registry.register(SaveMemoryTool())
    registry.register(SearchMemoryTool())
    registry.register(SearchPlaceTool())
    registry.register(SearchWeatherTool())
    registry.register(PlanRouteTool())
    return registry


def load_memory_items(memory_file: Path = MEMORY_FILE) -> list[dict[str, Any]]:
    if not memory_file.exists():
        return []

    items: list[dict[str, Any]] = []
    for line in memory_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return items


def normalize_memory_text(text: str) -> str:
    cleaned = text.strip()
    prefixes = [
        "记住：",
        "记住:",
        "记住，",
        "记住,",
        "帮我记住：",
        "帮我记住:",
        "帮我记住",
        "请记住：",
        "请记住:",
        "请记住",
    ]
    for prefix in prefixes:
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
            break
    return cleaned


def normalize_query(query: str) -> str:
    return query.strip().replace("？", "").replace("?", "").replace("。", "")


def extract_query_terms(query: str) -> list[str]:
    terms: list[str] = []
    compact = query.replace(" ", "")

    for piece in [query, compact]:
        if piece and len(piece) >= 2:
            terms.append(piece)

    phrase_aliases = {
        "骑摩托": ["摩托", "骑车", "机车", "摩托车"],
        "摩托": ["摩托", "机车", "摩托车"],
        "小猫": ["猫", "小猫", "宠物"],
        "名字": ["名字", "叫", "姓名"],
        "偏好": ["偏好", "喜欢", "不喜欢"],
    }
    for phrase, aliases in phrase_aliases.items():
        if phrase in compact:
            terms.extend(aliases)

    stop_terms = {"你", "我", "还", "记得", "一下", "之前", "说过", "我的", "用户"}
    for token in compact.split():
        token = token.strip()
        if len(token) >= 2 and token not in stop_terms:
            terms.append(token)

    deduped: list[str] = []
    for term in terms:
        if len(term) < 2:
            continue
        if term in stop_terms:
            continue
        if term not in deduped:
            deduped.append(term)
    return deduped


def score_memory_item(text: str, query: str, terms: list[str]) -> int:
    normalized_text = normalize_query(text)
    score = 0

    if query and query in normalized_text:
        score += 6

    for term in terms:
        if term in normalized_text:
            score += 2

    if query and any(char in normalized_text for char in query if len(char.strip()) > 0):
        score += 1

    return score


def parse_location(raw: str) -> dict[str, float] | None:
    text = str(raw).strip()
    if not text or "," not in text:
        return None
    try:
        lon_text, lat_text = text.split(",", 1)
        return {"lon": float(lon_text), "lat": float(lat_text)}
    except ValueError:
        return None


def resolve_place(query: str, *, api_key: str) -> dict[str, Any]:
    geocode = resolve_place_with_geocode(query, api_key=api_key)
    if geocode:
        return geocode

    return resolve_place_with_text_search(query, api_key=api_key)


def resolve_place_with_geocode(query: str, *, api_key: str) -> dict[str, Any] | None:
    params = {
        "address": query,
        "key": api_key,
    }
    url = f"{AMAP_BASE_URL}/v3/geocode/geo?{parse.urlencode(params)}"
    req = request.Request(url=url, method="GET")

    try:
        with request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"高德 API 请求失败，HTTP {exc.code}: {detail}") from exc
    except error.URLError as exc:
        raise RuntimeError(f"高德 API 请求失败: {exc.reason}") from exc

    if str(data.get("status")) != "1":
        info = data.get("info") or "未知错误"
        detail = data.get("infocode") or ""
        raise RuntimeError(f"高德 API 返回错误: {info} {detail}".strip())

    geocodes = data.get("geocodes", [])
    if not geocodes:
        return None

    item = geocodes[0]
    location = parse_location(item.get("location", ""))
    if not location:
        return None
    return {
        "name": item.get("formatted_address", query),
        "address": item.get("formatted_address", ""),
        "adcode": item.get("adcode", ""),
        "location": location,
    }


def resolve_place_with_text_search(query: str, *, api_key: str) -> dict[str, Any]:
    params = {
        "keywords": query,
        "offset": 1,
        "page": 1,
        "extensions": "base",
        "key": api_key,
    }
    url = f"{AMAP_BASE_URL}/v3/place/text?{parse.urlencode(params)}"
    req = request.Request(url=url, method="GET")

    try:
        with request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"高德 API 请求失败，HTTP {exc.code}: {detail}") from exc
    except error.URLError as exc:
        raise RuntimeError(f"高德 API 请求失败: {exc.reason}") from exc

    if "status" in data:
        if str(data.get("status")) != "1":
            info = data.get("info") or "未知错误"
            detail = data.get("infocode") or ""
            raise RuntimeError(f"高德 API 返回错误: {info} {detail}".strip())

    pois = data.get("pois", [])
    if not pois:
        raise RuntimeError(f"没有搜索到地点：{query}")

    poi = pois[0]
    location = parse_location(poi.get("location", ""))
    if not location:
        raise RuntimeError(f"地点缺少有效坐标：{query}")
    return {
        "name": poi.get("name", query),
        "address": poi.get("address", ""),
        "adcode": poi.get("adcode", ""),
        "location": location,
    }
