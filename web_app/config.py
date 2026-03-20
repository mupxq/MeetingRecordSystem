#!/usr/bin/env python3
"""
应用配置
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# 项目根目录
BASE_DIR = Path(__file__).resolve().parent.parent

# 数据目录
DATA_DIR = BASE_DIR / "data"
USER_DATA_FILE = DATA_DIR / "user" / "users.json"

# 上传目录
UPLOAD_DIR = BASE_DIR / "upload" / "audio"

# 输出目录
OUTPUT_DIR = BASE_DIR / "output"

# 会话密钥
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
SESSION_COOKIE_NAME = "session_id"

# CORS 配置
CORS_ORIGINS = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]

# ============================================
# 声纹识别配置 (Voiceprint Recognition Config)
# ============================================
# 这些参数控制声纹识别的行为，调整它们可以改变识别精度和匹配行为

# 最短识别时长（秒）：只有超过此时长的发言片段才会进行声纹识别
# 用途：过滤掉过短的发言，避免误识别
VOICEPRINT_MIN_DURATION = 15.0

# 相似度阈值：声纹匹配的最低相似度要求
# 范围：0.0 - 1.0，值越高匹配越严格
# 推荐：
#   0.5 -宽松匹配，容易找到匹配但可能不准确
#   0.7 -平衡设置（当前值）
#   0.8+ -严格匹配，只匹配非常相似的声纹
VOICEPRINT_SIMILARITY_THRESHOLD = 0.7

# 最大识别时长（秒）：每个说话人最多使用多少秒的音频进行匹配
# 用途：控制处理时间，60秒足够代表一个人的声纹特征
VOICEPRINT_MAX_DURATION = 60.0

# ASR 配置
ASR_APP_ID = os.getenv("APP_ID", "")
ASR_ACCESS_TOKEN = os.getenv("ACCESS_TOKEN", "")

# Dedao 配置
DEDAO_CLIENT_ID = os.getenv("DEDAO_CLIENT_ID", "")
DEDAO_AUTHORIZATION = os.getenv("DEDAO_AUTHORIZATION", "")

# 确保目录存在
def ensure_directories():
    """确保必要的目录存在"""
    directories = [
        DATA_DIR / "user",
        UPLOAD_DIR,
        OUTPUT_DIR,
    ]
    for d in directories:
        d.mkdir(parents=True, exist_ok=True)

ensure_directories()
