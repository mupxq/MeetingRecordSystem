#!/usr/bin/env python3
"""
会议录音声纹识别工具
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from dotenv import load_dotenv

# 自动从 .env 文件加载环境变量
load_dotenv()

# 导入本地模块
from src import volcengine_asr
from src.volcengine_asr import VolcengineASR, convert_and_upload, parse_asr_result
from src import dedao_api
from src.dedao_api import (
    DedaoAPI,
    parse_dedao_audio_content,
    get_audio_url_from_note,
    extract_speaker_name,
    format_time as dedao_format_time,
    merge_consecutive_speaker_segments,
    find_identifiable_segments,
    replace_speaker_names
)

# 导入声纹模块
try:
    import numpy as np
    import faiss
    from wespeaker.cli.speaker import load_model as wespeaker_load_model
    VOICEPRINT_AVAILABLE = True
except ImportError as e:
    VOICEPRINT_AVAILABLE = False
    print(f"警告: 声纹识别模块未安装: {e}")


def convert_audio(input_path: str, output_path: str) -> str:
    """转换音频格式为 WAV (16kHz, 单声道)

    Args:
        input_path: 输入音频路径
        output_path: 输出音频路径

    Returns:
        输出音频路径
    """
    cmd = [
        'ffmpeg', '-i', input_path,
        '-ar', '16000',           # 采样率 16kHz
        '-ac', '1',               # 单声道
        '-acodec', 'pcm_s16le',   # PCM 16bit
        '-y',                     # 覆盖输出文件
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"错误: 音频转换失败")
        print(result.stderr)
        sys.exit(1)
    return output_path


def slice_audio(audio_path: str, start: float, end: float, output_path: str) -> str:
    """从原音频中切出指定片段

    Args:
        audio_path: 原音频路径
        start: 开始时间 (秒)
        end: 结束时间 (秒)
        output_path: 输出文件路径

    Returns:
        切片音频路径
    """
    cmd = [
        'ffmpeg', '-i', audio_path,
        '-ss', str(start),
        '-to', str(end),
        '-c', 'copy',           # 直接复制，不重新编码
        '-y',
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"错误: 音频切片失败")
        print(result.stderr)
        sys.exit(1)
    return output_path


def find_identifiable_segments(segments: list, min_duration: float = 15.0) -> list:
    """找出可以识别声纹的片段

    条件：
    - 同一个 speaker 连续说话
    - 时长超过 min_duration 秒

    Args:
        segments: 语音识别结果中的片段列表
        min_duration: 最短时长 (默认 15 秒)

    Returns:
        可识别声纹的片段列表
    """
    if not segments:
        return []

    identifiable = []
    current_speaker = segments[0]['speaker']
    current_start = segments[0]['start']
    current_end = segments[0]['end']

    for seg in segments[1:]:
        if seg['speaker'] == current_speaker:
            # 同一个 speaker，累加时长
            current_end = seg['end']
        else:
            # speaker 切换，检查时长
            duration = current_end - current_start
            if duration >= min_duration:
                identifiable.append({
                    'speaker': current_speaker,
                    'start': current_start,
                    'end': current_end,
                    'duration': duration
                })
            # 重置
            current_speaker = seg['speaker']
            current_start = seg['start']
            current_end = seg['end']

    # 检查最后一段
    duration = current_end - current_start
    if duration >= min_duration:
        identifiable.append({
            'speaker': current_speaker,
            'start': current_start,
            'end': current_end,
            'duration': duration
        })

    return identifiable


def format_time(seconds: float) -> str:
    """将秒数转换为 MM:SS 格式"""
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{minutes:02d}:{secs:02d}"


def download_audio(url: str, output_path: str = None) -> str:
    """下载音频文件到本地

    Args:
        url: 音频文件 URL
        output_path: 输出路径（可选）

    Returns:
        本地文件路径
    """
    if output_path is None:
        temp_dir = tempfile.gettempdir()
        audio_name = url.split('/')[-1]
        output_path = os.path.join(temp_dir, audio_name)

    if os.path.exists(output_path):
        print(f"使用缓存文件: {output_path}")
        return output_path

    print(f"下载音频: {url}")
    try:
        urllib.request.urlretrieve(url, output_path)
        print(f"下载完成: {output_path}")
    except Exception as e:
        print(f"下载失败: {e}")
        # 尝试使用 curl
        subprocess.run(['curl', '-L', '-o', output_path, url], check=True)
    return output_path


def extract_voiceprint_embedding(model, audio_file: str) -> np.ndarray:
    """提取音频的声纹向量

    Args:
        model: wespeaker 模型
        audio_file: 音频文件路径

    Returns:
        声纹向量 (numpy array)
    """
    emb = model.extract_embedding(audio_file)
    if hasattr(emb, 'numpy'):
        emb = emb.numpy()
    return emb.astype(np.float32)


def identify_speaker_by_voiceprint(
    audio_path: str,
    segments: list,
    index_path: str,
    meta_path: str,
    model,
    min_duration: float = 15.0,
    similarity_threshold: float = 0.5
) -> dict:
    """通过声纹识别说话人

    Args:
        audio_path: 音频文件路径
        segments: 语音识别结果中的片段列表
        index_path: FAISS 索引文件路径
        meta_path: 元数据文件路径
        model: wespeaker 模型
        min_duration: 最短识别时长（秒）
        similarity_threshold: 相似度阈值

    Returns:
        更新后的片段列表（包含 speaker_name）
    """
    if not VOICEPRINT_AVAILABLE:
        print("声纹识别模块不可用")
        return segments

    # 加载 FAISS 索引
    if not os.path.exists(index_path):
        print(f"声纹索引不存在: {index_path}")
        print("请先注册声纹: python -m wespeaker.voiceprint_faiss register -a <音频文件>")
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

    # 找出超过 min_duration 的连续同 speaker 片段
    identifiable_segments = find_identifiable_segments(segments, min_duration)

    if not identifiable_segments:
        print(f"没有找到超过 {min_duration} 秒的连续片段")
        return segments

    print(f"找到 {len(identifiable_segments)} 个可识别声纹的片段")

    # 创建 speaker -> speaker_name 的映射
    speaker_name_map = {}

    for seg_info in identifiable_segments:
        speaker = seg_info['speaker']
        start = seg_info['start']
        end = seg_info['end']
        duration = seg_info['duration']

        # 跳过已识别的 speaker
        if speaker in speaker_name_map:
            print(f"  [{speaker}] {start:.1f}s-{end:.1f}s ({duration:.1f}s) -> {speaker_name_map[speaker]} (已识别)")
            continue

        # 切片音频
        temp_dir = tempfile.gettempdir()
        slice_path = os.path.join(temp_dir, f"slice_{speaker}_{start:.1f}_{end:.1f}.wav")

        print(f"  [{speaker}] {start:.1f}s-{end:.1f}s ({duration:.1f}s) 切片并识别...")
        slice_audio(audio_path, start, end, slice_path)

        try:
            # 提取声纹向量
            embedding = extract_voiceprint_embedding(model, slice_path)
            faiss.normalize_L2(embedding.reshape(1, -1))

            # 搜索
            k = min(5, index.ntotal)
            distances, indices = index.search(embedding.reshape(1, -1), k)

            # 找最佳匹配
            best_idx = indices[0][0]
            best_dist = distances[0][0]

            if best_idx >= 0 and best_dist >= similarity_threshold:
                meta = metadata[best_idx] if best_idx < len(metadata) else {}
                speaker_name = meta.get('meta', {}).get('name', meta.get('id', 'unknown'))
                speaker_name_map[speaker] = speaker_name
                print(f"    -> 识别为: {speaker_name} (相似度: {best_dist:.4f})")
            else:
                speaker_name_map[speaker] = f"未知_{speaker}"
                print(f"    -> 未匹配 (最高相似度: {best_dist:.4f})")
        except Exception as e:
            print(f"    -> 识别失败: {e}")
            speaker_name_map[speaker] = f"识别失败_{speaker}"
        finally:
            # 清理临时文件
            if os.path.exists(slice_path):
                os.remove(slice_path)

    # 更新所有片段的 speaker_name
    for seg in segments:
        speaker = seg.get('speaker', 'speaker_0')
        seg['speaker_name'] = speaker_name_map.get(speaker, speaker)
        # 同时保留 speaker_id
        seg['speaker_id'] = speaker

    return segments


def generate_markdown(result: dict, output_path: str):
    """生成 Markdown 格式的会议记录

    Args:
        result: 识别结果字典
        output_path: 输出文件路径
    """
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

    # 按 speaker 分组
    speaker_texts = {}
    for seg in result.get('segments', []):
        speaker = seg.get('speaker_name', seg.get('speaker_id', '未知'))
        if speaker not in speaker_texts:
            speaker_texts[speaker] = []
        start_time = format_time(seg['start'])
        end_time = format_time(seg['end'])
        speaker_texts[speaker].append(f"> {start_time} - {end_time}\n\n{seg['text']}")

    # 输出每个 speaker 的话
    for speaker, texts in speaker_texts.items():
        lines.append(f"## {speaker}\n")
        lines.append("\n\n".join(texts))
        lines.append("\n\n---\n")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))


def process(args):
    """完整流程：语音识别 + 声纹识别"""
    print(f"处理音频 URL: {args.url}")

    # Step 1: 语音识别
    print("\n=== Step 1: 语音识别 ===")
    result = recognize_audio(args)

    # Step 2: 声纹识别 (如果配置了声纹库)
    if args.voiceprint_index and args.voiceprint_meta:
        print("\n=== Step 2: 声纹识别 ===")
        if not VOICEPRINT_AVAILABLE:
            print("警告: 声纹识别模块未安装，跳过声纹识别")
        else:
            # 下载音频到本地
            audio_path = download_audio(args.url)

            # 转换音频格式（wespeaker 需要 WAV 16kHz）
            temp_dir = tempfile.gettempdir()
            audio_name = Path(args.url).stem
            wav_path = os.path.join(temp_dir, f"{audio_name}_16k.wav")

            print(f"转换音频格式...")
            convert_audio(audio_path, wav_path)

            # 加载 wespeaker 模型
            print(f"加载声纹模型...")
            model = wespeaker_load_model('chinese')

            # 执行声纹识别
            result['segments'] = identify_speaker_by_voiceprint(
                audio_path=wav_path,
                segments=result.get('segments', []),
                index_path=args.voiceprint_index,
                meta_path=args.voiceprint_meta,
                model=model,
                min_duration=15.0,
                similarity_threshold=0.5
            )

            # 清理临时 WAV 文件
            if os.path.exists(wav_path):
                os.remove(wav_path)
    else:
        # 没有声纹库时，使用 speaker_id 作为 speaker_name
        for seg in result.get('segments', []):
            seg['speaker_name'] = seg.get('speaker', '未知')
            seg['speaker_id'] = seg.get('speaker', '未知')

    # Step 3: 生成输出
    print("\n=== Step 3: 生成输出 ===")
    output_dir = args.output or 'output'
    os.makedirs(output_dir, exist_ok=True)

    audio_name = Path(args.url).stem
    json_path = os.path.join(output_dir, f"{audio_name}_result.json")
    md_path = os.path.join(output_dir, f"{audio_name}_result.md")

    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    generate_markdown(result, md_path)

    print(f"\n完成!")
    print(f"- JSON 结果: {json_path}")
    print(f"- Markdown: {md_path}")


def recognize_audio(args) -> dict:
    """识别音频文件

    Args:
        args: 命令行参数

    Returns:
        识别结果字典
    """
    audio_url = args.url

    try:
        # 初始化客户端 (会从 .env 文件自动加载环境变量)
        client = VolcengineASR()

        # 判断音频格式
        if audio_url.endswith('.mp3'):
            audio_format = 'mp3'
        elif audio_url.endswith('.wav'):
            audio_format = 'wav'
        elif audio_url.endswith('.ogg'):
            audio_format = 'ogg'
        else:
            audio_format = 'mp3'

        # 提交识别任务
        print(f"提交识别任务...")
        result = client.recognize(
            audio_url=audio_url,
            audio_format=audio_format,
            language='zh-CN'
        )

        # 解析结果
        parsed = parse_asr_result(result)
        parsed['audio_file'] = audio_url.split('/')[-1]

        return parsed

    except Exception as e:
        print(f"错误: {e}")
        sys.exit(1)


def recognize(args):
    """仅语音识别"""
    print(f"识别音频 URL: {args.url}")

    result = recognize_audio(args)

    # 保存结果
    output_path = args.output
    if not output_path:
        audio_name = Path(args.url).stem
        output_dir = 'output'
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, f"{audio_name}_asr_result.json")

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"结果已保存: {output_path}")


def identify(args):
    """仅声纹识别 - 基于已有的 ASR 结果进行声纹标注"""
    print(f"声纹识别: {args.audio}")

    if not VOICEPRINT_AVAILABLE:
        print("错误: 声纹识别模块未安装")
        print("请运行: pip install faiss-cpu wespeaker")
        sys.exit(1)

    # 加载 ASR 结果
    with open(args.result, 'r', encoding='utf-8') as f:
        result = json.load(f)

    # 确定声纹库路径
    index_path = args.voiceprint_index or 'wespeaker/voiceprint.index'
    meta_path = args.voiceprint_meta or 'wespeaker/voiceprint_meta.json'

    if not os.path.exists(index_path):
        print(f"错误: 声纹索引文件不存在: {index_path}")
        print("请先注册声纹: python -m wespeaker.voiceprint_faiss register -a <音频文件> -n <姓名>")
        sys.exit(1)

    # 下载/转换音频
    audio_path = download_audio(args.audio)

    # 转换音频格式
    temp_dir = tempfile.gettempdir()
    audio_name = Path(args.audio).stem
    wav_path = os.path.join(temp_dir, f"{audio_name}_16k.wav")

    print(f"转换音频格式...")
    convert_audio(audio_path, wav_path)

    # 加载 wespeaker 模型
    print(f"加载声纹模型...")
    model = wespeaker_load_model('chinese')

    # 执行声纹识别
    result['segments'] = identify_speaker_by_voiceprint(
        audio_path=wav_path,
        segments=result.get('segments', []),
        index_path=index_path,
        meta_path=meta_path,
        model=model,
        min_duration=15.0,
        similarity_threshold=0.5
    )

    # 清理临时 WAV 文件
    if os.path.exists(wav_path):
        os.remove(wav_path)

    # 保存结果
    output_path = args.output
    if not output_path:
        output_path = args.result.replace('.json', '_with_speaker.json')

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n声纹识别完成!")
    print(f"结果已保存: {output_path}")


def dedao_list(args):
    """列出笔聊所有笔记"""
    print("获取笔聊笔记列表...")

    try:
        api = DedaoAPI()
        notes = api.get_all_notes()

        print(f"\n共获取到 {len(notes)} 条笔记:\n")
        for note in notes:
            note_id = note.get('id', 'N/A')
            title = note.get('title', '无标题')
            created = note.get('created_at', 'N/A')
            print(f"ID: {note_id}")
            print(f"标题: {title}")
            print(f"创建时间: {created}")
            print("-" * 50)

    except Exception as e:
        print(f"错误: {e}")
        sys.exit(1)


def dedao_note(args):
    """根据笔记ID进行笔聊笔记声纹识别"""
    print(f"处理笔聊笔记 ID: {args.note_id}")

    try:
        # Step 1: 获取笔记详情
        print("\n=== Step 1: 获取笔记详情 ===")
        api = DedaoAPI()
        note_detail = api.get_note_detail(args.note_id)

        # 检查API返回是否成功
        if not note_detail.get('success', False):
            error_msg = note_detail.get('error', {}).get('message', '未知错误')
            print(f"错误: API返回错误 - {error_msg}")
            sys.exit(1)

        data = note_detail.get('data')
        if data is None:
            print("错误: 笔记详情返回为空，可能触发了频率限制")
            sys.exit(1)

        note = data.get('note', {})
        note_title = note.get('title', '未知标题')
        audio_content = note.get('audio', {}).get('original', '')

        if not audio_content:
            print("错误: 笔记中没有音频内容")
            sys.exit(1)

        print(f"笔记标题: {note_title}")

        # Step 2: 下载音频
        print("\n=== Step 2: 下载音频 ===")
        audio_url = get_audio_url_from_note(note_detail)
        audio_path = download_audio(audio_url)

        # Step 3: 解析说话人时间
        print("\n=== Step 3: 解析说话人时间 ===")
        raw_segments = parse_dedao_audio_content(audio_content)
        print(f"解析到 {len(raw_segments)} 个段落")

        # Step 4: 合并同说话人连续段落
        print("\n=== Step 4: 合并同说话人段落 ===")
        merged_segments = merge_consecutive_speaker_segments(raw_segments)
        print(f"合并后 {len(merged_segments)} 个段落")

        # 打印每个合并段落的时长
        for seg in merged_segments:
            duration = seg.get('duration', 0)
            speaker_name = seg.get('speaker_name', '')
            print(f"  [{speaker_name}] {duration:.1f}秒")

        # Step 5: 声纹识别（如果配置了声纹库）
        speaker_name_map = {}  # speaker_name -> 真实姓名

        if args.voiceprint_index and args.voiceprint_meta:
            print("\n=== Step 5: 声纹识别 ===")
            if not VOICEPRINT_AVAILABLE:
                print("警告: 声纹识别模块未安装，跳过声纹识别")
            else:
                # 转换音频格式
                temp_dir = tempfile.gettempdir()
                wav_path = os.path.join(temp_dir, f"dedao_{args.note_id}_16k.wav")

                print(f"转换音频格式...")
                convert_audio(audio_path, wav_path)

                # 加载 wespeaker 模型
                print(f"加载声纹模型...")
                model = wespeaker_load_model('chinese')

                # 找出超过15秒的片段进行声纹识别
                identifiable = dedao_api.find_identifiable_segments(merged_segments, min_duration=15.0)
                print(f"找到 {len(identifiable)} 个超过15秒的片段可进行声纹识别")

                for seg_info in identifiable:
                    speaker = seg_info.get('speaker', '')
                    speaker_label = seg_info.get('speaker_name', '')
                    start = seg_info.get('start', 0)
                    end = seg_info.get('end', 0)
                    duration = seg_info.get('duration', 0)

                    print(f"  [{speaker_label}] {start:.1f}s-{end:.1f}s ({duration:.1f}s) 切片并识别...")

                    # 切片音频
                    slice_path = os.path.join(temp_dir, f"slice_{speaker}_{start:.1f}_{end:.1f}.wav")
                    slice_audio(wav_path, start, end, slice_path)

                    try:
                        # 提取声纹向量
                        embedding = extract_voiceprint_embedding(model, slice_path)
                        faiss.normalize_L2(embedding.reshape(1, -1))

                        # 加载FAISS索引
                        index = faiss.read_index(args.voiceprint_index)
                        metadata = []
                        if os.path.exists(args.voiceprint_meta):
                            with open(args.voiceprint_meta, 'r', encoding='utf-8') as f:
                                metadata = json.load(f)

                        # 搜索
                        k = min(5, index.ntotal)
                        distances, indices = index.search(embedding.reshape(1, -1), k)

                        # 找最佳匹配
                        best_idx = indices[0][0]
                        best_dist = distances[0][0]

                        if best_idx >= 0 and best_dist >= 0.5:
                            meta = metadata[best_idx] if best_idx < len(metadata) else {}
                            real_name = meta.get('meta', {}).get('name', meta.get('id', 'unknown'))
                            speaker_name_map[speaker_label] = real_name
                            print(f"    -> 识别为: {real_name} (相似度: {best_dist:.4f})")
                        else:
                            speaker_name_map[speaker_label] = f"未知_{speaker_label}"
                            print(f"    -> 未匹配 (最高相似度: {best_dist:.4f})")
                    except Exception as e:
                        print(f"    -> 识别失败: {e}")
                        speaker_name_map[speaker_label] = f"识别失败_{speaker_label}"
                    finally:
                        if os.path.exists(slice_path):
                            os.remove(slice_path)

                # 更新 merged_segments 中所有超过15秒片段的 speaker_name
                for seg in identifiable:
                    seg_label = seg.get('speaker_name', '')
                    if seg_label in speaker_name_map:
                        seg['speaker_name'] = speaker_name_map[seg_label]

                # 清理临时WAV文件
                if os.path.exists(wav_path):
                    os.remove(wav_path)

        # Step 6: 人名替换
        print("\n=== Step 6: 人名替换 ===")
        final_segments = replace_speaker_names(merged_segments, speaker_name_map)

        for seg in final_segments:
            print(f"  [{seg.get('speaker_name', '')}] {seg.get('text', '')[:30]}...")

        # 构建结果
        result = {
            'audio_file': note_title + '.mp3',
            'note_id': args.note_id,
            'note_title': note_title,
            'duration': final_segments[-1].get('end', 0) if final_segments else 0,
            'segments': final_segments
        }

        # Step 7: 生成输出
        print("\n=== Step 7: 生成输出 ===")
        output_dir = args.output or 'output'
        os.makedirs(output_dir, exist_ok=True)

        # 生成文件名
        safe_title = "".join(c for c in note_title if c.isalnum() or c in (' ', '-', '_')).strip()
        json_path = os.path.join(output_dir, f"{safe_title}_result.json")
        md_path = os.path.join(output_dir, f"{safe_title}_result.md")

        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        generate_markdown(result, md_path)

        print(f"\n完成!")
        print(f"- JSON 结果: {json_path}")
        print(f"- Markdown: {md_path}")

    except Exception as e:
        print(f"错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def dedao(args):
    """根据笔记名称查找笔记并进行声纹识别"""
    note_name = args.note_name
    print(f"处理笔记: {note_name}")

    try:
        # Step 1: 获取笔记列表并查找
        print("\n=== Step 1: 查找笔记 ===")
        api = DedaoAPI()

        print("获取笔记列表...")
        notes = api.get_all_notes()
        print(f"共 {len(notes)} 条笔记")

        # 查找匹配的笔记
        note = api.find_note_by_name(note_name, notes)
        if not note:
            print(f"错误: 未找到匹配的笔记: {note_name}")
            print("请确认笔记名称正确")
            sys.exit(1)

        note_id = str(note.get('id', ''))
        note_title = note.get('title', '未知标题')
        print(f"找到匹配笔记: {note_title} (ID: {note_id})")

        # 使用 dedao_note 的逻辑
        args.note_id = note_id
        dedao_note(args)

    except Exception as e:
        print(f"错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description='会议录音声纹识别工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 完整流程（语音识别 + 声纹识别）
  python -m src.meeting_tool process -u "https://example.com/audio.mp3"

  # 仅语音识别
  python -m src.meeting_tool recognize -u "https://example.com/audio.mp3"

  # 仅声纹识别
  python -m src.meeting_tool identify -a "audio.wav" -r result.json

  # 笔聊笔记模式 - 根据笔记名称自动查找笔记
  python -m src.meeting_tool dedao -n "企业AI学习小组活动"

  # 列出笔聊所有笔记
  python -m src.meeting_tool dedao-list

  # 笔聊笔记模式 - 直接指定笔记ID
  python -m src.meeting_tool dedao-note -n "1904604715219063064"

环境变量:
  APP_ID            火山引擎 APP ID
  ACCESS_TOKEN       火山引擎 Access Token
  DEDAO_CLIENT_ID   笔聊 Client ID
  DEDAO_AUTHORIZATION 笔聊 Authorization Token
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='命令')

    # process 子命令
    process_parser = subparsers.add_parser('process', help='完整流程：语音识别 + 声纹识别')
    process_parser.add_argument('--url', '-u', required=True, help='音频文件 URL')
    process_parser.add_argument('--output', '-o', help='输出结果目录 (默认: output/)')
    process_parser.add_argument('--voiceprint-index', default='wespeaker/voiceprint.index', help='声纹索引文件')
    process_parser.add_argument('--voiceprint-meta', default='wespeaker/voiceprint_meta.json', help='声纹元数据文件')

    # recognize 子命令
    recognize_parser = subparsers.add_parser('recognize', help='仅语音识别')
    recognize_parser.add_argument('--url', '-u', required=True, help='音频文件 URL')
    recognize_parser.add_argument('--output', '-o', help='输出结果路径')

    # identify 子命令
    identify_parser = subparsers.add_parser('identify', help='仅声纹识别')
    identify_parser.add_argument('--audio', '-a', required=True, help='音频文件 URL')
    identify_parser.add_argument('--result', '-r', required=True, help='识别结果 JSON 文件')
    identify_parser.add_argument('--output', '-o', help='输出结果路径 (默认: 原文件_with_speaker.json)')
    identify_parser.add_argument('--voiceprint-index', default='wespeaker/voiceprint.index', help='声纹索引文件')
    identify_parser.add_argument('--voiceprint-meta', default='wespeaker/voiceprint_meta.json', help='声纹元数据文件')

    # dedao-list 子命令
    dedao_list_parser = subparsers.add_parser('dedao-list', help='列出笔聊所有笔记')

    # dedao-note 子命令
    dedao_note_parser = subparsers.add_parser('dedao-note', help='根据笔记ID进行笔聊笔记声纹识别')
    dedao_note_parser.add_argument('--note-id', '-n', required=True, help='笔聊笔记 ID')
    dedao_note_parser.add_argument('--output', '-o', help='输出结果目录 (默认: output/)')
    dedao_note_parser.add_argument('--voiceprint-index', default='wespeaker/voiceprint.index', help='声纹索引文件')
    dedao_note_parser.add_argument('--voiceprint-meta', default='wespeaker/voiceprint_meta.json', help='声纹元数据文件')

    # dedao 子命令
    dedao_parser = subparsers.add_parser('dedao', help='根据笔记名称查找笔记并进行声纹识别')
    dedao_parser.add_argument('--note-name', '-n', required=True, help='笔记名称')
    dedao_parser.add_argument('--output', '-o', help='输出结果目录 (默认: output/)')
    dedao_parser.add_argument('--voiceprint-index', default='wespeaker/voiceprint.index', help='声纹索引文件')
    dedao_parser.add_argument('--voiceprint-meta', default='wespeaker/voiceprint_meta.json', help='声纹元数据文件')

    args = parser.parse_args()

    if args.command == 'process':
        process(args)
    elif args.command == 'recognize':
        recognize(args)
    elif args.command == 'identify':
        identify(args)
    elif args.command == 'dedao-list':
        dedao_list(args)
    elif args.command == 'dedao-note':
        dedao_note(args)
    elif args.command == 'dedao':
        dedao(args)
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
