"""服务选择性停止测试，不启动或终止真实进程。"""

import pathlib
import sys
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import services

for only, expected in ((["qwen"], {"embed": 11}), (None, {})):
    with (
        patch.object(services, "load_state", return_value={"embed": 11, "qwen": 22}),
        patch.object(services, "save_state") as save,
        patch.object(services, "pid_running", return_value=True),
        patch.object(
            services.subprocess, "run", return_value=SimpleNamespace(returncode=0)
        ) as kill,
    ):
        assert services.cmd_stop(SimpleNamespace(only=only, all=False)) == 0
        assert save.call_args.args[0] == expected
        if only:
            assert kill.call_count == 1 and kill.call_args.args[0][2] == "22"
with (
    patch.object(services, "load_state", return_value={"embed": 11, "qwen": 22}),
    patch.object(services, "save_state") as save,
    patch.object(services, "pid_running", return_value=True),
    patch.object(services.subprocess, "run", return_value=SimpleNamespace(returncode=1)),
):
    assert services.cmd_stop(SimpleNamespace(only=["qwen"], all=False)) == 1
    assert save.call_args.args[0] == {"embed": 11, "qwen": 22}
with patch.object(sys, "argv", ["services.py", "stop", "--only", "qwen", "--all"]):
    try:
        services.main()
    except SystemExit as error:
        assert error.code == 2
    else:
        raise AssertionError("冲突参数未拒绝")
print("PASS 服务选择、全停、失败保留记录及参数互斥")
