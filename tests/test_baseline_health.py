"""基线环境失败回归，不访问正式库或服务。"""

import importlib.util
import pathlib
from types import SimpleNamespace
from unittest.mock import patch

path = pathlib.Path(__file__).with_name("test_retrieval_baseline.py")
spec = importlib.util.spec_from_file_location("baseline", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
with (
    patch.object(module.sys, "argv", ["baseline", "--json"]),
    patch.object(module.db, "load_config", return_value={}),
    patch.object(module.embed, "get_embedder", return_value=SimpleNamespace(available=False)),
    patch.object(module.sqlite3, "connect") as connect,
):
    assert module.main() == 2
    connect.assert_not_called()
connection = SimpleNamespace(close=lambda: None, execute=lambda *a: None)


class BrokenModel:
    available = True
    dim = 2
    model_id = "synthetic"

    def embed(self, texts):
        raise OSError("合成请求失败")


def context(config, conn, model):
    return model


def retrieve_failure(conn, query, context, limit):
    try:
        context.embed(["synthetic"])
    except OSError:
        pass
    return SimpleNamespace(candidates=[])


with (
    patch.object(module.sys, "argv", ["baseline", "--json"]),
    patch.object(module.db, "load_config", return_value={"db": {"path": "unused"}}),
    patch.object(module.db, "resolve_path", return_value="unused"),
    patch.object(module.embed, "get_embedder", return_value=BrokenModel()),
    patch.object(module.sqlite3, "connect", return_value=connection),
    patch.object(module.retrieve, "build_context", side_effect=context),
    patch.object(module.retrieve, "retrieve", side_effect=retrieve_failure),
):
    try:
        module.main()
    except RuntimeError:
        pass
    else:
        raise AssertionError("嵌入请求失败未拒绝结果")
print("PASS 嵌入不可用及请求中失败均拒绝有效基线")
