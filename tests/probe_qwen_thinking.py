import json
import time
import urllib.request

ENDPOINT = "http://127.0.0.1:8080"


def wait_ready(seconds=180):
    start = time.time()
    while time.time() - start < seconds:
        try:
            with urllib.request.urlopen(f"{ENDPOINT}/health", timeout=2) as response:
                if response.status == 200:
                    body = response.read().decode("utf-8", errors="replace")
                    if "loading" not in body.lower():
                        return True
        except Exception:
            pass
        time.sleep(2)
    return False


print("Qwen 就绪:", wait_ready())

PROMPT = """你在给一个外挂记忆系统生成"触发词"。用户会在对话里打这些词，系统据此把相关记忆文件推给他。

文件名：watermarks-remover-install
摘要：2026-09-03 安装的 AI 溯源标记清除技能（remove-ai-marks / clean-user-facing-text），来源仓库、运作方式与使用边界

给出 3-8 个中文口语触发词。要求：
- 用户在对话里真的会打出来的词，不是分类标签
- 每个 2-6 个字
- 具体、有区分度，不要"项目""配置""工具"这种放哪都行的词
- 只输出 JSON：{"triggers": ["...", "..."]}"""


def ask(extra_body, label):
    payload = {
        "model": "qwen3",
        "messages": [{"role": "user", "content": PROMPT}],
        "temperature": 0,
        "max_tokens": 300,
    }
    payload.update(extra_body)
    request = urllib.request.Request(
        f"{ENDPOINT}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=120) as response:
        body = json.loads(response.read().decode("utf-8"))
    elapsed = (time.perf_counter() - start) * 1000
    message = body["choices"][0]["message"]
    content = message.get("content") or ""
    reasoning = message.get("reasoning_content") or ""
    print(f"\n=== {label}  ({elapsed:.0f} ms, 输出 {body['usage']['completion_tokens']} token)")
    print(f"  reasoning 字段长度: {len(reasoning)}")
    print(f"  content: {content[:400]}")
    return content


ask({}, "默认（thinking 开）")
ask({"chat_template_kwargs": {"enable_thinking": False}}, "enable_thinking=False")
ask(
    {
        "messages": [{"role": "user", "content": PROMPT + " /no_think"}],
        "temperature": 0,
        "max_tokens": 300,
    },
    "/no_think 后缀",
)
