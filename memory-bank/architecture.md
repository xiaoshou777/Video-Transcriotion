# 系统架构

> 最后更新：2026-06-10（阶段十转写去重与纯文本展示优化后）

---

## 项目文件结构（逐步构建中）

```
langurage/
├── .env                          # API 密钥（不提交 Git）
├── .gitignore                    # Git 忽略规则
├── CLAUDE.md                     # Claude Code 项目指引
├── PRD.md                        # 产品需求文档（早期草稿）
├── memory-bank/
│   ├── architecture.md           # 本文件 — 系统架构记录
│   ├── design-document.md        # 产品设计文档（功能/API/UI 规格）
│   ├── tech-stack.md             # 技术栈选型及理由
│   ├── implementation-plan.md    # 分步实施计划（含验证测试）
│   └── progress.md               # 开发进度追踪
├── backend/                      # Python FastAPI 后端
│   ├── main.py                   # FastAPI 应用入口 + 路由注册
│   ├── config.py                 # Pydantic Settings 配置类
│   ├── models.py                 # Pydantic 数据模型（4 个类）
│   ├── session_store.py          # 线程安全的内存 dict 会话存储（单例）
│   ├── audio_processor.py        # ffmpeg 异步子进程音频转码（→ 16kHz mono s16le）
│   ├── asr_client.py             # DashScope ASR WebSocket 客户端（异步上下文管理器）
│   ├── llm_client.py             # DeepSeek LLM 客户端（词汇总结生成）
│   ├── summary_generator.py      # 词汇总结后台任务（拼接文本→调 LLM→存结果）
│   ├── requirements.txt          # Python 依赖清单（9 个）
│   ├── routers/
│   │   ├── __init__.py           # 包初始化（空文件）
│   │   ├── session.py            # REST API 路由（4 条端点）
│   │   └── websocket.py          # WebSocket 端点（/ws/transcribe/{id}）
│   ├── test_session_store.py     # 会话存储单元测试（9 个）
│   ├── test_session_api.py       # REST API 集成测试（10 个）
│   ├── test_audio_processor.py   # 音频处理器单元测试（7 个，mock ffmpeg）
│   ├── test_websocket.py         # WebSocket 端点测试（13 个，mock 外部依赖）
│   ├── test_asr_client.py        # DashScope ASR 客户端测试（12 个，mock WebSocket）
│   ├── test_websocket_integration.py  # WS + ffmpeg + ASR 集成测试（9 个）
│   ├── test_llm_client.py        # LLM 客户端单元测试（6 个，mock HTTP）
│   ├── test_summary_generator.py # 词汇总结后台任务测试（4 个，mock LLM）
│   └── venv/                     # 虚拟环境（Python 3.11.5，不提交）
└── frontend/                     # React 18 + Vite 前端
    ├── index.html                # HTML 入口，<title> 为「小鱼视频转写」
    ├── package.json              # 依赖与脚本（dev/build/test）
    ├── vite.config.js            # Vite 配置：React 插件 + /api 代理 + Vitest
    ├── tailwind.config.js        # Tailwind CSS v3 配置，content 扫描 src/
    ├── postcss.config.js         # PostCSS：tailwindcss + autoprefixer
    ├── eslint.config.js          # ESLint 配置（Vite 模板自带）
    ├── public/
    │   ├── vite.svg              # Vite 图标（模板自带）
    │   └── audio-processor.js    # AudioWorklet 处理器（Float32→Int16 PCM）
    └── src/
        ├── main.jsx              # React 入口，渲染 <StrictMode><App/></StrictMode>，导入 index.css
        ├── App.jsx               # 根组件：左右两栏布局 + 状态驱动 UI + 错误横幅
        ├── App.test.jsx          # App 布局测试（10 个，mock BrowserCheck + fetch）
        ├── index.css             # Tailwind 三指令（@tailwind base/components/utilities）
        ├── setupTests.js         # Vitest 全局 setup（导入 jest-dom 匹配器）
        ├── assets/               # 静态资源（当前含 react.svg）
        ├── components/
        │   ├── BrowserCheck.jsx        # 浏览器兼容性检测（纯特性检测）
        │   ├── BrowserCheck.test.jsx   # 3 个测试
        │   ├── VocabularyCard.jsx      # 可展开词汇卡片（word/reading/translation/example）
        │   ├── VocabularyCard.test.jsx # 6 个测试
        │   ├── TranscriptionItem.jsx   # 可编辑转写条目（时间戳 + 编辑/删除）
        │   └── TranscriptionItem.test.jsx # 7 个测试
        └── hooks/
            ├── useSession.js           # 全局状态机 Hook（5 状态 + 8 操作）
            ├── useSession.test.js      # 13 个测试
            ├── useScreenCapture.js     # 屏幕采集 Hook（getDisplayMedia 封装）
            ├── useScreenCapture.test.js # 8 个测试
            ├── useWebSocket.js         # WebSocket 客户端 Hook（连接/重连/心跳/收发）
            ├── useWebSocket.test.js    # 9 个测试
            ├── useAudioSender.js       # 音频管道 Hook（AudioContext→Worklet→WebSocket）
            └── useAudioSender.test.js  # 8 个测试
```

## 各文件职责说明

### 根目录

| 文件 | 职责 |
|------|------|
| `.env` | 存放 API 密钥和模型配置（`API_KEY`、`MODEL_ID`、`BASE_URL`、`DASHSCOPE_API_KEY`），不提交 Git。所有 4 个字段必须填写，否则应用启动报错 |
| `.gitignore` | 排除敏感文件和构建产物：`.env`、`venv/`、`node_modules/`、`__pycache__/`、`.idea/`、`*.pyc`、`dist/` |
| `CLAUDE.md` | Claude Code 项目指引：概述、技术栈、启动方式、关键约束 |
| `PRD.md` | 早期产品需求文档 |
| `memory-bank/` | 项目知识库：设计文档、技术决策、实施计划、进度记录 |

### 后端 (`backend/`)

