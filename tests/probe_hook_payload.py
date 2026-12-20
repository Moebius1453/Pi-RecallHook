"""抓一次真实的 UserPromptSubmit payload，确认 stdin 里到底有哪些字段。

为什么值得单独跑：H2（按会话去重）要拿 session_id。二进制里能 grep 到
`session_id` 字样，但"这个名字存在"不等于"hook 的 stdin 里有它"。
这个项目的一贯做法是不靠猜 —— 挂个临时 hook 把 stdin 原样落盘看一眼。

用 --settings 临时挂载，不动全局配置；本轮注入什么也不关心，只看 payload 长什么样。
"""

import json
import pathlib
import shutil
import subprocess
import sys

MAIN = pathlib.Path(__file__).resolve().parents[1]
SETTINGS = MAIN / "tmp-payload-settings.json"
DUMP = MAIN / "tmp-payload.json"

# 这个"hook"不注入任何东西，只是把 stdin 抄下来。
DUMPER = MAIN / "tmp_dump_stdin.py"
DUMPER.write_text(
    "import sys, pathlib\n"
    f"pathlib.Path(r'{DUMP}').write_text(sys.stdin.read(), encoding='utf-8')\n",
    encoding="utf-8",
)

SETTINGS.write_text(
    json.dumps(
        {
            "hooks": {
                "UserPromptSubmit": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": f'python "{DUMPER}"',
                                "timeout": 10,
                            }
                        ]
                    }
                ]
            }
        },
        ensure_ascii=False,
        indent=2,
    ),
    encoding="utf-8",
)

payload = (
    json.dumps(
        {"type": "user", "message": {"role": "user", "content": "只回复 A 一个字母"}},
        ensure_ascii=False,
    )
    + "\n"
)

done = subprocess.run(
    [
        "claude",
        "-p",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
        "--settings",
        str(SETTINGS),
    ],
    input=payload,
    capture_output=True,
    text=True,
    encoding="utf-8",
    timeout=300,
)

for path in (SETTINGS, DUMPER):
    path.unlink(missing_ok=True)

if done.returncode != 0:
    print("运行失败：", done.stderr[:500])
    sys.exit(1)
if not DUMP.exists():
    print("hook 没有被调用（payload 没落盘）")
    sys.exit(1)

raw = DUMP.read_text(encoding="utf-8")
try:
    data = json.loads(raw)
except json.JSONDecodeError:
    print("stdin 不是 JSON：", raw[:500])
    sys.exit(1)

print("字段清单：")
for key, value in sorted(data.items()):
    preview = json.dumps(value, ensure_ascii=False)
    print(f"  {key:<24} {type(value).__name__:<8} {preview[:70]}")

print()
for key in ("session_id", "transcript_path", "cwd", "hook_event_name"):
    print(f"  {key:<18} {'有' if key in data else '**没有**'}")

shutil.copy2(DUMP, MAIN / "docs" / "hook-payload-sample.json")
DUMP.unlink(missing_ok=True)
print(f"\n样本已存 docs/hook-payload-sample.json（{len(raw)} 字节）")
