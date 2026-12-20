"""本地筛选模型（Qwen3-8B）的调用边界。与 embed.py 并列 —— 都是"模型接口"。

关思考是必须的：实测默认开着 thinking 时，300 token 全被 reasoning 吃光、
content 返回空字符串。而 `/no_think` 后缀比 chat_template_kwargs 还快 5 倍
（0.7s vs 3.6s，见 08-interface-plan.md §5-D9）。
"""

import json
import re
import urllib.request
from dataclasses import dataclass

_NO_THINK = "/no_think"


@dataclass
class LlamaClient:
    endpoint: str
    model: str = "local"
    timeout_s: float = 120.0

    def chat(
        self, prompt: str, *, max_tokens: int = 400, temperature: float = 0.0, no_think: bool = True
    ) -> str:
        raw, _ = self._chat_response(
            prompt, max_tokens=max_tokens, temperature=temperature, no_think=no_think
        )
        return raw

    def _chat_response(
        self,
        prompt: str,
        *,
        max_tokens: int = 400,
        temperature: float = 0.0,
        no_think: bool = True,
        schema: dict | None = None,
    ) -> tuple[str, str | None]:
        content = prompt + ("\n\n" + _NO_THINK if no_think else "")
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if schema is not None:
            payload["response_format"] = {"type": "json_object", "schema": schema}
        request = urllib.request.Request(
            self.endpoint.rstrip("/") + "/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
            body = json.loads(response.read().decode("utf-8"))
        choice = body["choices"][0]
        return choice["message"].get("content") or "", choice.get("finish_reason")

    def chat_json(self, prompt: str, *, max_tokens: int = 400) -> dict | None:
        """要 JSON 就要容忍模型加解释或围栏 —— 抽第一个平衡的 {...}。"""
        return self.chat_json_reply(prompt, max_tokens=max_tokens).data

    def chat_json_reply(
        self, prompt: str, *, max_tokens: int = 400, schema: dict | None = None
    ) -> "JsonReply":
        raw, finish_reason = self._chat_response(prompt, max_tokens=max_tokens, schema=schema)
        if finish_reason == "length":
            return JsonReply("malformed", None, raw, finish_reason)
        data = extract_json(raw)
        if data is not None:
            return JsonReply("ok", data, raw, finish_reason)
        return JsonReply("empty" if not raw.strip() else "malformed", None, raw, finish_reason)


@dataclass(frozen=True)
class JsonReply:
    """模型回话的三种结局（08 §10.2-H4）。

    区分 empty 和 malformed 是这一条的全部意义 —— 两者要做的事完全不同：

    | kind | 含义 | 该做什么 |
    |---|---|---|
    | `empty` | 模型什么都没说 | 关思考失效 / 被 max_tokens 截断 / 服务降级 —— 该重试或调预算 |
    | `malformed` | 说了话但不是 JSON | prompt 没写清楚，或它在解释 —— 该改 prompt |

    混成一个 failed 计数就只能看到"失败了"，无从下手。实测踩过：默认开 thinking 时
    300 token 全被 reasoning 吃光、content 返回空串 —— 那正是 `empty`，重跑没用。
    """

    kind: str  # 'ok' | 'empty' | 'malformed'
    data: dict | None
    raw: str
    finish_reason: str | None = None

    @property
    def ok(self) -> bool:
        return self.kind == "ok"


def json_failure_reason(text: str) -> str:
    if not text or not text.strip():
        return "empty"
    fenced = re.search(r"```(?:json)?\s*(.+?)\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start = text.find("{")
    if start < 0:
        return "missing_object"
    try:
        parsed, _ = json.JSONDecoder().raw_decode(text, start)
    except json.JSONDecodeError as error:
        # 只保留解析器诊断和位置，不把模型响应中的凭据写进日志。
        return f"{error.msg}; line={error.lineno}; column={error.colno}; position={error.pos}"
    return "non_object" if not isinstance(parsed, dict) else "unrecognized_object"


def extract_json(text: str) -> dict | None:
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(.+?)\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start = text.find("{")
    if start < 0:
        return None
    depth, in_string, escaped = 0, False, False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(text[start : index + 1])
                except (json.JSONDecodeError, ValueError):
                    return None
                return parsed if isinstance(parsed, dict) else None
    return None


def get_client(config: dict) -> LlamaClient:
    settings = config.get("llama", {})
    return LlamaClient(
        endpoint=settings.get("endpoint", "http://127.0.0.1:8080"),
        model=settings.get("model", "local"),
        timeout_s=float(settings.get("timeout_s", 120.0)),
    )


def is_up(client: LlamaClient) -> bool:
    try:
        with urllib.request.urlopen(client.endpoint.rstrip("/") + "/health", timeout=2):
            return True
    except OSError:
        return False
