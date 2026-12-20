"""比对两条嵌入路线：同模型、同文本，看向量是否等价、延迟差多少。"""

import json
import pathlib
import statistics
import sys
import time
import urllib.request

import numpy as np

sys.path.insert(0, str(pathlib.Path(r"D:\ClaudecodeMem\main\src")))

ROUTE_A = "http://127.0.0.1:8765"
ROUTE_B = "http://127.0.0.1:8766"


def wait_ready(endpoint, seconds=90):
    start = time.time()
    while time.time() - start < seconds:
        try:
            with urllib.request.urlopen(f"{endpoint}/health", timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(1)
    return False


def call(endpoint, texts):
    payload = json.dumps({"input": texts, "model": "bge-small-zh-v1.5"}).encode("utf-8")
    request = urllib.request.Request(
        f"{endpoint}/v1/embeddings",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=60) as response:
        body = json.loads(response.read().decode("utf-8"))
    elapsed = (time.perf_counter() - start) * 1000
    rows = sorted(body["data"], key=lambda item: item["index"])
    return np.asarray([row["embedding"] for row in rows], dtype=np.float32), elapsed


for name, endpoint in (("A llama.cpp", ROUTE_A), ("B onnxruntime", ROUTE_B)):
    print(f"{name} ({endpoint}) 就绪: {wait_ready(endpoint)}")

TEXTS = [
    "课表记忆插件（astrbot_plugin_schedule_memoria）——教务 SSO 登录坑",
    "EDA 坐标/单位/ID 陷阱与正确工作流",
    "长会话降智与上下文控制",
]

vec_a, ms_a = call(ROUTE_A, TEXTS)
vec_b, ms_b = call(ROUTE_B, TEXTS)
print(f"\n形状 A={vec_a.shape} B={vec_b.shape}")

va = vec_a / np.linalg.norm(vec_a, axis=1, keepdims=True)
vb = vec_b / np.linalg.norm(vec_b, axis=1, keepdims=True)
sim = (va * vb).sum(axis=1)
print("同一文本两条路线的余弦（应接近 1.0）：")
for text, value in zip(TEXTS, sim):
    print(f"  {value:.4f}  {text[:34]}")

print(f"\n批量 3 条延迟：A {ms_a:.0f} ms｜B {ms_b:.0f} ms")

print("\n单条延迟（hook 真实路径）：")
for name, endpoint in (("A llama.cpp", ROUTE_A), ("B onnxruntime", ROUTE_B)):
    samples = []
    for _ in range(5):
        _, elapsed = call(endpoint, ["课表那个插件"])
        samples.append(elapsed)
    print(f"  {name:<14} 中位 {statistics.median(samples):5.0f} ms  最快 {min(samples):5.0f} ms")

print("\n批量 60 条（整库重建索引）：")
big = TEXTS * 20
for name, endpoint in (("A llama.cpp", ROUTE_A), ("B onnxruntime", ROUTE_B)):
    _, elapsed = call(endpoint, big)
    print(f"  {name:<14} {elapsed:6.0f} ms")