| 文件 | 职责 |
|------|------|
| `main.py` | **FastAPI 应用入口。** 创建 `FastAPI(title="小鱼视频转写")` 实例，注册路由。含 `GET /api/health` 健康检查端点。`lifespan` 处理器在启动时校验 `.env` 配置完整性 + ffmpeg 可用性，缺失时打印中文提示并拒绝启动。配置了 `logging.basicConfig` 使所有日志输出到 stderr。添加了 CORS 中间件。通过 `app.include_router(session_router, prefix="/api")` 注册 REST API 路由 |
| `config.py` | **Pydantic Settings 配置类。** 定义 `Settings` 类继承 `BaseSettings`，字段：`api_key`、`model_id`、`base_url`、`dashscope_api_key`。使用 `model_config = SettingsConfigDict(env_file="../.env")`（Pydantic v2 风格）。模块级单例 `settings = Settings()` 供其他模块导入使用 |
| `models.py` | **Pydantic 数据模型层。** 纯数据结构，不含业务逻辑。定义 4 个模型：`TranscriptionSegment`（转写片段 + 时间戳）、`VocabularyCard`（词汇卡片，含可选 reading 字段用于日语假名）、`VocabularySummary`（卡片列表 + 生成时间戳）、`SessionState`（完整会话状态机，含 language/status/segments/summary/计时字段）。`StatusType` 为 Literal 类型约束 5 种状态 |
| `session_store.py` | **线程安全的内存会话存储。** 内部 `dict[str, SessionState]` + `threading.Lock`。提供 `create(language)` → 生成 UUID 并初始化 IDLE；`get(session_id)` → SessionState 或 None；`update(session_id, **kwargs)` → 通过 setattr 更新字段（不存在抛 KeyError）；`delete(session_id)` → 移除。模块级单例 `session_store`，全后端共享同一实例。单 worker 环境下 Lock 提供对 async 交错的安全防护 |
| `audio_processor.py` | **ffmpeg 异步子进程音频转码。** 提供两种接口：① `convert_to_pcm()` — 一次性 ffmpeg 子进程调用，stdin/stdout 管道传入裸 Int16 PCM，输出 16kHz mono s16le PCM（用于批处理或向后兼容）；② `FFmpegStreamProcessor` — **持久化 ffmpeg 子进程**（ADR-039），会话期间保持存活，音频通过 stdin/stdout 持续流转，消除逐块 spawn 的 ~50-100ms 开销。均使用低延迟参数 `-fflags nobuffer -flags low_delay -avioflags direct`。零临时文件落盘。超时 5 秒，空输入直接抛 `ValueError`，非零退出码抛 `RuntimeError`（附带 stderr）。供 WebSocket 端点收到客户端音频后调用，输出送入 DashScope ASR |
| `asr_client.py` | **DashScope ASR WebSocket 客户端。** 异步上下文管理器 `DashScopeASRClient(language)`：`__aenter__` 连接 DashScope（wss://dashscope.aliyuncs.com/api-ws/v1/inference/），使用 `additional_headers` 传 API Key（兼容 websockets v16+）；发送 start 任务消息（模型 `paraformer-realtime-v2` + language_hints + format=pcm/sample_rate=16000 + **VAD/标点/ITN/去填充词** 精度增强参数，ADR-041）；`send_audio(pcm_bytes)` 异步发送 PCM s16le 二进制帧；`receive()` 异步迭代器，yield `dict(text, sentence_id, sentence_end)`——从 `payload.output.sentence` 路径提取（非 `result` 路径），记录前 5 条原始消息日志；`__aexit__` 发送 finish-task + 关闭连接。从 `config.settings.dashscope_api_key` 读取 API Key。关键设计：不等待 `sentence_end=True`（ADR-037），每条非空增量更新立即 yield |
| `llm_client.py` | **DeepSeek LLM 调用客户端。** 模块级常量 `_SYSTEM_PROMPT_EN` / `_SYSTEM_PROMPT_JA` 定义中英文词汇提取的 system prompt（角色、任务、输出格式、选取标准、例句来源）。公开函数 `generate_vocabulary_summary(transcript, language)`：空文本校验→构建 messages→通过 `httpx.AsyncClient` POST 到 `{base_url}/v1/chat/completions`（JSON mode + temperature=0.3）→解析 `choices[0].message.content` JSON→构建 `VocabularyCard` 列表→返回 `VocabularySummary`。30 秒超时，首次超时自动重试 1 次；非超时错误不重试。所有失败转为 `RuntimeError("词汇总结生成失败，请稍后重试")` |
| `summary_generator.py` | **词汇总结后台任务。** 公开函数 `run_summary_generation(session_id)`：从 session_store 获取会话→将所有 segments 的 text 按时间顺序拼接→调用 `generate_vocabulary_summary`→存入 session.summary 并置 DONE。若 LLM 调用失败，仍置 DONE 但 summary 包含 `[生成失败]` 标记卡片（前端可据此显示错误提示而非空白）。由 stop 路由通过 FastAPI `BackgroundTasks` 触发 |
| `routers/__init__.py` | 空文件，使 `routers/` 目录成为 Python 包 |
| `routers/session.py` | **REST API 路由层。** `APIRouter(tags=["session"])` 定义 4 条端点：① `POST /api/session` — 创建会话（language 校验 → 422/201）；② `POST /api/session/{id}/stop` — 停止转写，状态→SUMMARIZING，`BackgroundTasks` 启动词汇总结；③ `GET /api/session/{id}/summary` — 轮询总结状态（generating/done）；④ `GET /api/session/{id}/export` — 导出 TXT（仅 DONE 状态可用，400 否则），返回**连贯散文格式**（ADR-044）：头部含录制时段元数据、正文为所有 segment 空格拼接的整段文本，无逐行时间戳。返回 `PlainTextResponse` 含 Content-Disposition attachment |
| `routers/websocket.py` | **WebSocket 端点层。** 端点 `ws://host/ws/transcribe/{session_id}`：① 连接校验（session 存在且状态为 IDLE/RECORDING/PAUSED，否则 error JSON + close 1008——RECORDING/PAUSED 允许重连）；② 首次连接→初始化时间戳，重连→保留 total_recorded_seconds 仅更新 last_resume_time；③ `DashScopeASRClient` 连接成功、首次音频送达均打 INFO 日志；④ `_asr_receiver` 后台任务从 ASR 接收 dict(text, sentence_id, sentence_end)，**通过 `_last_sentence_id` 去重**（ADR-042）：同一 sentence_id 的增量更新**替换上一个 segment**（就地更新 text + end_time），新 sentence_id 才创建新 segment → push 前端；⑤ 消息循环：audio（base64 解码→`max_sample` 静音检测→读取 `sampleRate`→**持久化 ffmpeg `FFmpegStreamProcessor.process()`** 转码→`asr.send_audio`，连续 5 次处理失败向客户端发送含具体异常的 warning）、control/pause、control/resume、ping（静默忽略）；⑥ 断开时输出汇总（`audio_sent` / `asr_results` / `failures`），更新 total_recorded_seconds（不 auto-stop），cancel 接收器，close ASR，**stop 持久化 ffmpeg**。时间戳 `HH:MM:SS.mmm` 基于 `total_recorded_seconds`（暂停不计时）。logger 附加独立 `StreamHandler(sys.stderr)` 确保警告不被 uvicorn 配置吞掉 |
| `requirements.txt` | 9 个直接依赖的精简列表（含 websockets==16.0）。pip 自动解析传递依赖。不含版本锁定符号（`==` 指定当前安装版本），保证可复现 |
| `venv/` | Python 3.11.5 虚拟环境，隔离项目依赖。不提交 Git |
| `test_session_store.py` | 会话存储单元测试（9 个）：create en/ja、get 存在/不存在、update 成功/KeyError、delete 移除/不抛异常、唯一 ID |
| `test_session_api.py` | REST API 集成测试（10 个）：使用 FastAPI TestClient，覆盖创建(201/422)、停止(200/404)、轮询总结(generating/done/404)、导出(400+DONE 200+TXT 格式+日语假名) |
| `test_audio_processor.py` | 音频处理器单元测试（7 个）：mock ffmpeg 子进程，覆盖成功转换、PCM 长度验证、空输入报错、非零退出码、超时 kill、stdin 传递、非标采样率输入 |
| `test_websocket.py` | WebSocket 端点测试（13 个）：mock ffmpeg + DashScope 客户端，覆盖连接校验（合法/不存在/非 IDLE）、pause/resume 控制（正常/重复忽略）、音频管道（ffmpeg 调用/PAUSED 跳过/invalid base64/ffmpeg 输出→ASR）、时间戳（暂停不计时/断线更新/不 auto-stop） |
| `test_asr_client.py` | DashScope ASR 客户端测试（12 个）：mock WebSocket 连接，覆盖初始化(en/ja/不支持语言)、握手消息格式(en 含 language_hints)、send_audio（二进制帧发送/未连接报错）、receive（仅返回 final/跳过中间结果/跳过非 result 事件/跳过二进制帧/未连接报错）、连接关闭（stop 消息+close 调用） |
| `test_websocket_integration.py` | 全管道集成测试（9 个）：mock ffmpeg + DashScope，验证音频→PCM→ASR→segments 完整数据流（3 条音频→3 条转写、时间戳格式、ID 唯一递增）、暂停/恢复（暂停跳过 ffmpeg+ASR、恢复后继续、segments 数量正确）、管道正确性（ffmpeg 输出→ASR 输入、N 对 N 调用计数、日语 language 参数传播） |
| `test_llm_client.py` | LLM 客户端单元测试（6 个）：mock `httpx.AsyncClient`，覆盖英语词汇生成（word/translation/example 字段齐全、无 reading）、日语词汇生成（含 reading 假名）、空文本异常（ValueError 含中文提示）、超时重试（首次超时→第二次成功→2 次构造函数调用）、API 500 错误（RuntimeError 含中文提示）、配置校验（Settings 字段非空且 model_id 匹配 .env） |
| `test_summary_generator.py` | 词汇总结后台任务测试（4 个）：mock `generate_vocabulary_summary`，使用真实 session_store，覆盖成功生成（status→DONE + summary 非空）、文本拼接（LLM 收到的参数包含所有 segment 文本）、失败处理（LLM 抛异常→status 仍 DONE→summary 含 `[生成失败]` 标记卡片）、输出结构完整性（日语卡片含 reading 且所有字段非空） |

**后端启动约束：**

- 必须在 `backend/` 目录下启动 uvicorn（因为 `config.py` 用相对路径 `../.env` 读取配置）
- 禁止使用 `--workers` 参数（多 worker 进程会导致内存 dict 会话存储不共享）。默认单 worker 即可
- 必须安装 ffmpeg 并加入 PATH（启动时 `lifespan` 会检查，缺失则拒绝启动并打印安装指南）
- 标准启动命令：`cd backend && uvicorn main:app --port 8000`

**前端启动约束：**

- Vite 代理使用 `127.0.0.1:8000`（显式 IPv4），确保 Windows 下能连通 uvicorn
- WebSocket 通过独立的 `/ws` 代理规则转发（`ws: true`，target 用 `http://` 协议）

### 前端 (`frontend/`)

