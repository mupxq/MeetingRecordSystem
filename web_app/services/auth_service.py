#!/usr/bin/env python3
"""
认证服务
"""

import json
from typing import Optional
from pathlib import Path
from web_app.config import USER_DATA_FILE
from web_app.models.schemas import User


class AuthService:
    """认证服务"""

    @staticmethod
    def load_users() -> list:
        """加载用户数据"""
        if not USER_DATA_FILE.exists():
            return []
        with open(USER_DATA_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data.get('users', [])

    @staticmethod
    def save_users(users: list):
        """保存用户数据"""
        USER_DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(USER_DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump({'users': users}, f, ensure_ascii=False, indent=2)

    @classmethod
    def authenticate(cls, username: str, password: str) -> Optional[User]:
        """验证用户身份"""
        users = cls.load_users()
        for user_data in users:
            if user_data.get('username') == username and user_data.get('password') == password:
                return User(**user_data)
        return None

    @classmethod
    def get_user_by_username(cls, username: str) -> Optional[User]:
        """根据用户名获取用户"""
        users = cls.load_users()
        for user_data in users:
            if user_data.get('username') == username:
                return User(**user_data)
        return None

    @classmethod
    def create_default_user(cls):
        """创建默认用户（如果不存在）"""
        users = cls.load_users()
        if not users:
            default_users = [
                {
                    "username": "admin",
                    "password": "admin123",
                    "company_id": "default_company",
                    "company_name": "默认公司",
                    "user_id": "admin_uuid",
                    "voiceprint_index_path": "data/default_company/voiceprint.index",
                    "voiceprint_meta_path": "data/default_company/voiceprint_meta.json"
                }
            ]
            cls.save_users(default_users)
            # 创建公司目录
            Path("data/default_company").mkdir(parents=True, exist_ok=True)
