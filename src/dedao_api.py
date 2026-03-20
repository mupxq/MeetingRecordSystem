#!/usr/bin/env python3
"""
笔聊 API 客户端模块

用于从笔聊获取会议笔记、音频URL等信息
"""

import os
import re
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv

# 自动从 .env 文件加载环境变量
load_dotenv()


class DedaoAPI:
    """笔聊 API 客户端"""

    LIST_URL = "https://openapi.biji.com/open/api/v1/resource/note/list"
    DETAIL_URL = "https://openapi.biji.com/open/api/v1/resource/note/detail"

    def __init__(self, client_id: str = None, authorization: str = None):
        """初始化客户端

        Args:
            client_id: 笔聊 Client ID
            authorization: 笔聊 Authorization Token
        """
        self.client_id = client_id or os.environ.get('DEDAO_CLIENT_ID', '')
        self.authorization = authorization or os.environ.get('DEDAO_AUTHORIZATION', '')

        if not self.client_id or not self.authorization:
            raise ValueError(
                "请设置 DEDAO_CLIENT_ID 和 DEDAO_AUTHORIZATION 环境变量，"
                "或在参数中传入"
            )

        self._headers = {
            'X-Client-ID': self.client_id,
            'Authorization': self.authorization
        }

    def list_notes(self, since_id: str = "0") -> dict:
        """获取笔记列表

        Args:
            since_id: 分页用 ID

        Returns:
            笔记列表响应
        """
        params = {'since_id': since_id}
        response = requests.get(
            self.LIST_URL,
            headers=self._headers,
            params=params,
            timeout=30
        )
        return response.json()

    def get_all_notes(self) -> list:
        """获取所有笔记

        Returns:
            笔记列表
        """
        notes = []
        since_id = "0"

        while True:
            result = self.list_notes(since_id)

            # 检查API返回是否成功
            if not result.get('success', False):
                error_msg = result.get('error', {}).get('message', '未知错误')
                print(f"API返回错误: {error_msg}")
                break

            data = result.get('data')
            if data is None:
                print("API返回data为None，可能触发了频率限制")
                break

            note_list = data.get('notes', [])

            if not note_list:
                break

            notes.extend(note_list)

            # 获取最后一个笔记的ID作为下一页起点
            since_id = str(note_list[-1].get('id', '0'))

            # 如果返回的笔记数少于预期，说明没有更多了
            if len(note_list) < 20:
                break

        return notes

    def get_note_detail(self, note_id: str) -> dict:
        """获取笔记详情

        Args:
            note_id: 笔记 ID

        Returns:
            笔记详情响应
        """
        url = f"{self.DETAIL_URL}?id={note_id}"
        response = requests.get(url, headers=self._headers, timeout=30)
        return response.json()

    def find_note_by_name(self, note_name: str, notes: list = None) -> Optional[dict]:
        """根据笔记名称查找对应的笔记

        Args:
            note_name: 笔记名称，如 "企业AI学习小组活动：会议记录数据化任务布置与AI认知分享"
            notes: 笔记列表（如果为None，会自动获取）

        Returns:
            匹配的笔记，未找到返回 None
        """
        if notes is None:
            notes = self.get_all_notes()

        for note in notes:
            note_title = note.get('title', '')

            # 完全匹配
            if note_name == note_title:
                return note

            # 部分匹配（用户输入包含在笔记标题中，或反之）
            if note_name in note_title or note_title in note_name:
                return note

        return None


def get_audio_url_from_note(note_detail: dict) -> str:
    """从笔记详情中提取音频下载URL

    Args:
        note_detail: 笔记详情响应字典

    Returns:
        音频下载URL（包含签名验证参数）
    """
    note = note_detail.get('data', {}).get('note', {})
    attachments = note.get('attachments', [])

    if not attachments:
        raise ValueError("笔记中没有找到音频附件")

    audio_url = attachments[0].get('url')
    if not audio_url:
        raise ValueError("音频附件中没有URL")

    return audio_url


def parse_dedao_audio_content(content: str) -> list:
    """解析笔聊音频转写文本，提取说话人段落

    格式示例：
    🟢 说话人1 [00:00:00]
    文本内容...

    Args:
        content: audio.original 字段的文本内容

    Returns:
        段落列表，每项包含 speaker、start、start_seconds、text
    """
    segments = []

    # 匹配说话人行: 🟢 说话人1 [00:00:00]
    # 匹配模式: emoji + 空格 + 说话人名 + 空格 + [时间戳]
    speaker_pattern = re.compile(r'^([🟢🔵🟣🟡🟠🟤♠♣♥♦]\s*\S+)\s+\[(\d{2}:\d{2}:\d{2})\]$', re.MULTILINE)

    current_speaker = None
    current_start = None
    current_text_lines = []

    lines = content.split('\n')

    for line in lines:
        # 检查是否是说话人行
        speaker_match = speaker_pattern.match(line.strip())
        if speaker_match:
            # 保存上一个说话人的段落
            if current_speaker and current_text_lines:
                text = '\n'.join(current_text_lines).strip()
                if text:
                    segments.append({
                        'speaker': current_speaker,
                        'start': current_start,
                        'start_seconds': time_to_seconds(current_start),
                        'text': text
                    })

            # 开始新的段落
            current_speaker = speaker_match.group(1)
            current_start = speaker_match.group(2)
            current_text_lines = []
        elif current_speaker and line.strip():
            # 这是当前说话人的文本内容
            current_text_lines.append(line.strip())

    # 保存最后一个段落
    if current_speaker and current_text_lines:
        text = '\n'.join(current_text_lines).strip()
        if text:
            segments.append({
                'speaker': current_speaker,
                'start': current_start,
                'start_seconds': time_to_seconds(current_start),
                'text': text
            })

    # 计算 end_seconds（下一个段落的start时间，或者None）
    for i, seg in enumerate(segments):
        if i + 1 < len(segments):
            seg['end_seconds'] = segments[i + 1]['start_seconds']
        else:
            seg['end_seconds'] = None  # 最后一个段落没有结束时间

    return segments


