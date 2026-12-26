"""Skill 系统（参考 crossborder 三层加载架构）

架构：单 Agent 多 Skills，每个 Skill 是可加载、可替换、可独立测试的独立单元。
- L1 (SkillMetadata): SKILL.md frontmatter，启动时全量加载
- L2 (Skill Body): SKILL.md body，按需加载
- L3 (Skill References): references/ 目录文件，按需加载

v1 业务诊断扩展：
- source_agent: 拆解来源（原 8 Agent 之一）
- design_pattern: 设计模式分类（Detector / Analyzer / Coach / Tool Wrapper）
"""
from __future__ import annotations

from skills.skill_loader import (
    SkillMetadata,
    SkillInstance,
    SkillLoader,
    get_skill_loader,
    init_skill_loader,
)

__all__ = [
    "SkillMetadata",
    "SkillInstance",
    "SkillLoader",
    "get_skill_loader",
    "init_skill_loader",
]
