# 小鱼视频转写 — 实施计划

> 版本：v1.0 | 日期：2026-06-08 | 基于 design-document.md v1.0 + tech-stack.md v1.0
>
> **原则：** 每一步小而具体，每一步含验证测试，严禁包含代码，只写清晰指令。

---

## 阶段一：项目脚手架（前后端分离，双进程）

### 步骤 1.1 — 初始化前端项目（Vite + React 18）

**前置条件：** Node.js 18+ 已安装，`npm` 可用。

**指令：**
1. 在项目根目录下创建 `frontend/` 目录。
2. 在 `frontend/` 内使用 Vite 官方 React 模板初始化项目（执行 `npm create vite@latest . -- --template react` 或等价命令，注意当前目录已是 `frontend/`）。
3. 安装基础依赖：`npm install`。
4. 安装 Tailwind CSS v3：`npm install -D tailwindcss postcss autoprefixer`。
5. 初始化 Tailwind 配置：`npx tailwindcss init -p`，生成 `tailwind.config.js` 和 `postcss.config.js`。
6. 编辑 `tailwind.config.js`，在 `content` 数组中添加 `"./src/**/*.{js,jsx}"` 和 `"./index.html"`。
7. 在 `frontend/src/` 下创建 `index.css`，写入 Tailwind 三指令：`@tailwind base;`、`@tailwind components;`、`@tailwind utilities;`。
8. 在入口文件（`src/main.jsx`）中导入 `index.css`。
9. 清理 Vite 模板自带的 `App.jsx` 和 `App.css` 中所有示例内容，保留一个空的 `<div>` 占位。
10. 在 `index.html` 中把 `<title>` 改为"小鱼视频转写"。

**安装前端测试依赖：**
11. 安装测试相关包：`npm install -D vitest @testing-library/react @testing-library/jest-dom jsdom`。
12. 在 `package.json` 中添加 `"test": "vitest run"` 脚本。
13. 在 `vite.config.js` 中添加 Vitest 配置：`test: { globals: true, environment: 'jsdom', setupFiles: './src/setupTests.js' }`。
14. 创建 `frontend/src/setupTests.js`，写入 `import '@testing-library/jest-dom';`。

**配置 Vite 代理：**
15. 在 Vite 配置文件中添加 `server.proxy` 配置：将所有 `/api` 开头的请求代理到 `http://localhost:8000`，WebSocket 升级请求也要代理（`ws: true`）。

**验证测试：**
- 在 `frontend/` 下执行 `npm run dev`，浏览器打开 `http://localhost:5173`，确认页面不报错、显示空白无红色错误。
- 在终端执行 `npx tailwindcss --help`，确认 Tailwind CLI 可用（说明安装正确）。
- 在浏览器 DevTools 中检查 `<title>` 标签，确认显示"小鱼视频转写"。
- 执行 `npx vitest run`，确认测试框架可正常运行（无测试文件时输出为空或提示 no test files，不报配置错误）。

---

### 步骤 1.2 — 初始化后端项目（FastAPI + Uvicorn）

**前置条件：** Python 3.11+ 已安装。

**指令：**
1. 在项目根目录下创建 `backend/` 目录。
2. 在 `backend/` 内创建 Python 虚拟环境：`python -m venv venv`。
3. 激活虚拟环境后，安装依赖：`fastapi`、`uvicorn[standard]`、`httpx`、`pydantic`、`pydantic-settings`、`python-multipart`。
4. 安装测试依赖：`pytest`、`pytest-asyncio`、`httpx`（已在步骤 3 安装，确认即可）。
5. 将安装的所有依赖及其版本冻结到 `backend/requirements.txt`（用 `pip freeze > requirements.txt`，然后手动删掉非项目直接依赖的传递依赖包，只保留上述核心包及其直接子依赖）。
6. 创建 `backend/main.py`，写入一个 FastAPI 应用实例，添加一个 `GET /api/health` 路由，返回 `{"status": "ok"}`。
7. 创建 `backend/config.py`，使用 `pydantic_settings.BaseSettings` 定义配置类，包含字段：`api_key`、`model_id`、`base_url`、`dashscope_api_key`，均从 `.env` 文件读取。配置类的 `env_file` 指向项目根目录的 `.env`（注意：运行时工作目录为 `backend/`，所以路径应写 `../.env`）。

**创建 .gitignore：**
8. 在项目根目录下创建 `.gitignore`，排除以下内容：`.env`、`venv/`、`node_modules/`、`__pycache__/`、`.idea/`、`*.pyc`、`dist/`。

**启动约束（重要）：**
9. 本项目使用内存 `dict` 存储会话，**多 worker 会导致会话无法共享**。启动 uvicorn 时禁止使用 `--workers` 参数（默认单 worker），或显式指定 `--workers 1`。文档中所有启动命令均不包含多 worker 配置。

**验证测试：**
- 在 `backend/` 下执行 `uvicorn main:app --port 8000`，在另一个终端用 `curl http://localhost:8000/api/health` 确认返回 `{"status":"ok"}`。
- 在 `backend/` 下执行 `python -c "from config import Settings; s = Settings(); print(s.model_id)"`，确认打印出 `.env` 中 `MODEL_ID` 的值（如 `deepseek-v4-pro`），验证配置加载正确。
- 浏览器访问 `http://localhost:8000/docs`，确认 Swagger UI 自动生成，能看到 `/api/health` 路由。
- 执行 `pytest --version`，确认 pytest 已安装可用。
- 检查项目根目录存在 `.gitignore`，内容包含 `.env`、`venv/`、`node_modules/`、`__pycache__/`。

---

### 步骤 1.3 — 验证前后端联通

**前置条件：** 步骤 1.1 和 1.2 均已完成且验证通过。

**指令：**
1. 同时启动后端（`:8000`）和前端（`:5173`）。
2. 在前端 `App.jsx` 中用 `fetch('/api/health')` 发送请求，将响应状态码显示在页面上。
3. 打开浏览器 `http://localhost:5173`，确认页面显示 HTTP 200（说明 Vite 代理正常工作）。

**验证测试：**
- 页面显示 `200` 或 `ok` → 前后端联通成功。
- 打开浏览器 DevTools Network 面板，确认 `/api/health` 请求的 Remote Address 指向 `localhost:8000`（即代理生效，而非 Vite 自身响应）。

---

## 阶段二：后端核心 — 会话管理与 REST API

### 步骤 2.1 — 实现会话数据模型与会话存储

**前置条件：** 步骤 1.2 已完成。

**指令：**
1. 在 `backend/` 下创建 `models.py`，用 **Pydantic BaseModel** 定义以下数据结构（纯数据类，不含业务逻辑）：
   - `TranscriptionSegment`：字段 `id`（str）、`start_time`（str，格式 HH:MM:SS.mmm）、`end_time`（str）、`text`（str）、`language`（str）。
   - `VocabularyCard`：字段 `word`（str）、`translation`（str）、`example`（str）、`reading`（Optional[str]，仅日语时有值）。
   - `VocabularySummary`：字段 `cards`（list[VocabularyCard]）、`generated_at`（str，ISO 时间戳）。
   - `SessionState`：字段 `session_id`（str）、`language`（str，仅 "en" 或 "ja"）、`status`（str，枚举：IDLE/RECORDING/PAUSED/SUMMARIZING/DONE）、`segments`（list[TranscriptionSegment]）、`summary`（Optional[VocabularySummary]）、`created_at`（str）、`recording_start_time`（Optional[float]，Unix 时间戳）、`total_recorded_seconds`（float，已录制的实际时长，不含暂停间隔）、`last_resume_time`（Optional[float]）。
