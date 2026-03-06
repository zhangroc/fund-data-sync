"""
主应用入口
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.encoders import jsonable_encoder
from decimal import Decimal
import uvicorn

from config.settings import settings
from routes.api import router as api_router
from routes.repair import router as repair_router
from repository.database import async_engine
from scheduler.task_scheduler import init_scheduler

# 模板和静态文件路径
templates = Jinja2Templates(directory="templates")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    print(f"🚀 {settings.APP_NAME} v{settings.APP_VERSION} 启动中...")
    
    # 初始化定时任务
    if settings.SCHEDULER_ENABLED:
        init_scheduler()
        print("✅ 定时任务已启动")
    
    yield
    
    # 关闭时
    print("👋 应用关闭中...")
    await async_engine.dispose()


# 创建应用
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="基金净值数据更新系统 - 数据采集、校验、同步和监控",
    lifespan=lifespan
)

# CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静态文件 - 支持 /datasync 路径
from fastapi.responses import FileResponse
import os

@app.get("/static/{file_type}/{file_name}")
async def static_file(file_type: str, file_name: str):
    """静态文件服务"""
    file_path = f"static/{file_type}/{file_name}"
    if os.path.exists(file_path):
        return FileResponse(file_path)
    return {"error": "File not found"}

@app.get("/static/js/{file_name}")
async def static_js(file_name: str):
    return FileResponse(f"static/js/{file_name}")

@app.get("/static/css/{file_name}")
async def static_css(file_name: str):
    return FileResponse(f"static/css/{file_name}")

# API 路由
app.include_router(api_router, prefix="/api/v1")
app.include_router(repair_router, prefix="/api/v1/repair")


# ==================== 页面路由 ====================

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """主页 - 概览仪表盘"""
    return templates.TemplateResponse("dashboard.html", {"request": request})


@app.get("/tasks", response_class=HTMLResponse)
async def tasks_page(request: Request):
    """任务管理页面"""
    return templates.TemplateResponse("tasks.html", {"request": request})


@app.get("/quality", response_class=HTMLResponse)
async def quality_page(request: Request):
    """数据质量页面"""
    return templates.TemplateResponse("quality.html", {"request": request})


@app.get("/alerts", response_class=HTMLResponse)
async def alerts_page(request: Request):
    """告警中心页面"""
    return templates.TemplateResponse("alerts.html", {"request": request})


@app.get("/funds/{fund_code}", response_class=HTMLResponse)
async def fund_detail_page(request: Request, fund_code: str):
    """基金详情页面"""
    return templates.TemplateResponse("fund_detail.html", {
        "request": request,
        "fund_code": fund_code
    })


@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    """设置页面"""
    return templates.TemplateResponse("settings.html", {"request": request})


# ==================== 健康检查 ====================

@app.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "ok", "version": settings.APP_VERSION}


# ==================== 启动入口 ====================

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG
    )