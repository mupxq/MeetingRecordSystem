#!/usr/bin/env python3
"""
会议记录路由
"""

from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from web_app.services.meeting_service import MeetingService
from web_app.routers.auth import get_current_user
from pathlib import Path

router = APIRouter()
templates = Jinja2Templates(directory="web_app/templates")


def get_logged_in_user(request: Request) -> dict:
    """获取当前登录用户"""
    user = get_current_user(request)
    if not user:
        return None
    return user


@router.get("/", response_class=HTMLResponse)
async def meeting_page(request: Request):
    """会议处理页面（默认页面）"""
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    return templates.TemplateResponse("meeting_process.html", {
        "request": request,
        "username": user.get("username"),
        "company_name": user.get("company_name"),
    })


@router.post("/")
async def process_meeting(request: Request, note_name: str = Form(...)):
    """处理会议记录"""
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    company_id = user.get("company_id")
    voiceprint_index_path = user.get("voiceprint_index_path")
    voiceprint_meta_path = user.get("voiceprint_meta_path")

    try:
        result = MeetingService.process_dedao_note(
            company_id=company_id,
            note_name=note_name,
            voiceprint_index_path=voiceprint_index_path,
            voiceprint_meta_path=voiceprint_meta_path
        )

        return templates.TemplateResponse("meeting_process.html", {
            "request": request,
            "username": user.get("username"),
            "company_name": user.get("company_name"),
            "success": f"处理完成！",
            "meeting": result,
        })

    except Exception as e:
        return templates.TemplateResponse("meeting_process.html", {
            "request": request,
            "username": user.get("username"),
            "company_name": user.get("company_name"),
            "error": f"处理失败: {str(e)}",
        })


@router.get("/list", response_class=HTMLResponse)
async def meeting_list(request: Request):
    """会议历史列表页面"""
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    company_id = user.get("company_id")
    meetings = MeetingService.list_meetings(company_id)

    return templates.TemplateResponse("meeting_list.html", {
        "request": request,
        "username": user.get("username"),
        "company_name": user.get("company_name"),
        "meetings": meetings,
    })


@router.get("/download/{filename}")
async def download_meeting_file(request: Request, filename: str):
    """下载会议文件"""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    company_id = user.get("company_id")
    file_path = Path(f"output/{company_id}/meetings/{filename}")

    # 安全检查：确保文件在正确的目录下
    if not file_path.exists() or company_id not in str(file_path):
        return {"error": "文件不存在"}

    # 判断文件类型
    if filename.endswith('.md'):
        media_type = "text/markdown"
    elif filename.endswith('.json'):
        media_type = "application/json"
    else:
        media_type = "application/octet-stream"

    return FileResponse(
        path=file_path,
        filename=filename,
        media_type=media_type
    )


@router.post("/delete")
async def delete_meeting(request: Request):
    """删除会议记录"""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"success": False, "error": "未登录"})

    company_id = user.get("company_id")

    try:
        data = await request.json()
        name = data.get("name", "")
        json_file = data.get("json_file", "")
        md_file = data.get("md_file", "")

        success, error = MeetingService.delete_meeting(company_id, name, json_file, md_file)

        if success:
            return JSONResponse({"success": True})
        else:
            return JSONResponse({"success": False, "error": error})

    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)})