2. 在 `backend/` 下创建 `session_store.py`，实现一个线程安全的会话存储类，内部使用 `dict[str, SessionState]` 存储，提供以下方法：
   - `create(language: str) -> SessionState`：生成 UUID 作为 session_id，初始化 SessionState 并存入 dict，返回该 SessionState。
   - `get(session_id: str) -> SessionState | None`：按 ID 获取。
   - `update(session_id: str, **kwargs)`：更新指定会话的字段，session_id 不存在时抛出 KeyError。
   - `delete(session_id: str)`：删除会话。
3. 该存储类在模块级别实例化为单例，供路由直接导入使用。

**验证测试：**
- 编写一个 pytest 测试文件 `backend/test_session_store.py`：
  - 测试 `create("en")` 返回的 SessionState 的 language 为 "en"、status 为 "IDLE"、session_id 为合法 UUID 格式。
  - 测试 `get()` 对存在和不存在的 ID 分别返回正确结果和 None。
  - 测试 `update()` 能正确修改字段，对不存在的 ID 抛出 KeyError。
  - 测试 `delete()` 能移除会话。
- 终端执行 `pytest backend/test_session_store.py -v`，全部通过。

---

### 步骤 2.2 — 实现 REST API 路由（创建会话、停止、获取总结、导出）

**前置条件：** 步骤 2.1 已完成。

**指令：**
1. 在 `backend/` 下创建 `routers/session.py`，使用 FastAPI 的 `APIRouter` 定义以下路由：

   **`POST /api/session`**
   - 请求体 JSON：`{"language": "en"}` 或 `{"language": "ja"}`。
   - 校验 language 必须为 "en" 或 "ja"，否则返回 422。
   - 调用 session_store 创建会话，返回 SessionState（JSON，status_code=201）。

   **`POST /api/session/{session_id}/stop`**
   - 校验 session_id 存在，否则返回 404。
   - 将 session 状态改为 SUMMARIZING。
   - 以**后台任务**方式启动词汇总结生成（本步骤先留桩：只把状态改为 SUMMARIZING，暂不调用 LLM）。
   - 返回 `{"status": "SUMMARIZING"}`。

   **`GET /api/session/{session_id}/summary`**
   - 校验 session_id 存在，否则返回 404。
   - 如果 status 为 SUMMARIZING 且 summary 为 None → 返回 `{"status": "generating"}`。
   - 如果 summary 已存在 → 返回 `{"status": "done", "summary": {...}}`。

   **`GET /api/session/{session_id}/export`**
   - 校验 session_id 存在且 status 为 DONE，否则返回 400。
   - 返回 `PlainTextResponse`，内容按 design-document.md §2.2 F7 格式组织（头部信息 + 逐条转写文本带时间戳 + 词汇总结区），Content-Type 为 `text/plain; charset=utf-8`，Content-Disposition 设置为 `attachment; filename="transcript_<session_id前8位>.txt"`。

2. 在 `backend/main.py` 中注册此 router（prefix="/api"）。

**验证测试：**
- 编写 `backend/test_session_api.py`，使用 `httpx.AsyncClient` + `pytest-asyncio`（或 FastAPI 的 `TestClient`）：
  - `test_create_session_en`：POST `/api/session` with `{"language":"en"}` → 201，返回体中 status 为 "IDLE"，language 为 "en"。
  - `test_create_session_invalid_language`：POST with `{"language":"zh"}` → 422。
  - `test_stop_nonexistent_session`：POST `/api/session/not-exist/stop` → 404。
  - `test_stop_existing_session`：先创建会话，再停止 → 200，status 变为 "SUMMARIZING"。
  - `test_get_summary_generating`：停止后立即 GET summary → `{"status":"generating"}`。
  - `test_export_before_done`：在 DONE 之前 GET export → 400。
  - `test_export_after_done`：手动设置 session status 为 DONE 并填入 summary → GET export 返回 200，Content-Type 含 `text/plain`，Content-Disposition 含 `attachment`。
- 终端执行 `pytest backend/test_session_api.py -v`，全部通过。

---

### 步骤 2.3 — 实现 ffmpeg 音频处理模块

**前置条件：** 步骤 1.2 已完成，系统已安装 `ffmpeg`（终端可执行 `ffmpeg -version`）。

**指令：**
1. 在 `backend/` 下创建 `audio_processor.py`，提供一个异步函数，接受原始音频字节流（bytes）作为输入，调用 ffmpeg 子进程将音频转换为 **16kHz、单声道、16-bit PCM 小端序（s16le）** 格式，返回转换后的 bytes。
2. ffmpeg 参数设计：从 stdin（pipe:0）读取，输出到 stdout（pipe:1），指定采样率 `-ar 16000`、声道数 `-ac 1`、格式 `-f s16le`。
3. 使用 `asyncio.create_subprocess_exec` 启动 ffmpeg，通过 stdin/stdout 管道交互，避免临时文件落盘。
4. 设置合理的超时（如 5 秒），超时后终止子进程并抛出异常。
5. 处理 ffmpeg 的 stderr 输出：仅在返回码非零时收集 stderr 并抛出包含错误信息的异常。

**验证测试：**
- 编写 `backend/test_audio_processor.py`：
  - 生成一段 1 秒的 44100Hz 双声道正弦波假音频数据（在测试中用 `subprocess.run` 调用 ffmpeg 生成，或手写一个极小的有效音频文件读取为 bytes）。
  - 调用音频处理函数，验证返回的 bytes 非空。
  - 验证返回的 bytes 长度等于 `16000 * 1 * 2` 字节左右（16kHz * 1秒 * 2字节/sample），允许小幅偏差。
  - 传入空 bytes → 确认抛出异常（而非静默返回空）。
- 终端执行 `pytest backend/test_audio_processor.py -v`，全部通过。

---

## 阶段三：后端核心 — WebSocket 与 ASR 集成

### 步骤 3.1 — 实现 WebSocket 端点（含状态机与时间戳逻辑）

**前置条件：** 步骤 2.1 已完成。

**指令：**
1. 在 `backend/routers/` 下创建 `websocket.py`，实现 FastAPI WebSocket 端点 `ws://host/ws/transcribe/{session_id}`。

2. **连接建立阶段：**
   - 接受 WebSocket 连接。
   - 校验 `session_id` 对应的会话存在且 status 为 IDLE，否则发送错误 JSON 消息并关闭连接（状态码 1008）。
   - 将会话 status 更新为 RECORDING，记录 `recording_start_time` 为当前 Unix 时间戳（`time.time()`），`total_recorded_seconds` 初始化为 0，`last_resume_time` 设为当前时间戳。

3. **消息处理循环：**
   - 持续接收 JSON 文本消息。
   - 消息类型分派：
     - `{"type": "audio", "data": "<base64>"}`：将 base64 解码后的音频数据送入转写处理（本步骤先打印日志占位，步骤 3.2 接入 DashScope）。
     - `{"type": "control", "action": "pause"}`：仅在 status 为 RECORDING 时有效 → 将 status 改为 PAUSED，计算本次录制段的时长（`time.time() - last_resume_time`）累加到 `total_recorded_seconds`。
     - `{"type": "control", "action": "resume"}`：仅在 status 为 PAUSED 时有效 → 将 status 改为 RECORDING，将 `last_resume_time` 设为当前时间戳。
     - 未知消息类型 → 忽略并记录警告日志。