def time_to_seconds(time_str: str) -> float:
    """将 HH:MM:SS 格式转换为秒

    Args:
        time_str: 时间字符串 "HH:MM:SS" 或 "MM:SS"

    Returns:
        秒数
    """
    parts = time_str.split(':')
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    elif len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    return 0.0


def seconds_to_time(seconds: float) -> str:
    """将秒转换为 HH:MM:SS 格式

    Args:
        seconds: 秒数

    Returns:
        时间字符串 "HH:MM:SS"
    """
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_time(seconds: float) -> str:
    """将秒数转换为 MM:SS 格式（用于Markdown输出）

    Args:
        seconds: 秒数

    Returns:
        时间字符串 "MM:SS"
    """
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{minutes:02d}:{secs:02d}"


def extract_speaker_name(speaker_label: str) -> str:
    """从说话人标签中提取简称

    如 "🟢 说话人1" -> "说话人1"

    Args:
        speaker_label: 完整的说话人标签

    Returns:
        说话人名称
    """
    # 去除emoji
    name = re.sub(r'^[🟢🔵🟣🟡🟠🟤♠♣♥♦]\s*', '', speaker_label)
    return name.strip()


def merge_consecutive_speaker_segments(segments: list) -> list:
    """合并相邻的同说话人段落

    将相邻的同一说话人的多个段落合并成一个更长的段落，
    这样可以更容易找到超过15秒的片段用于声纹识别。

    Args:
        segments: 解析后的段落列表

    Returns:
        合并后的段落列表
    """
    if not segments:
        return []

    merged = []
    current_speaker = None
    current_start = None
    current_end = None
    current_text_parts = []

    for seg in segments:
        speaker = seg.get('speaker', '')
        start = seg.get('start_seconds', 0)
        end = seg.get('end_seconds') or start + 10
        text = seg.get('text', '')

        if speaker == current_speaker:
            # 继续累加
            current_end = end
            current_text_parts.append(text)
        else:
            # 保存上一个
            if current_speaker is not None:
                merged.append({
                    'speaker': current_speaker,
                    'speaker_name': extract_speaker_name(current_speaker),
                    'start': current_start,
                    'end': current_end,
                    'duration': current_end - current_start,
                    'text': '\n'.join(current_text_parts)
                })
            # 开始新的
            current_speaker = speaker
            current_start = start
            current_end = end
            current_text_parts = [text]

    # 保存最后一个
    if current_speaker is not None:
        merged.append({
            'speaker': current_speaker,
            'speaker_name': extract_speaker_name(current_speaker),
            'start': current_start,
            'end': current_end,
            'duration': current_end - current_start,
            'text': '\n'.join(current_text_parts)
        })

    return merged


def find_identifiable_segments(segments: list, min_duration: float = 15.0) -> list:
    """找出可以识别声纹的片段（超过指定时长）

    Args:
        segments: 合并后的段落列表
        min_duration: 最短时长 (默认 15 秒)

    Returns:
        可识别声纹的片段列表
    """
    identifiable = []
    for seg in segments:
        duration = seg.get('duration', 0)
        if duration >= min_duration:
            identifiable.append(seg)
    return identifiable


def replace_speaker_names(segments: list, speaker_name_map: dict) -> list:
    """将声纹识别结果（人名）替换到笔记段落中

    Args:
        segments: 笔记段落列表
        speaker_name_map: speaker_name -> 人名 的映射
                        如 {"说话人1": "张三", "说话人2": "李四"}

    Returns:
        更新后的段落列表
    """
    for seg in segments:
        speaker_name = seg.get('speaker_name', '')
        # 用声纹识别出的人名替换原来的"说话人一"等
        seg['speaker_name'] = speaker_name_map.get(speaker_name, speaker_name)
        # 保留原始speaker标签
        seg['speaker_id'] = seg.get('speaker', '')

    return segments


if __name__ == '__main__':
    # 测试代码
    print("笔聊 API 客户端测试")
    print("=" * 50)

    try:
        api = DedaoAPI()
        print("API 客户端初始化成功")

        # 获取笔记列表
        print("\n获取笔记列表...")
        notes = api.get_all_notes()
        print(f"共获取到 {len(notes)} 条笔记")

        for note in notes[:3]:
            print(f"  - {note.get('title', '无标题')[:50]}")

    except ValueError as e:
        print(f"错误: {e}")
        print("请确保 .env 文件中配置了 DEDAO_CLIENT_ID 和 DEDAO_AUTHORIZATION")