| 文件 | 职责 |
|------|------|
| `index.html` | 单页应用 HTML 壳，`<div id="root">` 挂载点，`<title>` 品牌名 |
| `package.json` | npm 依赖声明 + `npm run dev`（Vite）/ `npm test`（Vitest） |
| `vite.config.js` | Vite 核心配置 — 四件事：① `@vitejs/plugin-react` 编译 JSX；② `server.proxy` 将 `/api` 转发到 `http://127.0.0.1:8000`（显式 IPv4，避免 Windows IPv6 问题）；③ `/ws` 独立代理到 `http://127.0.0.1:8000`（`ws: true` 支持 WebSocket 升级，target 必须用 `http://` 不能用 `ws://`）；④ `test` 块配置 Vitest（globals + jsdom + setupFiles） |
| `tailwind.config.js` | Tailwind v3 配置 — `content` 指定扫描 `index.html` 和 `src/**/*.{js,jsx}` 中的类名，生产构建时 tree-shake 未使用的样式 |
| `postcss.config.js` | PostCSS 插件链：`tailwindcss` → `autoprefixer` |
| `src/main.jsx` | 应用入口 — `createRoot(document.getElementById('root'))` 渲染 `<StrictMode><App/></StrictMode>`，导入 `index.css` |
| `src/App.jsx` | **根组件。** 完整左右两栏布局（Tailwind Flexbox）：顶部通栏（标题 + 语言选择器）、左侧 40% 固定宽度（预览区 + 控制按钮）、右侧 flex-1（转写列表 + 词汇总结区）、底部导出按钮。启动时自动执行 `/api/health` 健康检查——后端不通时显示橙色横幅（含启动命令 + 重新检测按钮）。集成 `useSession` Hook + `BrowserCheck`/`VocabularyCard`/`TranscriptionItem` 组件。错误合并策略：sessionError > wsError > captureError。全局错误横幅（红色，5s 自动消失，可手动关闭）。SUMMARIZING 时显示骨架屏动画。`handleStart` 每次从 IDLE 均创建新会话（不复用旧 sessionId） |
| `src/App.test.jsx` | App 布局测试（10 个）：mock `BrowserCheck` + `fetch`，覆盖标题渲染、语言选择器状态、按钮启用/禁用逻辑（3 场景）、骨架屏动画、导出按钮 DONE 状态、IDLE 提示文案 |
| `src/index.css` | 全局样式入口 — `@tailwind base/components/utilities` 三条指令注入 Tailwind 的所有原子类 |
| `src/setupTests.js` | 测试环境初始化 — `import '@testing-library/jest-dom'` 扩展 Vitest 的 `expect` 匹配器（如 `toBeInTheDocument()`） |
| `src/components/BrowserCheck.jsx` | **浏览器兼容性检测组件。** 纯特性检测（不解析 User-Agent）：检查 `navigator.mediaDevices` 和 `getDisplayMedia`。不兼容时渲染居中卡片 + 中文提示"请使用 Chrome 或 Edge 浏览器"。兼容时渲染 children |
| `src/components/VocabularyCard.jsx` | **可展开词汇卡片组件。** Props: `word`/`translation`/`example`/`reading`(可选)。默认折叠显示原词+翻译，日语额外显示假名。点击展开/收起例句（📖 + 斜体引号）。支持键盘 Enter/Space 操作。Tailwind 卡片样式（圆角/边框/阴影/hover） |
| `src/components/TranscriptionItem.jsx` | **可编辑转写条目组件。** Props: `segment`/`onEdit`/`onDelete`/`editable`。显示**纯文本**（ADR-043：无逐行时间戳标签，文本自然流动）。编辑/删除图标仅在 editable 时 hover 显示（默认透明）。编辑模式：`<input>` 内联编辑，Enter 确认 / Escape 取消，自动聚焦+光标移至末尾 |
| `src/hooks/useSession.js` | **全局状态机 Hook。** 管理 5 个状态（sessionId/status/language/segments/summary/error）+ 11 个操作（createSession/setLanguage/startRecording/pauseRecording/resumeRecording/stopRecording/pollSummary/editSegment/deleteSegment/**addSegment（按 ID 替换，ADR-042）**/exportTxt/clearError）。`VALID_TRANSITIONS` 表严格约束状态流转，非法转换 console.warn + 忽略。`createSession` 区分 3 种错误类型：网络不通（TypeError/Failed to fetch → 提示启动后端）、服务器 5xx（→ 提示查看终端）、其他（→ 通用消息）。`stopRecording` 和 `exportTxt` 同样区分网络错误。pollSummary 使用 `setInterval` 轮询（1s 间隔/60s 超时）。所有方法使用 `useCallback` 稳定引用 |
| `public/audio-processor.js` | **AudioWorklet 处理器。** 在专用音频渲染线程运行，通过 `registerProcessor('pcm-processor', ...)` 注册。**`process(inputs)` 将 Float32 采样累积到内部 4096-sample 缓冲区**（ADR-040），填满后才转换为 Int16 PCM 小端序并通过 `postMessage(buffer, [buffer])` 零拷贝传递到主线程。累积到 4096 samples（≈85ms@48kHz）将消息频率从 ~375/s 降至 ~12/s，大幅降低 WebSocket/ffmpeg 开销。后端 ffmpeg 统一处理重采样，前端不负责 |
| `src/hooks/useScreenCapture.js` | **屏幕采集 Hook。** `startCapture()` 调用 `getDisplayMedia({ video: true, audio: true })`。处理三种异常路径：AbortError（用户取消 → 返回 null）、NotSupportedError（设置中文错误提示）、其他异常（通用权限错误）。检测音频轨道缺失时设置 warning 提示勾选系统音频。`stopCapture()` 停止所有轨道并清空状态 |
| `src/hooks/useWebSocket.js` | **WebSocket 客户端 Hook。** 管理后端 WS 连接生命周期：当 status 为 RECORDING/PAUSED 且 sessionId 存在时连接，离开活跃状态时断开。提供 `sendAudio(ArrayBuffer, sampleRate?)`（分块 base64 编码 + sampleRate 字段后发送）和 `sendControl(action)`。接收端解析 `type: "transcription"`（→`onTranscription`）、`type: "error"`（→`onError`）、`type: "warning"`（→`onError`）消息。内置断线重连（最多 3 次/2s 间隔）和 30s 心跳保活。使用 `useRef` 追踪最新 status 避免 onclose 闭包陷阱。URL 从 `window.location.host` 动态构建，适配开发/生产环境 |
| `src/hooks/useAudioSender.js` | **音频管道 Hook。** 组合 AudioContext + AudioWorklet → WebSocket。status=RECORDING 时创建 AudioContext → 捕获 `ctx.sampleRate` 存入 `sampleRateRef` → 加载 `audio-processor.js` → 创建 MediaStreamAudioSourceNode + AudioWorkletNode → 连接管道。Worklet 的 `port.onmessage` 将 Int16 PCM ArrayBuffer + sampleRate 传入 `sendAudio(data, sampleRate)`。PAUSED 时 `AudioContext.suspend()`，恢复时 `AudioContext.resume()`。离开活跃状态时 `AudioContext.close()` 释放资源。关键设计：不使用 effect cleanup 处理状态转换（React 先清理再重建会破坏 pause/resume），改为 effect body 显式分支 + unmount-only cleanup |

## 全栈数据流

```
浏览器 :5173
  │
  ├─ GET /                → Vite → index.html + main.jsx → React 渲染 UI
  ├─ GET /api/health      → Vite proxy → 127.0.0.1:8000 (启动健康检查)
  ├─ POST /api/*          → Vite proxy → 127.0.0.1:8000 → FastAPI 处理
  ├─ ws://* /ws/*         → Vite proxy (ws: true) → 127.0.0.1:8000 → FastAPI WebSocket
  └─ /src/*, /assets/*    → Vite 静态资源（HMR 热更新）

                  前端 (:5173)           │          后端 (:8000)
        Vite dev server (代理层)          │    Uvicorn ASGI server
                                         │         │
        React App ←→ fetch/WebSocket     │    FastAPI app
        (相对路径 /api/*, /ws/*)          │    (单 worker, 内存 dict 存储)
                                         │
        音频数据流（含 sampleRate）:        │
        getDisplayMedia                  │
          → AudioWorklet (Float32→Int16) │
          → sendAudio(data, sampleRate)  │
          → WS JSON(sampleRate 字段)      │
          → convert_to_pcm(..., input_sample_rate)
          → ffmpeg: -f s16le -ar <rate> -ac 1 -i pipe:0 → 16kHz s16le
          → DashScope ASR
```