4. **断开处理：**
   - WebSocket 断开时（正常或异常），若 status 为 RECORDING 或 PAUSED，不做自动停止（由客户端显式调用 `/api/session/{id}/stop` 来结束）。
   - 若 status 为 RECORDING，更新 `total_recorded_seconds`（与暂停逻辑相同）。

5. **向客户端推送消息的方法：**
   - 提供一个辅助函数 `push_transcription(ws, segment: TranscriptionSegment)`，将转写结果序列化为设计文档 §3.3 中约定的 JSON 格式后通过 WebSocket 发送。
   - 本步骤仅测试该辅助函数能被正确调用（即在消息循环中收到 audio 消息时调用它发送一条假的占位转写结果）。

6. **时间戳生成规则：**
   - 每条转写片段的 `startTime` 和 `endTime` 基于 `total_recorded_seconds` 计算（暂停期间不增长）。
   - 格式统一为 `HH:MM:SS.mmm`。

**验证测试：**
- 编写 `backend/test_websocket.py`，使用 `httpx.AsyncClient` 或 FastAPI `TestClient` 的 WebSocket 支持：
  - `test_connect_valid_session`：先创建会话，再连接 WebSocket → 连接成功，收到第一条消息（如果有欢迎消息）或无错误关闭。
  - `test_connect_invalid_session`：用不存在的 session_id 连接 → 连接被关闭（非 1000 状态码）。
  - `test_pause_resume_control`：连接后发送 pause 控制消息 → 通过 REST API GET session 确认 status 变为 PAUSED。再发送 resume → status 变回 RECORDING。
  - `test_receive_transcription_placeholder`：发送一条 audio 消息 → 确认收到一条 type 为 "transcription" 的推送消息，其 segment.text 非空（占位文本）。
  - `test_total_recorded_seconds_skips_pause`：发送 audio 消息 → pause → sleep 0.5s → resume → 检查 `total_recorded_seconds` 增长量小于实际经过时间（说明暂停期间不计时）。
- 终端执行 `pytest backend/test_websocket.py -v`，全部通过。

---

### 步骤 3.2 — 集成 DashScope 实时语音识别

**前置条件：** 步骤 2.3（音频处理）、步骤 3.1（WebSocket 端点）已完成。`.env` 中 `DASHSCOPE_API_KEY` 已配置。

**指令：**
1. 在 `backend/` 下创建 `asr_client.py`，封装 DashScope 语音识别服务的调用。
2. DashScope 实时语音识别采用 **WebSocket 双向流** 协议：
   - 服务端地址：DashScope 提供的 WebSocket 端点（具体 URL 查阅 DashScope 官方文档"实时语音识别"章节）。
   - 鉴权方式：在 WebSocket 连接 URL 的 query string 中携带 API Key（或通过 Header 传递，取决于 DashScope 最新文档）。
   - 音频数据格式：**PCM 16kHz 单声道 s16le 裸流**（无需 Opus 等编码封装，直接发送 PCM 字节）。
   - 识别结果：DashScope 通过同一 WebSocket 连接推送 JSON 消息，包含中间临时结果和最终结果。
3. 实现一个异步上下文管理器类 `DashScopeASRClient`：
   - `__aenter__`：建立与 DashScope 的 WebSocket 连接，发送握手/初始化消息（指定语言模型，根据 `language` 参数选择 en 或 ja 对应的模型标识符）。
   - `send_audio(bytes)`：发送 PCM 16kHz s16le 裸流音频数据（已通过步骤 2.3 的 ffmpeg 处理）。
   - `receive()`：异步迭代器或协程，返回识别结果文本。**只取最终结果（`isFinal: true` 的消息），忽略中间临时结果。**
   - `__aexit__`：发送结束信号，关闭与 DashScope 的连接。
4. 在 `backend/config.py` 中确认 `dashscope_api_key` 字段存在且能从 `.env` 加载。
5. 将步骤 3.1 WebSocket 端点中的"打印日志占位"替换为实际调用 `DashScopeASRClient`。
6. 注意：DashScope 连接的生命周期应与前端 WebSocket 连接绑定——前端断开时，DashScope 连接也需关闭。

**验证测试：**
- 编写 `backend/test_asr_client.py`（**仅 mock 测试，不做真实 API 调用**）：
  - 使用 `pytest-asyncio` + `unittest.mock` 或 `pytest-mock` mock `httpx.AsyncClient` 或底层 WebSocket 连接。
  - `test_asr_client_initializes_with_language_en`：验证初始化消息中语言参数为英语对应的模型标识符。
  - `test_asr_client_initializes_with_language_ja`：同上，日语。
  - `test_send_audio_encodes_correctly`：验证发送的音频数据格式与 DashScope 要求的格式匹配。
  - `test_receive_returns_final_transcript`：mock DashScope 返回一条包含最终识别结果的 JSON，验证 `receive()` 正确解析出文本。
  - `test_connection_closed_on_exit`：验证 `__aexit__` 时关闭底层连接。
- 终端执行 `pytest backend/test_asr_client.py -v`，全部通过。

---

### 步骤 3.3 — WebSocket 端点集成测试（端到端 mock）

**前置条件：** 步骤 3.2 已完成。

**指令：**
1. 编写 `backend/test_websocket_integration.py`，将步骤 3.1 的 WebSocket 端点、步骤 2.3 的音频处理、步骤 3.2 的 DashScope 客户端串联测试。
2. mock DashScope 的 WebSocket 连接（同步骤 3.2 的 mock 策略），注入预设的识别结果。
3. 具体测试用例：
   - `test_full_audio_flow`：创建会话 → 建立 WS → 发送 3 条 audio 消息 → 验证收到 3 条 transcription 推送（mock DashScope 对应返回 3 条识别结果）。
   - `test_pause_stops_transcription_push`：发送 audio 消息 → pause → 再发 audio → 验证 pause 后不再收到新的 transcription 推送（因为暂停期间音频不应被处理）。
   - `test_resume_continues_transcription`：pause → resume → 发 audio → 验证 resume 后又收到 transcription。
   - `test_audio_processing_pipeline`：验证 mock 的 ffmpeg 被调用（即音频处理管道被执行），且传入 DashScope 的数据是经过 ffmpeg 转换后的格式。
- 终端执行 `pytest backend/test_websocket_integration.py -v`，全部通过。

---

## 阶段四：后端核心 — LLM 词汇总结生成

### 步骤 4.1 — 实现 DeepSeek LLM 调用客户端

**前置条件：** 步骤 1.2（配置系统）已完成。`.env` 中 DeepSeek 相关配置已就位。

**指令：**
1. 在 `backend/` 下创建 `llm_client.py`，提供一个异步函数，接受全量转写文本（str）和语言标识（"en"|"ja"）作为输入，返回 `VocabularySummary`（步骤 2.1 中定义的 Pydantic 模型）。
2. 使用 `httpx.AsyncClient` 向 DeepSeek API（`BASE_URL` + `/v1/chat/completions` 或匹配的 chat completions 端点）发送 POST 请求。
3. 请求中携带：
   - Authorization Header（`Bearer {API_KEY}`）。
   - `model` 参数从 `Settings().model_id` 读取。
   - `messages`：system prompt + user prompt。system prompt 需明确：
     - 角色：语言学习助手。
     - 任务：从转写文本中提取重要词汇。
     - 输出格式：严格的 JSON 数组，每个元素包含 word/translation/example/+ reading（日语）。
     - 重要词汇标准：由模型根据出现频率、语义重要性、学习价值自主判断，不设数量上限或下限。
     - 例句来源：该词汇在原文本中**第一次出现**的完整句子。
   - `response_format: {"type": "json_object"}` 或等效的 JSON Mode 参数（依据 DeepSeek API 文档）。
