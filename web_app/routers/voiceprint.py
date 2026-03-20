#!/usr/bin/env python3
"""
声纹管理路由
"""

from fastapi import APIRouter, Request, Form, UploadFile, File, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from web_app.services.voiceprint_service import VoiceprintService, VOICEPRINT_AVAILABLE
from web_app.routers.auth import get_current_user
from web_app.config import UPLOAD_DIR
import subprocess
import tempfile
import os
from pathlib import Path

router = APIRouter()
templates = Jinja2Templates(directory="web_app/templates")


def get_logged_in_user(request: Request) -> dict:
    """获取当前登录用户"""
    user = get_current_user(request)
    if not user:
        return None
    return user


@router.get("/list", response_class=HTMLResponse)
async def voiceprint_list(request: Request):
    """声纹列表页面"""
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    company_id = user.get("company_id")
    voiceprints = VoiceprintService.list_voiceprints(company_id)

    return templates.TemplateResponse("voiceprint_list.html", {
        "request": request,
        "username": user.get("username"),
        "company_name": user.get("company_name"),
        "voiceprints": voiceprints,
    })


@router.get("/register", response_class=HTMLResponse)
async def voiceprint_register_page(request: Request):
    """声纹注册页面"""
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    return templates.TemplateResponse("voiceprint_register.html", {
        "request": request,
        "username": user.get("username"),
        "company_name": user.get("company_name"),
        "voiceprint_available": VOICEPRINT_AVAILABLE,
    })


@router.post("/register")
async def voiceprint_register(
    request: Request,
    name: str = Form(...),
    description: str = Form(""),
    audio_file: UploadFile = File(...)
):
    """处理声纹注册"""
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    company_id = user.get("company_id")

    # 检查文件类型
    allowed_types = ["audio/wav", "audio/mpeg", "audio/mp3", "audio/ogg", "audio/x-wav"]
    if audio_file.content_type not in allowed_types:
        return templates.TemplateResponse("voiceprint_register.html", {
            "request": request,
            "username": user.get("username"),
            "company_name": user.get("company_name"),
            "error": "不支持的文件类型，请上传 WAV、MP3 或 OGG 格式的音频文件",
            "voiceprint_available": VOICEPRINT_AVAILABLE,
        })

    try:
        # 读取上传的音频文件
        file_content = await audio_file.read()

        # 保存文件
        file_path = VoiceprintService.save_uploaded_audio(
            company_id, file_content, audio_file.filename
        )

        # 转换为 16kHz WAV 格式（wespeaker 需要）
        wav_path = file_path + "_16k.wav"
        cmd = [
            'ffmpeg', '-i', file_path,
            '-ar', '16000', '-ac', '1', '-acodec', 'pcm_s16le',
            '-y', wav_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            # 如果 ffmpeg 转换失败，尝试直接使用原文件
            wav_path = file_path

        # 注册声纹
        result = VoiceprintService.register_voiceprint(
            company_id=company_id,
            name=name,
            description=description,
            audio_file_path=wav_path
        )

        # 清理临时转换的文件
        if wav_path != file_path and os.path.exists(wav_path):
            try:
                os.remove(wav_path)
            except:
                pass

        return templates.TemplateResponse("voiceprint_register.html", {
            "request": request,
            "username": user.get("username"),
            "company_name": user.get("company_name"),
            "success": f"声纹注册成功！ID: {result['voiceprint_id']}",
            "voiceprint_available": VOICEPRINT_AVAILABLE,
        })

    except Exception as e:
        return templates.TemplateResponse("voiceprint_register.html", {
            "request": request,
            "username": user.get("username"),
            "company_name": user.get("company_name"),
            "error": f"注册失败: {str(e)}",
            "voiceprint_available": VOICEPRINT_AVAILABLE,
        })


# 预留：音频录制接口（后续实现）
@router.post("/record")
async def voiceprint_record(request: Request):
    """预留：网页端录制音频接口"""
    user = get_logged_in_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)

    # TODO: 实现网页端实时录音功能
    return JSONResponse({
        "message": "此接口预留，用于网页端实时录音功能",
        "status": "pending"
    })