## 架构决策记录

### ADR-001：Node.js 版本锁定与依赖降级

**日期：** 2026-06-09
**决策：** 鉴于当前环境 Node.js v18.19.0，前端依赖锁定在兼容版本（Vite 5、Vitest 1、jsdom 24、Tailwind 3），不强行升级 Node。
**理由：** 运行时稳定性优先。这些版本功能完整，与项目需求无差距。
**影响：** 后续安装新包需检查 Node 18 兼容性。升级 Node 后应同步更新这些包到最新主版本。

### ADR-002：Tailwind v3 而非 v4

**日期：** 2026-06-09
**决策：** 使用 Tailwind CSS v3.4，通过 PostCSS 插件集成，而非 v4 的 Vite 插件方式。
**理由：**
- v4 变更了配置体系（CSS-based 替代 JS-based），文档/社区资源以 v3 为主
- `npm install -D tailwindcss` 默认安装 v4，需显式指定 `tailwindcss@3`
- v3 经过充分验证，稳定性更好
**影响：** 使用 `tailwind.config.js` + `postcss.config.js` 双文件配置方式

### ADR-003：Vite 代理层（前端 → 后端）

**日期：** 2026-06-09
**决策：** 前端开发服务器通过 Vite `server.proxy` 将 `/api` 请求转发到后端 `:8000`，并启用 `ws: true` 支持 WebSocket 升级。
**理由：** 避免前端代码中硬编码后端地址，避免 CORS 问题，开发体验与生产一致。
**影响：** 前端代码中 fetch/WebSocket 使用相对路径（如 `/api/health`、`ws://localhost:5173/ws/...`），由 Vite 自动转发。

### ADR-004：配置管理 — Pydantic Settings + .env

**日期：** 2026-06-09
**决策：** 所有密钥和外部服务 URL 通过 `.env` 文件注入，使用 Pydantic Settings 的 `BaseSettings` 自动加载和校验。
**理由：**
- 密钥与代码分离，`.gitignore` 确保不提交到版本控制
- Pydantic 自动校验：启动时如果缺少必需字段，立即抛出明确错误，而非运行时才发现
- 切换环境（开发/生产）或更换 LLM 提供商只需修改 `.env`，代码零改动
- `env_file` 使用相对路径 `"../.env"`（相对于 `backend/` 工作目录），因此 `uvicorn` 必须在 `backend/` 下启动
**影响：** 启动命令固定为 `cd backend && uvicorn main:app --port 8000`

### ADR-005：单 Worker 约束

**日期：** 2026-06-09
**决策：** Uvicorn 禁止使用多 worker 模式（默认 `--workers 1` 或不传该参数）。
**理由：** 项目使用内存 `dict` 存储会话数据，无外部 Redis/数据库。多 worker 进程各自持有独立的 dict，导致不同请求可能路由到不同 worker 而无法共享会话状态。
**影响：** 所有启动命令不包含 `--workers` 参数。文档中统一使用 `uvicorn main:app --port 8000`。

### ADR-006：双终端开发工作流

**日期：** 2026-06-09
**决策：** 开发时使用两个终端分别启动前端和后端，通过 Vite 代理层连接。不做 Docker 封装。
**理由：**
- 步骤 1.3 已验证此模式运转正常：前端 `:5173` ↔ 代理 ↔ 后端 `:8000`
- 个人学习工具场景，无多人协作需求，双终端足够简单
- 调试直接看终端日志，无需进入容器或管理额外进程
**影响：** 所有开发/测试均在两个终端中进行。如需对外暴露，加一层 Nginx 反向代理即可。

### ADR-007：前端 API 调用规范 — 相对路径

**日期：** 2026-06-09
**决策：** 前端所有 fetch/WebSocket 请求使用相对路径（如 `/api/health`、`/ws/transcribe/...`），不硬编码 `localhost:8000`。
**理由：** 步骤 1.3 已验证 Vite 代理正确转发。使用相对路径意味着：
- 开发时 Vite 自动代理到 `:8000`
- 生产构建时只需在反向代理层（如 Nginx）配置相同的路由规则
- 前端代码与环境无关，迁移零改动
**影响：** 前端代码中永远不出现 `localhost:8000` 字面量。

### ADR-008：Pydantic 数据模型 — 纯结构，不含业务逻辑

**日期：** 2026-06-09
**决策：** `models.py` 中所有模型使用 Pydantic `BaseModel`，仅定义字段和类型，不添加方法或业务逻辑。状态枚举使用 `Literal` 类型约束。
**理由：**
- Pydantic 自动提供序列化（`.model_dump()`）和反序列化（`**data`），无需手写 to_dict/from_dict
- FastAPI 原生集成 Pydantic：`response_model=SessionState` 自动序列化响应
- Literal 类型提供编译时和运行时双重校验
- 业务逻辑集中在路由层和 service 层，模型保持纯数据角色
**影响：** 所有 API 响应直接返回 Pydantic 模型实例，FastAPI 自动处理 JSON 序列化。新增字段只需修改模型定义。

### ADR-009：会话存储 — 内存 dict + 线程锁（无外部数据库）

**日期：** 2026-06-09
**决策：** 会话数据使用内存 `dict[str, SessionState]` 存储，`threading.Lock` 保护写操作。模块级单例 `session_store` 供全后端共享。
**理由：**
- 设计约束明确"不持久化"——引入 Redis/SQLite 增加运维成本且无收益
- 单 worker 模式下（ADR-005），并发写冲突极少，Lock 提供防御性安全
- 单例模式确保所有路由/handler 看到同一份数据
- 进程重启自动清空，符合"会话内有效"的设计意图
**影响：** 所有后端代码通过 `from session_store import session_store` 获取存储实例。Uvicorn 必须单 worker（已由 ADR-005 约束）。

### ADR-010：REST API 路由组织 — APIRouter + prefix

**日期：** 2026-06-09
**决策：** 使用 FastAPI 的 `APIRouter` + `app.include_router(router, prefix="/api")` 模式组织路由。路由按功能域拆分（当前仅 session router，后续 websocket router 独立添加）。
**理由：**
- 代码分离清晰：`routers/session.py` 仅含 REST 端点，`routers/websocket.py` 仅含 WS 端点
- `prefix="/api"` 在注册时一次性设置，路由函数内只需写 `/session`、`/session/{id}/stop` 等相对路径
- 易于添加新路由域（如 `/api/admin`），无需修改已有路由
**影响：** `main.py` 中注册路由的格式固定为 `app.include_router(xxx_router, prefix="/api")`。路由模块内部使用相对路径。

### ADR-011：音频处理 — ffmpeg 子进程管道（无临时文件）

**日期：** 2026-06-09
**决策：** 音频转码通过 `asyncio.create_subprocess_exec` 启动 ffmpeg，stdin 管道传入原始音频、stdout 管道读取 PCM。不做临时文件落盘。
**理由：**
- ffmpeg 是音频处理的工业标准，格式兼容性最广
- stdin/stdout 管道模式避免磁盘 I/O：数据全程在内存中流转，延迟更低、无泄露风险
- `asyncio` 子进程非阻塞，不占 Python 线程，与 FastAPI async 模型无缝匹配
- 超时保护防止僵尸进程
**影响：** 部署环境必须安装 ffmpeg 命令行工具。当前开发环境未安装（测试通过 mock 子进程实现）。

### ADR-012：后台任务 — FastAPI BackgroundTasks（非 Celery/消息队列）

**日期：** 2026-06-09
**决策：** 词汇总结生成使用 FastAPI 内置的 `BackgroundTasks.add_task()` 机制，不引入 Celery/Redis 等消息队列。
**理由：**
- LLM 调用预期 < 5s（设计文档性能要求），`BackgroundTasks` 完全满足"HTTP 快速返回 + 后台继续"的语义
- 单用户场景，无并发 LLM 请求排队需求
- 引入 Celery 意味着需要 Broker（Redis）+ Worker 进程 + 部署复杂度翻倍
**影响：** stop 路由使用 `background_tasks.add_task(_generate_summary)` 启动后台任务。当前留桩实现直接创建空 summary 并置 DONE，步骤 4.2 替换为实际 LLM 调用。

### ADR-013：WebSocket 端点 — FastAPI 原生 WebSocket + 单一路由

