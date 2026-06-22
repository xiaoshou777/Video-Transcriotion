# 小鱼视频转写 — 技术栈选型

> 版本：v1.0 | 日期：2026-06-08 | 基于 design-document.md v1.0

---

## 总览

| 层级 | 选型 | 说明 |
|------|------|------|
| 前端框架 | **React 18 + Vite** | SPA，零配置，HMR 极快 |
| UI 样式 | **Tailwind CSS** | 原子化 CSS，无命名负担 |
| 后端框架 | **FastAPI (Python 3.11+)** | 异步原生，WebSocket 一等公民 |
| 音频处理 | **ffmpeg** (子进程) | 音频重采样/转码 |
| ASR 引擎 | **DashScope (阿里云)** | 流式语音识别，en/ja |
| LLM | **DeepSeek API** | 模型由 `.env` 中 `MODEL_ID` 指定 |
| 配置 | **`.env` + Pydantic Settings** | API key、模型名、base_url 全部环境变量注入 |
| 存储 | **无持久化存储** | 会话数据存内存 `dict`，关闭即销毁 |
| 认证 | **无** | 仅用 UUID session_id 隔离不同 Tab |
| 部署 | **本地双进程** | Vite dev server + Uvicorn，Vite 代理 API 请求 |
| 测试 | **pytest + Vitest** | 后端单测 + 前端单测，E2E 手动验证 |

---

## 逐层理由

### 1. 前端框架：React 18 + Vite

**为什么不是 Next.js？** 本应用是纯客户端 SPA，无 SEO 需求、无 SSR 场景、无路由嵌套。Next.js 引入的服务器组件、路由文件系统等概念是额外复杂度，无收益。

**为什么不是 Vue？** React 生态更大，第三方组件（如音频可视化、WebSocket hooks）选择更多。团队若更熟悉 Vue 也可替换，技术栈无硬绑定。

**Vite** 对比 CRA：CRA 已停止维护，Vite 是事实标准。

### 2. UI 样式：Tailwind CSS

单页面应用，组件数 < 15 个。Tailwind 直接写在 JSX 里，省去 CSS 文件跳转和维护成本。不引入组件库（Ant Design / MUI）——组件太少，没必要为几个按钮背负整个库的体积和样式覆盖成本。

### 3. 后端框架：FastAPI

设计文档已指定 Python。FastAPI 的理由：

- **WebSocket 原生支持**：核心链路是音频流 WS 长连接，FastAPI 的 `WebSocket` 是标准 ASGI，无需额外插件
- **异步 I/O**：同时处理 WS 音频流 + HTTP 请求 + LLM API 调用，async/await 模型天然匹配
- **自动 OpenAPI 文档**：`/docs` 即调试面板
- **Pydantic 验证**：请求/响应模型声明式定义，类型安全

对比：
- **Flask + flask-socketio**：SocketIO 协议层多余（无需兼容非 WS 浏览器），异步支持弱
- **Django + Channels**：太重，ORM/模板/中间件全用不上

### 4. 音频处理：ffmpeg 子进程

浏览器输出的音频格式取决于 OS/浏览器（常见为 Opus 编码）。语音识别 API 通常要求 16kHz PCM 单声道。直接用 `subprocess` 调 ffmpeg 做重采样和转码，比 Python 库（`pydub`、`librosa`）少一层内存拷贝，且 ffmpeg 在所有部署环境均可一键安装。

```python
# 典型调用
ffmpeg -i pipe:0 -ar 16000 -ac 1 -f s16le pipe:1
```

### 5. ASR 引擎：DashScope（阿里云）

- 阿里云语音识别服务，支持英语/日语流式转写
- API Key 从 `.env` 中 `DASHSCOPE_API_KEY` 读取
- 无需自建 GPU，延迟满足 ≤ 8s 要求

备选：OpenAI Whisper API、Azure Speech（切换只需改 `.env`，代码无需改动）。

### 6. LLM：DeepSeek API（模型由 `.env` 配置）

词汇总结是单次、非流式、结构化输出任务。`deepseek-v4-pro` 完全胜任，延迟 < 5s。

**所有 LLM 参数从 `.env` 注入，代码零硬编码：**

```env
# .env
API_KEY="sk-xxx"
MODEL_ID="deepseek-v4-pro"       # 切换模型只改这里
BASE_URL="https://api.deepseek.com"
```

