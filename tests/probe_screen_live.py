"""显式本地模型集成测试，仅合成对话和临时数据库。"""

import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import screen
from memlib import db, embed, llm, store

config = db.load_config()
model = embed.get_embedder(config)
client = llm.get_client(config)
assert model.available and llm.is_up(client), "需先启动本地服务"
with tempfile.TemporaryDirectory() as directory:
    path = pathlib.Path(directory) / "synthetic.db"
    db.ensure_schema(path)
    connection = db.connect(path)
    for index, text in enumerate(
        [
            "合成项目北星资料服务已完成部署，固定端口3100。用户确认该状态需要长期记录。",
            "合成项目南星资料服务已迁移至3200，旧端口停用。用户确认需要记住新状态。",
        ]
    ):
        store.insert_turn(
            connection,
            session_id=f"synthetic-{index}",
            source_path="synthetic",
            role="user",
            ts=None,
            uuid=str(index),
            text=text,
            text_hash=str(index),
        )
    connection.commit()
    stats = screen.run(connection, config, client, embedder=model, log=lambda _: None)
    assert stats["failed"] == 0 and stats["cards"] == 2, stats
    rows = connection.execute(
        "SELECT source_session,topic,summary,why,classification FROM candidate_cards"
    ).fetchall()
    assert {row[0] for row in rows} == {"synthetic-0", "synthetic-1"}
    assert all(all(isinstance(value, str) for value in row) for row in rows)
    assert connection.execute('SELECT COUNT(*) FROM turns WHERE status="new"').fetchone()[0] == 0
    connection.close()
print("PASS 真实本地模型、四字段schema、会话隔离、嵌入与临时库成卡")
