# AI 知识库对话项目

这是一个基于 Flask + Vue 3 的 AI 对话项目，支持用户登录、会话管理、文件上传、本地知识库检索、联网搜索和流式回答。项目后端负责认证、文件处理、向量检索与 AI 编排，前端提供对话工作台、文件列表、会话历史和用户管理界面。

## 功能特性

- 用户注册、登录、退出与修改密码
- 基于 session 的接口访问保护
- AI 流式对话响应
- 会话历史与线程管理
- 多格式文件上传与本地知识库检索
- FAISS 向量索引持久化
- Tavily 联网搜索补充信息
- Vue 3 对话工作台界面
- 前端消息安全渲染，避免 HTML 注入
- 上传文件名安全处理，避免路径穿越

## 技术栈

- 后端：Flask、Flask-SQLAlchemy、LangChain、LangGraph、FAISS
- 前端：Vue 3、Vite、Pinia、Vue Router、Axios、Lucide Icons
- 数据库：SQLite
- 向量模型：本地 BAAI embedding / reranker 模型

## 项目结构

```text
.
├── app_new.py                 # Flask 后端入口
├── models.py                  # 数据库模型
├── file_processor.py          # 文件解析与向量库写入
├── graph_builder.py           # AI 检索、路由、搜索与回答流程
├── security_utils.py          # 安全辅助函数
├── requirements.txt           # Python 依赖
├── templates/                 # Flask 页面模板
├── static/                    # Flask 静态资源与前端构建产物
├── vue_fronted/               # Vue 前端源码
├── stopword/                  # 停用词文件
├── docs/                      # 项目文档
├── test_app_security.py       # 后端接口安全测试
└── test_security_utils.py     # 安全工具测试
```

以下目录默认不上传到 GitHub：

- `BAAI/`：本地模型文件，通常体积很大
- `uploads/`：用户上传文件，可能包含隐私数据
- `faiss_index/`：本地向量索引
- `instance/`：SQLite 数据库
- `.env`：本地密钥配置
- `vue_fronted/node_modules/`：前端依赖

## 环境准备

### 1. 克隆项目

```bash
git clone https://github.com/ZenghuiZheng/Knowledge-Base-Chat-AI.git
cd chat-project
```

### 2. 创建并激活 Python 虚拟环境

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. 安装后端依赖

```powershell
pip install -r requirements.txt
```

如果启动时提示缺少额外包，请按报错补装对应依赖。文件解析和本地模型推理可能还需要 `torch`、`transformers`、`python-dotenv`、`langgraph`、`faiss-cpu`、`PyMuPDF`、`unstructured` 等依赖，具体取决于你的运行环境和上传文件类型。

### 4. 配置环境变量

复制示例配置：

```powershell
Copy-Item .env.example .env
```

然后编辑 `.env`：

```env
FLASK_SECRET_KEY="替换为一串足够长的随机密钥"
SESSION_COOKIE_SECURE="false"
SESSION_COOKIE_SAMESITE="Lax"
CORS_ORIGINS="http://localhost:5000,http://127.0.0.1:5000,http://localhost:5173,http://127.0.0.1:5173"

API_KEY="你的模型 API Key"
API_BASE_URL="你的模型 API 地址"
MODEL_PROVIDER="openai"
MODEL_NAME="你的服务商支持的模型名，例如 gpt-4o-mini、gpt-4.1-mini 或平台文档中的模型 ID"
TAVILY_API_KEY="你的 Tavily API Key"
```

### 5. 准备本地模型

项目默认读取以下本地模型目录：

```text
BAAI/bge-large-zh-v1.5
BAAI/bge-reranker-v2-m3
```

由于模型文件通常很大，未提交到 GitHub。部署时，需要自行下载并放到相同目录。

## 启动项目

### 后端完整运行

```powershell
python app_new.py
```

启动后访问：

```text
http://127.0.0.1:5000/login
```

登录后进入对话界面。

### 前端开发模式

如果需要单独开发前端：

```powershell
cd vue_fronted
npm.cmd install
npm.cmd run dev
```

前端开发地址：

```text
http://127.0.0.1:5173/
```

注意：即使直接访问前端开发地址，也需要先通过后端登录，否则前端会显示登录提示，不会进入对话工作台。

### 构建前端并同步到 Flask

```powershell
cd vue_fronted
npm.cmd run build
```

构建后需要将 `vue_fronted/dist/index.html` 和 `vue_fronted/dist/assets/` 同步到 Flask 的 `templates/index.html` 与 `static/assets/`。本项目当前已经包含同步后的构建产物。

## 测试

后端安全测试：

```powershell
python -m unittest test_security_utils.py test_app_security.py
```

前端单元测试：

```powershell
cd vue_fronted
npm.cmd run test:unit -- --run
```

前端构建：

```powershell
cd vue_fronted
npm.cmd run build
```