4. 解析响应中的 JSON，转换为 `VocabularySummary` 实例（`cards` 列表），附加当前时间戳。
5. 错误处理：
   - 传入空字符串或仅含空白字符的文本 → 直接抛出异常（不等 API 调用），异常信息为"无转写内容，无法生成词汇总结"。
   - API 调用超时（设 30 秒超时）→ 重试 1 次，仍失败则抛出异常，异常信息包含中文提示"词汇总结生成失败，请稍后重试"。
   - 响应 JSON 解析失败 → 抛出异常，附带原始响应摘要。
   - API 返回非 200 → 根据状态码抛出不同异常（4xx 为配置错误，5xx 为服务端错误）。
6. 在 `backend/config.py` 中确认所有 LLM 配置字段（`api_key`、`model_id`、`base_url`）均可从 `.env` 加载。

**验证测试：**
- 编写 `backend/test_llm_client.py`，使用 `pytest-mock` 或 `respx` mock HTTP 请求：
  - `test_llm_client_en`：mock DeepSeek 返回一段包含英语词汇的 JSON 响应，验证返回的 `VocabularySummary.cards` 列表长度 > 0，每个 card 包含 word/translation/example，不含 reading。
  - `test_llm_client_ja`：mock 日语响应，验证每个 card 包含 reading 字段且非空。
  - `test_llm_client_empty_transcript`：传入空字符串 → 验证抛出异常，异常信息包含"无转写内容，无法生成词汇总结"。
  - `test_llm_client_timeout_retry`：mock 第一次调用超时、第二次成功 → 验证最终返回正确结果。
  - `test_llm_client_api_error`：mock 返回 500 → 验证抛出异常。
  - `test_llm_client_config_from_env`：验证 `Settings().model_id` 的值等于 `.env` 中 `MODEL_ID`。
- 终端执行 `pytest backend/test_llm_client.py -v`，全部通过。

---

### 步骤 4.2 — 实现词汇总结生成的后台任务

**前置条件：** 步骤 4.1 已完成。

**指令：**
1. 在 `backend/` 下创建 `summary_generator.py`，实现一个异步函数，作为步骤 2.2 中 `/api/session/{session_id}/stop` 路由的后台任务。
2. 该函数流程：
   - 接收 `session_id` 参数。
   - 从 session_store 获取会话。
   - 将所有 `segments` 中的 text 按时间顺序拼接为一个全量文本字符串。
   - 调用步骤 4.1 的 LLM 客户端，传入全量文本和会话的 `language`。
   - 将返回的 `VocabularySummary` 存入会话的 `summary` 字段。
   - 将会话 status 更新为 DONE。
   - 若 LLM 调用失败 → 将 status 改为 DONE，但 summary 设为包含错误提示的特殊值（如 `cards` 为空 + 一个 error 标记）。
3. 修改步骤 2.2 中 `/api/session/{session_id}/stop` 路由，将后台任务从"留桩"替换为实际调用此函数。使用 FastAPI 的 `BackgroundTasks` 机制。
4. 性能要求：整个 LLM 调用 + 解析不超过 30 秒（已在步骤 4.1 设置超时），预期 < 5 秒。

**验证测试：**
- 编写 `backend/test_summary_generator.py`：
  - mock LLM 客户端，mock session_store。
  - `test_generator_updates_session_to_done`：传入一个有 3 条 segments 的会话，调用后台任务 → 验证 session.status 变为 DONE，session.summary 非 None。
  - `test_generator_concatenates_all_segments`：验证传给 LLM 客户端的文本包含所有 segments 的 text 内容（通过 mock 的参数断言）。
  - `test_generator_handles_llm_failure`：mock LLM 客户端抛出异常 → 验证 session.status 仍为 DONE，summary 包含错误标记。
  - `test_generator_output_structure`：验证返回的 summary 中每个 card 包含所有必需字段。
- 终端执行 `pytest backend/test_summary_generator.py -v`，全部通过。

---

## 阶段五：前端 — 基础 UI 与状态机

### 步骤 5.1 — 实现浏览器兼容性检测组件

**前置条件：** 步骤 1.1 已完成。

**指令：**
1. 在 `frontend/src/` 下创建 `components/BrowserCheck.jsx`。
2. 该组件在挂载时进行**纯特性检测**（不解析 User-Agent 字符串）：
   - 检查 `navigator.mediaDevices` 是否存在。
   - 检查 `navigator.mediaDevices.getDisplayMedia` 是否为函数。
   - 无需检查浏览器品牌或版本号。注意：此检测无法预先判断系统音频是否可用（如 Firefox 支持 getDisplayMedia 但不支持系统音频捕获），系统音频的实际可用性将在用户点击"开始录制"时通过步骤 6.1 的音频轨道检测来验证和提示。
3. 不兼容时（API 不存在），渲染一个居中的提示卡片，显示中文文案："当前浏览器不支持屏幕分享功能，请使用 Chrome 或 Edge 浏览器"。
4. 兼容时，渲染 `children`（即正常应用内容）。
5. 在 `App.jsx` 中用 `<BrowserCheck>` 包裹应用主内容。

**验证测试：**
- 编写 `frontend/src/components/BrowserCheck.test.jsx`（使用 Vitest + React Testing Library）：
  - `test_renders_children_when_compatible`：mock `navigator.mediaDevices.getDisplayMedia` 为存在的函数 → 渲染 children 内容。
  - `test_shows_warning_when_getDisplayMedia_missing`：mock `navigator.mediaDevices` 不存在 → 渲染不兼容提示文案。
  - `test_shows_warning_when_getDisplayMedia_not_function`：mock `navigator.mediaDevices` 存在但 `getDisplayMedia` 为 undefined → 渲染不兼容提示文案。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

### 步骤 5.2 — 实现全局状态管理（状态机 Hook）

**前置条件：** 步骤 2.1（后端 SessionState 模型已定义，前端需与之对齐）。

**指令：**
1. 在 `frontend/src/` 下创建 `hooks/useSession.js`，实现自定义 React Hook，管理以下状态：
   - `sessionId`（str|null）：后端返回的 session UUID。
   - `status`（str）：枚举 IDLE / RECORDING / PAUSED / SUMMARIZING / DONE。
   - `language`（str）："en" | "ja"，默认 "en"。
   - `segments`（Array）：转写片段列表，每项含 id、startTime、endTime、text、language。
   - `summary`（Object|null）：词汇总结数据。
   - `error`（str|null）：全局错误信息。
2. 提供以下操作方法（不在此步骤中实现具体逻辑，仅定义函数签名和基本的状态转换校验）：
   - `createSession()`：调用 `POST /api/session` → 设置 sessionId 和 status="IDLE"。
   - `setLanguage(lang)`：仅在 status==="IDLE" 时可切换。
   - `startRecording()`：设置 status="RECORDING"（具体逻辑在步骤 6.1 实现）。
   - `pauseRecording()`：设置 status="PAUSED"。
   - `resumeRecording()`：设置 status="RECORDING"。
   - `stopRecording()`：调用 `POST /api/session/{id}/stop` → 设置 status="SUMMARIZING"。
   - `pollSummary()`：轮询 `GET /api/session/{id}/summary` → 当返回 done 时设置 summary 和 status="DONE"。
   - `editSegment(id, newText)`：更新本地 segments 中指定项的 text。
   - `deleteSegment(id)`：从本地 segments 中移除指定项。
