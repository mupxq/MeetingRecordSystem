#!/usr/bin/env python3
"""
火山引擎录音文件识别 API 调用模块
"""

import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv

# 自动从 .env 文件加载环境变量
load_dotenv()


class VolcengineASR:
    """火山引擎录音文件识别客户端"""

    # API 地址
    SUBMIT_URL = "https://openspeech-direct.zijieapi.com/api/v3/auc/bigmodel/submit"
    QUERY_URL = "https://openspeech-direct.zijieapi.com/api/v3/auc/bigmodel/query"

    def __init__(
        self,
        app_id: str = None,
        access_token: str = None,
        resource_id: str = "volc.bigasr.auc"
    ):
        """初始化客户端

        Args:
            app_id: 火山引擎 APP ID
            access_token: 火山引擎 Access Token
            resource_id: 资源 ID，默认 volc.bigasr.auc (豆包录音文件识别模型1.0)
        """
        self.app_key = app_id or os.environ.get('APP_ID', '')
        self.access_key = access_token or os.environ.get('ACCESS_TOKEN', '')
        self.resource_id = resource_id

        if not self.app_key or not self.access_key:
            raise ValueError(
                "请设置 APP_ID 和 ACCESS_TOKEN 环境变量，"
                "或直接在参数中传入"
            )

    def submit_task(
        self,
        audio_url: str,
        audio_format: str = "wav",
        language: str = "zh-CN",
        enable_speaker_info: bool = True,
        enable_itn: bool = True,
        enable_punc: bool = False,
        **kwargs
    ) -> str:
        """提交识别任务

        Args:
            audio_url: 音频文件 URL
            audio_format: 音频格式 (raw/wav/mp3/ogg)
            language: 语言 (zh-CN/en-US 等)
            enable_speaker_info: 启用说话人分离
            enable_itn: 启用文本规范化
            enable_punc: 启用标点

        Returns:
            任务 ID (X-Api-Request-Id)
        """
        request_id = str(uuid.uuid4())

        headers = {
            'X-Api-App-Key': self.app_key,
            'X-Api-Access-Key': self.access_key,
            'X-Api-Resource-Id': self.resource_id,
            'X-Api-Request-Id': request_id,
            'X-Api-Sequence': '-1',
            'Content-Type': 'application/json'
        }

        payload = {
            "user": {
                "uid": ""
            },
            "audio": {
                "url": audio_url,
                "format": audio_format,
                "language": language if language else "zh-CN"
            },
            "request": {
                "model_name": "bigmodel",
                "enable_itn": enable_itn,
                "enable_punc": enable_punc,
                "enable_speaker_info": enable_speaker_info,
                "enable_channel_split": True,
                "enable_ddc": True,
                "show_utterances": True,
                **kwargs
            }
        }

        response = requests.post(
            self.SUBMIT_URL,
            headers=headers,
            json=payload,
            timeout=30
        )

        status_code = response.headers.get('X-Api-Status-Code', '')
        message = response.headers.get('X-Api-Message', '')

        if status_code != '20000000':
            raise RuntimeError(f"提交任务失败: {status_code} - {message}")

        return request_id

    def query_result(self, request_id: str) -> dict:
        """查询识别结果

        Args:
            request_id: 任务 ID

        Returns:
            识别结果字典
        """
        headers = {
            'X-Api-App-Key': self.app_key,
            'X-Api-Access-Key': self.access_key,
            'X-Api-Resource-Id': self.resource_id,
            'X-Api-Request-Id': request_id,
            'Content-Type': 'application/json'
        }

        response = requests.post(
            self.QUERY_URL,
            headers=headers,
            json={},
            timeout=30
        )

        status_code = response.headers.get('X-Api-Status-Code', '')
        message = response.headers.get('X-Api-Message', '')

        if status_code == '20000001':
            # 正在处理中
            return None

        if status_code != '20000000':
            raise RuntimeError(f"查询失败: {status_code} - {message}")

        return response.json()

    def wait_for_result(self, request_id: str, interval: int = 5, timeout: int = 300) -> dict:
        """等待识别结果

        Args:
            request_id: 任务 ID
            interval: 查询间隔 (秒)
            timeout: 超时时间 (秒)

        Returns:
            识别结果字典
        """
        start_time = time.time()

        while time.time() - start_time < timeout:
            result = self.query_result(request_id)
            if result is not None:
                return result

            print(f"任务处理中... ({int(time.time() - start_time)}s)")
            time.sleep(interval)

        raise TimeoutError(f"等待识别结果超时 ({timeout}s)")

    def recognize(
        self,
        audio_url: str,
        audio_format: str = "wav",
        language: str = "zh-CN",
        wait: bool = True,
        **kwargs
    ) -> dict:
        """识别音频文件

        Args:
            audio_url: 音频文件 URL
            audio_format: 音频格式
            language: 语言
            wait: 是否等待结果

        Returns:
            识别结果
        """
        request_id = self.submit_task(
            audio_url=audio_url,
            audio_format=audio_format,
            language=language,
            **kwargs
        )

        print(f"任务已提交: {request_id}")

        if wait:
            return self.wait_for_result(request_id)
        else:
            return {'request_id': request_id}


