# 会议录音声纹识别系统 - Web项目开发文档

## 项目概述

将现有的会议录音声纹识别系统改造为以 Python 为后端的 Web 项目，采用 FastAPI 框架，前端使用原生 HTML（Python 渲染）。

## 技术栈

| 组件 | 技术选型 |
|------|----------|
| Web 框架 | FastAPI |
| 模板引擎 | Jinja2（FastAPI 内置） |
| 前端 | 原生 HTML + CSS + JavaScript |
| 用户认证 | Session-based 认证 |
| 数据存储 | JSON 文件（用户数据、声纹 metadata） |
| 向量检索 | FAISS（声纹索引） |
| 语音识别 | 火山引擎 ASR（已有） |
| 声纹识别 | wespeaker + FAISS（已有） |

## 项目结构

```
MeetingRecordSystem/
├── web_app/                      # Web 应用根目录
│   ├── main.py                   # FastAPI 主应用入口
│   ├── config.py                 # 配置管理
│   ├── routers/                  # 路由模块
│   │   ├── __init__.py
│   │   ├── auth.py               # 认证相关路由
│   │   ├── voiceprint.py         # 声纹管理路由
│   │   └── meeting.py            # 会议记录路由
│   ├── services/                 # 业务逻辑层
│   │   ├── __init__.py
│   │   ├── auth_service.py        # 认证服务
│   │   ├── voiceprint_service.py # 声纹服务
│   │   └── meeting_service.py     # 会议处理服务
│   ├── models/                   # 数据模型
│   │   ├── __init__.py
│   │   └── schemas.py             # Pydantic 模型
│   ├── templates/                # HTML 模板
│   │   ├── base.html              # 基础模板
│   │   ├── login.html             # 登录页面
│   │   ├── dashboard.html         # 主仪表盘（含侧边栏）
│   │   ├── voiceprint_list.html   # 声纹列表页面
│   │   ├── voiceprint_register.html # 声纹注册页面
│   │   ├── meeting_process.html   # 会议记录生成页面
│   │   └── meeting_list.html      # 会议历史记录页面
│   └── static/                   # 静态文件
│       ├── css/
│       └── js/
├── data/                         # 数据目录
│   ├── user/
│   │   └── users.json            # 用户数据
│   └── {company_id}/             # 各公司独立目录
│       ├── voiceprint.index      # 公司声纹索引
│       └── voiceprint_meta.json  # 公司声纹元数据
├── upload/                        # 上传文件目录
│   └── audio/                    # 音频文件上传目录
├── output/                        # 输出目录
│   └── {company_id}/             # 各公司独立目录
│       └── meetings/             # 生成的会议记录
│           ├── *.md              # Markdown 会议记录
│           └── *.json            # JSON 数据
├── src/                          # 现有业务逻辑（参考，暂保留）
│   ├── meeting_tool.py           # 参考用，实现后删除
│   ├── volcengine_asr.py         # 参考用，实现后删除
│   └── dedao_api.py              # 参考用，实现后删除
└── wespeaker/                    # 声纹模块（参考，暂保留）
    └── voiceprint_faiss.py       # 参考用，实现后删除
```

> **注意：** web_app 中的 services 层会重新实现以下功能：
> - 火山引擎 ASR 调用
> - 笔聊 API 调用
> - 声纹注册与识别（wespeaker + FAISS）
> - 会议处理流程
>
> 重写完成后，可删除 src/ 和 wespeaker/ 目录。

## 用户数据结构

### 用户 JSON 文件 (`data/user/users.json`)

```json
{
  "users": [
    {
      "username": "admin_a",
      "password": "password_a",
      "company_id": "company_a",
      "company_name": "A公司",
      "user_id": "uuid_a",
      "voiceprint_index_path": "data/company_a/voiceprint.index",
      "voiceprint_meta_path": "data/company_a/voiceprint_meta.json"
    },
    {
      "username": "admin_b",
      "password": "password_b",
      "company_id": "company_b",
      "company_name": "B公司",
      "user_id": "uuid_b",
      "voiceprint_index_path": "data/company_b/voiceprint.index",
      "voiceprint_meta_path": "data/company_b/voiceprint_meta.json"
    }
  ]
}
```

### 声纹 Metadata 结构 (`data/{company_id}/voiceprint_meta.json`)

```json
[
  {
    "id": "voiceprint_uuid",
    "audio": "zhangsan.wav",
    "meta": {
      "name": "张三",
      "description": "研发部工程师",
      "created_at": "2026-03-20T10:00:00",
      "updated_at": "2026-03-20T10:00:00"
    }
  }
]
```

## 功能模块

### 1. 用户认证模块

#### 1.1 登录页面 (`/login`)

**功能描述：**
- 显示用户名和密码输入框
- 表单提交后验证用户身份
- 登录成功跳转到仪表盘，失败显示错误信息

**数据流：**
1. 用户输入用户名、密码
2. 后端读取 `data/user/users.json`
3. 根据 username 查找用户
4. 验证密码是否匹配
5. 验证通过后，创建 session，将 `company_id` 存入 session
6. 重定向到 `/dashboard`

**API 端点：**

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/login` | 显示登录页面 |
| POST | `/login` | 处理登录请求 |

**请求/响应：**
```python
# POST /login
# Form Data:
#   username: str
#   password: str