**日期：** 2026-06-09
**决策：** 使用 FastAPI 的 `@router.websocket()` 装饰器实现 WebSocket 端点，所有 WS 逻辑集中在一个路由函数中（而非拆分多个 handler）。
**理由：**
- FastAPI 的 WebSocket 支持基于 ASGI 标准，无需 socketio 等额外协议层（浏览器原生 WebSocket 即可连接）
- 单一路由函数内管理完整生命周期（连接→消息循环→断开），状态流转清晰，调试直观
- Vite 代理已配置 `ws: true`，自动转发 `/ws/*` 到后端
**影响：** 前端 WebSocket URL 格式为 `ws://localhost:5173/ws/transcribe/{session_id}`（开发时经过 Vite 代理）。

### ADR-014：ASR 接收器 — asyncio.create_task 后台任务模式

**日期：** 2026-06-09
**决策：** DashScope 的识别结果通过后台 `asyncio.create_task` 启动的协程异步接收并推送客户端，与主消息循环（接收客户端 audio/control）并发运行。
**理由：**
- DashScope `receive()` 是阻塞式异步迭代器——必须持续读取才能获取新结果
- 主消息循环被 `ws.receive_json()` 阻塞，等待客户端消息
- 两个协程并发运行：主循环等待客户端→发送音频；后台任务等待 DashScope→推送转写
- 无须引入额外的消息队列——两个协程通过同一个 WebSocket 连接各自收发
**影响：** 每次 WS 连接创建 1 个后台 task。断开时必须 cancel 该 task 并 await 其完成（`CancelledError`），最后关闭 ASR 客户端。

### ADR-015：DashScope 协议 — 仅取最终结果，忽略中间结果（⚠️ 已被 ADR-036 + ADR-037 替代）

**日期：** 2026-06-09 | **替代日期：** 2026-06-10
**原决策：** `receive()` 中过滤 DashScope 推送的消息，仅 yield `isFinal: true` 的完整句子。
**替代原因：** DashScope Paraformer 不使用 `isFinal` 字段——实际标记为 `sentence_end`，且可能数分钟不出现。等待句子边界意味着录制 20 秒停止后转写完全空白。现改为每条增量更新实时推送（ADR-037），从正确的 `output.sentence` 路径提取（ADR-036）。

### ADR-016：音频管道 — 前端采任意采样率 → ffmpeg 统一转换为 16kHz

**日期：** 2026-06-09
**决策：** 前端不负责重采样（浏览器默认采样率 44.1k/48kHz 直接采集），后端 ffmpeg 统一转换为 16kHz mono s16le。前端仅需使用 AudioWorklet 将 Float32 → Int16 PCM。
**理由：**
- 浏览器 `AudioContext.sampleRate` 取决于 OS/硬件，无法跨平台统一
- ffmpeg 已处理任意格式→16kHz 转换，前端重采样是冗余逻辑
- 前端 AudioWorklet 仅做格式转换（Float32→Int16），代码更简单
**影响：** 前端 AudioWorklet 处理器（步骤 6.3）输出 Int16 PCM 不用重采样；后端 `convert_to_pcm` 负责最终的 16kHz 转换。

### ADR-017：WebSocket 断开不自动停止

**日期：** 2026-06-09
**决策：** WebSocket 连接断开（正常或异常）时，仅更新 `total_recorded_seconds`，不自动将会话状态改为 SUMMARIZING 或 DONE。停止操作由客户端显式调用 `POST /api/session/{id}/stop` 触发。
**理由：**
- 前端可能因网络抖动暂时断线——自动停止会导致一次偶然断开即锁定会话
- 前端有重连机制（步骤 6.2：最多 3 次），应在重连成功后继续录制
- 显式停止更符合用户预期（用户点击"停止"才停止）
**影响：** 断开不会丢失已录制的时长。客户端如需继续录制，需创建新 session（当前 WS 端点仅接受 IDLE 状态连接）。若未来需要断线重连功能，需调整 WS 端点接受 RECORDING/PAUSED 状态的连接。

### ADR-018：LLM 调用 — httpx 直调 API（无 LangChain/LlamaIndex）

**日期：** 2026-06-09
**决策：** LLM 调用使用 `httpx.AsyncClient` 直接向 DeepSeek API 发送 HTTP 请求，不引入 LangChain、LlamaIndex 等 LLM 框架。
**理由：**
- 项目仅一次 LLM 调用（停止后生成词汇总结），不需要链式调用、Agent、RAG 等框架特性
- `httpx` 已是项目依赖（用于测试），零额外依赖
- 直接构造 messages + `response_format: {"type": "json_object"}` 足够可靠，JSON Mode 由 API 端约束
- 减少抽象层意味着调试时直接看 HTTP 请求/响应，定位问题更快
**影响：** `llm_client.py` 中手动拼接 URL、headers、payload。若未来需要流式输出或 function calling，需重构为更灵活的请求构造方式。

### ADR-019：词汇总结失败处理 — 标记而非静默

**日期：** 2026-06-09
**决策：** LLM 调用失败时，session.status 仍置为 DONE，但 summary 中包含一个 `[生成失败]` 标记卡片（word="[生成失败]"、translation="词汇总结生成失败，请稍后重试"），而非将 status 回退或保持 SUMMARIZING。
**理由：**
- 前端通过轮询 `/api/session/{id}/summary` 等待完成——如果 LLM 失败后 status 不回 DONE，前端会永远显示"生成中…"直到 60s 超时
- 标记卡片让前端能展示明确的"生成失败"中文提示，用户知道发生了什么
- 状态机保持简洁：SUMMARIZING → DONE 单向流转，无回退分支
**影响：** 前端需检查 summary.cards[0].word 是否为 `[生成失败]` 以区分成功/失败展示。

### ADR-020：LLM System Prompt — 模块级常量，按语言分离

**日期：** 2026-06-09
**决策：** 英语和日语的 system prompt 分别定义为模块级常量 `_SYSTEM_PROMPT_EN` / `_SYSTEM_PROMPT_JA`，通过语言代码查字典获取。
**理由：**
- 两种语言对词汇卡片的字段要求不同（日语需 reading 假名），prompt 需分别描述
- 模块级常量便于非开发人员（如语言教师）review 和调整 prompt 策略，无需深入代码逻辑
- 字典查找 O(1)，default 回退到英语 prompt
**影响：** 新增语言时需添加对应的 `_SYSTEM_PROMPT_XX` 常量并在 `_SYSTEM_PROMPTS` 字典中注册。

### ADR-021：前端状态管理 — 自定义 Hook（无 Redux/Zustand）

**日期：** 2026-06-09
**决策：** 前端全局状态使用自定义 `useSession` Hook 管理，通过 React 内置 `useState` + `useCallback` 实现，不引入 Redux、Zustand 等状态管理库。
**理由：**
- 应用仅一个页面，状态维度少（6 个字段），状态消费组件少（App + 3 个子组件）
- `useSession` 提供语义化方法（`startRecording`、`pauseRecording` 等），对调用方隐藏状态转换细节
- 零额外依赖，bundle size 不受影响
- 状态转换通过 `VALID_TRANSITIONS` 集中校验，与后端状态机对齐
**影响：** 所有状态逻辑集中在 `useSession.js`。若未来页面拆分多个路由，可提取为 Context 或迁移到 Zustand。

### ADR-022：前端 API 调用 — fetch（无 axios）

**日期：** 2026-06-09
**决策：** 前端所有 HTTP 请求使用浏览器原生 `fetch` API，不引入 axios。
**理由：**
- 调用量极少（创建会话、停止、轮询总结、导出），不需要拦截器/取消令牌等 axios 高级特性
- 零依赖，减少 bundle size
- Vite 代理已处理跨域，无需 axios 的 baseURL 配置
**影响：** 所有 API 调用使用 `fetch()` + `res.json()` 模式。如需请求超时控制，需自行用 `AbortController` 实现。

### ADR-023：组件交互模式 — Props 下传 + 回调上抛

**日期：** 2026-06-09
**决策：** 子组件（VocabularyCard、TranscriptionItem）通过 Props 接收数据，通过回调（onEdit、onDelete）向上通知。不做组件内 API 调用。
**理由：**
- 组件保持纯展示/交互角色，数据获取和状态变更集中在 App 层
- 组件可独立测试（只需 mock 回调，无需 mock fetch）
- 数据流单向清晰：App(useSession) → Props → Component → Callback → App(useSession)
**影响：** 所有 API 调用集中在 `useSession` Hook 和 App 的 `handleExport` 中。子组件不强依赖后端 API 契约。

### ADR-024：Tailwind 原子类 — 零自定义 CSS 文件

