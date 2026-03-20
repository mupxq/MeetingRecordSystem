#!/usr/bin/env python3
"""
Wespeaker 声纹模型测试脚本

用法:
    python test_wespeaker.py [audio_file]

示例:
    python test_wespeaker.py sample/test.wav
    python test_wespeaker.py  # 使用默认测试音频
"""

import sys
import numpy as np

# 延迟导入，避免启动错误
try:
    import torch
except ImportError as e:
    print(f"❌ 导入 torch 失败: {e}")
    print("请运行: pip install torch")
    sys.exit(1)

try:
    import wespeaker
except ImportError as e:
    print(f"❌ 导入 wespeaker 失败: {e}")
    print("请运行: pip install wespeaker")
    sys.exit(1)


def test_wespeaker(audio_path: str = None):
    """测试 wespeaker 模型"""
    print("=" * 50)
    print("Wespeaker 声纹模型测试")
    print("=" * 50)

    # 默认测试音频
    if audio_path is None:
        audio_path = "sample/test.wav"

    # 1. 检查音频文件
    import os
    if not os.path.exists(audio_path):
        print(f"❌ 音频文件不存在: {audio_path}")
        sys.exit(1)

    print(f"\n📁 测试音频: {audio_path}")
    print(f"   文件大小: {os.path.getsize(audio_path) / 1024:.2f} KB")

    # 2. 加载模型
    print("\n🔄 加载 wespeaker 模型...")
    try:
        # 注意：使用 'chinese' 模型，这是中文声纹识别模型
        from wespeaker.cli.speaker import load_model as wespeaker_load_model
        model = wespeaker_load_model('chinese')
        print("✅ 模型加载成功 (chinese)")
    except Exception as e:
        print(f"❌ 模型加载失败: {e}")
        sys.exit(1)

    # 3. 提取声纹特征
    print("\n🔄 提取声纹特征...")
    try:
        # 返回的是 speaker embedding (numpy array)
        embedding = model.extract_embedding(audio_path)

        print(f"✅ 声纹提取成功!")
        print(f"   Embedding 形状: {embedding.shape}")
        print(f"   Embedding 类型: {embedding.dtype}")
        print(f"   Embedding 均值: {embedding.mean():.6f}")
        print(f"   Embedding 标准差: {embedding.std():.6f}")
        print(f"   Embedding 范围: [{embedding.min():.6f}, {embedding.max():.6f}]")

        # 检查是否是有效 embedding
        if np.isnan(embedding).any():
            print("⚠️ 警告: Embedding 包含 NaN 值")
        elif np.isinf(embedding).any():
            print("⚠️ 警告: Embedding 包含无穷值")
        else:
            print("✅ Embedding 数值正常")

    except Exception as e:
        print(f"❌ 声纹提取失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    # 4. 测试两个相同音频的相似度
    print("\n🔄 测试声纹相似度 (同一音频对比)...")
    try:
        embedding2 = model.extract_embedding(audio_path)

        # 计算余弦相似度
        cos_sim = np.dot(embedding, embedding2) / (np.linalg.norm(embedding) * np.linalg.norm(embedding2))

        print(f"✅ 相似度计算成功")
        print(f"   余弦相似度: {cos_sim:.6f}")

        if cos_sim > 0.99:
            print("✅ 同一音频相似度接近 1.0，符合预期")
        else:
            print(f"⚠️ 同一音频相似度异常: {cos_sim}")

    except Exception as e:
        print(f"❌ 相似度测试失败: {e}")

    print("\n" + "=" * 50)
    print("测试完成!")
    print("=" * 50)


if __name__ == "__main__":
    audio_path = sys.argv[1] if len(sys.argv) > 1 else None
    test_wespeaker(audio_path)