3. 状态转换校验规则（必须严格执行）：
   - IDLE → RECORDING（仅通过 startRecording）。
   - RECORDING → PAUSED（仅通过 pauseRecording）。
   - PAUSED → RECORDING（仅通过 resumeRecording）。
   - RECORDING/PAUSED → SUMMARIZING（仅通过 stopRecording）。
   - SUMMARIZING → DONE（仅通过 pollSummary 检测到完成）。
   - 其他任何转换均为非法，打印 console.warn 并忽略。

**验证测试：**
- 编写 `frontend/src/hooks/useSession.test.js`（使用 `@testing-library/react` 的 `renderHook` + `act`，mock fetch）：
  - `test_initial_state`：初始 status 为 IDLE，language 为 "en"。
  - `test_set_language_only_in_idle`：在 IDLE 时可切换语言；手动设置 status 为 RECORDING 后切换语言无效，language 保持不变。
  - `test_create_session`：mock `/api/session` 返回 201 + session 数据 → 调用 createSession → sessionId 被设置。
  - `test_state_transition_idle_to_recording`：createSession → startRecording → status 变为 RECORDING。
  - `test_state_transition_recording_to_paused`：RECORDING → pauseRecording → PAUSED。
  - `test_state_transition_paused_to_recording`：PAUSED → resumeRecording → RECORDING。
  - `test_state_transition_recording_to_summarizing`：RECORDING → stopRecording → SUMMARIZING（mock stop API 返回 200）。
  - `test_invalid_transition_ignored`：IDLE → pauseRecording → status 仍为 IDLE（打印 warn）。
  - `test_poll_summary_updates_to_done`：mock summary API 先返回 generating 再返回 done → 多次轮询后 status 变为 DONE，summary 被填充。
  - `test_edit_segment`：手动设置 segments → editSegment → text 被更新。
  - `test_delete_segment`：手动设置 segments → deleteSegment → 该项被移除。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

### 步骤 5.3 — 搭建页面主布局（左右两栏）

**前置条件：** 步骤 5.1 已完成。

**指令：**
1. 在 `frontend/src/App.jsx` 中实现左右两栏布局（使用 Tailwind CSS 的 Flex/Grid）：
   - 左侧栏：宽度固定最小 360px（`min-w-[360px]`），占约 40% 宽度，包含屏幕预览区（上）和控制按钮（下）。
   - 右侧栏：自适应填充剩余宽度（`flex-1`），包含实时转写区（上）和词汇总结区（下）。
2. 顶部通栏：应用标题 "🐟 小鱼视频转写" + 语言选择器（右侧）。
   - 语言选择器使用两个按钮（英语 / 日语）或下拉选择，当前选中项高亮。录制中（status 非 IDLE）时禁用。
3. 左侧预览区：一个固定宽高比的灰色占位框（16:9），IDLE 状态显示"点击开始录制以预览"，RECORDING/PAUSED 状态显示屏幕捕捉画面（本步骤先用灰色背景 + 状态文字占位，画面实现在步骤 6.1）。
4. 左侧控制按钮：三个按钮横向排列——"▶ 开始"、"⏸ 暂停"、"⏹ 停止"，根据当前 status 按设计文档 §4.2 状态表启用/禁用。
5. 右侧转写区：滚动列表区域，每条转写显示时间戳 + 文本，status 为 IDLE 时显示"等待开始录制…"。
6. 右侧词汇总结区：status 为 DONE 时显示词汇卡片列表；SUMMARIZING 时显示骨架屏动画（灰色条脉动）。
7. 底部导出按钮：仅在 DONE 状态可用，点击触发 TXT 下载。
8. 所有中文 UI 文案直接硬编码，不引入 i18n。

**验证测试：**
- 编写 `frontend/src/App.test.jsx`：
  - `test_layout_has_two_columns`：渲染 App，验证存在左右两栏布局元素。
  - `test_title_displayed`：页面标题"小鱼视频转写"可见。
  - `test_language_selector_present`：语言选择器可见，默认选中"英语"。
  - `test_language_selector_disabled_during_recording`：设置 status=RECORDING → 语言选择器 disabled。
  - `test_start_button_enabled_in_idle`：status=IDLE → 开始按钮可点击，暂停和停止按钮禁用。
  - `test_all_buttons_enabled_in_recording`：status=RECORDING → 三个按钮均可点击。
  - `test_pause_becomes_resume_in_paused`：status=PAUSED → 暂停按钮文案变为"继续"，开始按钮禁用。
  - `test_buttons_disabled_in_summarizing`：status=SUMMARIZING → 所有按钮禁用。
  - `test_skeleton_shown_during_summarizing`：status=SUMMARIZING → 词汇总结区显示骨架屏动画元素。
  - `test_export_button_enabled_only_in_done`：仅在 status=DONE 时导出按钮可点击。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

### 步骤 5.4 — 实现词汇卡片组件

**前置条件：** 步骤 5.3 已完成。

**指令：**
1. 在 `frontend/src/components/` 下创建 `VocabularyCard.jsx`，接受单个词汇卡片的 props：word、translation、example、reading（可选）。
2. 渲染一个卡片样式的容器（Tailwind：圆角、边框、内边距、阴影）。
3. 卡片内容：
   - 原词（word）显示在顶部，字号较大加粗。若 reading 存在，在其下方用更小字号灰色显示假名（如 `べんきょう`）。
   - 翻译（translation）显示在原词下方，用次要颜色。
   - 例句（example）显示在翻译下方，用斜体 + 引号包裹，前面加 "📖" 图标。
4. 支持点击展开/收起：默认显示原词 + 翻译，例句默认隐藏；点击卡片后展开显示例句。使用本地 state 控制展开状态。

**验证测试：**
- 编写 `frontend/src/components/VocabularyCard.test.jsx`：
  - `test_renders_word_and_translation`：传入 props → word 和 translation 可见。
  - `test_renders_reading_when_provided`：传入 reading → 假名可见。
  - `test_does_not_render_reading_when_not_provided`：不传 reading → 无假名元素。
  - `test_example_hidden_by_default`：初始渲染 → 例句不可见。
  - `test_example_shown_on_click`：点击卡片 → 例句出现。再次点击 → 例句隐藏。
  - `test_example_has_quote_formatting`：例句展开后包含引号样式。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

### 步骤 5.5 — 实现转写文本编辑组件

**前置条件：** 步骤 5.3 已完成。

**指令：**
1. 在 `frontend/src/components/` 下创建 `TranscriptionItem.jsx`，接受单条转写片段的 props：segment（含 id、startTime、endTime、text）、onEdit、onDelete、editable（bool，仅在 DONE 状态为 true）。
2. 渲染：
   - 时间戳标签：`[startTime]`，等宽字体，灰色小字。
   - 文本内容：
     - 默认模式：纯文本展示。
     - 编辑模式：`<input>` 或 `<textarea>` 内联编辑，初始值为原 text。按 Enter 或点击 ✓ 确认修改并退出编辑，按 Esc 取消编辑并恢复原文本。
   - 操作图标：
     - ✏️ 编辑按钮：仅在 editable 为 true 时显示，点击进入编辑模式。
     - 🗑 删除按钮：仅在 editable 为 true 时显示，点击触发 onDelete(id)。
3. 确认编辑时调用 `onEdit(id, newText)`。
4. 编辑模式下自动聚焦输入框，光标移到文本末尾。

