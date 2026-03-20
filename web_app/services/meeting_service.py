#!/usr/bin/env python3
"""
会议处理服务
"""

import json
import os
import subprocess
import tempfile
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import numpy as np

from web_app.config import (
    ASR_APP_ID, ASR_ACCESS_TOKEN,
    DEDAO_CLIENT_ID, DEDAO_AUTHORIZATION,
    VOICEPRINT_MIN_DURATION, VOICEPRINT_MAX_DURATION,
    VOICEPRINT_SIMILARITY_THRESHOLD
)

# 尝试导入 FAISS
try:
    import faiss
    VOICEPRINT_AVAILABLE = True
except ImportError:
    VOICEPRINT_AVAILABLE = False


def get_wespeaker_model():
    """延迟加载 wespeaker 模型"""
    try:
        from wespeaker.cli.speaker import load_model as wespeaker_load_model
        return wespeaker_load_model
    except Exception as e:
        print(f"警告: wespeaker 导入失败: {e}")
        return None


class DedaoAPI:
    """笔聊 API 客户端"""

    def __init__(self):
        self.client_id = DEDAO_CLIENT_ID
        self.authorization = DEDAO_AUTHORIZATION
        self.base_url = "https://openapi.biji.com"

    def get_all_notes(self) -> List[dict]:
        """获取所有笔记"""
        import requests

        headers = {
            "X-Client-ID": self.client_id,
            "Authorization": self.authorization
        }

        response = requests.get(
            f"{self.base_url}/open/api/v1/resource/note/list",
            headers=headers,
            params={"since_id": 0},
            timeout=30
        )

        if response.status_code == 200:
            data = response.json()
            return data.get('data', {}).get('notes', [])
        return []

    def get_note_detail(self, note_id: str) -> dict:
        """获取笔记详情"""
        import requests

        headers = {
            "X-Client-ID": self.client_id,
            "Authorization": self.authorization
        }

        response = requests.get(
            f"{self.base_url}/open/api/v1/resource/note/detail",
            headers=headers,
            params={"id": note_id},
            timeout=30
        )

        if response.status_code == 200:
            return response.json()
        return {}

    def find_note_by_name(self, name: str, notes: List[dict]) -> Optional[dict]:
        """根据名称查找笔记"""
        for note in notes:
            if name in note.get('title', ''):
                return note
        return None


class VolcengineASR:
    """火山引擎 ASR 客户端"""

    def __init__(self):
        self.app_id = ASR_APP_ID
        self.access_token = ASR_ACCESS_TOKEN

    def recognize(self, audio_url: str, audio_format: str = "mp3", language: str = "zh-CN") -> dict:
        """识别音频"""
        import requests

        url = "https://openspeech.bytedance.com/api/v3/asr/submit"

        headers = {
            "Content-Type": "application/json",
            "Authorization": self.access_token,
            "X-App-Id": self.app_id,
        }

        data = {
            "app": {
                "appid": self.app_id,
                "token": self.access_token,
                "cluster": "volcengine_streaming_common"
            },
            "user": {
                "uid": "0"
            },
            "audio": {
                "url": audio_url,
                "format": audio_format,
                "rate": 16000,
                "bits": 16,
                "channel": 1
            },
            "request": {
                "reqid": f"req_{datetime.now().timestamp()}",
                "sequence": 1,
                "language": language,
                "enable_punctuation_prediction": True,
                "enable_voice_detection": False
            }
        }

        response = requests.post(url, headers=headers, json=data, timeout=60)

        if response.status_code == 200:
            return response.json()
        return {}


