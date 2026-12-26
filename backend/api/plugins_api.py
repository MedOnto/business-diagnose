"""插件管理 API - 查询已注册插件及输出Schema

GET /api/v1/plugins           - 列出所有已注册插件
GET /api/v1/plugins/:type     - 查询指定项目类型的插件详情
GET /api/v1/plugins/:type/schema - 获取指定项目类型的输出Schema（供前端动态渲染）
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from plugins.registry import list_plugins, get_scoring, get_schema, has_scoring, has_schema

router = APIRouter(prefix="/plugins", tags=["插件管理"])


@router.get("", summary="列出所有已注册插件")
def list_all_plugins():
    """返回所有已注册的评分插件/数据适配器/输出Schema"""
    return list_plugins()


@router.get("/{project_type}", summary="查询指定项目类型的插件详情")
def get_plugin_detail(project_type: str):
    """查询指定项目类型的插件元信息"""
    if not has_scoring(project_type):
        raise HTTPException(status_code=404, detail=f"未注册的插件: {project_type}")

    scoring = get_scoring(project_type)
    return {
        "project_type": project_type,
        "plugin_type": scoring.plugin_type,
        "plugin_name": scoring.plugin_name,
        "plugin_version": scoring.plugin_version,
        "description": scoring.description,
        "supported_layers": scoring.get_supported_layers(),
    }


@router.get("/{project_type}/schema", summary="获取输出Schema")
def get_output_schema(project_type: str):
    """获取指定项目类型的输出Schema（供前端动态渲染诊断卡片）"""
    if not has_schema(project_type):
        raise HTTPException(status_code=404, detail=f"未注册的Schema: {project_type}")

    schema = get_schema(project_type)
    return {
        "project_type": project_type,
        **schema.to_dict(),
    }