**验证测试：**
- 编写 `frontend/src/components/TranscriptionItem.test.jsx`：
  - `test_renders_timestamp_and_text`：传入 segment → 时间戳和文本均可见。
  - `test_edit_icon_not_shown_when_not_editable`：editable=false → ✏️ 图标不可见。
  - `test_edit_icon_shown_when_editable`：editable=true → ✏️ 图标可见，🗑 图标可见。
  - `test_click_edit_enters_edit_mode`：点击 ✏️ → 文本变为输入框，初始值等于原 text。
  - `test_confirm_edit_calls_onEdit`：进入编辑模式 → 修改文本 → 按 Enter → onEdit 被调用，参数正确。
  - `test_cancel_edit_restores_text`：进入编辑模式 → 修改文本 → 按 Esc → 输入框消失，显示原文本，onEdit 未被调用。
  - `test_delete_calls_onDelete`：点击 🗑 → onDelete 被调用，参数为 segment.id。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

## 阶段六：前端 — 屏幕采集与 WebSocket 连接

### 步骤 6.1 — 实现屏幕采集 Hook

**前置条件：** 步骤 5.2（useSession）已完成。

**指令：**
1. 在 `frontend/src/hooks/` 下创建 `useScreenCapture.js`，实现自定义 Hook。
2. Hook 功能：
   - `startCapture()`：调用 `navigator.mediaDevices.getDisplayMedia({ video: true, audio: true })`，弹出浏览器屏幕选择器。用户选择后返回 `MediaStream`。
   - 如果用户取消选择（抛出 `AbortError`），返回 null，不做任何处理。
   - 如果浏览器不支持（抛出 `NotSupportedError` 或其他错误），设置 error 状态。
   - 从 `MediaStream` 中提取音频轨道（`getAudioTracks()`），检查是否有音频轨道。如果没有音频轨道，设置 warning 提示"未检测到系统音频，请确认勾选了'分享系统音频'"。
   - 提供 `stopCapture()`：停止所有轨道（`track.stop()`）。
   - 提供 `mediaStream` 状态：当前活动的 MediaStream，供视频预览使用。
3. 在预览区使用 `<video>` 元素，将 `mediaStream` 设为 `srcObject`，自动播放（muted 防止回声）、不显示控制条。

**验证测试：**
- 编写 `frontend/src/hooks/useScreenCapture.test.js`：
  - `test_startCapture_gets_display_media`：mock `getDisplayMedia` 返回 mock stream → startCapture → getDisplayMedia 被调用，参数包含 `{video: true, audio: true}`。
  - `test_startCapture_sets_media_stream`：mock 成功 → mediaStream 被设置。
  - `test_startCapture_handles_abort_error`：mock `getDisplayMedia` 抛出 `DOMException(name: "AbortError")` → 返回 null，无异常抛出。
  - `test_startCapture_handles_not_supported_error`：mock 抛出 `DOMException(name: "NotSupportedError")` → error 状态被设置。
  - `test_stopCapture_stops_all_tracks`：mock track.stop → stopCapture → 每个 track 的 stop 被调用。
  - `test_no_audio_track_warning`：mock stream 的 `getAudioTracks()` 返回空数组 → warning 状态被设置。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

### 步骤 6.2 — 实现 WebSocket 客户端 Hook

**前置条件：** 步骤 5.2 已完成。

**指令：**
1. 在 `frontend/src/hooks/` 下创建 `useWebSocket.js`，实现自定义 Hook，管理后端 WebSocket 连接。
2. Hook 接收参数：`sessionId`（str|null）、`status`（用于判断何时建立/断开连接）。
3. 连接管理：
   - 当 `status` 变为 RECORDING 且 `sessionId` 存在时，建立 WebSocket 连接到 `ws://localhost:5173/ws/transcribe/{sessionId}`（Vite 代理会自动转发到后端 `:8000`）。
   - 当 `status` 变为 STOPPED/IDLE/DONE 时，关闭 WebSocket 连接。
   - 断线重连：关闭时若 status 仍为 RECORDING 或 PAUSED，自动重连，最多 3 次，间隔 2 秒。3 次失败后设置 error。
4. 消息收发：
   - 提供 `sendAudio(audioChunk: ArrayBuffer)`：将音频数据编码为 base64 后，发送 JSON 消息 `{"type": "audio", "data": "<base64>"}`（注意：这里 JavaScript 的 ArrayBuffer 需要先转 base64 字符串）。
   - 提供 `sendControl(action: "pause" | "resume")`：发送 JSON 消息 `{"type": "control", "action": "..."}`。
   - 接收消息：监听 `onmessage`，解析 JSON，按 `type` 分派：
     - `type: "transcription"` → 将 `segment` 追加到本地 segments 列表（通过回调 `onTranscription(segment)` 通知外部）。
     - 未知 type → 打印 console.warn。
5. 心跳机制（可选但推荐）：每 30 秒发送 ping 消息保持连接活跃。

**验证测试：**
- 编写 `frontend/src/hooks/useWebSocket.test.js`（mock 全局 `WebSocket` 类）：
  - `test_connects_when_status_recording`：设置 status=RECORDING, sessionId="xxx" → WebSocket 被创建，URL 包含 sessionId。
  - `test_does_not_connect_when_no_session_id`：status=RECORDING, sessionId=null → WebSocket 未被创建。
  - `test_closes_when_status_changes_to_summarizing`：RECORDING → SUMMARIZING → WS.close() 被调用。
  - `test_send_audio_encodes_base64`：sendAudio(buffer) → WS.send 被调用，参数 JSON 中 type="audio"，data 为 base64 字符串。
  - `test_send_control_pause`：sendControl("pause") → WS.send 被调用，参数 JSON 中 type="control"，action="pause"。
  - `test_receive_transcription_calls_callback`：mock WS.onmessage 接收一条 transcription 消息 → onTranscription 回调被调用，参数为 segment 对象。
  - `test_reconnect_up_to_3_times`：WS.onclose 触发，status 仍为 RECORDING → 自动创建新 WebSocket，最多 3 次，第 4 次不再重连且设置 error。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

### 步骤 6.3 — 实现音频采集与发送循环

**前置条件：** 步骤 6.1（屏幕采集）和步骤 6.2（WebSocket）已完成。

**指令：**
1. 在 `frontend/public/` 下创建 `audio-processor.js`，实现 AudioWorklet 处理器：接收浏览器默认采样率的 Float32 音频，转换为 **Int16 PCM 小端序** 后通过 `postMessage` 发送到主线程。转换公式：`int16Sample = Math.max(-32768, Math.min(32767, floatSample * 32767))`。
2. 在 `frontend/src/hooks/` 下创建 `useAudioSender.js`，组合 `useScreenCapture` 和 `useWebSocket`。
3. Hook 功能：
   - 当 status 为 RECORDING 且有 mediaStream 时，创建 `AudioContext`，从音频轨道创建 `MediaStreamAudioSourceNode`。
   - 加载 AudioWorklet 模块（`audio-processor.js`），使用 `AudioWorkletNode`（**严禁使用已弃用的 `createScriptProcessor`**）以固定缓冲区大小（4096 samples）处理音频数据。
   - 监听 AudioWorklet 的 `onmessage`，将收到的 Int16 PCM ArrayBuffer 直接通过 `sendAudio` 发送到 WebSocket（无需额外格式转换，WebSocket 层负责 base64 编码）。
   - 当 status 为 PAUSED 时，调用 `AudioContext.suspend()` 暂停处理，resume 时调用 `AudioContext.resume()` 恢复。
   - 当 status 非 RECORDING 且非 PAUSED 时，调用 `AudioContext.close()` 释放资源。
4. 注意：后端 ffmpeg 可接受任意采样率的 Int16 PCM 输入并统一转换为 16kHz，因此前端无需重采样——保持浏览器默认采样率（通常 44100Hz 或 48000Hz）即可。

