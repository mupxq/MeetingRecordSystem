# 声纹识别工具 (Voiceprint Recognition)

基于 [wespeaker](https://github.com/wenet-e2e/wespeaker) 和 [FAISS](https://github.com/facebookresearch/faiss) 实现的声纹注册与比对工具。

## 功能特性

- **声纹注册**: 提取音频声纹向量，存储到 FAISS 索引
- **声纹比对**: 在已注册的声纹库中搜索相似声纹
- **元数据存储**: 支持为每个声纹附加 metadata（如说话人姓名）
- **多语言支持**: 支持中文(chinese)和英文(english)模型

## 环境要求

- Python 3.9+ (已在 Python 3.11 venv 中测试通过)
- PyTorch 2.2.0
- ffmpeg (系统已安装)

## 安装依赖

```bash
# 激活虚拟环境
source venv/bin/activate

# 已安装的依赖
pip install wespeaker faiss-cpu soundfile pyyaml requests onnxruntime s3prl peft openai-whisper
```

## 快速开始

### 1. 注册声纹

```bash
python voiceprint_faiss.py register -a "音频文件.wav" -n "说话人姓名" -i voiceprint.index -m voiceprint_meta.json
```

**参数说明:**
- `-a, --audio`: 音频文件路径 (支持 .wav 格式)
- `-n, --name`: 说话人姓名 (可选，会存入 metadata)
- `-i, --index`: FAISS 索引文件路径 (默认: voiceprint.index)
- `-m, --meta`: 元数据文件路径 (默认: voiceprint_meta.json)
- `-l, --language`: 语言模型 (chinese/english, 默认: chinese)

**示例:**
```bash
# 注册第一个说话人
python voiceprint_faiss.py register -a "/path/to/user1.wav" -n "张三" -i voiceprint.index -m voiceprint_meta.json

# 注册第二个说话人
python voiceprint_faiss.py register -a "/path/to/user2.wav" -n "李四" -i voiceprint.index -m voiceprint_meta.json
```

### 2. 声纹比对

```bash
python voiceprint_faiss.py search -a "待比对音频.wav" -i voiceprint.index -m voiceprint_meta.json
```

**参数说明:**
- `-a, --audio`: 待比对的音频文件路径
- `-i, --index`: FAISS 索引文件路径
- `-m, --meta`: 元数据文件路径
- `-t, --top`: 返回前 N 个相似结果 (默认: 5)
- `-l, --language`: 语言模型

**示例:**
```bash
# 比对音频，返回前 5 个相似结果
python voiceprint_faiss.py search -a "/path/to/test.wav" -i voiceprint.index -m voiceprint_meta.json
```

**输出示例:**
```
输入音频: /path/to/test.wav
找到 2 个相似声纹:

排名     声纹ID         相似度          来源音频                           元数据
------------------------------------------------------------------------------------------
1      e05dedd5     0.9856       user1.wav                       {'name': '张三'}
2      653ce4c5     0.7234       user2.wav                       {'name': '李四'}
```

### 3. 列出已注册声纹

```bash
python voiceprint_faiss.py list -m voiceprint_meta.json
```

**输出示例:**
```
已注册声纹数量: 2

声纹ID         来源音频                                     元数据
--------------------------------------------------------------------------------
e05dedd5     user1.wav                           {'name': '张三'}
653ce4c5     user2.wav                           {'name': '李四'}
```

## 工作原理

### 文件结构

```
wespeaker/
├── venv/                      # Python 虚拟环境
├── voiceprint_faiss.py       # 主程序
├── voiceprint.index          # FAISS 声纹向量索引 (二进制)
└── voiceprint_meta.json      # 元数据 (JSON 格式)
```

### 向量匹配机制

FAISS 索引和元数据通过**数组索引位置**匹配，而非声纹ID：

```
FAISS 索引                    meta.json
┌─────────────┐              ┌─────────────────────┐
│ 向量[0]    │ ───────────→ │ meta[0]: {id: ".."} │
│ 向量[1]    │ ───────────→ │ meta[1]: {id: ".."} │
│ 向量[2]    │ ───────────→ │ meta[2]: {id: ".."} │
└─────────────┘              └─────────────────────┘
      数组下标                      数组下标
```

- FAISS 索引只存储声纹向量
- 元数据文件存储声纹ID、音频来源、自定义信息
- 搜索时返回匹配的向量位置，再用位置索引元数据

## 注意事项

1. **删除声纹**: FAISS 不支持直接删除向量，需要重建索引
2. **索引大小**: IndexFlatIP 适合小规模数据集（几千个），大规模建议用 IVF 索引
3. **音频格式**: 推荐使用 16kHz 采样的 WAV 文件
4. **相似度阈值**: 余弦相似度 > 0.7 通常认为是同一人

## 常见问题

**Q: 提示 "Couldn't find appropriate backend"**
A: 确保已设置 `TORCHAUDIO_USE_BACKEND_DISPATCHER=1`，激活 venv 后会自动设置。

**Q: 相似度多少算同一个人？**
A: 一般余弦相似度 > 0.7 可认为是同一人，> 0.85 可信度较高。具体阈值需根据场景调整。
