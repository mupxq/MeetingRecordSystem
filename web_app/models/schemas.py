#!/usr/bin/env python3
"""
Pydantic 数据模型
"""

from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class User(BaseModel):
    """用户模型"""
    username: str
    password: str
    company_id: str
    company_name: str
    user_id: str
    voiceprint_index_path: str
    voiceprint_meta_path: str


class LoginRequest(BaseModel):
    """登录请求"""
    username: str
    password: str


class VoiceprintMeta(BaseModel):
    """声纹元数据"""
    name: str
    description: Optional[str] = ""
    created_at: str
    updated_at: str


class Voiceprint(BaseModel):
    """声纹模型"""
    id: str
    audio: str
    meta: VoiceprintMeta


class VoiceprintRegisterRequest(BaseModel):
    """声纹注册请求"""
    name: str
    description: Optional[str] = ""


class MeetingProcessRequest(BaseModel):
    """会议处理请求"""
    note_name: str


class MeetingRecord(BaseModel):
    """会议记录模型"""
    name: str
    created_at: str
    md_file: str
    json_file: str


class SessionData(BaseModel):
    """会话数据"""
    user_id: str
    username: str
    company_id: str
    company_name: str
    voiceprint_index_path: str
    voiceprint_meta_path: str