**验证测试：**
- 编写 `frontend/src/hooks/useAudioSender.test.js`（mock Web Audio API，包括 AudioWorklet）：
  - `test_creates_audio_context_when_recording`：status=RECORDING, mediaStream 存在 → AudioContext 被创建，AudioWorkletNode 被初始化。
  - `test_suspends_audio_context_when_paused`：status 从 RECORDING 变为 PAUSED → AudioContext.suspend() 被调用。
  - `test_resumes_audio_context_on_resume`：PAUSED → RECORDING → AudioContext.resume() 被调用。
  - `test_closes_audio_context_on_stop`：status 变为 DONE → AudioContext.close() 被调用。
  - `test_sends_int16_pcm_via_websocket`：模拟 AudioWorklet 处理器 postMessage → sendAudio 被调用，参数为 ArrayBuffer（Int16 PCM 格式）。
  - `test_does_not_send_audio_when_paused`：PAUSED 状态 → AudioWorklet 消息不被转发到 sendAudio。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

## 阶段七：前端 — 集成与导出

### 步骤 7.1 — App 顶层集成（串联所有 Hook 和组件）

**前置条件：** 阶段五、六所有步骤已完成。

**指令：**
1. 在 `App.jsx` 中引入所有 Hook 和组件，串联为完整应用。
2. 数据流：
   - `useSession` 提供全局状态 + 操作方法。
   - `useScreenCapture` 提供 `startCapture`、`stopCapture`、`mediaStream`。
   - `useWebSocket` 提供 `sendAudio`、`sendControl`、接收转写回调。
   - `useAudioSender` 在 status=RECORDING 时连接音频 → WebSocket。
3. 交互流程：
   - 用户选择语言（IDLE 状态下）→ 调用 `setLanguage`。
   - 用户点击"开始" → `createSession()` → `startCapture()` → `startRecording()`（触发 WS 连接 + 音频发送）。
   - 用户点击"暂停" → `pauseRecording()` → `sendControl("pause")`。
   - 用户点击"继续" → `resumeRecording()` → `sendControl("resume")`。
   - 用户点击"停止" → `stopCapture()` → `stopRecording()`（调用后端 stop API + 关闭 WS）→ 开始 `pollSummary()` 轮询。
   - 轮询到 summary 完成 → 状态变为 DONE → 展示词汇总结卡片 + 启用编辑/导出。
4. 轮询策略：停止后每 1 秒轮询一次 `/api/session/{id}/summary`，直到返回 done 或超过 60 秒超时（超时显示"生成超时，请重试"）。

**验证测试：**
- 编写 `frontend/src/App.integration.test.jsx`（集成测试，mock 所有外部依赖——fetch、getDisplayMedia、WebSocket、AudioContext）：
  - `test_full_flow_idle_to_recording`：点击"开始"按钮 → fetch `/api/session` 被调用 → getDisplayMedia 被调用 → status 变为 RECORDING。
  - `test_pause_and_resume_flow`：RECORDING → 点击"暂停" → WS.sendControl("pause") 被调用，按钮变为"继续" → 点击"继续" → WS.sendControl("resume") 被调用。
  - `test_stop_flow_triggers_summary_polling`：RECORDING → 点击"停止" → fetch stop API 被调用 → fetch summary API 被轮询调用。
  - `test_summary_done_shows_cards_and_export`：mock summary 返回 done + cards → 词汇卡片渲染，导出按钮可用。
  - `test_transcription_segments_displayed`：mock WS 推送 2 条转写 → 右侧转写区显示 2 条记录。
  - `test_edit_segment_in_done_state`：DONE 状态 → 点击某条转写的编辑图标 → 进入编辑模式 → 修改 → 确认 → 文本更新。
  - `test_delete_segment_in_done_state`：DONE 状态 → 点击某条转写的删除图标 → 该项从列表中移除。
  - `test_video_preview_visible_during_recording`：RECORDING 状态 → 左侧视频预览区显示 `<video>` 元素。
  - `test_polling_timeout_shows_error`：mock summary 始终返回 generating → 60 秒后显示超时错误提示。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

### 步骤 7.2 — 实现 TXT 导出功能

**前置条件：** 步骤 7.1 已完成。

**指令：**
1. 在 `useSession` Hook 中增加 `exportTxt()` 方法：
   - 调用 `GET /api/session/{session_id}/export`。
   - 将响应的文本内容创建为 `Blob`（`type: "text/plain;charset=utf-8"`）。
   - 创建临时 `<a>` 元素，设置 `href` 为 `URL.createObjectURL(blob)`，`download` 属性为 `小鱼视频转写_导出.txt`，触发点击下载。
   - 下载完成后调用 `URL.revokeObjectURL` 释放内存。
2. 导出按钮（位于页面底部，词汇总结区下方）绑定此方法。
3. 仅在 DONE 状态下按钮可用，其余状态按钮为灰色禁用态 + tooltip 提示"请等待转写完成"。

**验证测试：**
- 补充 `useSession.test.js` 中的测试：
  - `test_export_creates_blob_and_downloads`：mock fetch 返回文本内容 → exportTxt → Blob 被创建，`<a>` 的 click 被触发，download 属性正确，URL.revokeObjectURL 被调用。
  - `test_export_file_name_format`：验证 download 文件名格式符合预期。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

### 步骤 7.3 — 错误处理与用户提示

**前置条件：** 步骤 7.1 已完成。

**指令：**
1. 在 `useSession` Hook 中增加 `error` 状态和 `clearError()` 方法。
2. 以下场景设置 error 并给出中文提示文案：
   - 创建会话 API 失败 → "无法创建会话，请检查网络连接后刷新页面重试"。
   - 停止转写 API 失败 → "停止失败，请稍后重试"。
   - 词汇总结轮询超时（60s） → "词汇总结生成超时，请刷新页面后重试"。
   - WebSocket 断线 3 次重连失败 → "连接已断开，请检查网络后刷新页面重试"。
   - 屏幕采集被拒绝（非 AbortError） → "无法获取屏幕权限，请检查浏览器设置"。
3. 在 App 顶部（标题栏下方）渲染一个全局错误横幅（Toast 样式）：
   - 背景色红色/橙色（根据错误严重程度）。
   - 右侧有关闭按钮（×），点击调用 `clearError`。
   - 5 秒后自动消失。
4. 在关键操作失败时同步显示浏览器原生 toast（如网络断开）。

**验证测试：**
- 补充 `App.integration.test.jsx`：
  - `test_error_banner_shown_on_api_failure`：mock 创建会话 API 返回 500 → 错误横幅渲染，文案匹配"无法创建会话"。
  - `test_error_banner_dismissible`：错误横幅显示 → 点击关闭按钮 → 横幅消失。
  - `test_error_banner_auto_dismiss`：使用 fake timers → 5 秒后横幅自动消失。
  - `test_websocket_reconnect_failure_error`：mock WS 重连 3 次失败 → 错误提示显示"连接已断开"。
- 在 `frontend/` 下执行 `npx vitest run`，全部通过。

---

## 阶段八：端到端验证与收尾

### 步骤 8.1 — 手动 E2E 验证清单

**前置条件：** 所有步骤已完成，前后端均可正常启动。

**指令：**
1. 同时启动后端和前端。
2. 使用 Chrome 浏览器打开 `http://localhost:5173`。
3. 按以下清单逐项手动验证，逐项打勾：

