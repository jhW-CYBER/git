"""可切换的 Chat Completions 模型入口；默认无网络请求。"""
import json
import os
from pathlib import Path
import re
from urllib import request, error
from urllib.parse import urlsplit, urlunsplit


DEFAULT_CONFIG = Path(__file__).with_name("profiles.example.json")
_FIELDS = {"mode", "url", "model", "key_env", "thinking_disabled"}
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
_ENV = re.compile(r"[A-Z_][A-Z0-9_]{0,79}")


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def endpoint_url(url, mode):
    try:
        p = urlsplit(url)
        host = p.hostname
        port = p.port
    except ValueError:
        raise ValueError("模型接口地址无效。") from None
    if (not host or p.username is not None or p.password is not None or p.query or p.fragment
            or not p.path.rstrip("/").endswith("/chat/completions")):
        raise ValueError("请用完整的 /chat/completions 地址，不能在 URL 中放认证信息或参数。")
    if mode == "local":
        if host not in {"localhost", "127.0.0.1", "::1"} or p.scheme not in {"http", "https"}:
            raise ValueError("本地模式只允许回环地址（127.0.0.1、localhost 或 ::1）。")
        # 固定回环，不依赖 localhost 的 DNS/hosts 配置。
        addr = "[::1]" if host == "::1" else "127.0.0.1"
        netloc = f"{addr}:{port}" if port is not None else addr
        return urlunsplit((p.scheme, netloc, p.path.rstrip("/"), "", ""))
    if mode != "online" or p.scheme != "https":
        raise ValueError("联网模式必须使用 HTTPS。")
    return urlunsplit((p.scheme, p.netloc, p.path.rstrip("/"), "", ""))


def read_profiles(path=DEFAULT_CONFIG):
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        raise ValueError("配置文件打不开，或不是有效 JSON。") from None
    if not isinstance(raw, dict) or set(raw) != {"profiles"} or not isinstance(raw["profiles"], dict):
        raise ValueError("配置文件应包含 profiles 对象。")
    for name, row in raw["profiles"].items():
        if (not _NAME.fullmatch(name) or not isinstance(row, dict) or set(row) - _FIELDS
                or type(row.get("thinking_disabled", False)) is not bool
                or not isinstance(row.get("url"), str) or not isinstance(row.get("model"), str)):
            raise ValueError("配置项无效。不要把密钥、请求头或其他额外字段写入文件。")
        endpoint_url(row["url"], row.get("mode"))
        key_env = row.get("key_env")
        if row["mode"] == "online" and (not isinstance(key_env, str) or not _ENV.fullmatch(key_env)):
            raise ValueError("联网配置必须指定密钥所在的环境变量名 key_env。")
        if row["mode"] == "local" and key_env is not None:
            raise ValueError("本地端点不接收云端密钥；删除该配置的 key_env。")
    return raw["profiles"]


class ChatAPI:
    """同一协议适配器，按配置切换模型和服务。"""
    def __init__(self, url, model, key=None, *, mode="online", thinking_disabled=False):
        self.url = endpoint_url(url, mode)
        self.model = model.strip()
        self.mode = mode
        if not self.model or self.model.startswith("<"):
            raise ValueError("请在配置里填真实模型 ID，或通过 --model 指定。")
        if mode == "local" and (key or re.search(r"[:_-]cloud(?:[:_-]|$)", self.model, re.I)):
            raise ValueError("本地模式不发送密钥，也不能使用转接云端的模型标记。")
        if mode == "online" and (not key or any(ord(c) < 33 or ord(c) > 126 for c in key)):
            raise ValueError("联网模式需要有效的环境变量密钥。")
        self._key = key
        self.thinking_disabled = thinking_disabled
        self.timeout = 120 if mode == "local" else 45

    @classmethod
    def from_env(cls):
        names = ("AGENT_API_URL", "AGENT_MODEL", "AGENT_API_KEY")
        values = [os.environ.get(k, "").strip() for k in names]
        missing = [k for k, v in zip(names, values) if not v]
        if missing:
            raise ValueError("缺少环境变量：" + "、".join(missing))
        return cls(*values)

    @classmethod
    def for_profile(cls, mode, name, path=DEFAULT_CONFIG, model_override=None):
        rows = read_profiles(path)
        if name not in rows:
            raise ValueError("找不到指定配置。可用 --list-profiles 查看。")
        r = rows[name]
        if r["mode"] != mode:
            raise ValueError("所选配置与 --mode 不一致，不会自动切换。")
        key = os.environ.get(r["key_env"], "").strip() if mode == "online" else None
        if mode == "online" and not key:
            raise ValueError(f"请在终端设置环境变量 {r['key_env']}，不要把密钥填进配置文件。")
        return cls(r["url"], model_override if model_override is not None else r["model"],
                   key, mode=mode, thinking_disabled=r.get("thinking_disabled", False))

    def __call__(self, messages, tools):
        body = {"model": self.model, "messages": messages}
        if self.thinking_disabled:
            body["thinking"] = {"type": "disabled"}
        if tools:
            body.update(tools=tools, tool_choice="auto")
        headers = {"Content-Type": "application/json"}
        if self._key is not None:
            headers["Authorization"] = "Bearer " + self._key
        req = request.Request(self.url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                              headers=headers, method="POST")
        # 本地模式禁用代理；任何模式均不自动跟随重定向或回退另一模型。
        handlers = [NoRedirect()]
        if self.mode == "local":
            handlers.insert(0, request.ProxyHandler({}))
        try:
            with request.build_opener(*handlers).open(req, timeout=self.timeout) as response:
                raw = response.read(1_048_577)
            if len(raw) > 1_048_576:
                raise ValueError("response too large")
            message = json.loads(raw)["choices"][0]["message"]
            if not isinstance(message, dict):
                raise ValueError("invalid message")
            return message
        except error.HTTPError as exc:
            raise RuntimeError(
                f"{self.mode} 模型接口返回 HTTP {exc.code}。检查接口、型号和工具调用兼容性。"
            ) from None
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            raise RuntimeError(f"{self.mode} 模型没有返回可用内容；未切换到其他模型。") from None


def probe_tool(api):
    """发送合成探针，不读输入文件，不发送真实科研任务。"""
    function = {"type": "function", "function": {
        "name": "tool_ping", "description": "Check whether local function calling works.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}}
    start = [{"role": "user", "content": "Call tool_ping once with {}. After receiving its result, reply with exactly the tool result."}]
    first = api(start, [function])
    calls = first.get("tool_calls")
    if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
        raise RuntimeError("探针未收到恰好一次 tool_ping 工具调用。")
    call = calls[0]
    f = call.get("function") or {}
    try:
        arguments = json.loads(f.get("arguments", "")) if isinstance(f, dict) else None
    except (TypeError, ValueError):
        arguments = None
    if (not isinstance(f, dict) or f.get("name") != "tool_ping" or arguments != {}
            or not isinstance(call.get("id"), str) or not call["id"]):
        raise RuntimeError("探针收到不符合预期的工具名、参数或调用 ID。")
    final = api(start + [
        {"role": "assistant", "content": first.get("content") or "", "tool_calls": calls},
        {"role": "tool", "tool_call_id": call["id"], "content": "PROBE_OK"},
    ], [])
    if final.get("tool_calls") or "PROBE_OK" not in (final.get("content") or ""):
        raise RuntimeError("工具被调用，但模型没有确认工具回包。")
    return "工具调用往返通过（发送探针、调用工具、回传结果）。"