**日期：** 2026-06-09
**决策：** 所有样式使用 Tailwind 原子类直接写在 JSX `className` 中，不创建独立的 `.css` 文件（`index.css` 仅含 Tailwind 三指令）。
**理由：**
- 组件数 < 10，每个组件样式规则少，原子类足够表达
- 避免 CSS 文件跳转和命名冲突
- Tailwind 的 `disabled:`、`group-hover:`、`animate-pulse` 等变体覆盖所有交互状态
- 生产构建时 tree-shake 未使用的类，最终 CSS ~5KB
**影响：** JSX 中 className 可能较长，但换行组织可保持可读性。如需复杂动画或关键帧，可在 `index.css` 中用 `@layer utilities` 添加。

### ADR-025：createSession 返回值 — 返回会话 ID 而非依赖闭包状态

**日期：** 2026-06-09
**决策：** `useSession.createSession()` 改为返回 `string | null`（成功时返回 session_id，失败时返回 null），而非仅通过 setState 静默设置。
**理由：**
- 阶段七的 `handleStart` 流程中需要在 createSession 后、startCapture 前判断会话是否创建成功
- React 的 useState 在闭包中不会立即更新，`sessionId` 在 `await createSession()` 之后仍是旧值（null）
- 若不做此判断，createSession 失败后仍会弹出屏幕选择器，造成 UX 混乱（用户选了屏幕但会话无效）
**影响：** 所有调用 `createSession` 的地方可用返回值判断成功与否。`handleStart` 模式固定为 `sid = await createSession(); if (!sid) return;`

### ADR-026：测试分层 — Unit tests mock hooks, Integration tests mock external APIs

**日期：** 2026-06-09
**决策：** 
- **App.test.jsx**（UI 单元测试）：mock 所有 Phase 6/7 hooks 为 no-op，聚焦验证布局、按钮状态、骨架屏、语言选择器等纯 UI 逻辑
- **App.integration.test.jsx**（交互集成测试）：mock 外部 API（fetch、getDisplayMedia、WebSocket、AudioContext），验证完整的用户交互流程和 Hook 间串联
**理由：**
- App.test.jsx 已有 10 个测试验证 UI 状态逻辑，引入真实 hook 的外部依赖（getDisplayMedia、WebSocket）会导致测试复杂化且偏离测试目标
- 集成测试独立文件，可以完整模拟所有外部依赖，验证跨 Hook 数据流
- 两套测试关注点分离，修改 Hook 内部实现不影响 UI 测试
**影响：** 新增 Hook 时需同时更新 App.test.jsx 的 mock 列表。集成测试与单元测试各自独立运行。

### ADR-027：App 层错误合并策略 — sessionError 优先于 captureError

**日期：** 2026-06-09
**决策：** App.jsx 使用 `const error = sessionError || captureError` 将多个 Hook 的错误合并为单一错误源显示。session 错误优先于 capture 错误。
**理由：**
- 页面只有一个全局错误横幅，多个 Hook 可能同时产生错误
- session 层错误（API 调用失败、轮询超时）对用户更重要，应优先显示
- 简单 OR 逻辑，不引入优先级队列或复杂合并
**影响：** 错误横幅始终显示最高优错误。清除时调用 `clearSessionError()`，captureError 由后续屏幕采集操作决定。

### ADR-028：handleStart 防御式流程 — 分步验证而非 cascading catch

**日期：** 2026-06-09
**决策：** `handleStart` 采用显式分步验证模式：`sid = await createSession()` → `if (!sid) return` → `stream = await startCapture()` → `if (!stream) return` → `startRecording()`。不使用 try/catch 包裹全流程。
**理由：**
- 每步已有内部错误处理（各自 setError），handleStart 只需判断返回值
- 分步 early return 清晰表达"任一步骤失败即中止"的意图
- 避免 try/catch 吞掉意外异常（如 React 渲染错误）
**影响：** 开始录制的三步骤（创建会话 → 屏幕采集 → 状态转换）严格顺序执行，不可并行或调换顺序。

### ADR-029：Vite 代理使用 127.0.0.1 而非 localhost（Windows IPv6 兼容）

**日期：** 2026-06-09
**决策：** Vite `server.proxy` 的 target 使用 `http://127.0.0.1:8000`（显式 IPv4），而非 `http://localhost:8000`。
**理由：** Windows 默认将 `localhost` 优先解析为 IPv6 `::1`，而 uvicorn 默认监听 `127.0.0.1`（IPv4 only）。两者不匹配导致代理连接失败（前端 health check → 橙色"无法连接到后端服务"横幅）。
**影响：** `vite.config.js` 中所有 target 地址固定使用 `127.0.0.1`。前端 WebSocket URL 仍可从 `window.location.host` 动态构建（浏览器 ↔ Vite 之间的连接不受影响，只有 Vite ↔ uvicorn 需要 IPv4）。

### ADR-030：前端启动时健康检查（主动检测后端连通性）

**日期：** 2026-06-09
**决策：** App.jsx 挂载时立即 `fetch('/api/health')`，根据结果设置 `backendOnline` 状态。后端不可用时显示橙色警告横幅，含启动命令和"重新检测"按钮。
**理由：**
- 用户原来要点击"开始" → 选屏幕 → 失败后才知道后端没启动，体验差
- 页面加载时主动检测，用户第一时间看到问题
- "重新检测"按钮避免刷新整个页面
**影响：** App.jsx 新增 `backendOnline` 状态和 `useEffect` 健康检查。所有测试需要 mock 此 fetch 调用（`/api/health`）。

### ADR-031：ffmpeg 启动前强制检查

**日期：** 2026-06-09
**决策：** 后端 `lifespan` 中使用 `shutil.which("ffmpeg")` 检查 ffmpeg 是否在 PATH 中。不存在则打印中文安装指南并拒绝启动（`raise RuntimeError`）。
**理由：** ffmpeg 是音频管道的关键依赖——没有它，所有音频数据被静默丢弃，ASR 永远不返回结果，用户只看到"转写中…"而不知道原因。启动时即失败比运行时静默失败好。
**影响：** 部署环境必须安装 ffmpeg 并加入 PATH。Windows 推荐 `winget install ffmpeg`。

### ADR-032：音频处理错误必须对客户端可见

**日期：** 2026-06-09
**决策：** 后端 WebSocket 端点中：
- 连续 5 次音频处理失败后，通过 WebSocket 发送 `type: "warning"` 消息给前端
- ASR 连接失败（`DashScopeASRClient.__aenter__` 异常）时，发送 `type: "error"` 并附带具体错误原因（区分 API Key 无效 / 超时 / DNS 失败 / 其他）
- ASR receiver 异常日志级别 `debug` → `warning`
**理由：** 原来所有音频管道错误都静默记录日志，用户界面只显示"转写中…"无法排查。现在错误会实时推送到前端红色横幅。
**影响：** 前端 `useWebSocket` 的 `onmessage` 新增 `error` 和 `warning` 消息类型处理；App.jsx 新增 `wsError` 状态合并到全局错误。

### ADR-033：WebSocket 端点接受 RECORDING/PAUSED 会话重连

**日期：** 2026-06-10
**决策：** WebSocket 端点的连接校验从 `state.status != "IDLE"` 改为 `state.status not in ("IDLE", "RECORDING", "PAUSED")`。重连时保留 `total_recorded_seconds` 和 `recording_start_time`，仅更新 `last_resume_time`。
**理由：**
- 前端 `useWebSocket` 在断线后会自动重连（最多 3 次），使用相同 sessionId
- 原逻辑拒绝对非 IDLE 会话的重连 → 用户看到 `Session is RECORDING, expected IDLE` 错误
- ADR-017 规定断开不自动停止（允许恢复），但未考虑重连场景
**影响：** DONE/SUMMARIZING 状态的会话仍然拒绝连接（合理——已完成的会话不可恢复）。测试从 1 个改为 3 个（DONE 拒绝 + RECORDING 重连 + PAUSED 重连）。

### ADR-034：裸 PCM 传输需显式指定 ffmpeg 输入格式

**日期：** 2026-06-10
**决策：** 前端 AudioWorklet 输出裸 Int16 PCM（无容器头），ffmpeg 需被告知输入格式：`-f s16le -ar <browser_sample_rate> -ac 1 -i pipe:0`。浏览器 `AudioContext.sampleRate` 通过 WebSocket JSON 消息的 `sampleRate` 字段传递到后端。
**理由：**
- 原命令 `ffmpeg -i pipe:0 ...` 依赖自动检测——裸 PCM 无文件头，检测失败报 `Invalid data`
- 浏览器采样率因 OS/硬件而异（常见 44100/48000），不能硬编码
- 前端 AudioWorklet 不重采样（ADR-016），仅做 Float32→Int16，后端 ffmpeg 统一转 16kHz
**影响：** 4 个文件联动修改传递采样率：
- `useAudioSender.js` → 捕获 `ctx.sampleRate` 传给 `sendAudio(data, sampleRate)`
- `useWebSocket.js` → `sendAudio` 在 JSON 中加入 `sampleRate` 字段
- `routers/websocket.py` → 读取 `sampleRate` 传给 `convert_to_pcm`
- `audio_processor.py` → `convert_to_pcm` 新增 `input_sample_rate` 参数

