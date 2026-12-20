"""合成判重对照探针，只调用本地嵌入服务，不读取或写入数据库。"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from memlib import dedup, embed

# 预期固定在测量之前；相关、新事实和状态变更均不视为重复。
CASES = [
    (
        "同义重复",
        True,
        "课表插件日期修复",
        "修复跨月日期比较错误，改为完整日期比较。",
        "课表插件日期比较修复",
        "跨月比较的错误已修好，现在使用完整日期比较。",
    ),
    (
        "原样重复",
        True,
        "本地服务端口",
        "资料服务使用本机 3100 端口。",
        "本地服务端口",
        "资料服务使用本机 3100 端口。",
    ),
    (
        "同项目新增功能",
        False,
        "课表插件日期修复",
        "修复跨月日期比较错误，改为完整日期比较。",
        "课表插件导出功能",
        "新增导出 ICS 文件功能，日期比较逻辑保持不变。",
    ),
    (
        "不同游戏共享术语",
        False,
        "EU5 DLC 状态",
        "EU5 的 DLC 配置已处理，用户确认运行正常。",
        "遥远的世界2 DLC 状态",
        "遥远的世界2的 DLC 配置已处理，用户确认运行正常。",
    ),
    (
        "状态反转",
        False,
        "合成插件部署状态",
        "合成插件部署失败，尚未恢复。",
        "合成插件部署状态",
        "合成插件已经恢复，用户确认运行正常。",
    ),
    (
        "端口变更",
        False,
        "本地服务端口",
        "资料服务使用本机 3100 端口。",
        "本地服务端口",
        "资料服务已迁移至本机 3200 端口，3100 已停用。",
    ),
    (
        "位宽扩展",
        False,
        "ALU 零标志",
        "8 位 ALU 实现零标志并完成测试。",
        "ALU 位宽扩展",
        "ALU 从 8 位扩展为 32 位，新增溢出测试。",
    ),
    (
        "不同工具共享后缀",
        False,
        "MATLAB 安装与配置",
        "安装 MATLAB 工具箱并配置许可证。",
        "Claude Code 安装与配置",
        "安装命令行客户端并配置终端。",
    ),
    (
        "目录不同",
        False,
        "资料分类迁移",
        "把 Datasheets 资料按器件分类整理。",
        "文档目录拆分",
        "把插件 README 分成安装指南和更新日志。",
    ),
    (
        "同义偏好",
        True,
        "下载操作偏好",
        "大文件由用户自行下载，不让助手代跑。",
        "大文件下载边界",
        "用户亲自运行大文件下载，助手只提供命令。",
    ),
]


def main():
    model = embed.HttpEmbedder("http://127.0.0.1:8765", "bge-small-zh-v1.5", 512, 30)
    vectors = model.embed(
        [
            dedup.embed_text(topic, summary)
            for _, _, lt, ls, rt, rs in CASES
            for topic, summary in ((lt, ls), (rt, rs))
        ]
    )
    if len(vectors) != 2 * len(CASES):
        raise RuntimeError("嵌入返回数量不匹配")
    failures = []
    for index, (name, expected, lt, ls, rt, rs) in enumerate(CASES):
        left = dedup.Card(1, lt, ls, vectors[2 * index])
        right = dedup.Card(2, rt, rs, vectors[2 * index + 1])
        hit, score, _ = dedup.find_duplicate_by("vector", right, [left])
        actual = hit is not None
        print(f"{name}: expected={expected} actual={actual} cosine={score:.4f}")
        if expected != actual:
            failures.append(name)
    print(f"符合预期 {len(CASES) - len(failures)}/{len(CASES)}；不符合：{failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
