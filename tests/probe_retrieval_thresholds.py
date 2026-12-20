"""只读阈值对照，不修改配置、meta、触发词或正式数据。"""

import importlib.util
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from memlib import db, embed, retrieve

spec = importlib.util.spec_from_file_location(
    "baseline", pathlib.Path(__file__).with_name("test_retrieval_baseline.py")
)
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
CASES = [
    ("fpga-exp3-review-requirements", "实验三所有Task用同一个工程"),
    ("no-prompt-injected-reporting", "不要插件另起模型替白说话"),
    ("starsector-governance-project", "远行星号自由身后期建国"),
    ("linear-algebra-learning", "线性代数从基础重新学"),
    ("datasheets-library", "Datasheets文档库整理"),
    ("feedback-wsl-maintenance-safety", "WSL维护两次事故有什么边界"),
]
config = db.load_config()
model = embed.get_embedder(config)
assert model.available
c = sqlite3.connect(f"file:{db.resolve_path(config['db']['path'])}?mode=ro", uri=True)
c.execute("pragma query_only=ON")


class CachedModel:
    available = True
    dim = model.dim
    model_id = model.model_id

    def __init__(self):
        self.cache = {}

    def embed(self, texts):
        for text in texts:
            if text not in self.cache:
                self.cache[text] = model.embed([text])[0]
        return [self.cache[text] for text in texts]


try:
    base = retrieve.build_context(config, c, CachedModel())
    for threshold in (0.70, 0.68, 0.65, 0.60):
        ctx = dict(base, vector_threshold=threshold)

        def names(q, context=ctx):
            return [x.name for x in retrieve.retrieve(c, q, context=context, limit=3).candidates]

        old = sum(names(q)[:1] == [t] for q, t in b.POSITIVE)
        false = sum(bool(names(q)) for q in b.NEGATIVE_PLAIN + b.NEGATIVE_HARD)
        new = sum(t in names(q) for t, q in CASES)
        print(
            f"threshold={threshold:.2f} old_first={old}/18 negative_hits={false}/24 new_contains={new}/6"
        )
finally:
    c.close()
