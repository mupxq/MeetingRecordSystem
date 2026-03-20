#!/usr/bin/env python3
"""
声纹服务
"""

import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import numpy as np

from web_app.config import UPLOAD_DIR, VOICEPRINT_MIN_DURATION, VOICEPRINT_SIMILARITY_THRESHOLD

# 尝试导入 FAISS 和 wespeaker
# 注意：wespeaker 可能在某些环境下有兼容性问题，这里延迟导入
try:
    import faiss
    VOICEPRINT_AVAILABLE = True
except ImportError:
    VOICEPRINT_AVAILABLE = False
    print("警告: FAISS 未安装")


def get_wespeaker_model():
    """延迟加载 wespeaker 模型"""
    try:
        from wespeaker.cli.speaker import load_model as wespeaker_load_model
        return wespeaker_load_model
    except Exception as e:
        print(f"警告: wespeaker 导入失败: {e}")
        return None


class VoiceprintService:
    """声纹服务"""

    @staticmethod
    def ensure_company_dir(company_id: str) -> Path:
        """确保公司目录存在"""
        company_dir = Path(f"data/{company_id}")
        company_dir.mkdir(parents=True, exist_ok=True)
        return company_dir

    @staticmethod
    def get_index_path(company_id: str) -> Path:
        """获取声纹索引路径"""
        return Path(f"data/{company_id}/voiceprint.index")

    @staticmethod
    def get_meta_path(company_id: str) -> Path:
        """获取声纹元数据路径"""
        return Path(f"data/{company_id}/voiceprint_meta.json")

    @classmethod
    def list_voiceprints(cls, company_id: str) -> List[dict]:
        """列出所有声纹"""
        meta_path = cls.get_meta_path(company_id)

        if not meta_path.exists():
            return []

        with open(meta_path, 'r', encoding='utf-8') as f:
            metadata = json.load(f)

        return metadata

    @classmethod
    def register_voiceprint(
        cls,
        company_id: str,
        name: str,
        description: str,
        audio_file_path: str
    ) -> dict:
        """注册新声纹"""

        if not VOICEPRINT_AVAILABLE:
            raise Exception("FAISS 未安装，请运行: pip install faiss-cpu")

        # 确保公司目录存在
        cls.ensure_company_dir(company_id)

        index_path = cls.get_index_path(company_id)
        meta_path = cls.get_meta_path(company_id)

        # 加载 wespeaker 模型
        print("加载声纹模型...")
        wespeaker_load_model = get_wespeaker_model()
        if wespeaker_load_model is None:
            raise Exception("wespeaker 模块导入失败，请检查依赖")
        model = wespeaker_load_model('chinese')

        # 确保使用绝对路径
        audio_file_path = str(Path(audio_file_path).resolve())
        if not os.path.exists(audio_file_path):
            raise Exception(f"音频文件不存在: {audio_file_path}")

        # 提取声纹向量
        print(f"提取声纹向量: {audio_file_path}")
        emb = model.extract_embedding(audio_file_path)
        if hasattr(emb, 'numpy'):
            emb = emb.numpy()
        embedding = emb.astype(np.float32)

        # 生成声纹 ID
        voiceprint_id = str(uuid.uuid4())[:8]

        # 加载或创建索引
        dimension = len(embedding)
        if index_path.exists():
            index = faiss.read_index(str(index_path))
        else:
            index = faiss.IndexFlatIP(dimension)

        # 归一化向量
        faiss.normalize_L2(embedding.reshape(1, -1))
        index.add(embedding.reshape(1, -1))

        # 保存索引
        faiss.write_index(index, str(index_path))

        # 保存元数据
        metadata = []
        if meta_path.exists():
            with open(meta_path, 'r', encoding='utf-8') as f:
                metadata = json.load(f)

        now = datetime.now().isoformat()
        meta_entry = {
            'id': voiceprint_id,
            'audio': os.path.basename(audio_file_path),
            'meta': {
                'name': name,
                'description': description,
                'created_at': now,
                'updated_at': now
            }
        }

        metadata.append(meta_entry)

        with open(meta_path, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)

        return {
            'voiceprint_id': voiceprint_id,
            'index_path': str(index_path),
            'meta_path': str(meta_path)
        }

    @classmethod
    def save_uploaded_audio(cls, company_id: str, file_content: bytes, filename: str) -> str:
        """保存上传的音频文件"""
        company_upload_dir = UPLOAD_DIR / company_id
        company_upload_dir.mkdir(parents=True, exist_ok=True)

        # 生成唯一文件名
        unique_filename = f"{uuid.uuid4().hex}_{filename}"
        file_path = company_upload_dir / unique_filename

        with open(file_path, 'wb') as f:
            f.write(file_content)

        return str(file_path)

    @classmethod
    def delete_voiceprint(cls, company_id: str, voiceprint_id: str) -> bool:
        """删除声纹"""
        meta_path = cls.get_meta_path(company_id)

        if not meta_path.exists():
            return False

        with open(meta_path, 'r', encoding='utf-8') as f:
            metadata = json.load(f)

        # 查找并删除
        new_metadata = [m for m in metadata if m.get('id') != voiceprint_id]

        if len(new_metadata) == len(metadata):
            return False  # 没有找到要删除的

        with open(meta_path, 'w', encoding='utf-8') as f:
            json.dump(new_metadata, f, ensure_ascii=False, indent=2)

        return True
