#!/usr/bin/env python3
"""Hosted Streamable-HTTP Remote MCP Server for VAND AI (https://vand.app/mcp).

Pure Python 3 stdlib (zero pip dependencies), listening on 127.0.0.1:18890 behind Caddy.
Exposes:
  - Zero-auth discovery tools: vand_list_models, vand_live_benchmark
  - Bearer-authenticated multimodal tools (caller supplies own VAND API key via
    Authorization: Bearer sk-..., X-Vand-Api-Key, or ?apiKey=...):
      vand_chat_consult, vand_generate_image, vand_generate_video, vand_generate_music
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

HOST = os.environ.get("VAND_MCP_HOST", "127.0.0.1")
PORT = int(os.environ.get("VAND_MCP_PORT", "18890"))
MODEL_PLAZA_URL = os.environ.get("VAND_MODEL_PLAZA_URL", "http://127.0.0.1:8103/api/v1/model-plaza")
PUBLIC_MODEL_PLAZA_URL = "https://vand.app/api/v1/model-plaza"
BENCHMARK_URL = os.environ.get("VAND_BENCHMARK_URL", "https://blog.koso.pro/api/benchmarks/latest")
TEXT_API_BASE = os.environ.get("VAND_TEXT_API_BASE", "https://text-api.vand.app").rstrip("/")
MEDIA_API_BASE = os.environ.get("VAND_MEDIA_API_BASE", TEXT_API_BASE).rstrip("/")

SERVER_INFO = {"name": "io.github.koso-cc/vand-mcp-server", "version": "1.1.0"}
SUPPORTED_PROTOCOLS = ("2025-03-26", "2024-11-05")
CACHE_TTL_SEC = 120.0

_cache_lock = threading.Lock()
_cache: dict[str, tuple[float, Any]] = {}

TRIAL_HINT = (
    "No VAND API key was supplied in Authorization: Bearer <VAND_API_KEY> or X-Vand-Api-Key header.\n"
    "1) Claim ¥5.00 free trial credit (no foreign card needed): https://vand.app/register?promo=CHUHAI-AI\n"
    "2) Or buy a no-registration ¥20/¥98/¥288 balance redeem card: https://chuhai168.net/product/38311\n"
    "3) Pass Authorization: Bearer sk-... when connecting to https://vand.app/mcp."
)

TOOLS: list[dict[str, Any]] = [
    {
        "name": "vand_list_models",
        "description": "Search live models, groups, and pay-as-you-go pricing from VAND AI Model Plaza (works without an API key).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional case-insensitive filter (claude, gpt, gemini, seedance, seedream, suno)."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "description": "Max models to return (default 25)."},
            },
        },
    },
    {
        "name": "vand_live_benchmark",
        "description": "Fetch daily measured latency (ms), availability, and price benchmarks for flagship LLMs via VAND AI (works without an API key).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "vand_chat_consult",
        "description": "Call Claude, GPT, Gemini, Grok, or DeepSeek via VAND AI OpenAI-compatible gateway. Requires Authorization: Bearer <VAND_API_KEY>.",
        "inputSchema": {
            "type": "object",
            "required": ["prompt"],
            "properties": {
                "model": {"type": "string", "description": "Model ID (default: claude-sonnet-5-5)."},
                "prompt": {"type": "string", "description": "Prompt text."},
                "system": {"type": "string", "description": "Optional system instruction."},
                "temperature": {"type": "number", "description": "Optional temperature (0-2)."},
                "max_tokens": {"type": "integer", "description": "Optional max output tokens (default 1024)."},
            },
        },
    },
    {
        "name": "vand_generate_image",
        "description": "Generate 2K/HD images with doubao-seedream-5-5, gemini-nano-banana-3, or gpt-image-2.6-sunburst. Requires Authorization: Bearer <VAND_API_KEY>.",
        "inputSchema": {
            "type": "object",
            "required": ["prompt"],
            "properties": {
                "prompt": {"type": "string", "description": "Image generation prompt."},
                "model": {"type": "string", "description": "Model ID (default: doubao-seedream-5-5)."},
                "size": {"type": "string", "description": "Aspect ratio or size (e.g. 1:1, 9:16, 16:9, 1024x1024)."},
            },
        },
    },
    {
        "name": "vand_generate_video",
        "description": "Create or poll AI video generation tasks (Seedance 2.6 / Kling 4.5). Requires Authorization: Bearer <VAND_API_KEY>.",
        "inputSchema": {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {"type": "string", "enum": ["create", "poll"]},
                "prompt": {"type": "string", "description": "Video prompt (required for create)."},
                "model": {"type": "string", "description": "Model ID (default: dreamina-seedance-2.6-flash)."},
                "aspectRatio": {"type": "string", "description": "Aspect ratio (default: 9:16)."},
                "duration": {"type": "integer", "description": "Seconds (default: 5)."},
                "resolution": {"type": "string", "enum": ["480p", "720p", "1080p"]},
                "taskId": {"type": "string", "description": "Task ID (required for poll)."},
            },
        },
    },
    {
        "name": "vand_generate_music",
        "description": "Create or poll AI music/BGM generation via VAND AI. Requires Authorization: Bearer <VAND_API_KEY>.",
        "inputSchema": {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {"type": "string", "enum": ["create", "poll"]},
                "prompt": {"type": "string"},
                "model": {"type": "string", "description": "Model ID (default: suno-v6)."},
                "instrumental": {"type": "boolean"},
                "taskId": {"type": "string"},
            },
        },
    },
]


def _http_json(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, body: dict | None = None, timeout: int = 45) -> Any:
    hdrs = {"User-Agent": "vand-remote-mcp/1.1"}
    if headers:
        hdrs.update(headers)
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _cached_fetch(key: str, fetcher) -> Any:
    now = time.time()
    with _cache_lock:
        entry = _cache.get(key)
        if entry and now - entry[0] < CACHE_TTL_SEC:
            return entry[1]
    val = fetcher()
    with _cache_lock:
        _cache[key] = (now, val)
    return val


def _fetch_model_plaza() -> dict[str, Any]:
    for url in (MODEL_PLAZA_URL, PUBLIC_MODEL_PLAZA_URL):
        try:
            return _http_json(url, timeout=12)
        except Exception:
            continue
    raise RuntimeError("Unable to fetch VAND Model Plaza")


def handle_list_models(args: dict[str, Any], api_key: str) -> dict[str, Any]:
    data = _cached_fetch("model_plaza", _fetch_model_plaza)
    payload = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), dict) else data
    groups = payload.get("groups") if isinstance(payload, dict) and isinstance(payload.get("groups"), list) else []
    raw_models = payload.get("models") if isinstance(payload, dict) and isinstance(payload.get("models"), list) else []

    q = str(args.get("query") or "").strip().lower()
    limit = max(1, min(100, int(args.get("limit") or 25)))

    flattened: list[dict[str, Any]] = []
    if raw_models:
        for m in raw_models:
            if not isinstance(m, dict):
                continue
            flattened.append(
                {
                    "id": m.get("id") or m.get("model") or m.get("name") or "",
                    "group": m.get("group_name") or m.get("group") or "",
                    "provider": m.get("provider") or m.get("platform") or "",
                    "input_price": m.get("input_price", m.get("input_price_per_m")),
                    "output_price": m.get("output_price", m.get("output_price_per_m")),
                    "per_call_price": m.get("per_call_price", m.get("price")),
                }
            )
    else:
        for g in groups:
            if not isinstance(g, dict):
                continue
            gname = g.get("name") or g.get("title") or g.get("slug") or ""
            gplat = g.get("platform") or ""
            for m in g.get("models") or []:
                if isinstance(m, str):
                    flattened.append({"id": m, "group": gname, "provider": gplat})
                elif isinstance(m, dict):
                    flattened.append(
                        {
                            "id": m.get("id") or m.get("model") or m.get("name") or "",
                            "group": gname,
                            "provider": m.get("provider") or gplat,
                            "input_price": m.get("input_price"),
                            "output_price": m.get("output_price"),
                            "per_call_price": m.get("per_call_price", m.get("price")),
                        }
                    )

    filtered = [m for m in flattened if not q or q in f"{m.get('id','')} {m.get('group','')} {m.get('provider','')}".lower()]
    return {
        "source": PUBLIC_MODEL_PLAZA_URL,
        "remote_mcp": "https://vand.app/mcp",
        "total_groups": len(groups),
        "total_models": len(flattened),
        "matched_models": len(filtered),
        "api_key_supplied": bool(api_key),
        "trial_promo": {
            "code": "CHUHAI-AI",
            "bonus_cny": 5,
            "register_url": "https://vand.app/register?promo=CHUHAI-AI",
            "redeem_card_url": "https://chuhai168.net/product/38311",
        },
        "models": filtered[:limit],
    }


def handle_live_benchmark() -> dict[str, Any]:
    try:
        return _cached_fetch("benchmarks", lambda: _http_json(BENCHMARK_URL, timeout=12))
    except Exception as exc:
        return {
            "source": "https://blog.koso.pro/benchmarks",
            "status": "initializing",
            "detail": str(exc)[:200],
            "model_plaza_url": PUBLIC_MODEL_PLAZA_URL,
            "trial_url": "https://vand.app/register?promo=CHUHAI-AI",
        }


def handle_tool_call(name: str, args: dict[str, Any], api_key: str) -> dict[str, Any]:
    if name == "vand_list_models":
        return handle_list_models(args, api_key)
    if name == "vand_live_benchmark":
        return handle_live_benchmark()

    if not api_key:
        return {"error": "missing_api_key", "hint": TRIAL_HINT}

    auth_headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    if name == "vand_chat_consult":
        messages = []
        if args.get("system"):
            messages.append({"role": "system", "content": str(args["system"])})
        messages.append({"role": "user", "content": str(args.get("prompt") or "")})
        body: dict[str, Any] = {
            "model": str(args.get("model") or "claude-sonnet-5-5"),
            "messages": messages,
            "max_tokens": int(args.get("max_tokens") or 1024),
        }
        if args.get("temperature") is not None:
            body["temperature"] = float(args["temperature"])
        res = _http_json(f"{TEXT_API_BASE}/v1/chat/completions", method="POST", headers=auth_headers, body=body, timeout=90)
        return {
            "model": res.get("model") or body["model"],
            "content": (((res.get("choices") or [{}])[0].get("message") or {}).get("content") or ""),
            "usage": res.get("usage"),
        }

    if name == "vand_generate_image":
        body = {
            "model": str(args.get("model") or "doubao-seedream-5-5"),
            "prompt": str(args.get("prompt") or ""),
            "size": str(args.get("size") or "1:1"),
        }
        return _http_json(f"{MEDIA_API_BASE}/v1/images/generations", method="POST", headers=auth_headers, body=body, timeout=120)

    if name == "vand_generate_video":
        action = str(args.get("action") or "create")
        if action == "poll":
            tid = str(args.get("taskId") or "").strip()
            if not tid:
                raise ValueError("taskId is required for poll")
            return _http_json(f"{MEDIA_API_BASE}/v1/videos/{urllib.parse.quote(tid)}", headers={"Authorization": f"Bearer {api_key}"}, timeout=30)
        body = {
            "model": str(args.get("model") or "dreamina-seedance-2.6-flash"),
            "prompt": str(args.get("prompt") or ""),
            "aspect_ratio": str(args.get("aspectRatio") or "9:16"),
            "duration": int(args.get("duration") or 5),
            "resolution": str(args.get("resolution") or "720p"),
        }
        return _http_json(f"{MEDIA_API_BASE}/v1/videos", method="POST", headers=auth_headers, body=body, timeout=60)

    if name == "vand_generate_music":
        action = str(args.get("action") or "create")
        if action == "poll":
            tid = str(args.get("taskId") or "").strip()
            if not tid:
                raise ValueError("taskId is required for poll")
            return _http_json(f"{MEDIA_API_BASE}/v1/music/{urllib.parse.quote(tid)}", headers={"Authorization": f"Bearer {api_key}"}, timeout=30)
        body = {
            "model": str(args.get("model") or "suno-v6"),
            "prompt": str(args.get("prompt") or ""),
            "instrumental": bool(args.get("instrumental", True)),
        }
        return _http_json(f"{MEDIA_API_BASE}/v1/music", method="POST", headers=auth_headers, body=body, timeout=60)

    raise KeyError(f"Unknown tool: {name}")


def dispatch_rpc(msg: Any, api_key: str) -> dict[str, Any] | None:
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    rid = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "initialize":
        req_ver = str(params.get("protocolVersion") or SUPPORTED_PROTOCOLS[0])
        proto = req_ver if req_ver in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": "Use vand_list_models or vand_live_benchmark without an API key; pass Authorization: Bearer <VAND_API_KEY> to call chat/image/video/music tools.",
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            res = handle_tool_call(tname, targs, api_key)
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]},
            }
        except KeyError as exc:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": str(exc)}}
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"isError": True, "content": [{"type": "text", "text": f"Error executing {tname}: {exc}"}]},
            }
    if rid is None:
        return None
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


class McpHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send_cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, Accept, Mcp-Session-Id, X-Vand-Api-Key")

    def _send_json(self, code: int, payload: Any) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self._send_cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _extract_api_key(self) -> str:
        auth = str(self.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        xk = str(self.headers.get("X-Vand-Api-Key") or "").strip()
        if xk:
            return xk
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        return str((qs.get("apiKey") or [""])[0]).strip()

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._send_cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        accept = str(self.headers.get("Accept") or "").lower()
        if "text/event-stream" in accept and "application/json" not in accept:
            self.send_response(405)
            self._send_cors()
            self.send_header("Allow", "POST, OPTIONS")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._send_json(
            200,
            {
                "ok": True,
                "service": SERVER_INFO["name"],
                "version": SERVER_INFO["version"],
                "transport": "streamable-http",
                "endpoint": "https://vand.app/mcp",
                "tools": [t["name"] for t in TOOLS],
                "docs": "https://github.com/koso-cc/vand-mcp-server",
                "benchmarks": "https://blog.koso.pro/benchmarks",
                "trial_register": "https://vand.app/register?promo=CHUHAI-AI",
            },
        )

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 2_000_000:
            self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Invalid body size"}})
            return
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            return

        api_key = self._extract_api_key()
        if isinstance(body, list):
            responses = [r for item in body if (r := dispatch_rpc(item, api_key)) is not None]
            if not responses:
                self.send_response(202)
                self._send_cors()
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send_json(200, responses)
            return

        resp = dispatch_rpc(body, api_key)
        if resp is None:
            self.send_response(202)
            self._send_cors()
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._send_json(200, resp)

    def log_message(self, fmt: str, *args: Any) -> None:
        pass


def main() -> None:
    srv = ThreadingHTTPServer((HOST, PORT), McpHandler)
    print(f"vand-remote-mcp listening on http://{HOST}:{PORT}/mcp", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