def upload_file_to_url(file_path: str, upload_url: str) -> str:
    """上传文件到指定 URL

    Args:
        file_path: 本地文件路径
        upload_url: 上传目标 URL

    Returns:
        上传后的文件 URL
    """
    with open(file_path, 'rb') as f:
        files = {'file': (Path(file_path).name, f)}
        response = requests.post(upload_url, files=files, timeout=300)

    if response.status_code != 200:
        raise RuntimeError(f"文件上传失败: {response.status_code}")

    return response.text.strip()


def convert_and_upload(
    local_file: str,
    upload_url: str = None,
    temp_dir: str = None
) -> str:
    """转换音频格式并上传

    Args:
        local_file: 本地音频文件路径
        upload_url: 上传目标 URL (可选)
        temp_dir: 临时目录

    Returns:
        音频文件的 URL 或本地路径
    """
    from meeting_tool import convert_audio
    import tempfile

    if temp_dir is None:
        temp_dir = tempfile.gettempdir()

    audio_name = Path(local_file).stem
    wav_path = os.path.join(temp_dir, f"{audio_name}.wav")

    print(f"转换音频格式: {local_file} -> {wav_path}")
    convert_audio(local_file, wav_path)

    if upload_url:
        print(f"上传音频文件...")
        audio_url = upload_file_to_url(wav_path, upload_url)
        return audio_url

    return wav_path


def parse_asr_result(result: dict) -> dict:
    """解析火山引擎 ASR 结果

    Args:
        result: 火山引擎 API 返回的原始结果

    Returns:
        标准化后的结果
    """
    utterances = result.get('result', {}).get('utterances', [])
    duration = result.get('audio_info', {}).get('duration', 0)

    segments = []
    for utt in utterances:
        start_ms = utt.get('start_time', 0)
        end_ms = utt.get('end_time', 0)

        segment = {
            'start': start_ms / 1000.0,  # 转换为秒
            'end': end_ms / 1000.0,
            'text': utt.get('text', ''),
            'speaker': utt.get('speaker', f"speaker_{utt.get('speaker_id', 0)}")
        }

        # 如果没有 speaker 字段，尝试从 additions 获取
        if segment['speaker'] == 'speaker_0' or segment['speaker'] is None:
            additions = utt.get('additions', {})
            speaker_info = additions.get('speaker_info', {})
            if speaker_info:
                segment['speaker'] = speaker_info.get('speaker_id', 'speaker_0')

        segments.append(segment)

    return {
        'duration': duration / 1000.0,  # 转换为秒
        'segments': segments
    }