class MeetingService:
    """会议处理服务"""

    @staticmethod
    def get_output_dir(company_id: str) -> Path:
        """获取公司输出目录"""
        output_dir = Path(f"output/{company_id}/meetings")
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir

    @staticmethod
    def download_audio(url: str, headers: dict = None) -> str:
        """下载音频文件"""
        import tempfile
        import uuid
        import requests

        temp_dir = tempfile.gettempdir()

        # 从 URL 中提取文件名
        audio_name = url.split('/')[-1]
        # 如果文件名无效或为空，生成一个随机文件名
        if not audio_name or '.' not in audio_name:
            audio_name = f"audio_{uuid.uuid4().hex[:8]}.mp3"

        # 清理 URL 参数
        if '?' in audio_name:
            audio_name = audio_name.split('?')[0]

        output_path = os.path.join(temp_dir, audio_name)

        if os.path.exists(output_path):
            print(f"使用缓存文件: {output_path}")
            return output_path

        print(f"下载音频: {url}")
        try:
            response = requests.get(url, headers=headers, timeout=60, stream=True)
            response.raise_for_status()
            with open(output_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
        except Exception as e:
            print(f"下载失败: {e}")
            raise Exception(f"音频下载失败: {e}")

        return output_path

    @staticmethod
    def convert_audio(input_path: str, output_path: str) -> str:
        """转换音频格式为 WAV (16kHz, 单声道)"""
        cmd = [
            'ffmpeg', '-i', input_path,
            '-ar', '16000', '-ac', '1', '-acodec', 'pcm_s16le',
            '-y', output_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise Exception(f"音频转换失败: {result.stderr}")
        return output_path

    @staticmethod
    def slice_audio(audio_path: str, start: float, end: float, output_path: str) -> str:
        """从原音频中切出指定片段"""
        cmd = [
            'ffmpeg', '-i', audio_path,
            '-ss', str(start), '-to', str(end),
            '-c', 'copy', '-y', output_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise Exception(f"音频切片失败: {result.stderr}")
        return output_path

    @staticmethod
    def concat_audio_segments(audio_path: str, segments: List[dict], output_path: str) -> str:
        """合并多个音频片段为一个文件

        Args:
            audio_path: 原音频路径
            segments: 片段列表，每项包含 start 和 end
            output_path: 输出文件路径

        Returns:
            输出文件路径
        """
        import tempfile

        # 如果只有一个片段，直接切出来
        if len(segments) == 1:
            seg = segments[0]
            return MeetingService.slice_audio(
                audio_path, seg['start'], seg['end'], output_path
            )

        # 多个片段：先分别切出来，再用 ffmpeg 合并
        temp_dir = tempfile.gettempdir()
        temp_files = []

        try:
            # 分别切出每个片段
            for i, seg in enumerate(segments):
                temp_file = os.path.join(temp_dir, f"concat_temp_{i}.wav")
                MeetingService.slice_audio(audio_path, seg['start'], seg['end'], temp_file)
                temp_files.append(temp_file)

            # 创建合并文件列表
            concat_list = os.path.join(temp_dir, "concat_list.txt")
            with open(concat_list, 'w') as f:
                for temp_file in temp_files:
                    f.write(f"file '{temp_file}'\n")

            # 合并音频
            cmd = [
                'ffmpeg', '-f', 'concat', '-safe', '0',
                '-i', concat_list,
                '-c', 'copy',
                '-y', output_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                raise Exception(f"音频合并失败: {result.stderr}")

            return output_path

        finally:
            # 清理临时文件
            for temp_file in temp_files:
                if os.path.exists(temp_file):
                    try:
                        os.remove(temp_file)
                    except:
                        pass
            if os.path.exists(concat_list):
                try:
                    os.remove(concat_list)
                except:
                    pass

    @classmethod
    def identify_single_speaker(
        cls,
        audio_path: str,
        speaker: str,
        segments: List[dict],
        index_path: str,
        meta_path: str,
        max_duration: float = VOICEPRINT_MAX_DURATION,
        similarity_threshold: float = 0.7
    ) -> str:
        """识别单个说话人的声纹

        Args:
            audio_path: 音频文件路径（已转换为16kHz WAV）
            speaker: 说话人标识（完整标签如"🟢 说话人1"）
            segments: 该说话人的所有片段
            index_path: FAISS 索引路径
            meta_path: 元数据路径
            max_duration: 最大识别时长（默认60秒）
            similarity_threshold: 相似度阈值

        Returns:
            识别出的人名，如果没有匹配返回原始 speaker
        """
        import tempfile

        if not VOICEPRINT_AVAILABLE:
            return speaker

        if not os.path.exists(index_path):
            print(f"  声纹索引不存在，跳过识别")
            return speaker

        index = faiss.read_index(index_path)

        metadata = []
        if os.path.exists(meta_path):
            with open(meta_path, 'r', encoding='utf-8') as f:
                metadata = json.load(f)

        if index.ntotal == 0:
            print(f"  声纹库为空，跳过识别")
            return speaker

        # 加载模型
        wespeaker_load_model = get_wespeaker_model()
        if wespeaker_load_model is None:
            return speaker
        model = wespeaker_load_model('chinese')

        temp_dir = tempfile.gettempdir()
        # 使用 speaker 的哈希值作为文件名，避免特殊字符问题
        speaker_key = str(hash(speaker))
        speaker_audio_path = os.path.join(temp_dir, f"speaker_{speaker_key}.wav")

        try:
            # 合并该说话人的所有片段
            print(f"  合并 {len(segments)} 个片段...")
            cls.concat_audio_segments(audio_path, segments, speaker_audio_path)

            # 检查时长，如果超过 max_duration 则切到 max_duration
            import subprocess
            result = subprocess.run(
                ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                 '-of', 'default=noprint_wrappers=1:nokey=1', speaker_audio_path],
                capture_output=True, text=True
            )
            duration = float(result.stdout.strip()) if result.returncode == 0 else 0

            # 如果超过60秒，切到60秒
            if duration > max_duration:
                print(f"  时长 {duration:.1f}秒，超过{max_duration}秒，切取前{max_duration}秒")
                final_audio_path = os.path.join(temp_dir, f"speaker_{speaker_key}_60s.wav")
                cls.slice_audio(speaker_audio_path, 0, max_duration, final_audio_path)
                speaker_audio_path = final_audio_path

            # 提取声纹向量
            print(f"  提取声纹向量...")
            embedding = model.extract_embedding(speaker_audio_path)
            if hasattr(embedding, 'numpy'):
                embedding = embedding.numpy()
            embedding = embedding.astype(np.float32)
            faiss.normalize_L2(embedding.reshape(1, -1))

            # 搜索
            k = min(5, index.ntotal)
            distances, indices = index.search(embedding.reshape(1, -1), k)

            # 取最佳匹配
            best_idx = indices[0][0]
            best_dist = distances[0][0]

            if best_idx >= 0 and best_dist >= similarity_threshold:
                meta = metadata[best_idx] if best_idx < len(metadata) else {}
                real_name = meta.get('meta', {}).get('name', meta.get('id', 'unknown'))
                print(f"  -> 识别为: {real_name} (相似度: {best_dist:.4f})")
                return real_name
            else:
                print(f"  -> 未匹配 (最高相似度: {best_dist:.4f})")
                return speaker

        except Exception as e:
            print(f"  -> 识别失败: {e}")
            return speaker
        finally:
            # 清理临时文件
            if os.path.exists(speaker_audio_path):
                try:
                    os.remove(speaker_audio_path)
                except:
                    pass

    @staticmethod
    def parse_dedao_audio_content(content: str) -> List[dict]:
        """解析笔聊音频内容

        格式示例：
        🟢 说话人1 [00:00:00]
        文本内容...

        支持多种emoji: 🟢🔵🟣🟡🟠🟤♠♣♥♦
        """
        import re

        segments = []
        lines = content.split('\n')

        # 匹配说话人行: emoji + 空格 + 说话人名 + 空格 + [时间戳]
        # 例如: 🟢 说话人1 [00:00:00]
        speaker_pattern = re.compile(r'^([🟢🔵🟣🟡🟠🟤♠♣♥♦])\s*(\S+)\s*\[(\d{2}:\d{2}:\d{2})\]')

        current_speaker = None
        current_start = None
        current_text_lines = []

        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue

            # 检查是否是说话人行
            speaker_match = speaker_pattern.match(stripped)
            if speaker_match:
                # 保存上一个说话人的段落
                if current_speaker and current_text_lines:
                    text = '\n'.join(current_text_lines).strip()
                    if text:
                        segments.append({
                            'speaker': current_speaker,
                            'speaker_name': current_speaker,  # 保留完整标签如"🟢 说话人1"
                            'start': current_start,
                            'start_seconds': MeetingService.time_to_seconds(current_start),
                            'text': text
                        })

                # 开始新的段落
                emoji = speaker_match.group(1)
                speaker_name = speaker_match.group(2)
                current_speaker = f"{emoji} {speaker_name}"  # 完整标签
                current_start = speaker_match.group(3)
                current_text_lines = []
            elif current_speaker and stripped:
                # 这是当前说话人的文本内容
                current_text_lines.append(stripped)

        # 保存最后一个段落
        if current_speaker and current_text_lines:
            text = '\n'.join(current_text_lines).strip()
            if text:
                segments.append({
                    'speaker': current_speaker,
                    'speaker_name': current_speaker,
                    'start': current_start,
                    'start_seconds': MeetingService.time_to_seconds(current_start),
                    'text': text
                })

        # 计算 end_seconds
        for i, seg in enumerate(segments):
            if i + 1 < len(segments):
                seg['end_seconds'] = segments[i + 1]['start_seconds']
            else:
                seg['end_seconds'] = seg['start_seconds'] + 30  # 估计30秒

        return segments

    @staticmethod
    def time_to_seconds(time_str: str) -> float:
        """将 HH:MM:SS 格式转换为秒"""
        parts = time_str.split(':')
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        elif len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        return 0.0

    @classmethod
    def merge_consecutive_speaker_segments(cls, segments: List[dict]) -> List[dict]:
        """合并连续的同说话人片段"""
        if not segments:
            return []

        merged = []
        # 统一使用 start_seconds 和 end_seconds 字段
        first = segments[0]
        current = {
            'speaker': first['speaker'],
            'speaker_name': first['speaker_name'],
            'start': first['start_seconds'],
            'end': first.get('end_seconds', first['start_seconds'] + 30),
            'start_seconds': first['start_seconds'],
            'end_seconds': first.get('end_seconds', first['start_seconds'] + 30),
            'text': first['text'],
            'duration': (first.get('end_seconds', first['start_seconds'] + 30)) - first['start_seconds']
        }

        for seg in segments[1:]:
            if seg['speaker'] == current['speaker']:
                current['end'] = seg.get('end_seconds', seg['start_seconds'] + 30)
                current['end_seconds'] = seg.get('end_seconds', seg['start_seconds'] + 30)
                current['text'] += '\n' + seg['text']
                current['duration'] = current['end'] - current['start']
            else:
                merged.append(current)
                current = {
                    'speaker': seg['speaker'],
                    'speaker_name': seg['speaker_name'],
                    'start': seg['start_seconds'],
                    'end': seg.get('end_seconds', seg['start_seconds'] + 30),
                    'start_seconds': seg['start_seconds'],
                    'end_seconds': seg.get('end_seconds', seg['start_seconds'] + 30),
                    'text': seg['text'],
                    'duration': (seg.get('end_seconds', seg['start_seconds'] + 30)) - seg['start_seconds']
                }

        merged.append(current)
        return merged

    @classmethod
    def find_identifiable_segments(cls, segments: List[dict], min_duration: float = 15.0) -> List[dict]:
        """找出超过最小 duration 的连续同 speaker 片段"""
        identifiable = []

        for seg in segments:
            if seg.get('duration', 0) >= min_duration:
                identifiable.append(seg)

        return identifiable

    @classmethod
    def identify_speaker_by_voiceprint(
        cls,
        audio_path: str,
        segments: List[dict],
        index_path: str,
        meta_path: str,
        min_duration: float = 15.0,
        similarity_threshold: float = 0.7
    ) -> List[dict]:
        """通过声纹识别说话人"""

        if not VOICEPRINT_AVAILABLE:
            print("警告: 声纹识别模块未安装")
            return segments

        if not os.path.exists(index_path):
            print(f"声纹索引不存在: {index_path}")
            return segments

        index = faiss.read_index(index_path)

        # 加载元数据
        metadata = []
        if os.path.exists(meta_path):
            with open(meta_path, 'r', encoding='utf-8') as f:
                metadata = json.load(f)

        if index.ntotal == 0:
            print("声纹库为空")
            return segments

        # 加载模型
        print("加载声纹模型...")
        wespeaker_load_model = get_wespeaker_model()
        if wespeaker_load_model is None:
            print("警告: wespeaker 模块导入失败，跳过声纹识别")
            return segments
        model = wespeaker_load_model('chinese')

        # 找出超过 min_duration 的片段
        identifiable_segments = cls.find_identifiable_segments(segments, min_duration)
        print(f"找到 {len(identifiable_segments)} 个可识别声纹的片段")

        # 创建 speaker -> speaker_name 的映射
        speaker_name_map = {}

        temp_dir = tempfile.gettempdir()

        for seg_info in identifiable_segments:
            speaker = seg_info['speaker']
            speaker_label = seg_info.get('speaker_name', '')
            start = seg_info['start']
            end = seg_info['end']
            duration = seg_info.get('duration', 0)

            if speaker in speaker_name_map:
                print(f"  [{speaker_label}] {start:.1f}s-{end:.1f}s -> {speaker_name_map[speaker]} (已识别)")
                continue

            # 切片音频
            slice_path = os.path.join(temp_dir, f"slice_{speaker}_{start:.1f}_{end:.1f}.wav")
            print(f"  [{speaker_label}] {start:.1f}s-{end:.1f}s ({duration:.1f}s) 切片并识别...")

            try:
                cls.slice_audio(audio_path, start, end, slice_path)

                # 提取声纹向量
                embedding = model.extract_embedding(slice_path)
                if hasattr(embedding, 'numpy'):
                    embedding = embedding.numpy()
                embedding = embedding.astype(np.float32)
                faiss.normalize_L2(embedding.reshape(1, -1))

                # 搜索
                k = min(5, index.ntotal)
                distances, indices = index.search(embedding.reshape(1, -1), k)

                # 找最佳匹配
                best_idx = indices[0][0]
                best_dist = distances[0][0]

                if best_idx >= 0 and best_dist >= similarity_threshold:
                    meta = metadata[best_idx] if best_idx < len(metadata) else {}
                    real_name = meta.get('meta', {}).get('name', meta.get('id', 'unknown'))
                    speaker_name_map[speaker] = real_name
                    print(f"    -> 识别为: {real_name} (相似度: {best_dist:.4f})")
                else:
                    speaker_name_map[speaker] = f"未知_{speaker_label}"
                    print(f"    -> 未匹配 (最高相似度: {best_dist:.4f})")
            except Exception as e:
                print(f"    -> 识别失败: {e}")
                speaker_name_map[speaker] = f"识别失败_{speaker_label}"
            finally:
                if os.path.exists(slice_path):
                    try:
                        os.remove(slice_path)
                    except:
                        pass

        # 更新所有片段的 speaker_name
        for seg in segments:
            speaker = seg.get('speaker', 'speaker_0')
            seg['speaker_name'] = speaker_name_map.get(speaker, seg.get('speaker_name', speaker))

        return segments

    @classmethod
    def format_time(cls, seconds: float) -> str:
        """将秒数转换为 MM:SS 格式"""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

    @classmethod
    def generate_markdown(cls, result: dict, output_path: str):
        """生成 Markdown 格式的会议记录（按时间顺序）"""
        lines = []

        audio_name = result.get('audio_file', '会议录音')
        duration = result.get('duration', 0)
        minutes = int(duration // 60)
        seconds = int(duration % 60)

        # 获取所有 speaker
        speakers = set()
        for seg in result.get('segments', []):
            speaker = seg.get('speaker_name', seg.get('speaker_id', '未知'))
            speakers.add(speaker)

        lines.append(f"# {audio_name}\n")
        lines.append(f"\n- 音频文件: {audio_name}")
        lines.append(f"- 时长: {minutes}分{seconds}秒")
        lines.append(f"- 说话人数: {len(speakers)}人\n")
        lines.append("---\n")

        # 按时间顺序输出每个片段
        for seg in result.get('segments', []):
            speaker = seg.get('speaker_name', seg.get('speaker_id', '未知'))
            start_time = cls.format_time(seg['start'])
            end_time = cls.format_time(seg.get('end_seconds', seg.get('end', 0)))
            text = seg.get('text', '')

            lines.append(f"### {start_time} - {end_time}")
            lines.append(f"**{speaker}**:")
            lines.append(f"\n{text}\n")
            lines.append("---\n")

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))

    @classmethod
    def process_dedao_note(cls, company_id: str, note_name: str, voiceprint_index_path: str, voiceprint_meta_path: str) -> dict:
        """处理笔聊笔记"""

        # Step 1: 获取笔记列表并查找
        print("\n=== Step 1: 查找笔记 ===")
        api = DedaoAPI()
        notes = api.get_all_notes()
        print(f"共 {len(notes)} 条笔记")

        note = api.find_note_by_name(note_name, notes)
        if not note:
            raise Exception(f"未找到匹配的笔记: {note_name}")

        note_id = str(note.get('id', ''))
        note_title = note.get('title', '未知标题')
        print(f"找到匹配笔记: {note_title} (ID: {note_id})")

        # Step 2: 获取笔记详情
        print("\n=== Step 2: 获取笔记详情 ===")
        note_detail = api.get_note_detail(note_id)

        if not note_detail.get('success', False):
            raise Exception(f"API返回错误: {note_detail.get('error', {}).get('message', '未知错误')}")

        data = note_detail.get('data', {})
        note_data = data.get('note', {})

        # 获取音频内容（转写文本）
        audio_content = note_data.get('audio', {}).get('original', '')

        if not audio_content:
            raise Exception("笔记中没有音频内容")

        # 获取音频 URL（从 attachments 获取）
        attachments = note_data.get('attachments', [])
        if not attachments:
            raise Exception("笔记中没有找到音频附件")

        audio_url = attachments[0].get('url', '')
        if not audio_url:
            raise Exception("音频附件中没有URL")

        # Step 3: 下载音频
        print("\n=== Step 3: 下载音频 ===")
        print(f"音频URL: {audio_url}")
        audio_headers = {
            "X-Client-ID": api.client_id,
            "Authorization": api.authorization
        }
        audio_path = cls.download_audio(audio_url, headers=audio_headers)

        # Step 4: 解析说话人时间
        print("\n=== Step 4: 解析说话人时间 ===")
        raw_segments = cls.parse_dedao_audio_content(audio_content)
        print(f"解析到 {len(raw_segments)} 个段落")

        # Step 5: 合并同说话人连续段落
        print("\n=== Step 5: 合并同说话人段落 ===")
        merged_segments = cls.merge_consecutive_speaker_segments(raw_segments)
        print(f"合并后 {len(merged_segments)} 个段落")

        for seg in merged_segments:
            duration = seg.get('duration', 0)
            speaker_name = seg.get('speaker_name', '')
            print(f"  [{speaker_name}] {duration:.1f}秒")

        # Step 6: 先转换为 16kHz WAV（后续声纹识别需要）
        print("\n=== Step 6: 音频格式转换 ===")
        temp_dir = tempfile.gettempdir()
        wav_path = os.path.join(temp_dir, f"dedao_{note_id}_16k.wav")
        print("转换音频格式为 16kHz WAV...")
        cls.convert_audio(audio_path, wav_path)

        # Step 7: 构建初始结果（此时 speaker_name 还是原始标签）
        result = {
            'audio_file': note_title + '.mp3',
            'note_id': note_id,
            'note_title': note_title,
            'duration': merged_segments[-1].get('end', 0) if merged_segments else 0,
            'segments': merged_segments
        }

        # Step 8: 生成初始输出文件
        print("\n=== Step 7: 生成初始文档 ===")
        output_dir = cls.get_output_dir(company_id)
        safe_title = "".join(c for c in note_title if c.isalnum() or c in (' ', '-', '_')).strip()
        json_path = output_dir / f"{safe_title}_result.json"
        md_path = output_dir / f"{safe_title}_result.md"

        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        cls.generate_markdown(result, str(md_path))
        print(f"初始文档已生成")

        # Step 9: 声纹识别（每个说话人单独处理）
        if os.path.exists(voiceprint_index_path) and VOICEPRINT_AVAILABLE:
            print("\n=== Step 8: 声纹识别 ===")

            # 按说话人分组
            speaker_segments_map = {}
            for seg in merged_segments:
                speaker = seg.get('speaker', '')
                if speaker not in speaker_segments_map:
                    speaker_segments_map[speaker] = []
                speaker_segments_map[speaker].append(seg)

            # 对每个说话人进行声纹识别
            speaker_name_map = {}
            for speaker, segments in speaker_segments_map.items():
                speaker_label = segments[0].get('speaker_name', speaker)
                print(f"\n处理说话人: {speaker_label}")
                real_name = cls.identify_single_speaker(
                    audio_path=wav_path,
                    speaker=speaker,
                    segments=segments,
                    index_path=voiceprint_index_path,
                    meta_path=voiceprint_meta_path,
                    max_duration=VOICEPRINT_MAX_DURATION,
                    similarity_threshold=VOICEPRINT_SIMILARITY_THRESHOLD
                )
                speaker_name_map[speaker] = real_name

            # Step 10: 更新结果中的 speaker_name
            print("\n=== Step 9: 更新识别结果 ===")
            for seg in merged_segments:
                speaker = seg.get('speaker', '')
                seg['speaker_name'] = speaker_name_map.get(speaker, seg.get('speaker_name', speaker))
                print(f"  {speaker} -> {seg['speaker_name']}")

            # Step 11: 更新 JSON 文件
            result['segments'] = merged_segments
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            print(f"JSON 文件已更新")

            # Step 12: 重新生成 MD 文件
            cls.generate_markdown(result, str(md_path))
            print(f"MD 文件已更新")

            # 清理临时 WAV 文件
            if os.path.exists(wav_path):
                try:
                    os.remove(wav_path)
                except:
                    pass
        else:
            if not os.path.exists(voiceprint_index_path):
                print("\n=== 跳过声纹识别（索引文件不存在） ===")
            elif not VOICEPRINT_AVAILABLE:
                print("\n=== 跳过声纹识别（模块不可用） ===")

        print(f"\n完成!")
        print(f"- JSON 结果: {json_path}")
        print(f"- Markdown: {md_path}")

        return {
            'note_title': note_title,
            'json_file': str(json_path),
            'md_file': str(md_path),
            'created_at': datetime.now().isoformat()
        }

    @classmethod
    def list_meetings(cls, company_id: str) -> List[dict]:
        """列出公司的所有会议记录"""
        output_dir = cls.get_output_dir(company_id)

        meetings = []
        if not output_dir.exists():
            return meetings

        # 查找所有 JSON 文件
        for json_file in output_dir.glob("*_result.json"):
            md_file = json_file.with_suffix('.md')

            # 从文件名提取会议名
            name = json_file.stem.replace('_result', '')

            # 获取创建时间
            created_at = datetime.fromtimestamp(json_file.stat().st_mtime).isoformat()

            meetings.append({
                'name': name,
                'created_at': created_at,
                'json_file': json_file.name,
                'md_file': md_file.name if md_file.exists() else None,
            })

        # 按时间倒序
        meetings.sort(key=lambda x: x['created_at'], reverse=True)
        return meetings

    @classmethod
    def delete_meeting(cls, company_id: str, name: str, json_file: str, md_file: str) -> tuple:
        """删除会议记录

        Args:
            company_id: 公司ID
            name: 会议名称
            json_file: JSON文件名
            md_file: MD文件名

        Returns:
            (success, error_message)
        """
        try:
            output_dir = cls.get_output_dir(company_id)

            deleted = False

            # 删除 JSON 文件
            if json_file:
                json_path = output_dir / json_file
                if json_path.exists():
                    json_path.unlink()
                    deleted = True

            # 删除 MD 文件
            if md_file:
                md_path = output_dir / md_file
                if md_path.exists():
                    md_path.unlink()
                    deleted = True

            if deleted:
                return (True, None)
            else:
                return (False, "文件不存在")

        except Exception as e:
            return (False, str(e))
