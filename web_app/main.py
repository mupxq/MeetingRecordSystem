#!/usr/bin/env python3
"""
会议录音声纹识别系统 - FastAPI Web 应用
"""

import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path

# 配置日志
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

from web_app.routers import auth, voiceprint, meeting
from web_app.config import CORS_ORIGINS

# 创建 FastAPI 应用
app = FastAPI(
    title="会议录音声纹识别系统",
    description="会议录音 AI 分析工具，支持语音识别、人声分离和声纹识别",
    version="1.0.0"
)

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载静态文件
app.mount("/static", StaticFiles(directory="web_app/static"), name="static")

# 注册路由
app.include_router(auth.router, tags=["认证"])
app.include_router(voiceprint.router, prefix="/voiceprint", tags=["声纹管理"])
app.include_router(meeting.router, prefix="/meeting", tags=["会议记录"])


@app.get("/")
def root():
    """根路径重定向到登录页"""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/login")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("web_app.main:app", host="0.0.0.0", port=8000, reload=True)
