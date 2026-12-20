import pathlib
import sys

MAIN = pathlib.Path(r"D:\ClaudecodeMem\main")
sys.path.insert(0, str(MAIN / "src"))

import gen_triggers as gen
from memlib import db, llm, store

config = db.load_config(MAIN / "config.toml")
conn = db.connect(db.resolve_path(config["db"]["path"]))
client = llm.get_client(config)

rows = store.list_files(conn)[:3]
print("=== 同一 prompt 跑 3 次，看模型是否确定性 ===")
for row in rows:
    stem = pathlib.Path(row["path"]).stem
    prompt = gen.build_prompt(stem, row["description"] or "")
    outputs = [client.chat(prompt, max_tokens=300) for _ in range(3)]
    same = len(set(outputs)) == 1
    print(f"\n{row['name']}: {'确定性一致' if same else '★ 三次不同'}")
    for index, text in enumerate(outputs):
        print(f"   [{index}] {text[:110]}")

print("\n=== 出问题的文件当前触发词 ===")
for name in (
    "minecraft-modpack-journey",
    "modpack-stability-consent",
    "claude-code-plugins",
    "docker-setup",
    "eda-mcp-pitfalls",
):
    found = store.find_file_by_name(conn, name)
    if found:
        rows_t = store.list_trigger_rows(conn, found["id"])
        active = [w for w, s, st in rows_t if st == "active"]
        rejected = [
            (w, r)
            for w, s, st, r in [
                (a, b, c, d)
                for a, b, c, d in conn.execute(
                    "SELECT keyword, source, status, reason FROM triggers WHERE file_id=?",
                    (found["id"],),
                )
            ]
            if st == "rejected"
        ]
        print(f"\n{name}")
        print(f"   active: {active}")
        if rejected:
            print(f"   rejected: {rejected[:5]}")
conn.close()
