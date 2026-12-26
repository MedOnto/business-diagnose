"""FastAPI 应用入口

启动顺序：
1. 加载 settings
2. lifespan: init_db() + 初始化服务单例
3. 注册路由（按模块存在性渐进注册）
4. 启动 uvicorn

LLM 不可用时降级为"规则结果 + 固定模板报告"（架构师 13.2）
"""
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from models.database import init_db
from models.schemas import HealthResponse
from utils.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """应用生命周期：启动时初始化 DB + SkillLoader，关闭时清理资源

    C2 阶段（2026-07-25 招待费聚焦）：启动时注册业务事件 consumers
    v1 Agent+Skills 架构（2026-07-25）：启动时 init_skill_loader（加载所有 SKILL.md L1）
    """
    logger.info("启动业务诊断平台...")
    init_db()
    logger.info(f"LLM 可用性: {settings.llm_available}")

    # 初始化 SkillLoader（v1：扫描所有 SKILL.md frontmatter 到内存）
    try:
        from skills.skill_loader import init_skill_loader
        skill_loader = init_skill_loader()
        app.state.skill_loader = skill_loader
        logger.info(f"SkillLoader 已初始化: {len(skill_loader.list_skills())} skills 加载")
    except Exception as e:
        logger.warning(f"SkillLoader 初始化失败: {e}")
        app.state.skill_loader = None

    # 注册业务事件 consumers（C2 阶段）
    try:
        from services.event_consumers import register_default_consumers
        consumers = register_default_consumers()
        app.state.event_consumers = consumers
        logger.info("业务事件 consumers 已注册: audit / notifier / sla / stats")
    except Exception as e:
        logger.warning(f"注册事件 consumers 失败: {e}")
        app.state.event_consumers = None

    yield

    # 关闭事件 consumers
    consumers = getattr(app.state, "event_consumers", None)
    if consumers:
        for name in ("sla", "stats", "notifier", "audit"):
            c = consumers.get(name)
            if c and hasattr(c, "stop"):
                try:
                    c.stop()
                except Exception as e:
                    logger.warning(f"关闭 consumer {name} 失败: {e}")
        logger.info("业务事件 consumers 已停止")

    logger.info("应用关闭")


app = FastAPI(
    title="业务诊断体系 API",
    description="企业级 AI Agent 业务诊断平台 - Q3 MVP",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# 全局异常处理
# ============================================================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception(f"未捕获异常: {exc}")
    return JSONResponse(
        status_code=500,
        content={"error": "internal_error", "detail": str(exc), "trace_id": getattr(request.state, "trace_id", None)},
    )


# ============================================================
# 健康检查与指标
# ============================================================

@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health():
    """健康检查"""
    return HealthResponse(
        status="ok",
        version="1.0.0",
        llm_available=settings.llm_available,
        db_path=f"{settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}",
    )


@app.get("/metrics", tags=["system"])
async def metrics():
    """Prometheus 指标"""
    from fastapi import Response
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# ============================================================
# 路由注册（按模块存在性渐进注册）
# ============================================================

def _register_routes():
    """按模块存在性注册路由，便于渐进开发"""
    route_modules = [
        ("api.auth", "auth"),
        ("api.projects", "projects"),
        ("api.metrics", "metrics"),
        ("api.rules", "rules"),
        ("api.strategies", "strategies"),  # P0-1 多项目支撑（2026-07-25）
        ("api.workflow_templates", "workflow-templates"),  # P0-3 多项目支撑（2026-07-25）
        ("api.ingestion", "ingestion"),
        ("api.runs", "runs"),
        ("api.cases", "cases"),
        ("api.tasks", "tasks"),
        ("api.workflows", "workflows"),
        # ("api.knowledge", "knowledge"),  # A5 移除：去向量库后知识检索简化为 BM25（services/search_service.py）
        ("api.dashboard", "dashboard"),
        ("api.stream", "stream"),
        ("api.audit", "audit"),
        ("api.reports", "reports"),
        ("api.person_journey", "person_journey"),
        ("api.domains", "domains"),
        ("api.plugins_api", "plugins"),
        ("api.advisor", "advisor"),
    ]
    for module_name, prefix in route_modules:
        try:
            module = __import__(module_name, fromlist=["router"])
            if hasattr(module, "router"):
                app.include_router(module.router, prefix=f"/api/v1/{prefix}", tags=[prefix])
                logger.info(f"路由已注册: /api/v1/{prefix}")
        except ImportError as e:
            logger.debug(f"路由模块未就绪（跳过）: {module_name} - {e}")
        except Exception as e:
            logger.warning(f"路由模块加载失败 {module_name}: {e}")


# ============================================================
# 根路由
# ============================================================

@app.get("/", tags=["root"])
async def root():
    return {
        "name": "业务诊断体系 API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }


# 启动时注册路由
_register_routes()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.DEBUG,
        log_level="info" if settings.DEBUG else "warning",
    )