### ADR-035：handleStart 从 IDLE 状态始终创建新会话

**日期：** 2026-06-10
**决策：** `handleStart` 不再检查 `sessionId` 是否已存在——每次从 IDLE 点"开始"都调用 `createSession()` 获取全新 sessionId。
**理由：**
- 旧会话可能处于 RECORDING/PAUSED 状态（如上次断线后前端重置了状态但后端未清理）
- 复用旧 sessionId 导致 WebSocket 连接被拒绝
- 内存无持久化，旧会话泄漏不影响系统资源
**影响：** `App.jsx` 的 `handleStart` 去掉 `if (!sid)` 判断。旧 sessionId 自然成为孤儿数据，进程重启时清理。

### ADR-036：DashScope Paraformer 消息结构校正 — `output.sentence` 而非 `output.result`

**日期：** 2026-06-10
**决策：** `_extract_transcript()` 从 DashScope 返回消息的 `payload.output.sentence` 路径提取转写文本，用 `sentence_end` 标记句子完成（而非之前假设的 `payload.output.result.is_final`）。
**理由：** DashScope Paraformer 实时 API 的实际 JSON 结构与设计假设不同。消息样例：
```json
{"payload": {"output": {"sentence": {
  "sentence_id": 1, "text": "Hello", "sentence_end": false, "words": [...]
}}}}
```
原代码查找 `output.result` → 永远返回 None → 所有转写被丢弃 → `asr_results=0`。
**影响：**
- `asr_client.py` 的 `_extract_transcript` 重写，返回 `dict(text, sentence_id, sentence_end)`
- `receive()` 的 yield 类型从 `str` 变为 `dict`，调用方相应调整
- 所有 ASR 测试 helper (`_make_final_result` 等) 更新为真实消息结构

### ADR-037：增量转写实时推送 — 不等待句子边界

**日期：** 2026-06-10
**决策：** 取消 ADR-015 的"仅取最终结果"约束。DashScope 每秒多次推送增量更新（text 字段逐渐增长："" → "If" → "If she" → "If she gets…"），每条非空更新立即创建 TranscriptionSegment 并推送到前端。
**理由：**
- DashScope 的 `sentence_end` 可能数分钟不出现（连续语音），等待句子边界才显示意味着用户录制 20 秒停止后转写区完全空白
- 实时反馈是核心功能需求（F2：实时语音转写，延迟容忍 3~8 秒）
- 增量版本的 segment 列表可读性略差但远好于零反馈
**影响：**
- `_extract_transcript` 不再检查 `sentence_end`
- 同一条 DashScope sentence 会产生多个 TranscriptionSegment（文本递增版本）
- 后续可加 `sentence_id` 去重优化（前端替换而非追加），当前版本接受此行为

### ADR-038：全链路诊断日志策略

**日期：** 2026-06-10
**决策：** 音频管道的关键环节全部添加 `INFO` 级别日志，逐级可追踪。包含：
- **入口**：首个浏览器原始音频块的长度和 `max_sample`（>0 表示非静音）
- **处理中**：每 50 次 ffmpeg 转换后输出 PCM 长度和 `max_sample`（验证转码后仍含有效信号）
- **ASR 输入**：前 5 条 DashScope 返回消息的完整原始 JSON（用于验证协议格式）
- **ASR 输出**：每条解析后的转写文本
- **出口**：WebSocket 断开时汇总 `audio_sent` / `asr_results` / `failures`
- **安全保障**：每个关键模块的 logger 加独立 `StreamHandler(sys.stderr)`，防止被 uvicorn 日志配置静默
**理由：** 阶段八调试中最大的障碍是"不知道哪个环节断了"——音频到了 ffmpeg 吗？ffmpeg 输出正确吗？DashScope 返回了什么？日志覆盖全链路后，一眼就能定位瓶颈。
**影响：** 日志量增加，但不影响性能（INFO 级别仅在首次和每 50 次触发）。生产环境可调为 WARNING。

### ADR-039：持久化 ffmpeg 子进程替代逐块 spawn

**日期：** 2026-06-10
**决策：** 使用持久化 ffmpeg 子进程（`FFmpegStreamProcessor`）替代逐音频块 spawn `convert_to_pcm()`。ffmpeg 在会话开始时启动一次，音频通过 stdin/stdout 管道持续流转，会话结束时统一清理。
**理由：**
- 逐块 spawn ffmpeg 在 Windows 上开销 ~50-100ms，AudioWorklet 默认 128-sample 量子（~375 msg/s）远超 ffmpeg 吞吐能力
- 持久化进程消除 spawn 开销后，管道吞吐量从 ~10 chunks/s 提升到 ~100+ chunks/s
- 原始 PCM 重采样无容器头/编码，输入输出字节比固定（`16000/input_rate`），可通过 `stdout.readexactly()` 精确匹配
- 低延迟参数（`-fflags nobuffer -flags low_delay -avioflags direct`）确保 ffmpeg 内部缓冲最小化
**影响：** 
- `audio_processor.py` 新增 `FFmpegStreamProcessor` 类，原 `convert_to_pcm()` 保留向后兼容
- `routers/websocket.py` 在首条音频到达时延迟初始化处理器（获取浏览器采样率），断开时 stop
- 若 ffmpeg 进程中途崩溃，当前实现在下一次 `process()` 调用时抛出异常；未来可加自动重启
- `stdout.readexactly()` 在 Python 3.11+ 可用（本项目使用 Python 3.11.5）

### ADR-040：AudioWorklet 采样累积减少消息频率

**日期：** 2026-06-10
**决策：** AudioWorklet (`audio-processor.js`) 内部累积 4096 samples 后才 `postMessage` 到主线程，而非每个浏览器量子（128 samples）即时发送。
**理由：**
- 浏览器默认 audio rendering quantum 为 128 samples（~2.67ms@48kHz），产生 ~375 msg/s
- 每条消息经过 base64 编码→JSON 序列化→WebSocket 发送→base64 解码→ffmpeg 处理，开销远超 2.67ms
- 累积到 4096 samples（~85ms@48kHz）将消息频率降至 ~12/s——足以满足 ≤8s 延迟要求（设计文档 §5.1），同时降低全链路开销 32x
- Audioworklet 运行在专用渲染线程，累积不阻塞主线程
**影响：** 每条转写 segment 的文本增量步长变大（~85ms 音频对应 ~5-8 个英文词），但不影响最终转写完整性。最后不足 4096 的尾部采样在停止时丢失（<85ms，用户无感知）。

### ADR-041：DashScope 精度增强参数启用

**日期：** 2026-06-10
**决策：** DashScope `paraformer-realtime-v2` 的 start 消息中启用全部精度增强参数：VAD（`vad_enabled`）、disfluency removal（`disfluency_removal_enabled`）、punctuation（`punctuation_prediction_enabled`）、ITN（`inverse_text_normalization_enabled`）、semantic punctuation（`semantic_punctuation_enabled`）。
**理由：**
- 这些是 DashScope 官方支持的参数，启用不增加额外 API 调用或成本
- VAD 过滤静音段：避免无声时段干扰模型（录制中常有数秒无声间隔）
- Disfluency removal 去除 uh/um/er 等填充词，提升可读性
- Punctuation + ITN 使输出更接近自然书写文本（特别是数字、日期、货币等口语表达）
- Semantic punctuation 基于语义而非纯声学特征加标点，准确率更高
**影响：** `_build_start_message()` 的 `parameters` 字段新增 5 个布尔参数。API 若不支持某参数会静默忽略（向后兼容）。后续可考虑根据语言调整参数（如日语 ITN 行为可能不同）。

### ADR-042：sentence_id 去重 — segment 替换替代追加

