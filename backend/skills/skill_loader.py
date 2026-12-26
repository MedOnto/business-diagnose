"""Skill 三层加载引擎（参考 crossborder 适配）

参考架构：/Users/xg/Downloads/crossborder/backend/skills/skill_loader.py
适配说明：保留三层加载机制（backward-compatible），按业务诊断项目需求简化字段。

三层定义：
- L1: SKILL.md frontmatter（YAML）— 启动时全量加载到 SkillMetadata
- L2: SKILL.md body（Markdown）— 按需加载（agent.execute_skill 时）
- L3: references/*.md — 按需加载（agent.execute_skill 引用时）

核心能力：
1. name_map 三重映射：kebab-case / snake_case / spaced → 原名
2. allowed_tools 白名单：Skill 只能看到声明的工具子集
3. Skill 失败降级：execute_with_tools 路径（crossborder 同款）
4. register_dynamic：运行时从 Skill Market DB 注入（v2 扩展）
5. intent 路由：Agent 内 _select_skill(intent) 按 metadata.intent 匹配
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any, Optional

from loguru import logger
from pydantic import BaseModel, Field

# ============================================================
# L1: SkillMetadata
# ============================================================


class SkillMetadata(BaseModel):
    """Skill 元数据（YAML frontmatter 解析结果）

    启动时全量加载到内存。供 Agent._select_skill(intent) / find_by_name 路由使用。
    """

    name: str
    description: str = Field(..., max_length=1024)
    license: Optional[str] = None
    compatibility: Optional[str | dict] = None
    metadata: Optional[dict[str, Any]] = None
    allowed_tools: Optional[list[str]] = None
    phase: Optional[int] = None
    intent: Optional[str] = None
    # v1 业务诊断扩展
    source_agent: Optional[str] = None
    design_pattern: Optional[str] = None


# ============================================================
# L2 + L3: SkillInstance
# ============================================================


class SkillInstance:
    """单个 Skill 实例（按需加载 body + references）

    工作流程：
    1. 启动时 SkillLoader._scan() 解析 SKILL.md frontmatter → 构造 SkillInstance
    2. 调 SkillLoader.find_by_name(name) → 返回 SkillInstance
    3. 调 skill.execute_with_tools(ctx, tools) → 自动 import impl.py → 调 run() 函数
    4. Skill 失败 → 兜底 execute_with_tools（业务诊断场景：规则优先 + LLM 增强）
    """

    def __init__(self, skill_dir: Path, metadata: SkillMetadata):
        self.skill_dir = skill_dir
        self.metadata = metadata
        self._body: Optional[str] = None
        self._references: dict[str, str] = {}
        self._impl_module: Any = None
        self._impl_class: Any = None

    def _load_impl(self) -> None:
        """L3+: 加载 skill_dir/impl.py 模块（懒加载）"""
        if self._impl_module is not None:
            return
        impl_path = self.skill_dir / "impl.py"
        if not impl_path.exists():
            return
        try:
            import importlib.util

            # 用 skill 名生成稳定的 module name（避免冲突）
            module_name = f"skills.{self.metadata.name}.impl"
            spec = importlib.util.spec_from_file_location(module_name, impl_path)
            if not spec or not spec.loader:
                return
            module = importlib.util.module_from_spec(spec)
            # 注册到 sys.modules 以支持相互 import
            import sys
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
            self._impl_module = module
            # 找 Skill 类（命名约定：XxxSkill）
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if isinstance(attr, type) and attr_name.endswith("Skill") and attr_name != "Skill":
                    self._impl_class = attr
                    break
            logger.debug(f"L3+ impl loaded: skill={self.metadata.name} class={self._impl_class.__name__ if self._impl_class else None}")
        except Exception as e:
            logger.warning(f"加载 impl.py 失败 {impl_path}: {e}")

    async def load_body(self) -> str:
        """L2: 加载 SKILL.md body（按需）"""
        if self._body is None:
            skill_md = self.skill_dir / "SKILL.md"
            if not skill_md.exists():
                logger.warning(f"Skill body not found: {skill_md}")
                self._body = ""
            else:
                self._body = skill_md.read_text(encoding="utf-8")
                logger.debug(f"L2 loaded: skill={self.metadata.name} body_len={len(self._body)}")
        return self._body

    async def load_reference(self, ref_path: str) -> str:
        """L3: 加载 references/<ref_path>（按需）"""
        if ref_path not in self._references:
            ref_file = self.skill_dir / ref_path
            if not ref_file.exists():
                logger.warning(f"Skill reference not found: {ref_file}")
                self._references[ref_path] = ""
            else:
                self._references[ref_path] = ref_file.read_text(encoding="utf-8")
                logger.debug(f"L3 loaded: skill={self.metadata.name} ref={ref_path}")
        return self._references[ref_path]

    async def execute(self, user_input: str, *, trace_id: Optional[str] = None, agent_id: Optional[str] = None) -> dict:
        """纯 LLM 路径（默认不使用，业务诊断推荐 execute_with_tools）

        调 LLM with body as system prompt + user_input as user message。
        v1 增强：自动注入 agent_id / skill_id / skill_intent 到 audit_ai_generation
        """
        body = await self.load_body()
        from utils.llm_client import llm_chat

        messages = [
            {"role": "system", "content": body},
            {"role": "user", "content": user_input},
        ]
        resp = llm_chat(
            messages,
            agent_id=agent_id or "skill",
            skill_id=self.metadata.name,
            skill_intent=self.metadata.intent or "",
            trace_id=trace_id,
        )
        return {
            "content": resp.text if hasattr(resp, "text") else str(resp),
            "skill_name": self.metadata.name,
        }

    async def execute_with_tools(
        self,
        ctx: dict[str, Any],
        tools: list[Any],
        *,
        trace_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        agent_class: Optional[str] = None,
    ) -> dict:
        """规则优先 + LLM 增强路径（业务诊断推荐）

        优先级：
        1. 若有 impl.py + SkillClass → 调 class.execute_with_tools()（业务逻辑）
        2. 若有 impl.py + run() 函数 → 调 run(ctx) 直接执行
        3. 都没有 → 回退到纯 LLM 路径

        v1 增强：
        - agent_id / agent_class 从 ctx 读（如未传则使用 "skill" 默认）
        - llm_chat 调用时自动注入 audit_metadata 落库
        """
        self._load_impl()

        # 从 ctx 中提取 audit metadata（供 impl.py 使用）
        actual_agent_id = agent_id or ctx.get("agent_id") or "skill"
        actual_agent_class = agent_class or ctx.get("agent_class") or "Skill"
        actual_trace_id = trace_id or ctx.get("trace_id")

        # 路径 1：SkillClass.execute_with_tools
        if self._impl_class:
            try:
                skill_obj = self._impl_class()
                if hasattr(skill_obj, "execute_with_tools"):
                    return await skill_obj.execute_with_tools(
                        ctx, tools,
                        trace_id=actual_trace_id,
                        agent_id=actual_agent_id,
                        agent_class=actual_agent_class,
                    )
            except Exception as e:
                logger.warning(f"SkillClass.execute_with_tools 失败: {e}, 尝试 run()")

        # 路径 2：impl.run() 函数
        if self._impl_module and hasattr(self._impl_module, "run"):
            try:
                result = self._impl_module.run(ctx)
                if isinstance(result, dict):
                    result["trace_id"] = actual_trace_id
                    result["agent_id"] = actual_agent_id
                    result["skill_id"] = self.metadata.name
                return result
            except Exception as e:
                logger.warning(f"impl.run() 失败: {e}, 回退 LLM")

        # 路径 3：纯 LLM
        user_input = str(ctx)
        return await self.execute(user_input, trace_id=actual_trace_id, agent_id=actual_agent_id)


# ============================================================
# 三层加载引擎：SkillLoader
# ============================================================


class SkillLoader:
    """Skill 三层加载引擎（单例）

    启动时调 _scan() 全量加载 L1 frontmatter。
    按需调用 SkillInstance.load_body() / load_reference() 加载 L2/L3。
    """

    _instance: Optional["SkillLoader"] = None

    def __new__(cls) -> "SkillLoader":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._skills: dict[str, SkillInstance] = {}
        self._name_map: dict[str, str] = {}  # 三重映射 → 原名
        self._intents: dict[str, str] = {}  # intent → skill_name
        self._scan()
        self._initialized = True

    def _scan(self) -> None:
        """扫描 backend/skills/ 下所有 SKILL.md，构造 SkillInstance（L1 全量加载）

        v2 2026-07-25 改造：
        - 跳过 SKILL.md body 含 [DEPRECATED] 标签的 Skill
        - 规则类不作为 Agent 技能，固定规则保留在 services/rule_engine.py
        """
        skills_dir = Path(__file__).parent
        for skill_md in skills_dir.rglob("SKILL.md"):
            # 跳过 references/ 子目录下的 SKILL.md（如果有）
            if skill_md.parent.name == "references":
                continue
            try:
                text = skill_md.read_text(encoding="utf-8")
                # v2：跳过 [DEPRECATED] 标签的 v1 假技能
                body_start = text.split("---", 2)[-1] if text.count("---") >= 2 else text
                if "[DEPRECATED" in body_start[:500]:
                    logger.info(f"Skip DEPRECATED skill: {skill_md.parent.name}")
                    continue
                frontmatter = self._parse_frontmatter(text)
                if not frontmatter or "name" not in frontmatter:
                    logger.warning(f"SKILL.md missing 'name' in frontmatter: {skill_md}")
                    continue
                metadata = SkillMetadata(**frontmatter)
                instance = SkillInstance(skill_md.parent, metadata)
                self._skills[metadata.name] = instance
                # 三重映射：原名 / kebab / snake / spaced
                self._name_map[metadata.name] = metadata.name
                kebab = metadata.name.replace("_", "-")
                snake = metadata.name.replace("-", "_")
                spaced = metadata.name.replace("-", " ").replace("_", " ")
                self._name_map[kebab] = metadata.name
                self._name_map[snake] = metadata.name
                self._name_map[spaced] = metadata.name
                # intent 映射
                if metadata.intent:
                    self._intents[metadata.intent] = metadata.name
                logger.info(
                    f"L1 loaded: skill={metadata.name} intent={metadata.intent} "
                    f"source_agent={metadata.source_agent} pattern={metadata.design_pattern}"
                )
            except Exception as e:
                logger.error(f"Failed to load SKILL.md {skill_md}: {e}")
        logger.info(f"SkillLoader._scan done: {len(self._skills)} skills loaded")

    @staticmethod
    def _parse_frontmatter(text: str) -> dict[str, Any]:
        """解析 SKILL.md 顶部的 YAML frontmatter（---...--- 块）"""
        if not text.startswith("---"):
            return {}
        # 找第二个 --- 结束位置
        m = re.search(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL | re.MULTILINE)
        if not m:
            return {}
        import yaml

        try:
            data = yaml.safe_load(m.group(1)) or {}
            # 兼容两种写法：source_agent / design_pattern 顶层 或 在 metadata 嵌套下
            meta = data.get("metadata") or {}
            if "source_agent" in meta and "source_agent" not in data:
                data["source_agent"] = meta["source_agent"]
            if "design_pattern" in meta and "design_pattern" not in data:
                data["design_pattern"] = meta["design_pattern"]
            return data
        except Exception as e:
            logger.warning(f"frontmatter YAML parse failed: {e}")
            return {}

    def find_by_name(self, name: str) -> Optional[SkillInstance]:
        """按 Skill 名查找（支持 kebab/snake/spaced 三种形式）"""
        canonical = self._name_map.get(name, name)
        return self._skills.get(canonical)

    def find_by_intent(self, intent: str) -> Optional[SkillInstance]:
        """按 intent 查找（Agent 内部路由用）"""
        skill_name = self._intents.get(intent)
        if skill_name:
            return self._skills.get(skill_name)
        return None

    def list_skills(self) -> list[SkillInstance]:
        """列出所有 Skill（L1 元数据）"""
        return list(self._skills.values())

    def list_metadata(self) -> list[SkillMetadata]:
        """列出所有 Skill 的元数据（用于前端展示）"""
        return [s.metadata for s in self._skills.values()]

    def filter_tools(self, skill_name: str, all_tools: list[Any]) -> list[Any]:
        """按 Skill.allowed_tools 白名单过滤工具"""
        skill = self.find_by_name(skill_name)
        if not skill or not skill.metadata.allowed_tools:
            return all_tools
        allowed = set(skill.metadata.allowed_tools)
        return [t for t in all_tools if self._tool_name(t) in allowed]

    @staticmethod
    def _tool_name(tool: Any) -> str:
        """从 tool 字典/对象中提取工具名"""
        if isinstance(tool, dict):
            return tool.get("function", {}).get("name") or tool.get("name") or ""
        return getattr(tool, "name", "")

    def register_dynamic(self, record: dict[str, Any]) -> str:
        """运行时从 Skill Market DB 注入新 Skill（v2 扩展，v1 暂不实现）

        Returns:
            注册后的 skill_name
        """
        # v1 暂不实现，保留接口兼容性
        logger.warning("register_dynamic 暂未实现（v2 Skill Market 功能）")
        return record.get("name", "unknown")


# ============================================================
# 全局单例与初始化
# ============================================================


def get_skill_loader() -> SkillLoader:
    """获取 SkillLoader 单例（首次调用触发 _scan）"""
    return SkillLoader()


def init_skill_loader() -> SkillLoader:
    """初始化 SkillLoader（在 main.py lifespan 启动时调用）"""
    loader = get_skill_loader()
    logger.info(
        f"SkillLoader initialized: {len(loader.list_skills())} skills, "
        f"{len(loader._intents)} intents"
    )
    return loader