| # | 验证项 | 预期行为 |
|---|--------|----------|
| 1 | 页面加载 | 标题显示"小鱼视频转写"，左右两栏布局正常，语言选择器默认"英语" |
| 2 | 浏览器兼容性 | 用不支持的浏览器（不支持 getDisplayMedia 的旧浏览器或模拟环境）打开 → 页面显示不兼容提示。Firefox 可通过页面加载检测（因它有 getDisplayMedia），但开始录制时会因无系统音频而收到 warning 提示 |
| 3 | 语言切换 | 在 IDLE 状态切换语言到"日语"→ 成功切换；开始录制后切换 → 禁用不可点 |
| 4 | 选择屏幕 | 点击"开始"→ 弹出屏幕选择器 → 选择窗口/标签页 + 勾选系统音频 |
| 5 | 视频预览 | 左侧预览区显示屏幕画面（视频实时预览） |
| 6 | 实时转写 | 播放一段英语/日语视频 → 右侧转写区逐条出现转写文本（含时间戳） |
| 7 | 暂停/继续 | 点击"暂停"→ 按钮变为"继续"，转写停止追加；点击"继续"→ 恢复 |
| 8 | 停止 + 生成总结 | 点击"停止"→ 控制按钮全部禁用 → 词汇总结区显示骨架屏动画 → 稍后出现词汇卡片 |
| 9 | 词汇卡片展开 | 点击卡片 → 例句展开/收起 |
| 10 | 编辑转写文本 | 在 DONE 状态 → 点击 ✏️ → 修改文本 → 按 Enter 确认 → 文本更新 |
| 11 | 删除转写文本 | 点击 🗑 → 该项从转写列表消失 |
| 12 | 导出 TXT | 点击"导出 TXT"按钮 → 浏览器下载一个 `.txt` 文件 → 用记事本打开，格式符合设计文档 F7 |
| 13 | 编辑不联动总结 | 修改/删除转写文本 → 词汇总结保持不变（确认解耦） |
| 14 | 暂停间隔不计时 | 录制 → 暂停 5 秒 → 继续录制 → 检查转写的时间戳是否跳过了暂停期间 |

**验证测试：** 全部 14 项通过即为 E2E 验证通过。

---

### 步骤 8.2 — 代码质量与最终检查

**前置条件：** 步骤 8.1 已完成。

**指令：**
1. 执行后端所有测试：`pytest backend/ -v`，确认全部通过，无 skip 无 fail。
2. 执行前端所有测试：`cd frontend && npx vitest run`，确认全部通过。
3. 检查项目文件结构是否符合预期：

```
langurage/
├── .env                      # API 密钥配置（不提交 Git）
├── .gitignore                # 排除 .env, venv/, node_modules/, __pycache__/
├── CLAUDE.md                 # 项目说明
├── PRD.md                    # 产品需求文档
├── memory-bank/
│   ├── architecture.md       # 系统架构（待填充）
│   ├── design-document.md   # 产品设计文档
│   ├── tech-stack.md        # 技术栈选型
│   ├── implementation-plan.md # 实施计划（本文档）
│   └── progress.md          # 开发进度（待填充）
├── backend/
│   ├── main.py               # FastAPI 应用入口
│   ├── config.py             # Pydantic Settings 配置
│   ├── models.py             # Pydantic 数据模型
│   ├── session_store.py      # 会话存储（内存 dict）
│   ├── audio_processor.py    # ffmpeg 音频转换
│   ├── asr_client.py         # DashScope ASR 客户端
│   ├── llm_client.py         # DeepSeek LLM 客户端
│   ├── summary_generator.py  # 词汇总结后台任务
│   ├── routers/
│   │   ├── session.py        # REST API 路由
│   │   └── websocket.py      # WebSocket 路由
│   ├── requirements.txt      # Python 依赖
│   ├── test_*.py             # 后端测试文件
│   └── venv/                 # 虚拟环境（不提交）
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.js
    ├── tailwind.config.js
    ├── postcss.config.js
    ├── public/
    │   └── audio-processor.js   # AudioWorklet 处理器
    ├── src/
    │   ├── main.jsx
    │   ├── App.jsx
    │   ├── App.test.jsx
    │   ├── App.integration.test.jsx
    │   ├── index.css
    │   ├── setupTests.js          # Vitest 全局配置
    │   ├── components/
    │   │   ├── BrowserCheck.jsx + .test.jsx
    │   │   ├── VocabularyCard.jsx + .test.jsx
    │   │   └── TranscriptionItem.jsx + .test.jsx
    │   └── hooks/
    │       ├── useSession.js + .test.js
    │       ├── useScreenCapture.js + .test.js
    │       ├── useWebSocket.js + .test.js
    │       └── useAudioSender.js + .test.js
    └── node_modules/         # 不提交
```

4. 确认 `.gitignore` 已正确配置，`.env` 不在 Git 追踪中。
5. 确认 `backend/requirements.txt` 和 `frontend/package.json` 均包含所有必需依赖。

**验证测试：**
- `pytest backend/ -v --tb=short` 输出中无 FAILED。
- `cd frontend && npx vitest run` 输出中无 FAILED。
- `git status` 不显示 `.env`（若项目已初始化 Git）。

---

## 附录 A：各步骤依赖关系图

```
阶段一：脚手架
  1.1（前端项目初始化）──┐
  1.2（后端项目初始化）──┤
                         ├── 1.3（前后端联通验证）
                         │
阶段二：后端 REST API
  1.2 ──► 2.1（会话存储）──► 2.2（REST 路由）──► 2.3（ffmpeg 音频处理）
                         │
阶段三：WebSocket + ASR
  2.1 + 2.3 ──► 3.1（WS 端点）──► 3.2（DashScope 集成）──► 3.3（集成测试）
                         │
阶段四：LLM 总结
  1.2 ──► 4.1（LLM 客户端）──► 4.2（后台任务）── 依赖 2.2 的 stop 路由
                         │
阶段五：前端 UI
  1.1 ──► 5.1（浏览器检测）──► 5.2（状态机 Hook）
         5.2 ──► 5.3（主布局）──► 5.4（词汇卡片组件）
                                   ──► 5.5（转写编辑组件）
                         │
阶段六：前端采集与通信
  5.2 ──► 6.1（屏幕采集）──► 6.2（WebSocket 客户端）──► 6.3（音频发送循环）
                         │
阶段七：前端集成
  5.x + 6.x ──► 7.1（App 顶层集成）──► 7.2（TXT 导出）──► 7.3（错误处理）
                         │
阶段八：收尾
  全部 ──► 8.1（手动 E2E）──► 8.2（代码质量检查）
```

## 附录 B：测试策略总结

| 层级 | 工具 | 覆盖范围 |
|------|------|----------|
| 后端单元测试 | pytest | 会话存储 CRUD、ffmpeg 处理、数据模型 |
| 后端集成测试 | pytest + httpx | REST API 路由、WebSocket 消息协议（mock 外部依赖） |
| 后端 mock 测试 | pytest + unittest.mock | DashScope 调用、DeepSeek LLM 调用（不发起真实网络请求） |
| 前端单元测试 | Vitest + RTL | 组件渲染、状态机流转、Hook 逻辑 |
| 前端集成测试 | Vitest + RTL | 完整用户交互流程（mock 所有外部 API） |
| E2E 手动验证 | 人工 | 完整录制流程、实际 ASR/LLM 表现 |

**不覆盖的范围：**
- DashScope API 的真实网络调用（不稳定、有成本）
- DeepSeek API 的真实网络调用（同上）
- Safari / Firefox 兼容性（设计约束已排除）
- 移动端 / 响应式布局（仅桌面端 Chrome/Edge）
