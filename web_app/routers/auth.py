#!/usr/bin/env python3
"""
认证路由
"""

from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from web_app.services.auth_service import AuthService
from web_app.config import SESSION_COOKIE_NAME, SECRET_KEY
import secrets
import json
from pathlib import Path

router = APIRouter()
templates = Jinja2Templates(directory="web_app/templates")


# 简单的会话存储（生产环境应使用 Redis）
sessions = {}


def create_session(user) -> str:
    """创建会话"""
    session_id = secrets.token_urlsafe(32)
    sessions[session_id] = {
        "user_id": user.user_id,
        "username": user.username,
        "company_id": user.company_id,
        "company_name": user.company_name,
        "voiceprint_index_path": user.voiceprint_index_path,
        "voiceprint_meta_path": user.voiceprint_meta_path,
    }
    return session_id


def get_session(session_id: str) -> dict:
    """获取会话数据"""
    return sessions.get(session_id, {})


def delete_session(session_id: str):
    """删除会话"""
    if session_id in sessions:
        del sessions[session_id]


def get_current_user(request: Request) -> dict:
    """获取当前登录用户"""
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_id:
        return None
    return get_session(session_id)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    """登录页面"""
    # 检查是否已登录
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if session_id and session_id in sessions:
        return RedirectResponse(url="/dashboard", status_code=302)

    return templates.TemplateResponse("login.html", {"request": request})


@router.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    """处理登录请求"""
    user = AuthService.authenticate(username, password)

    if user:
        session_id = create_session(user)
        response = RedirectResponse(url="/dashboard", status_code=302)
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=session_id,
            httponly=True,
            max_age=3600 * 24 * 7,  # 7 天
            samesite="lax"
        )
        return response

    return templates.TemplateResponse("login.html", {
        "request": request,
        "error": "用户名或密码错误"
    })


@router.get("/logout")
def logout(request: Request):
    """登出"""
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if session_id:
        delete_session(session_id)

    response = RedirectResponse(url="/login", status_code=302)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    """仪表盘页面"""
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_id or session_id not in sessions:
        return RedirectResponse(url="/login", status_code=302)

    session_data = get_session(session_id)
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "username": session_data.get("username"),
        "company_name": session_data.get("company_name"),
        "company_id": session_data.get("company_id"),
    })


def require_auth(func):
    """认证装饰器（用于路由函数）"""
    async def wrapper(request: Request, *args, **kwargs):
        session_id = request.cookies.get(SESSION_COOKIE_NAME)
        if not session_id or session_id not in sessions:
            return RedirectResponse(url="/login", status_code=302)
        return await func(request, *args, **kwargs)
    return wrapper