后端用 Pydantic Settings 加载：
```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    api_key: str
    model_id: str
    base_url: str

    class Config:
        env_file = ".env"

settings = Settings()  # 一行搞定
```

LLM 调用设计要点：
- 使用 **JSON Mode** 约束输出结构，保证词汇卡片格式
- Prompt 中明确数量由模型自主判断，不设硬上限

### 7. 存储：无持久化

设计约束为会话内数据有效，因此不需要数据库。后端用 `dict` 或 `SimpleNamespace` 按 `session_id` 存储转写文本和词汇总结，进程重启自动清空。不用 Redis——单进程场景下 `dict` 就是 Redis 的超集（功能上），引入 Redis 只增加运维成本。

### 8. 认证：无

无用户系统，仅用一个随机 UUID 作为 `session_id` 隔离不同浏览器 Tab。WebSocket 连接携带该 ID，后端校验其存在即可。

### 9. 部署：本地双进程

**个人学习工具，不需要 Docker。** 两个终端窗口即可：

```
终端 1: cd backend  && uvicorn main:app --port 8000
终端 2: cd frontend && npm run dev           # Vite :5173
```

Vite 配置文件一行代理，前端所有 `/api/*` 请求自动转发到后端：

```ts
// vite.config.ts
export default defineConfig({
  server: {
    proxy: { '/api': 'http://localhost:8000' }
  }
})
```

**请求路径：**

```
Browser ── localhost:5173 ── /api/*  ──▶ proxy ──▶ Uvicorn :8000
                            ── 其他   ──▶ Vite 静态服务
```

**为什么不做 Docker / Nginx？**
- 目标用户是个人开发者，不是运维团队
- 单用户、单会话、纯本地使用——无并发、无 SSL、无 CDN 需求
- 双进程足够简单，调试直接看终端日志
- 如需对外暴露，加一层 Nginx 反向代理即可（10 行配置，不复杂）

启动脚本 `start.sh`（可选的一键启动）：

```bash
#!/bin/bash
cd backend  && uvicorn main:app --port 8000 &
cd frontend && npm run dev &
wait
```

### 10. 测试

| 层 | 工具 | 测什么 |
|----|------|--------|
| 后端单元测试 | **pytest + httpx** | API 路由、WebSocket 消息收发、LLM prompt 模板 |
| 前端单元测试 | **Vitest + React Testing Library** | 状态机流转、组件渲染、按钮禁用逻辑 |
| E2E | **手动验证** | 完整流程：开始录制 → 暂停 → 停止 → 词汇总结 → 导出 |

不做的事：对 DashScope / DeepSeek 的外部 API 调用的集成测试——成本高且不稳定，直接在 pytest 中 mock `httpx.AsyncClient` 即可。

---

## 依赖清单（核心）

**前端 (`package.json`)：**
```
react, react-dom, tailwindcss, @tailwindcss/vite
```
不引入状态管理库——单页面、状态简单，React 内置 `useState`/`useReducer` 足够。

**后端 (`requirements.txt`)：**
```
fastapi, uvicorn[standard], httpx, pydantic, pydantic-settings, python-multipart
```
不引入 `langchain`/`llamaindex`——仅一次 LLM 调用，直接用 httpx 调 API 更轻量。

`.env` 示例（**不提交到 Git**）：
```env
API_KEY="sk-xxx"
MODEL_ID="deepseek-v4-pro"
BASE_URL="https://api.deepseek.com"
DASHSCOPE_API_KEY="sk-xxx"
```

---

## 架构约束与取舍

| 决策 | 取舍 | 理由 |
|------|------|------|
| 不做微服务 | 所有逻辑在单个 FastAPI 进程 | 功能简单、用户量小、上线速度优先 |
| 不做消息队列 | 词汇总结直接同步调用 LLM | 单次请求，延迟 < 5s，引入 Celery/Redis 是过度设计 |
| 不做 ORM | 无数据库 | 设计约束：会话内数据不持久化 |
| 不做前端路由 | 单页面 | 仅一个页面，React Router 无必要 |
| 不做 CI/CD 复杂管线 | `start.sh` 双进程启动 | MVP 阶段，本地开发即部署 |

---

> 📌 本技术栈选型基于 2026-06-08 的需求讨论。如后续新增持久化 / 用户系统 / 多语言翻译等功能，需重新评估存储和认证层。