**日期：** 2026-06-10
**决策：** `_asr_receiver()` 追踪 `_last_sentence_id`。当新抵达的 ASR 结果与上一个 segment 具有相同的 `sentence_id` 时，**原地替换**该 segment（更新 text 和 end_time）并推送相同 ID 的 segment 到前端；`sentence_id` 变化时才创建新 segment。
**理由：**
- DashScope Paraformer 对同一句子发送多次增量更新（"If" → "If she" → "If she gets"），原逻辑（ADR-037）每次都创建新 segment，导致转写列表充满中间版本
- 用户看到大量重复/近似内容，无法分辨哪些是"最终版本"
- 替换而非追加的方式既保留了实时反馈（每个中间版本仍推送到前端即时更新），又避免了重复
- segment ID 保持不变，前端通过 ID 识别替换（`useSession.addSegment` 按 ID 查找并替换），无需新增 WebSocket 消息类型
**影响：**
- `routers/websocket.py` 的 `_asr_receiver` 新增 `_last_sentence_id` 追踪（只追踪上一个 ID，简单高效）
- `useSession.js` 的 `addSegment` 从 `[...prev, segment]` 改为按 ID 查找并替换
- 转写列表长度从"所有增量版本"变为"每个句子的最终版本"，大幅减少条目数
- 若 ASR 出现 sentence_id 回跳（如 1→1→2→1），仅与上一个 sentence_id 比较的策略会错误追加而非替换最后一条，但 DashScope 不会产生此行为

### ADR-043：前端纯文本连续展示 — 剔除每行时间戳

**日期：** 2026-06-10
**决策：** `TranscriptionItem` 不再渲染 `[HH:MM:SS.mmm]` 时间戳标签，仅显示纯文本。App.jsx 的转写区域使用 `text-sm leading-relaxed` 包裹为连续文本块。
**理由：**
- 每行前置时间戳标签切断文本连贯性，阅读体验差
- 用户需求是将整段内容整合为连贯完整文本，而非逐行审视时间
- 时间戳仍保留在数据模型中（`TranscriptionSegment.start_time/end_time`），可用于导出时的录制时段元数据
- 去除时间戳后，多条 segment 在视觉上自然合并为一整段连贯文本
**影响：** `TranscriptionItem.jsx` 移除 timestamp span 元素。前端测试更新以验证时间戳不渲染。App.jsx 的转录区添加 `leading-relaxed` 提升段落可读性。

### ADR-044：导出格式 — 纯文本散文，无逐行时间戳

**日期：** 2026-06-10
**决策：** 导出 TXT 格式从 `[{timestamp}] {text}` 逐行格式改为纯文本散文格式：头部保留录制时段元数据（`录制时段：{first_ts} — {last_ts}`），正文为所有 segment 空格拼接的连贯文本。
**理由：**
- 对应用户需求"剔除单行时间戳，将整段内容整合为连贯的完整文本"
- 复习/分享文本时，连贯的散文格式远比逐行时间戳文本可读
- 录制时段作为元数据保留在头部，仍可追溯时间范围
- 设计文档 F7 的原始格式（含时间戳）已不再适用于当前使用场景
**影响：** `routers/session.py` 的 `export_transcript()` 重构导出格式。已有的 `test_export_after_done` 和 `test_export_japanese_with_reading` 测试更新断言。

## 当前状态

- [x] 前端项目骨架就绪（Vite + React 18 + Tailwind CSS v3 + Vitest）
- [x] 后端项目骨架就绪（FastAPI + Uvicorn + Pydantic Settings + pytest）
- [x] 前后端联通验证通过（Vite 代理 `/api` → `:8000`）
- [x] **阶段一（项目脚手架）完成 🎉**
- [x] 数据模型层就绪（`models.py` — 4 个 Pydantic 模型，对齐设计文档）
- [x] 会话存储层就绪（`session_store.py` — 线程安全内存 dict，单例）
- [x] REST API 层就绪（`routers/session.py` — 4 条端点：创建/停止/总结/导出）
- [x] 音频处理层就绪（`audio_processor.py` — ffmpeg 异步管道转码，含裸 PCM 输入格式支持）
- [x] **阶段二（会话管理 & REST API）完成 🎉**（26 个测试全部通过）
- [x] WebSocket 端点就绪（`routers/websocket.py` — 状态机 + pause/resume + 时间戳 + 重连支持 + 错误推送）
- [x] DashScope ASR 客户端就绪（`asr_client.py` — 异步上下文管理器，仅取 final 结果，兼容 websockets v16）
- [x] 音频管道串联验证通过（ffmpeg → DashScope → segments 存储）
- [x] **阶段三（WebSocket & ASR 集成）完成 🎉**（34+4=38 个测试全部通过，累计 64 个）
- [x] LLM 客户端就绪（`llm_client.py` — DeepSeek API 调用，中英文 system prompt，JSON mode，超时+重试）
- [x] 词汇总结后台任务就绪（`summary_generator.py` — 拼接文本→调 LLM→存结果→失败标记）
- [x] **阶段四（LLM 词汇总结生成）完成 🎉**（10 个测试全部通过，累计 74 个）
- [x] 浏览器兼容性检测就绪（`BrowserCheck.jsx` — 纯特性检测，不兼容中文提示）
- [x] 全局状态机就绪（`useSession.js` — 5 状态 + 8 操作，严格转换校验，API 调用 + 轮询 + 错误区分）
- [x] 页面主布局就绪（`App.jsx` — 左右两栏，状态驱动 UI，骨架屏动画，错误横幅，启动健康检查）
- [x] 词汇卡片组件就绪（`VocabularyCard.jsx` — 展开/收起，日语假名，键盘可访问）
- [x] 转写编辑组件就绪（`TranscriptionItem.jsx` — 原地编辑，Enter/Escape，hover 图标）
- [x] **阶段五（前端基础 UI）完成 🎉**（39 个测试全部通过，累计 113 个）
- [x] useScreenCapture Hook 就绪（`useScreenCapture.js` — getDisplayMedia 封装，全异常路径覆盖，中文错误提示）
- [x] useWebSocket Hook 就绪（`useWebSocket.js` — 连接/重连/心跳/收发，base64 分块编码，断线 3 次重试，服务端 error/warning 处理）
- [x] AudioWorklet 处理器就绪（`audio-processor.js` — Float32→Int16 PCM，专用线程零拷贝传输）
- [x] useAudioSender Hook 就绪（`useAudioSender.js` — AudioContext + AudioWorklet → WebSocket 完整音频管道，含采样率传递）
- [x] **阶段六（屏幕采集与 WebSocket 连接）完成 🎉**（25 个测试全部通过，累计 138 个）
- [x] App.jsx 全 Hook 集成（useSession + useScreenCapture + useWebSocket + useAudioSender），完整 start/pause/resume/stop 流程
- [x] useSession 扩展：`addSegment`（WS 转写追加）、`exportTxt`（Blob 下载）、`createSession` 返回 sessionId
- [x] App.integration.test.jsx 就绪（13 个集成测试，mock 全部外部依赖）
- [x] **阶段七（前端集成与导出）完成 🎉**（19 个测试全部通过，累计 157 个）
- [x] 后端启动前检查（`.env` 配置校验 + ffmpeg 可用性检查）+ CORS 中间件
- [x] Windows IPv6 兼容性修复（`127.0.0.1` 替代 `localhost`）
- [x] 前端启动健康检查（后端不可用时橙色横幅 + 重新检测按钮）
- [x] 错误信息差异化（网络不通 vs 服务器错误 vs API Key 无效）
- [x] WebSocket 重连支持（RECORDING/PAUSED 可重连）
- [x] websockets v16 兼容（`additional_headers` 参数名）
- [x] 裸 PCM 管道修复（浏览器采样率全链路传递→ffmpeg 显式输入格式）
- [x] DashScope 消息结构校正（`output.sentence` 替代 `output.result`，`sentence_end` 替代 `is_final`）
- [x] 增量转写实时推送（移除 sentence_end 过滤，每条更新立即显示）
- [x] 全链路诊断日志（音频入口→ffmpeg→ASR 输入→ASR 输出→断开汇总，每环节可追踪）
- [x] **阶段八（全链路调试与修复）完成 🎉**（153 个测试全部通过：72 后端 + 81 前端）
- [x] AudioWorklet 采样累积（128→4096 samples，消息频率 32x 降低）
- [x] 持久化 ffmpeg 子进程（`FFmpegStreamProcessor`，消除逐块 spawn 开销）
- [x] DashScope 精度增强参数（VAD / disfluency / punctuation / ITN / semantic punctuation）
- [x] **阶段九（转写延迟与准确率优化）完成 🎉**（153 个测试全部通过：72 后端 + 81 前端）
- [x] sentence_id 去重（segment 替换替代追加，消除增量中间版本冗余）
- [x] 前端纯文本展示（TranscriptionItem 剔除时间戳，连续文本块渲染）
- [x] 导出格式纯文本散文化（无逐行时间戳，连贯文本 + 头部录制时段元数据）
- [x] **阶段十（转写去重与纯文本展示优化）完成 🎉**（156 个测试全部通过：74 后端 + 82 前端）