# Success Response: 302 Redirect to /dashboard
# Failure Response: 200 with error message
```

#### 1.2 登出 (`/logout`)

**功能描述：**
- 清除 session
- 重定向到登录页面

### 2. 声纹管理模块

#### 2.1 声纹列表页面 (`/voiceprint`)

**功能描述：**
- 展示当前公司所有已注册的声纹
- 显示每条声纹的：ID、名称、描述、创建时间、更新时间
- 需要用户已登录

**数据展示：**
| 声纹ID | 声纹名称 | 描述 | 创建时间 | 更新时间 |
|--------|----------|------|----------|----------|

#### 2.2 声纹注册页面 (`/voiceprint/register`)

**功能描述：**
- 表单包含：真实姓名、个人描述、音频文件上传
- 点击注册调用后端 API 注册声纹
- **预留音频录入接口**：页面包含"录入声音"按钮，先留好接口，后续实现

**表单字段：**
| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| name | text | 是 | 真实姓名 |
| description | textarea | 是 | 个人描述 |
| audio_file | file | 是 | 音频文件（当前方式） |
| record_audio | button | - | 预留：网页录音按钮 |

**API 端点：**

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/voiceprint/register` | 显示注册页面 |
| POST | `/voiceprint/register` | 处理注册请求 |

#### 2.3 音频录入接口（预留）

**接口路径：** `POST /api/voiceprint/record`

**说明：** 后续实现网页端实时录音功能时使用，当前先预留接口。

**预期参数：**
```json
{
  "audio_data": "base64 encoded audio",
  "duration": 30
}
```

### 3. 会议记录生成模块

#### 3.1 会议处理页面 (`/meeting`)

**功能描述：**
- 输入会议文档名
- 调用现有 `meeting_tool` 逻辑处理会议
- 匹配声纹库中的声纹
- 生成带声纹标注的 MD 文档和 JSON 数据
- 提供下载按钮

**输入：**
- 会议文档名（文本输入）

**处理流程：**
1. 根据会议名调用 `dedao` 模式处理
2. 使用公司对应的声纹索引进行声纹匹配
3. 生成结果文件到 `output/meetings/`

**输出：**
- `output/{company_id}/meetings/{会议名}_result.md` - Markdown 会议记录
- `output/{company_id}/meetings/{会议名}_result.json` - JSON 数据

**API 端点：**

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/meeting` | 显示会议处理页面 |
| POST | `/meeting` | 处理会议记录 |
| GET | `/meeting/download/{filename}` | 下载生成的文件 |

#### 3.2 会议列表 (`/meeting/list`)

**功能描述：**
- 展示当前公司所有历史生成的会议记录
- 显示每条记录的：会议名称、生成时间、状态
- 支持重复下载 MD 和 JSON 文件

**数据展示：**
| 会议名称 | 生成时间 | 操作 |
|----------|----------|------|
| 企业AI学习小组活动 | 2026-03-20 10:30 | [下载MD] [下载JSON] |

**API 端点：**

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/meeting/list` | 显示会议列表页面 |
| GET | `/meeting/download/{filename}` | 下载指定的会议文件 |

## 页面布局

### 仪表盘布局 (`dashboard.html`)

```
┌─────────────────────────────────────────────────────┐
│  Logo/公司名称                          [用户名] [登出] │
├─────────────┬───────────────────────────────────────┤
│             │                                       │
│  声纹管理    │                                       │
│   ├ 声纹列表  │         主内容区域                     │
│   └ 注册声纹  │                                       │
│             │                                       │
│  ─────────  │                                       │
│             │                                       │
│  会议记录    │                                       │
│   ├ 生成标签  │                                       │
│   └ 历史记录  │                                       │
│             │                                       │
└─────────────┴───────────────────────────────────────┘
```

**默认页面：** 会议文档生成标签

## 会话管理

### Session 数据结构

```python
session = {
    "user_id": "uuid",
    "username": "admin_a",
    "company_id": "company_a",
    "company_name": "A公司",
    "voiceprint_index_path": "data/company_a/voiceprint.index",
    "voiceprint_meta_path": "data/company_a/voiceprint_meta.json"
}
```

### 中间件

- 所有 `/voiceprint/*` 和 `/meeting*` 路由需要登录
- 未登录用户访问时重定向到 `/login`

## 安全考虑

1. **密码存储：** 实际项目中应哈希存储密码（当前小项目可明文）
2. **Session 安全：** 使用安全 cookie 设置
3. **文件上传：** 限制文件类型和大小
4. **公司数据隔离：** 根据 session 中的 `company_id` 加载对应数据

## 部署说明

### 环境要求

- Python 3.9+
- ffmpeg（音频处理）
- 已有依赖：faiss-cpu, wespeaker, python-dotenv, requests

### 启动方式

```bash
# 激活虚拟环境
source venv/bin/activate

# 启动服务
uvicorn web_app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 目录权限

确保以下目录可写：
- `data/` - 声纹数据
- `upload/audio/` - 上传文件
- `output/meetings/` - 会议输出

## 待后续实现的功能

1. **网页音频录入**：点击"录入声音"按钮，录制30秒音频并上传
2. **飞书文档集成**：将生成的会议记录直接同步到飞书文档
3. **密码哈希**：生产环境应使用 bcrypt 或 argon2
4. **用户管理后台**：管理员添加/编辑/删除用户
