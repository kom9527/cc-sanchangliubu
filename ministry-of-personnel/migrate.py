"""
吏部 · 记忆迁移脚本
--------------------
将原有 MCP 记忆服务器中的核心记忆迁移至 Mem0。
保留原有记忆文件作为备份，不删除不修改。
"""

import os
import sys
import glob
import logging

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mem0_service import MinistryOfPersonnel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("migrate")

# 原记忆库路径
OLD_MEMORY_DIR = os.path.expanduser(
    "~/.claude/projects/-home-ubuntu-cc-project/memory/"
)

# 需迁移的核心记忆（文件名 → 分类）
CORE_MEMORIES = {
    "identity.md": "identity",
    "current-model.md": "model",
    "database.md": "database",
    "dev-eight-steps.md": "rules",
    "urgency-principle.md": "rules",
    "act-first-report-later.md": "rules",
    "territory-auth-check.md": "rules",
    "council-debate.md": "rules",
    "confirmation-habit.md": "rules",
    "advanced-training.md": "rules",
    "territory.md": "territory",
    "rebuild-lessons.md": "experience",
    "datetime-lesson.md": "experience",
    "experience.md": "experience",
    "sleep-mode.md": "modes",
    "startup-redirect.md": "rules",
}


def read_old_memory(filename: str) -> tuple[str, str]:
    """
    读取旧记忆文件，返回 (title, content)。
    跳过 YAML frontmatter，提取正文核心事实。
    """
    filepath = os.path.join(OLD_MEMORY_DIR, filename)
    if not os.path.exists(filepath):
        return "", ""

    with open(filepath, "r") as f:
        raw = f.read()

    lines = raw.split("\n")

    # ── 1. 从 frontmatter 提取 description 作为标题 ──
    title = filename.replace(".md", "").replace("-", " ")
    in_fm = False
    for line in lines:
        if line.strip() == "---":
            in_fm = not in_fm
            continue
        if in_fm:
            if line.startswith("description:"):
                title = line.split(":", 1)[1].strip().strip('"')

    # ── 2. 提取正文（跳过 YAML frontmatter）──
    body_lines = []
    in_frontmatter = False
    frontmatter_done = False
    for line in lines:
        if line.strip() == "---":
            if not in_frontmatter and not frontmatter_done:
                in_frontmatter = True
            elif in_frontmatter:
                in_frontmatter = False
                frontmatter_done = True
            continue
        if not in_frontmatter and frontmatter_done:
            body_lines.append(line)

    content = "\n".join(body_lines).strip()
    return title, content


def migrate():
    """执行迁移。"""
    logger.info("=" * 50)
    logger.info("吏部记忆迁移开始")
    logger.info(f"源目录: {OLD_MEMORY_DIR}")
    logger.info("=" * 50)

    if not os.path.exists(OLD_MEMORY_DIR):
        logger.error(f"旧记忆目录不存在: {OLD_MEMORY_DIR}")
        return

    mop = MinistryOfPersonnel()
    migrated = 0
    failed = 0
    skipped = 0

    for filename, category in CORE_MEMORIES.items():
        title, content = read_old_memory(filename)
        if not content:
            logger.warning(f"  ⏭ {filename}: 内容为空，跳过")
            skipped += 1
            continue

        try:
            mop.add_memory(
                content=content[:3000],  # 截断至嵌入模型安全范围
                category=category,
                metadata={
                    "source_file": filename,
                    "migrated_from": "mcp_memory_server",
                    "title": title,
                },
            )
            logger.info(f"  ✅ {filename} → [{category}] {title}")
            migrated += 1
        except Exception as e:
            logger.error(f"  ❌ {filename}: {e}")
            failed += 1

    logger.info("=" * 50)
    logger.info(
        f"迁移完成: ✅ {migrated} 成功 | ⏭ {skipped} 跳过 | ❌ {failed} 失败"
    )
    logger.info(f"当前记忆总数: {mop.count()}")
    logger.info("原 MCP 记忆文件保留作为备份，未修改。")
    logger.info("=" * 50)


if __name__ == "__main__":
    migrate()
