#!/usr/bin/env python3
"""
声纹注册与比对工具
结合 wespeaker 和 FAISS 实现声纹识别
"""

import argparse
import json
import os
import sys
import uuid

import numpy as np

try:
    import faiss
except ImportError:
    print("请先安装 FAISS: pip install faiss-cpu 或 pip install faiss-gpu")
    sys.exit(1)

from wespeaker.cli.speaker import load_model as wespeaker_load_model


def load_model(language='chinese'):
    """加载 wespeaker 模型"""
    return wespeaker_load_model(language)


def extract_embedding(model, audio_file):
    """提取音频的声纹向量"""
    emb = model.extract_embedding(audio_file)
    # 转换为 numpy 数组
    if hasattr(emb, 'numpy'):
        emb = emb.numpy()
    return emb


def register_voiceprint(audio_file, index_file, meta_file, model, meta=None):
    """注册声纹到索引"""
    # 提取嵌入向量
    embedding = extract_embedding(model, audio_file)
    embedding = embedding.astype(np.float32)

    # 生成声纹 ID
    voiceprint_id = str(uuid.uuid4())[:8]

    # 加载或创建索引
    dimension = len(embedding)
    if os.path.exists(index_file):
        index = faiss.read_index(index_file)
    else:
        # 使用内积索引（余弦相似度需要归一化向量）
        index = faiss.IndexFlatIP(dimension)
        # L2 索引备用
        # index = faiss.IndexFlatL2(dimension)

    # 归一化向量用于余弦相似度
    faiss.normalize_L2(embedding.reshape(1, -1))
    index.add(embedding.reshape(1, -1))

    # 保存索引
    faiss.write_index(index, index_file)

    # 保存元数据
    metadata = []
    if os.path.exists(meta_file):
        with open(meta_file, 'r', encoding='utf-8') as f:
            metadata = json.load(f)

    meta_entry = {
        'id': voiceprint_id,
        'audio': os.path.basename(audio_file),
    }
    if meta:
        meta_entry['meta'] = meta

    metadata.append(meta_entry)

    with open(meta_file, 'w', encoding='utf-8') as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)

    return voiceprint_id


def search_voiceprint(audio_file, index_file, meta_file, model, top_k=5):
    """在索引中搜索声纹"""
    # 提取嵌入向量
    embedding = extract_embedding(model, audio_file)
    embedding = embedding.astype(np.float32)

    # 加载索引
    if not os.path.exists(index_file):
        print(f"错误: 索引文件不存在: {index_file}")
        print("请先注册声纹")
        sys.exit(1)

    index = faiss.read_index(index_file)

    # 加载元数据
    metadata = []
    if os.path.exists(meta_file):
        with open(meta_file, 'r', encoding='utf-8') as f:
            metadata = json.load(f)

    # 归一化查询向量
    faiss.normalize_L2(embedding.reshape(1, -1))

    # 搜索
    k = min(top_k, index.ntotal)
    if k == 0:
        print("索引为空")
        return

    distances, indices = index.search(embedding.reshape(1, -1), k)

    # 加载所有向量重新计算精确的余弦相似度
    # 因为 IndexFlatIP 返回的是内积值，归一化后即余弦相似度
    print(f"\n输入音频: {audio_file}")
    print(f"找到 {k} 个相似声纹:\n")
    print(f"{'排名':<6} {'声纹ID':<12} {'相似度':<12} {'来源音频':<30} {'元数据'}")
    print("-" * 90)

    for i, (dist, idx) in enumerate(zip(distances[0], indices[0])):
        if idx < 0:
            continue
        meta = metadata[idx] if idx < len(metadata) else {}
        similarity = dist  # 归一化后内积即余弦相似度
        audio_name = meta.get('audio', 'N/A')
        meta_info = meta.get('meta', 'N/A')
        if isinstance(meta_info, dict):
            meta_info = str(meta_info)
        print(f"{i+1:<6} {meta.get('id', 'N/A'):<12} {similarity:<12.4f} {audio_name:<30} {meta_info}")


def list_voiceprints(meta_file):
    """列出所有已注册的声纹"""
    if not os.path.exists(meta_file):
        print("暂无注册的声纹")
        return

    with open(meta_file, 'r', encoding='utf-8') as f:
        metadata = json.load(f)

    print(f"\n已注册声纹数量: {len(metadata)}\n")
    print(f"{'声纹ID':<12} {'来源音频':<40} {'元数据'}")
    print("-" * 80)
    for meta in metadata:
        audio_name = meta.get('audio', 'N/A')
        meta_info = meta.get('meta', 'N/A')
        if isinstance(meta_info, dict):
            meta_info = str(meta_info)
        print(f"{meta.get('id', 'N/A'):<12} {audio_name:<40} {meta_info}")


def main():
    parser = argparse.ArgumentParser(
        description='声纹注册与比对工具 (wespeaker + FAISS)'
    )
    subparsers = parser.add_subparsers(dest='command', help='命令')

    # 注册声纹
    register_parser = subparsers.add_parser('register', help='注册声纹')
    register_parser.add_argument('--audio', '-a', required=True, help='音频文件路径')
    register_parser.add_argument('--index', '-i', default='voiceprint.index', help='索引文件路径')
    register_parser.add_argument('--meta', '-m', default='voiceprint_meta.json', help='元数据文件路径')
    register_parser.add_argument('--name', '-n', help='说话人名字')
    register_parser.add_argument('--language', '-l', default='chinese', choices=['chinese', 'english'], help='语言')

    # 搜索声纹
    search_parser = subparsers.add_parser('search', help='搜索声纹')
    search_parser.add_argument('--audio', '-a', required=True, help='音频文件路径')
    search_parser.add_argument('--index', '-i', default='voiceprint.index', help='索引文件路径')
    search_parser.add_argument('--meta', '-m', default='voiceprint_meta.json', help='元数据文件路径')
    search_parser.add_argument('--top', '-t', type=int, default=5, help='返回前 N 个结果')
    search_parser.add_argument('--language', '-l', default='chinese', choices=['chinese', 'english'], help='语言')

    # 列出声纹
    list_parser = subparsers.add_parser('list', help='列出所有声纹')
    list_parser.add_argument('--meta', '-m', default='voiceprint_meta.json', help='元数据文件路径')

    args = parser.parse_args()

    if args.command == 'register':
        # 加载模型
        print(f"加载模型 ({args.language})...")
        model = load_model(args.language)

        # 注册声纹
        print(f"正在注册声纹: {args.audio}")
        meta = {'name': args.name} if args.name else None
        voiceprint_id = register_voiceprint(
            args.audio, args.index, args.meta, model, meta
        )

        print(f"\n注册成功!")
        print(f"声纹ID: {voiceprint_id}")
        print(f"索引文件: {args.index}")
        print(f"元数据文件: {args.meta}")

    elif args.command == 'search':
        # 加载模型
        print(f"加载模型 ({args.language})...")
        model = load_model(args.language)

        # 搜索声纹
        search_voiceprint(args.audio, args.index, args.meta, model, args.top)

    elif args.command == 'list':
        list_voiceprints(args.meta)

    else:
        parser.print_help()


if __name__ == '__main__':
    main()
