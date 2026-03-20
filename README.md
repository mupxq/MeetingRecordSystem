# 会议录音声纹识别系统

会议录音 AI 分析工具，支持语音识别、人声分离和声纹识别。

## 功能特性

- **语音识别**：上传音频到火山引擎，获取带说话人标注的识别结果
- **声纹识别**：对超过 15 秒的说话人片段进行声纹识别，自动匹配已知人员
- **笔聊笔记模式**：从笔聊获取已分好说话人的会议笔记，自动进行声纹识别和人名标注
- **Markdown 输出**：生成结构化的会议记录文档

## 项目结构

```
MeetingRecordSystem/
├── src/
│   ├── meeting_tool.py      # 主入口，CLI 命令行工具
│   ├── volcengine_asr.py   # 火山引擎 ASR API 客户端
│   └── dedao_api.py        # 笔聊 API 客户端
├── docs/
│   └── 开发文档.md          # 详细开发文档
├── wespeaker/              # 声纹识别模型和索引
│   ├── voiceprint.index    # FAISS 声纹索引
│   └── voiceprint_meta.json # 声纹元数据
├── output/                 # 输出目录
└── venv/                   # Python 虚拟环境
```

## 安装

### 1. 创建虚拟环境

```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或
.\venv\Scripts\activate   # Windows
```

### 2. 安装依赖

```bash
pip install requests python-dotenv faiss-cpu wespeaker
```

### 3. 配置环境变量

复制 `.env.example` 为 `.env`，填入你的凭证：

```bash
cp .env.example .env
```

编辑 `.env` 文件：

```env
# 火山引擎配置
APP_ID=your_app_id_here
ACCESS_TOKEN=your_access_token_here

# 笔聊 API 配置
DEDAO_CLIENT_ID=your_client_id_here
DEDAO_AUTHORIZATION=your_authorization_token_here
```

## 使用方法

### 完整流程（语音识别 + 声纹识别）

```bash
python -m src.meeting_tool process -u "https://example.com/audio.mp3"
```

### 仅语音识别

```bash
python -m src.meeting_tool recognize -u "https://example.com/audio.mp3"
```

### 仅声纹识别

```bash
python -m src.meeting_tool identify -a "audio.wav" -r result.json
```

### 笔聊笔记模式

根据笔记名称自动查找并处理：

```bash
python -m src.meeting_tool dedao -n "企业AI学习小组活动"
```

或直接指定笔记 ID：

```bash
python -m src.meeting_tool dedao-note -n "1904604715219063064"
```

列出所有笔聊笔记：

```bash
python -m src.meeting_tool dedao-list
```

## 声纹库注册

在使用声纹识别功能前，需要先注册声纹：

```bash
python -m wespeaker.voiceprint_faiss register -a <音频文件> -n <姓名>
```

例如：

```bash
python -m wespeaker.voiceprint_faiss register -a xiazhe.wav -n 夏哲
```

这会在 `wespeaker/` 目录下生成：
- `voiceprint.index` - FAISS 声纹索引
- `voiceprint_meta.json` - 元数据

## 输出说明

运行完成后会在 `output/` 目录下生成：

- `{filename}_result.json` - 完整结果（JSON 格式）
- `{filename}_result.md` - 会议记录文档（Markdown 格式）

Markdown 文档按说话人分组显示内容，每段标注时间戳。

## 笔聊笔记模式说明

笔聊笔记模式是一种便捷的会议记录处理方式：

1. 笔聊的笔记已包含说话人时间标注（格式：`🟢 说话人1 [00:00:00]`）
2. 系统自动解析时间标记，切出各说话人的音频片段
3. 对超过 15 秒的片段进行声纹识别
4. 将识别出的人名替换原来的"说话人一"、"说话人二"等匿名标签
5. 生成标注了真实姓名的 Markdown 文档

## 命令行参数

### process

```
--url, -u           音频文件 URL（必需）
--output, -o        输出目录（默认: output/）
--voiceprint-index  声纹索引文件（默认: wespeaker/voiceprint.index）
--voiceprint-meta   声纹元数据文件（默认: wespeaker/voiceprint_meta.json）
```

### dedao

```
--note-name, -n     笔记名称（必需）
--output, -o        输出目录（默认: output/）
--voiceprint-index  声纹索引文件
--voiceprint-meta   声纹元数据文件
```

## 技术栈

- **火山引擎 ASR**：语音识别
- **wespeaker**：声纹识别
- **FAISS**：向量相似度检索
- **笔聊 API**：会议笔记获取
