import pathlib
import sys
import time
import urllib.request

MAIN = pathlib.Path(r"D:\ClaudecodeMem\main")
sys.path.insert(0, str(MAIN / "src"))

ENDPOINT = "http://127.0.0.1:8765"


def wait_ready(seconds=60):
    start = time.time()
    while time.time() - start < seconds:
        try:
            with urllib.request.urlopen(f"{ENDPOINT}/health", timeout=2) as response:
                if response.status == 200:
                    body = response.read().decode("utf-8", errors="replace")
                    if "loading" not in body.lower():
                        return True, body
        except Exception:
            pass
        time.sleep(1)
    return False, "timeout"


ok, body = wait_ready()
print("health:", ok, body[:160])
if not ok:
    sys.exit(1)

from memlib import embed  # noqa: E402

client = embed.HttpEmbedder(endpoint=ENDPOINT, model_id="bge-small-zh-v1.5", dim=512, timeout_s=30)
print("available:", client.available)

texts = ["课表插件", "EDA 画板坐标陷阱", "今天天气不错"]
start = time.perf_counter()
matrix = client.embed(texts)
elapsed = (time.perf_counter() - start) * 1000
print(f"embed {len(texts)} 条: {elapsed:.0f} ms  形状 {matrix.shape}")

import numpy as np  # noqa: E402

norms = np.linalg.norm(matrix, axis=1)
unit = matrix / norms[:, None]
sim = unit @ unit.T
print("两两余弦:")
labels = ["课表插件", "EDA画板", "今天天气"]
for i in range(len(labels)):
    for j in range(i + 1, len(labels)):
        print(f"  {labels[i]} <-> {labels[j]}: {sim[i][j]:.3f}")

print("\n单条延迟（hook 路径要用的）:")
for _ in range(3):
    start = time.perf_counter()
    client.embed(["课表那个插件"])
    print(f"  {(time.perf_counter() - start) * 1000:.0f} ms")

fa = embed.get_embedder(
    {
        "embed": {"endpoint": ENDPOINT, "model": "bge-small-zh-v1.5", "dim": 512, "timeout_s": 5},
    }
)
print("\nget_embedder 探测:", fa.available, getattr(fa, "reason", ""))
