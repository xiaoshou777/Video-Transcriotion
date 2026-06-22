# 开发进度

> 最后更新：2026-06-10（阶段十 — 转写去重与纯文本展示优化）

---

## 阶段十：转写去重与纯文本展示优化

**日期：** 2026-06-10

### 问题诊断

用户反馈转写结果存在**内容重复**问题，且每行前置时间戳标签破坏文本连贯性。

| # | 根因 | 影响 |
|---|------|------|
| 1 | DashScope 对同一句子发送多次增量更新（"If" → "If she" → "If she gets"），每次创建新 segment 并追加到列表（ADR-037 的副作用） | **内容重复** — 转写列表含大量中间版本 |
| 2 | 每条 segment 渲染时显示 `[HH:MM:SS.mmm]` 时间戳标签 | **文本碎片化** — 阅读体验差，不像连贯文本 |
| 3 | 导出 TXT 格式同样逐行带时间戳 | **导出不可读** — 复习/分享困难 |

### 修复方案

#### 🔄 去重（sentence_id 维度）

| 文件 | 改动 | 效果 |
|------|------|------|
| `backend/routers/websocket.py` | `_asr_receiver()` 追踪 `_last_sentence_id`；同一 sentence_id 的增量更新**替换上一个 segment**（就地更新 text + end_time）而非追加新 segment。新 sentence_id 才创建新 segment 并更新追踪值。segment ID 在替换时保持不变，前端据此识别更新 | 消除中间版本冗余。"If"→"If she"→"If she gets" 最终仅保留 1 条完整句子 |
| `frontend/src/hooks/useSession.js` | `addSegment()` 从始终追加改为**按 ID 替换**：若已有相同 id 的 segment 则替换，否则追加 | 前端实时显示时自动合并增量更新，不累积冗余 |

#### 📝 纯文本展示（剔除时间戳）

| 文件 | 改动 | 效果 |
|------|------|------|
| `frontend/src/components/TranscriptionItem.jsx` | 移除 `[{segment.startTime}]` 时间戳 span 元素，仅保留纯文本 + 编辑/删除图标 | 每条 segment 显示为流畅的行内文本 |
| `frontend/src/App.jsx` | 转写区域包裹为 `<div className="text-sm text-gray-800 leading-relaxed">` 连续文本块 | 所有 segment 在视觉上合并为连贯段落 |
| `backend/routers/session.py` | 导出格式从 `[{timestamp}] {text}` 逐行格式改为**纯文本散文格式**：头部保留录制时段元数据，正文为所有 segment 空格拼接的一整段连贯文本 | 导出文件可读性大幅提升 |

### 新增测试

| 文件 | 测试 | 目的 |
|------|------|------|
| `backend/test_websocket_integration.py` | `TestDedupBySentenceId` 类（2 个新测试） | 验证同一 sentence_id 替换、不同 sentence_id 追加 |
| `frontend/src/hooks/useSession.test.js` | `addSegment replaces existing segment when same id arrives` | 验证前端按 ID 替换逻辑 |
| `frontend/src/components/TranscriptionItem.test.jsx` | 更新 `renders text content` 断言 | 验证时间戳不再渲染 |
| `backend/test_session_api.py` | 更新 `test_export_after_done` 断言 | 验证导出为连贯文本格式 |

### 测试状态

| 层级 | 数量 | 状态 |
|------|------|------|
| 后端 (pytest) | 74 | ✅ 全部通过 |
| 前端 (Vitest) | 82 | ✅ 全部通过 |
| **合计** | **156** | ✅ |

### 新增 ADR

- **ADR-042**：sentence_id 去重 — segment 替换替代追加
- **ADR-043**：前端 display — 纯文本连续展示，剔除每行时间戳
- **ADR-044**：导出格式 — 纯文本散文，无逐行时间戳

---

## 阶段九：转写延迟与准确率优化

**日期：** 2026-06-10

### 问题诊断

用户反馈转写**响应时间过长**、**准确率过低**。经分析发现两个根因：

| # | 根因 | 影响 |
|---|------|------|
| 1 | AudioWorklet 以浏览器默认 128-sample 量子输出（~375 msg/s），每条消息触发一次 ffmpeg 子进程 spawn（Windows ~50-100ms）。管道理论吞吐量远低于消息速率，大量音频在排队中被丢弃或严重滞后 | **延迟过高** |
| 2 | DashScope `paraformer-realtime-v2` 未启用 VAD（静音过滤）、disfluency removal（填充词去除）、punctuation（标点）、ITN（逆文本规范化）等精度增强参数 | **准确率过低** |

### 修复方案

#### 🚀 延迟优化

| 文件 | 改动 | 效果 |
|------|------|------|
| `frontend/public/audio-processor.js` | AudioWorklet 内部累积 4096 samples 后才 `postMessage`（原为每 128 samples 即时发送） | 消息频率 375/s → ~12/s（32x 降低），每条消息携带 ~85ms 音频 |
| `backend/audio_processor.py` | 新增 `FFmpegStreamProcessor` 类 — **持久化 ffmpeg 子进程**，会话期间保持存活，音频通过 stdin/stdout 管道连续流转。追加 `-fflags nobuffer -flags low_delay -avioflags direct` 低延迟参数。原 `convert_to_pcm()` 保留向后兼容 | 消除每个音频块的 ffmpeg spawn 开销（~50-100ms → 0ms），总吞吐量从 ~10 chunks/s 提升到 ~100+ chunks/s |
| `backend/routers/websocket.py` | 使用 `FFmpegStreamProcessor` 替代逐块 `convert_to_pcm()` 调用。处理器在首条音频到达时延迟初始化（获悉浏览器采样率），会话结束时统一清理 | 端到端延迟从可能的 3~10s 降至预期的 0.5~2s |

#### 🎯 准确率优化

| 文件 | 改动 | 效果 |
|------|------|------|
| `backend/asr_client.py` | DashScope start 消息新增 5 个参数：`vad_enabled`（静音过滤）、`disfluency_removal_enabled`（去除 uh/um）、`punctuation_prediction_enabled`（标点）、`inverse_text_normalization_enabled`（数字转写）、`semantic_punctuation_enabled`（语义标点） | 消除静音段干扰、去除填充词、增强可读性 |

### 测试状态

| 层级 | 数量 | 状态 |
|------|------|------|
| 后端 (pytest) | 72 | ✅ 全部通过 |
| 前端 (Vitest) | 81 | ✅ 全部通过 |
| **合计** | **153** | ✅ |

### 新增 ADR

- **ADR-039**：持久化 ffmpeg 子进程替代逐块 spawn
- **ADR-040**：AudioWorklet 采样累积减少消息频率
- **ADR-041**：DashScope 精度增强参数启用

---

## 阶段八：全链路调试与修复

**日期：** 2026-06-09 ~ 2026-06-10

用户首次启动时遇到一连串问题。以下按时间线记录每项修复的根因、方案和影响。

---

### ✅ 修复 1：前端"无法创建会话"——错误信息过于笼统 + 缺少启动前检查

**症状：** 点击"开始"后红色横幅"无法创建会话，请检查网络连接后刷新页面重试"。

**根因：** `useSession.createSession()` 对所有 fetch 失败（网络不通/服务器 500/连接拒绝）使用同一条笼统消息。用户无法判断是后端未启动还是其他原因。

**修复内容：**

| 文件 | 改动 |
|------|------|
| `backend/main.py` | 添加 `lifespan` 启动处理器：校验 `.env` 配置完整性；添加 CORS 中间件；添加 `logging.basicConfig` 使终端可见所有日志 |
| `backend/config.py` | Pydantic v2 迁移：`class Config` → `model_config = SettingsConfigDict(env_file="...")`，消除弃用警告 |
| `frontend/vite.config.js` | `/ws` 路径独立代理；`localhost` → `127.0.0.1` 修复 Windows IPv6 优先级问题；`ws://` → `http://` 修复 WS 代理协议错误 |
| `frontend/src/App.jsx` | 页面加载时自动 `fetch('/api/health')` 检测后端连通性；后端未启动时显示橙色警告横幅（含启动命令 + 重新检测按钮） |
| `frontend/src/hooks/useSession.js` | `createSession` 区分 3 种错误：网络不通 → 提示启动后端；500 → 提示查看终端；其他 → 保留原消息 |

**新增 ADR：** ADR-029（Windows IPv6 兼容性）、ADR-030（启动前健康检查）

---

### ✅ 修复 2：实时转写卡在"转写中…"——ffmpeg 未安装时静默失败

**症状：** 录制中右侧转写区始终显示"转写中…"，没有任何转写结果。

**根因分析（多个子问题链式触发）：**

| # | 子问题 | 影响 |
|---|--------|------|
| 2a | ffmpeg 未安装 | `audio_processor.py` 调 `asyncio.create_subprocess_exec("ffmpeg", ...)` 抛 `FileNotFoundError`，被静默吞掉（`logger.warning`） |
| 2b | `asr_client.py.__aenter__()` 在 try 块外 | DashScope 连接失败时异常直接传播导致 WebSocket 断开，无错误提示 |
| 2c | ASR receiver 异常用 `logger.debug` | 生产环境下 ASR 接收器停止但终端无可见日志 |

**修复内容：**

| 文件 | 改动 |
|------|------|
| `backend/main.py` | `lifespan` 中调用 `shutil.which("ffmpeg")` 检查，不存在则打印中文安装指南并拒绝启动 |
| `backend/routers/websocket.py` | ASR 连接失败时向客户端发送具体错误（区分 API Key/超时/DNS 等）；连续 5 次音频处理失败向客户端发送 warning；ASR receiver 异常级别 `debug` → `warning` |
| `frontend/src/App.jsx` | 新增 `wsError` 状态承接 WebSocket 层的服务端错误/警告，合并到全局 error 横幅 |
| `frontend/src/hooks/useWebSocket.js` | `onmessage` 中新增 `type: "error"` 和 `type: "warning"` 处理，转发到 `onError` 回调 |

**新增 ADR：** ADR-031（ffmpeg 启动前检查）、ADR-032（音频处理错误对客户端可见）

---

### ✅ 修复 3："Session is RECORDING, expected IDLE"——WebSocket 断线重连与状态校验冲突

**症状：** 点"开始"后触发错误：`Session is RECORDING, expected IDLE`。

**根因：**
1. 首次连接 → WebSocket 建立 → 后端 session: IDLE → RECORDING
2. WebSocket 断开（任何原因）→ 后端保持 RECORDING（ADR-017，不自动停止）
3. 前端 `useWebSocket` 断线重连 → 相同 sessionId → 后端拒绝（`state.status != "IDLE"`）

另外，`handleStart` 复用旧 sessionId 也会触发此问题。

**修复内容：**

| 文件 | 改动 |
|------|------|
| `backend/routers/websocket.py` | 连接校验从 `!= "IDLE"` 扩展为 `not in ("IDLE", "RECORDING", "PAUSED")`；重连时保留 `total_recorded_seconds` 不重置 |
| `backend/test_websocket.py` | 旧测试 `test_connect_non_idle_session` 拆分为 3 个：DONE 拒绝、RECORDING 接受（重连）、PAUSED 接受（重连） |
| `frontend/src/App.jsx` | `handleStart` 从 IDLE 状态点"开始"时始终调 `createSession()` 创建新会话，不复用旧 sessionId |

**新增 ADR：** ADR-033（WebSocket 重连允许非 IDLE 状态）

---

### ✅ 修复 4：DashScope 连接失败——websockets v16 参数名变更

**症状：** 点"开始"后前端报错：`BaseEventLoop.create_connection() got an unexpected keyword argument 'extra_headers'`。

**根因：** `websockets` 库从 v13 起将 `connect()` 的参数 `extra_headers` 重命名为 `additional_headers`。当前环境安装的是 v16.0，代码使用了旧参数名。

**修复：** `asr_client.py` 第 61 行：`extra_headers=` → `additional_headers=`

---

### ✅ 修复 5：ffmpeg 报 `Invalid data found when processing input`——裸 PCM 无法自动检测格式

**症状：** ffmpeg 已安装，但每次音频处理都失败：`Invalid data found when processing input`。

**根因：** 前端 AudioWorklet 输出的是**裸 Int16 PCM**（无 WAV 容器头），原 ffmpeg 命令 `ffmpeg -i pipe:0 -ar 16000 -ac 1 -f s16le pipe:1` 的 `-i` 尝试自动检测格式——裸 PCM 无文件头，检测失败。

**修复：** 完整管道改造——将浏览器 `AudioContext.sampleRate` 从前往后传递：

```
前端 AudioContext.sampleRate
  → sendAudio(audioChunk, sampleRate)
    → JSON {"type":"audio", "data":"...", "sampleRate": 48000}
      → 后端 convert_to_pcm(input_bytes, input_sample_rate=48000)
        → ffmpeg -f s16le -ar 48000 -ac 1 -i pipe:0 -ar 16000 -ac 1 -f s16le pipe:1
```

| 文件 | 改动 |
|------|------|
| `backend/audio_processor.py` | `convert_to_pcm()` 新增 `input_sample_rate` 参数（默认 48000）；ffmpeg 命令在 `-i` 前添加 `-f s16le -ar <rate> -ac 1` |
| `frontend/src/hooks/useAudioSender.js` | 创建 AudioContext 时捕获 `ctx.sampleRate` 存入 `sampleRateRef`；`sendAudio(data, sampleRateRef.current)` |
| `frontend/src/hooks/useWebSocket.js` | `sendAudio(audioChunk, sampleRate)` 在 JSON 中加入 `"sampleRate"` 字段 |
| `backend/routers/websocket.py` | 读取 `data["sampleRate"]` 传入 `convert_to_pcm(..., input_sample_rate=...)` |
| `backend/test_websocket_integration.py` | 更新 `assert_called_with` 以匹配新签名 |
| `frontend/src/hooks/useAudioSender.test.js` | 更新 `sendAudio` 断言以接收 sampleRate 参数 |

**新增 ADR：** ADR-034（裸 PCM 传输需显式指定输入格式）

---

### ✅ 修复 6：DashScope 返回 `result-generated` 但无转写结果——JSON 消息路径不匹配

**日期：** 2026-06-10

**症状：** 终端显示 `DashScope msg #2: event=result-generated`，但 `asr_results=0`，转写区始终空白。

**根因：** DashScope Paraformer 实时 API 的实际返回结构与代码预期不同：
- 代码查找：`payload.output.result.is_final` + `payload.output.result.text`
- 实际结构：`payload.output.sentence.sentence_end` + `payload.output.sentence.text`

`_extract_transcript()` 永远找不到 `result` 键，所有转写结果被丢弃。

**DashScope 真实消息格式：**
```json
{
  "header": {"event": "result-generated"},
  "payload": {"output": {"sentence": {
    "sentence_id": 1,
    "text": "Hello world",
    "sentence_end": false,   ← incremental update
    "words": [...]
  }}}
}
```

**修复内容：**
| 文件 | 改动 |
|------|------|
| `backend/asr_client.py` | `_extract_transcript()` 重写：从 `output.sentence` 路径提取，用 `sentence_end` 判断完成 |
| `backend/test_asr_client.py` | 更新 `_make_final_result` / `_make_intermediate_result` 等 helper 函数，mock 正确的消息结构 |
| `backend/test_websocket_integration.py` | `_make_asr_mock` 的 `receive()` 改为 yield dict 而非字符串 |

**新增 ADR：** ADR-036（DashScope Paraformer 消息结构校正）

---

### ✅ 修复 7：转写不显示——只有 `sentence_end=true` 才推送，句子中间停止时永远不显示

**日期：** 2026-06-10

**症状：** 修复 6 后 `asr_results` 仍为 0。所有 `result-generated` 消息的 `sentence_end` 都是 `False`，用户停止录制时句子尚未完成。

**根因：** 原设计（ADR-015）约定"仅取最终结果"——但 DashScope 的"最终"由 `sentence_end` 标记，可能几分钟都不出现。录制 10~20 秒后停止时，DashScope 还在等句子结尾。

**修复：** 移除 `sentence_end` 过滤——现在每个非空文本更新都立即实时推送到前端。用户边录边看到文本流入。

**副作用与处理：**
- 同一条句子每次增量更新（"If" → "If she" → "If she gets"）都生成一个新 segment，转写列表会累积中间版本
- **可接受**：实时反馈优先于列表整洁。后续可加 `sentence_id` 去重（在前端用相同 ID 替换而非追加）

**新增 ADR：** ADR-037（增量转写实时推送，不以句边界为门槛）

---

### ✅ 修复 8：全链路诊断日志增强

**日期：** 2026-06-10

在排查修复 1~7 的过程中，发现多处静默失败点。添加了贯穿整条管道的诊断日志：

| 位置 | 新增日志 | 目的 |
|------|---------|------|
| `asr_client.py` — `__aenter__` | ASR 连接成功 + start 消息详情 | 确认 DashScope 握手成功 |
| `asr_client.py` — `receive()` | 前 5 条原始消息完整 JSON + 后续 result 消息摘要 | 发现消息格式不匹配 |
| `routers/websocket.py` — 音频处理 | 首个原始音频块 `max_sample` + interval 实时 `max_sample` | 发现浏览器静音问题 |
| `routers/websocket.py` — 音频发送 | 首次/每 50 次发送日志含 `sampleRate` + PCM 长度 | 确认音频管道正常 |
| `routers/websocket.py` — ASR 接收 | 每条收到的转写结果含文本内容 | 确认 ASR 输出 |
| `routers/websocket.py` — 断开 | 汇总：`audio_sent` / `asr_results` / `failures` | 一眼看出瓶颈在哪个环节 |
| `routers/websocket.py` — 日志 handler | 独立 `StreamHandler(sys.stderr)` | 确保警告不被 uvicorn 日志配置吞掉 |
| `routers/websocket.py` — ping | `ping` 心跳消息静默忽略 | 消除无意义的 "Unknown message type" 警告 |

---

### 当前测试状态

| 层级 | 数量 | 状态 |
|------|------|------|
| 后端 (pytest) | 72 | ✅ 全部通过 |
| 前端 (Vitest) | 81 | ✅ 全部通过 |
| **合计** | **153** | ✅ |

---

## 阶段一：项目脚手架

### ✅ 步骤 1.1 — 初始化前端项目（Vite + React 18）

**完成日期：** 2026-06-09

**操作摘要：**

1. 在项目根目录创建 `frontend/`，使用 `npm create vite@5 -- --template react` 初始化 React 18 项目。
2. 安装 Tailwind CSS v3 + PostCSS + Autoprefixer，生成 `tailwind.config.js` 和 `postcss.config.js`。
3. 配置 `tailwind.config.js` 的 `content` 字段包含 `./index.html` 和 `./src/**/*.{js,jsx}`。
4. 将 `src/index.css` 替换为 Tailwind 三指令（`@tailwind base/components/utilities`）。
5. 清理 Vite 模板——`App.jsx` 只保留空 `<div>`，删除 `App.css`。
6. `index.html` 的 `<title>` 改为「小鱼视频转写」。
7. 安装测试依赖（Vitest + React Testing Library + jest-dom + jsdom），在 `package.json` 添加 `"test": "vitest run"` 脚本。
8. 配置 `vite.config.js`：Vitest 全局模式 + jsdom 环境 + `setupFiles`；Vite 代理 `/api` → `http://localhost:8000`（含 WebSocket `ws: true`）。
9. 创建 `src/setupTests.js`（导入 `@testing-library/jest-dom`）。

**版本降级说明（Node.js v18.19.0 兼容）：**

| 包 | 计划版本 | 实际版本 | 原因 |
|---|---------|---------|------|
| vite | latest (v8) | 5.4.21 | v8 要求 Node 20+ |
| vitest | latest (v4) | 1.6.1 | v4 要求 Node 20+ |
| jsdom | latest (v29) | 24.1.3 | v29 要求 Node 20+ |
| tailwindcss | v3 | 3.4.19 | v4 变更配置体系且与 Node 18 兼容性差 |

**已创建/修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/package.json` | 修改 | 添加 test 脚本，锁定依赖版本 |
| `frontend/vite.config.js` | 修改 | 添加 server.proxy 和 test 配置 |
| `frontend/tailwind.config.js` | 修改 | 添加 content 扫描路径 |
| `frontend/postcss.config.js` | 新建 | Tailwind + autoprefixer 插件 |
| `frontend/index.html` | 修改 | 标题改为「小鱼视频转写」 |
| `frontend/src/main.jsx` | 不变 | 模板自带，已导入 index.css |
| `frontend/src/index.css` | 重写 | Tailwind 三指令替代 Vite 默认样式 |
| `frontend/src/App.jsx` | 重写 | 清空为最小占位组件 |
| `frontend/src/App.css` | 删除 | 不再需要 |
| `frontend/src/setupTests.js` | 新建 | Vitest 全局 setup |

**验证结果：** ✅ 全部通过
- `npm run dev` → Vite v5.4.21 在 :5173 正常启动
- `npx tailwindcss --help` → v3.4.19 CLI 可用
- `npx vitest run` → 框架正常运行（无测试文件，符合预期）

**后续开发者注意事项：**
- 当前 Node.js 环境为 v18.19.0，后续安装任何新包时需检查引擎兼容性。如需升级到 Node 20+，需同步升级 vite/vitest/jsdom 到最新版。
- Vite 代理已配置：前端 `:5173` 的 `/api/*` 和 `/ws/*` 请求会转发到后端 `:8000`，无需在前端代码中硬编码后端地址。
- Tailwind v3 使用 PostCSS 插件方式集成，非 Vite 插件方式（v4 的 `@tailwindcss/vite`）。

---

### ✅ 步骤 1.2 — 初始化后端项目（FastAPI + Uvicorn）

**完成日期：** 2026-06-09

**操作摘要：**

1. 在项目根目录创建 `backend/`，使用 `python -m venv venv` 创建虚拟环境。
2. 安装核心依赖：`fastapi`、`uvicorn[standard]`、`httpx`、`pydantic`、`pydantic-settings`、`python-multipart`。
3. 安装测试依赖：`pytest`、`pytest-asyncio`。
4. 精简依赖列表写入 `backend/requirements.txt`（8 个直接依赖 + pip 自动解析传递依赖）。
5. 创建 `backend/main.py`：FastAPI 应用实例，`GET /api/health` 返回 `{"status": "ok"}`。
6. 创建 `backend/config.py`：Pydantic Settings 类，从 `../.env` 读取 `api_key`、`model_id`、`base_url`、`dashscope_api_key`。
7. 创建项目根目录 `.gitignore`：排除 `.env`、`venv/`、`node_modules/`、`__pycache__/`、`.idea/`、`*.pyc`、`dist/`。
8. 确认单 worker 启动（不传 `--workers` 参数），确保内存 dict 会话存储不被多进程分裂。

**已创建/修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/main.py` | 新建 | FastAPI 应用入口，含 `/api/health` |
| `backend/config.py` | 新建 | Pydantic Settings，从 `.env` 加载配置 |
| `backend/requirements.txt` | 新建 | 8 个直接依赖的精简列表 |
| `backend/venv/` | 新建 | Python 虚拟环境（Python 3.11.5） |
| `.gitignore` | 新建 | Git 忽略规则 |

**安装的包及版本：**

| 包 | 版本 | 用途 |
|---|------|------|
| fastapi | 0.136.3 | 异步 Web 框架 |
| uvicorn | 0.49.0 | ASGI 服务器（含 websockets、watchfiles 等 standard 扩展） |
| httpx | 0.28.1 | 异步 HTTP 客户端（调用外部 API + 测试） |
| pydantic | 2.13.4 | 数据验证与序列化 |
| pydantic-settings | 2.14.1 | 环境变量加载 |
| python-multipart | 0.0.32 | 表单/文件上传解析 |
| pytest | 9.0.3 | 测试框架 |
| pytest-asyncio | 1.4.0 | 异步测试支持 |

**验证结果：** ✅ 全部通过
- `uvicorn main:app --port 8000` → 服务正常启动
- `curl http://localhost:8000/api/health` → `{"status":"ok"}` (HTTP 200)
- `python -c "from config import Settings; s = Settings(); print(s.model_id)"` → `deepseek-v4-pro`
- `http://localhost:8000/docs` → Swagger UI 自动生成，`/api/health` 可见
- `pytest --version` → 9.0.3 可用
- `.gitignore` 已创建，包含 `.env`、`venv/`、`node_modules/`、`__pycache__/`

**后续开发者注意事项：**
- 配置类 `Settings` 的 `env_file` 路径为 `"../.env"`（相对于 `backend/` 工作目录），因此 uvicorn 必须在 `backend/` 目录下启动。
- 启动命令禁止使用 `--workers` 参数（多 worker 会导致内存 dict 会话不共享）。默认单 worker 即可。
- `.env` 中所有 4 个字段（`API_KEY`、`MODEL_ID`、`BASE_URL`、`DASHSCOPE_API_KEY`）都必须有值，否则应用启动时报错。

---

### ✅ 步骤 1.3 — 验证前后端联通

**完成日期：** 2026-06-09

**操作摘要：**

1. 修改 `frontend/src/App.jsx`，添加 `fetch('/api/health')` 调用。
2. 页面渲染一个连通性检测卡片：加载中显示黄色「检测中…」，成功显示绿色 `HTTP 200`，失败显示红色错误信息。
3. 同时启动后端和前端，浏览器打开 `http://localhost:5173` 验证。

**验证结果：** ✅ 全部通过
- 页面显示绿色 `HTTP 200`，确认前端通过 Vite 代理成功调用后端 `/api/health`
- 浏览器 DevTools Network 面板确认 `/api/health` 请求的 Remote Address 指向 `localhost:8000`（代理生效，非 Vite 自身响应）

**关键确认：**
- Vite 代理配置（`server.proxy`）正确工作，前端无需硬编码后端地址
- Tailwind CSS 已通过 PostCSS 正确编译（构建时类名 tree-shaking 正常）
- 双进程开发环境运转正常：终端 1 跑后端 `:8000`，终端 2 跑前端 `:5173`

**App.jsx 当前内容（后续步骤会替换）：** 一个简单的连通性检测组件，包含 `useState`/`useEffect` + `fetch`。后续步骤将替换为完整的左右两栏布局。

---

### ✅ 阶段一完成 — 项目脚手架全部就绪

**阶段总结：**
- 前后端双进程开发环境已搭建完毕并验证联通
- 前端：React 18 + Vite 5 + Tailwind CSS v3 + Vitest 1
- 后端：FastAPI 0.136 + Uvicorn 0.49 + Pydantic Settings + pytest 9
- 所有依赖版本已锁定（`package.json` / `requirements.txt`）
- `.gitignore` 已配置（密钥和构建产物不提交）

---

## 阶段二：后端核心 — 会话管理与 REST API

### ✅ 步骤 2.1 — 实现会话数据模型与会话存储

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `backend/models.py`，用 Pydantic BaseModel 定义 4 个数据结构：
   - `TranscriptionSegment`：`id`、`start_time`（HH:MM:SS.mmm）、`end_time`、`text`、`language`
   - `VocabularyCard`：`word`、`translation`、`example`、`reading`（Optional，仅日语）
   - `VocabularySummary`：`cards`（list[VocabularyCard]）、`generated_at`（ISO 时间戳）
   - `SessionState`：`session_id`、`language`（en/ja）、`status`（枚举 IDLE→RECORDING→PAUSED→SUMMARIZING→DONE）、`segments`、`summary`（Optional）、`created_at`、`recording_start_time`（Optional float）、`total_recorded_seconds`、`last_resume_time`（Optional float）
   - 使用 `StatusType = Literal["IDLE", "RECORDING", "PAUSED", "SUMMARIZING", "DONE"]` 约束状态枚举
2. 创建 `backend/session_store.py`，实现线程安全的 `SessionStore` 类：
   - 内部 `dict[str, SessionState]` + `threading.Lock` 保护
   - `create(language)` → 生成 UUID，初始化 IDLE 状态，返回 SessionState
   - `get(session_id)` → 返回 SessionState 或 None
   - `update(session_id, **kwargs)` → 通过 `setattr` 更新字段，不存在抛 KeyError
   - `delete(session_id)` → 移除会话
   - 模块级单例 `session_store = SessionStore()` 供路由直接导入
3. 编写 9 个 pytest 测试覆盖全部 CRUD 操作和边界条件。

**已创建/修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/models.py` | 新建 | Pydantic 数据模型（4 个类） |
| `backend/session_store.py` | 新建 | 线程安全的内存 dict 会话存储 + 单例 |
| `backend/test_session_store.py` | 新建 | 9 个测试，覆盖 CRUD + 边界条件 |

**验证结果：** ✅ 9/9 passed

---

### ✅ 步骤 2.2 — 实现 REST API 路由（创建会话、停止、获取总结、导出）

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `backend/routers/__init__.py`（空文件，使 routers/ 成为 Python 包）。
2. 创建 `backend/routers/session.py`，使用 `APIRouter(tags=["session"])` 定义 4 条路由：
   - **`POST /api/session`**：校验 `language` 必为 "en" 或 "ja"（否则 422），调用 session_store.create()，返回 SessionState JSON，status_code=201。
   - **`POST /api/session/{session_id}/stop`**：校验存在（否则 404），将 status 改为 SUMMARIZING，以 `BackgroundTasks` 启动词汇总结后台任务（当前留桩：直接创建空 summary 并设 DONE）。
   - **`GET /api/session/{session_id}/summary`**：校验存在（否则 404），若 summary 为 None 返回 `{"status":"generating"}`，否则返回 `{"status":"done","summary":{...}}`。
   - **`GET /api/session/{session_id}/export`**：校验存在且 status==DONE（否则 400），返回 `PlainTextResponse`，按设计文档 F7 格式组装 TXT（标题行 + 语言 + 导出时间 + 逐条时间戳转写 + 词汇总结区），Content-Disposition 含 attachment。
3. 修改 `backend/main.py`：`app.include_router(session_router, prefix="/api")`。
4. 编写 10 个 pytest 测试，使用 `FastAPI TestClient`，覆盖正常路径、422/404/400 错误、TXT 格式验证（英文和日语含假名场景）。

**已创建/修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/routers/__init__.py` | 新建 | 空包文件 |
| `backend/routers/session.py` | 新建 | 4 条 REST API 路由 |
| `backend/main.py` | 修改 | 注册 session router（prefix="/api"） |
| `backend/test_session_api.py` | 新建 | 10 个测试，覆盖全部路由 |

**验证结果：** ✅ 10/10 passed

**后续开发者注意事项：**
- stop 路由的后台任务当前为占位实现（直接创建空 summary 并置 DONE），步骤 4.2 将替换为实际 LLM 调用。
- Export 路由的文件名格式为 `transcript_{session_id前8位}.txt`。

---

### ✅ 步骤 2.3 — 实现 ffmpeg 音频处理模块

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `backend/audio_processor.py`，实现 `convert_to_pcm()` 异步函数：
   - 使用 `asyncio.create_subprocess_exec` 启动 ffmpeg，通过 stdin/stdout 管道交互，无临时文件落盘。
   - ffmpeg 参数：`-i pipe:0 -ar 16000 -ac 1 -f s16le pipe:1`（任意格式输入 → 16kHz 单声道 s16le PCM 输出）。
   - 超时 5 秒，超时后 kill 子进程并抛出 `TimeoutError`。
   - 空 bytes 输入直接抛出 `ValueError`（不等 ffmpeg 启动）。
   - 非零退出码 → 收集 stderr 并抛出 `RuntimeError`。
2. 编写 7 个 pytest 测试（mock ffmpeg 子进程），覆盖成功转换、输出长度验证、空输入报错、非零退出码、超时处理、stdin 传递正确性。

**已创建/修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/audio_processor.py` | 新建 | ffmpeg 子进程音频转码模块 |
| `backend/test_audio_processor.py` | 新建 | 7 个测试（mock 子进程） |

**验证结果：** ✅ 7/7 passed

**环境状态：** 当前开发环境中 `ffmpeg` 未安装（不在 PATH 中）。代码已就绪，部署前需在目标环境安装 ffmpeg。

---

### ✅ 阶段二完成 — 后端会话管理与 REST API 全部就绪

**阶段总结：**
- 数据模型层（models.py）：4 个 Pydantic 模型，对齐设计文档中的所有数据结构
- 会话存储层（session_store.py）：线程安全的内存 dict，单例模式
- API 层（routers/session.py）：4 条 REST 路由，完整的状态机驱动
- 音频处理层（audio_processor.py）：ffmpeg 管道转码，异步非阻塞
- 测试覆盖：26 个 pytest（9 + 10 + 7），全部通过

**依赖关系：** 阶段二为阶段三（WebSocket + ASR）提供基础——会话存储供 WS 端点读写状态，音频处理器供 WS 端点转换音频后送入 DashScope。

---

## 阶段三：后端核心 — WebSocket 与 ASR 集成

### ✅ 步骤 3.1 — 实现 WebSocket 端点（含状态机与时间戳逻辑）

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `backend/routers/websocket.py`，实现 FastAPI WebSocket 端点 `ws://host/ws/transcribe/{session_id}`：
   - **连接建立阶段**：accept → 校验 session 存在且 IDLE（否则发送 error JSON + close 1008）→ 将 status 改为 RECORDING，初始化 `recording_start_time`、`total_recorded_seconds=0`、`last_resume_time`。
   - **消息处理循环**：接收 JSON，按 type 分派：
     - `audio`：base64 解码 → ffmpeg 转换（`convert_to_pcm`）→ DashScope 发送（`send_audio`）。PAUSED 状态下跳过。
     - `control/pause`：仅在 RECORDING 时有效 → status→PAUSED，累加 `total_recorded_seconds`。
     - `control/resume`：仅在 PAUSED 时有效 → status→RECORDING，设置 `last_resume_time`。
     - 未知 type → 记录 warning 日志并忽略。
   - **断开处理**：RECORDING 时更新 `total_recorded_seconds`，不做 auto-stop。
   - **时间戳格式**：`_format_timestamp(seconds)` → `HH:MM:SS.mmm`，基于 `total_recorded_seconds`（暂停期间不增长）。
   - **辅助函数**：`push_transcription(ws, segment)` 按设计文档 §3.3 格式发送 JSON。
2. 修改 `backend/main.py`：注册 `websocket_router`（无 prefix，WS 路径自带 `/ws`）。
3. 编写 13 个 pytest 测试（mock ffmpeg + DashScope），覆盖连接校验、pause/resume 控制、音频处理管道、时间戳逻辑。

**本步骤最初实现的是占位转写（直接创建假 segment），步骤 3.2 中已替换为真实的音频处理管道（ffmpeg → DashScope）。**

**已创建/修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/routers/websocket.py` | 新建 | WebSocket 端点 + 状态机 + 音频管道集成 |
| `backend/main.py` | 修改 | 注册 websocket_router |
| `backend/test_websocket.py` | 新建 | 13 个测试（mock 外部依赖） |

**验证结果：** ✅ 13/13 passed

---

### ✅ 步骤 3.2 — 集成 DashScope 实时语音识别

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `backend/asr_client.py`，实现 `DashScopeASRClient` 异步上下文管理器：
   - **`__aenter__`**：通过 `websockets` 库连接到 DashScope WebSocket 端点（`wss://dashscope.aliyuncs.com/api-ws/v1/inference/`），Authorization Header 携带 API Key。发送 start-of-stream 任务消息（含 model、language_hints、format=pcm/sample_rate=16000）。
   - **`send_audio(pcm_bytes)`**：异步发送 PCM 16kHz mono s16le 裸流二进制帧。
   - **`receive()`**：异步迭代器，持续接收 DashScope 推送的 JSON 消息；**仅 yield `isFinal: true` 的结果文本**，跳过中间结果、二进制帧和非 result-generated 事件。连接关闭时优雅退出。
   - **`__aexit__`**：发送 finish-task 消息，关闭 WebSocket 连接。
   - **语言映射**：英语/日语均使用 `paraformer-realtime-v2` 模型，通过 `language_hints` 参数区分。
2. 将步骤 3.1 WebSocket 端点中的占位转写替换为实际管道：
   - WS 连接建立后创建 `DashScopeASRClient` 并 `__aenter__`
   - 启动 `asyncio.create_task` 后台任务 `_asr_receiver()`：持续从 DashScope `receive()` 读取，创建 `TranscriptionSegment`（含 ID、时间戳），追加到 session.segments，通过 `push_transcription` 推送给客户端
   - 音频消息处理：base64 解码 → `await convert_to_pcm()` → `await asr.send_audio()`
   - WS 断开时 cancel 后台任务、close ASR 客户端
3. 更新 `backend/requirements.txt`：添加 `websockets==16.0`（实为 uvicorn[standard] 的传递依赖，因直接 import 而显式列出）。
4. 编写 12 个 pytest 测试（mock WebSocket 连接），覆盖初始化(en/ja)、握手消息格式、send_audio 二进制发送、receive 过滤机制（仅 final/跳过中间结果/跳过二进制帧/跳过非 result 事件）、连接关闭、未连接时调用报错。

**已创建/修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/asr_client.py` | 新建 | DashScope ASR WebSocket 客户端（异步上下文管理器） |
| `backend/routers/websocket.py` | 修改 | 占位转写替换为 ffmpeg→DashScope 真实管道 |
| `backend/requirements.txt` | 修改 | 添加 websockets==16.0 |
| `backend/test_asr_client.py` | 新建 | 12 个测试（mock DashScope WebSocket） |

**验证结果：** ✅ 12/12 passed

**后续开发者注意事项：**
- DashScope 端点 URL 和消息协议基于阿里云文档设计，实际部署时需验证格式是否与最新 API 版本一致。
- `send_audio` 是 async 方法，必须在 async 上下文中 `await` 调用。

---

### ✅ 步骤 3.3 — WebSocket 端点集成测试（端到端 mock）

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `backend/test_websocket_integration.py`，将 WebSocket 端点 + ffmpeg 音频处理器 + DashScope ASR 客户端串联测试，**全 mock 无外部依赖**：
   - 使用共享的 `_make_asr_mock(transcriptions)` 工厂函数，创建可配置输出文本的 mock DashScope 实例。
   - 验证方式：通过 session_store 中的 segments 状态来验证管道完整性（避免 TestClient WebSocket 同步 receive 阻塞）。
2. 9 个测试用例：
   - `test_full_audio_flow_segments_stored`：发送 3 条 audio → session.segments 包含 3 条转写，文本与 mock 输出一致。
   - `test_segments_have_timestamps`：每条 segment 的 start_time/end_time 符合 HH:MM:SS.mmm 格式。
   - `test_segments_have_unique_ids`：seg_001/seg_002/seg_003 顺序递增。
   - `test_pause_stops_audio_processing`：暂停后音频不触发 ffmpeg/ASR 调用。
   - `test_resume_continues_audio_processing`：恢复后音频重新流经管道。
   - `test_segments_count_respects_pause`：仅活跃期间的音频产生 segments（暂停期间的被忽略）。
   - `test_ffmpeg_output_feeds_dashscope`：传入 DashScope 的是 ffmpeg 输出（非原始音频）。
   - `test_multiple_audio_chunks_pipeline`：N 个音频块 → N 次 ffmpeg + N 次 ASR 发送。
   - `test_language_propagates_to_asr`：日语 session → DashScopeASRClient 被构造时传入 language="ja"。

**已创建/修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/test_websocket_integration.py` | 新建 | 9 个集成测试（全 mock 管道串联） |

**验证结果：** ✅ 9/9 passed

---

### ✅ 阶段三完成 — WebSocket 端点与 ASR 集成全部就绪

**阶段总结：**
- WebSocket 端点（routers/websocket.py）：完整状态机驱动，连接校验→RECORDING，pause/resume 时间戳控制，音频→ffmpeg→DashScope 管道，后台 ASR 接收器推送转写，断线清理
- DashScope ASR 客户端（asr_client.py）：异步上下文管理器，WebSocket 双向流，PCM s16le 裸流发送，JSON 结果接收（仅 final），语言映射 en/ja
- 全管道集成已验证（mock 测试）：音频→ffmpeg→DashScope→转写→session 存储 的数据流完整跑通
- 测试覆盖：34 个 pytest（13 WS + 12 ASR + 9 integration），全部通过。累计 60 个测试（含阶段二 26 个）

**依赖关系：** 阶段三为阶段四（LLM 词汇总结生成）提供转写文本输入——session.segments 中的全量转写文本将作为 DeepSeek API 的输入。

---

## 阶段四：后端核心 — LLM 词汇总结生成

### ✅ 步骤 4.1 — 实现 DeepSeek LLM 调用客户端

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `backend/llm_client.py`，实现 `generate_vocabulary_summary(transcript, language)` 异步函数：
   - 输入校验：空文本或纯空白字符串直接抛出 `ValueError("无转写内容，无法生成词汇总结")`。
   - System prompt：英语和日语各有独立模板，明确角色（语言学习助手）、任务（提取重要词汇）、输出格式（严格 JSON）、词汇选取标准（频率/语义重要性/学习价值，数量由模型自主判断）、例句来源（原文首次出现的完整句子）。
   - API 调用：使用 `httpx.AsyncClient` 向 `{base_url}/v1/chat/completions` 发送 POST 请求，携带 Authorization Header、model（从 settings 读取）、messages（system + user）、`response_format: {"type": "json_object"}`、temperature=0.3。
   - 超时与重试：30 秒超时，首次超时自动重试 1 次；非超时错误（HTTPError/RequestError/JSON解析失败）不重试。
   - 所有失败最终转为 `RuntimeError("词汇总结生成失败，请稍后重试")`。
2. 响应解析：从 `choices[0].message.content` 提取 JSON → 解析 cards 数组 → 构建 `VocabularyCard` 列表 → 返回带时间戳的 `VocabularySummary`。

**已创建的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/llm_client.py` | 新建 | DeepSeek LLM 客户端，异步函数 + 中英文 system prompt |

**验证结果：** ✅ 6/6 passed

---

### ✅ 步骤 4.2 — 实现词汇总结生成的后台任务

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `backend/summary_generator.py`，实现 `run_summary_generation(session_id)` 异步函数：
   - 从 session_store 获取会话，将所有 `segments` 的 text 按时间顺序拼接为全量文本。
   - 调用 `generate_vocabulary_summary(full_text, language)`。
   - 成功 → `session_store.update(session_id, status="DONE", summary=summary)`。
   - 失败 → status 仍设为 DONE，summary 包含一个错误标记卡片 `[生成失败]` 供前端展示。
2. 修改 `backend/routers/session.py` 的 stop 路由：
   - 移除占位实现（直接创建空 summary 的 `_generate_summary` 内嵌函数）。
   - 替换为 `background_tasks.add_task(run_summary_generation, session_id)`，使用真实的 LLM 后台任务。
   - 更新 docstring 去除"stubbed"描述。
3. 导入更新：`from summary_generator import run_summary_generation` 替代 `from models import VocabularySummary`。

**已创建/修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/summary_generator.py` | 新建 | 词汇总结后台任务（拼接文本→调 LLM→存结果） |
| `backend/routers/session.py` | 修改 | stop 路由的后台任务从占位替换为实际 LLM 调用 |

**验证结果：** ✅ 4/4 passed（含 generator 更新 session + 文本拼接 + 失败处理 + 输出结构）

---

### ✅ 阶段四完成 — LLM 词汇总结生成全部就绪

**阶段总结：**
- LLM 客户端（llm_client.py）：异步调用 DeepSeek API，中英文 system prompt，JSON mode 结构化输出，30s 超时 + 1 次重试，完整错误处理
- 词汇总结后台任务（summary_generator.py）：拼接全量转写文本 → LLM 提取词汇 → 存入 session，失败时存入错误标记卡片
- REST API 集成：stop 路由已接入真实后台任务，链路完整：用户停止 → SUMMARIZING → LLM 生成 → DONE → 前端轮询获取
- 测试覆盖：10 个 pytest（6 llm_client + 4 summary_generator），全部通过。**累计 70 个测试**（阶段二 26 + 阶段三 34 + 阶段四 10）

**后续开发者注意事项：**
- LLM 调用的 system prompt 在 `llm_client.py` 中以模块级常量 `_SYSTEM_PROMPT_EN` / `_SYSTEM_PROMPT_JA` 定义。如需调整词汇提取策略（数量、难度、例句选择标准），修改这些 prompt 即可。
- DeepSeek API 端点假定为 OpenAI 兼容格式（`/v1/chat/completions`）。如果更换为其他 LLM 提供商，只需修改 `_call_deepseek` 中的 URL 拼接和请求格式。
- `response_format: {"type": "json_object"}` 要求模型支持 JSON Mode。如果模型不支持此参数，可以移除该行改为在 prompt 中强调 JSON 输出格式。
- 后台任务失败时 summary 会被设为包含 `[生成失败]` 标记卡片的错误状态，前端可据此展示"生成失败"提示而非空白。
- 当前使用 FastAPI `BackgroundTasks`（进程内），不保证服务器重启后重试。如需持久化任务队列，可迁移到 Celery/Redis。

---

## 阶段五：前端 — 基础 UI 与状态机

### ✅ 步骤 5.1 — 实现浏览器兼容性检测组件

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `frontend/src/components/BrowserCheck.jsx`：
   - 纯特性检测（不解析 User-Agent）：检查 `navigator.mediaDevices` 是否存在 + `getDisplayMedia` 是否为函数。
   - 检测结果通过 `useState` + `useEffect` 管理（null=检测中, true=兼容, false=不兼容）。
   - 不兼容时渲染居中卡片，显示中文文案："当前浏览器不支持屏幕分享功能，请使用 Chrome 或 Edge 浏览器"。
   - 兼容时直接渲染 `children`。
2. 编写 3 个测试：兼容浏览器渲染 children、mediaDevices 不存在时显示警告、getDisplayMedia 非函数时显示警告。

**已创建的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/src/components/BrowserCheck.jsx` | 新建 | 浏览器兼容性检测组件（纯特性检测） |
| `frontend/src/components/BrowserCheck.test.jsx` | 新建 | 3 个测试 |

**验证结果：** ✅ 3/3 passed

---

### ✅ 步骤 5.2 — 实现全局状态管理（状态机 Hook）

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `frontend/src/hooks/useSession.js`，实现自定义 React Hook：
   - **状态**：`sessionId`、`status`（IDLE→RECORDING→PAUSED→SUMMARIZING→DONE）、`language`（默认 en）、`segments`、`summary`、`error`。
   - **状态转换校验**：通过 `VALID_TRANSITIONS` 映射表严格约束合法状态流转，非法转换打印 `console.warn` 并忽略。
   - **方法**（使用 `useCallback` 稳定引用）：
     - `createSession()` → `POST /api/session`，设置 sessionId。
     - `setLanguage(lang)` → 仅在 IDLE 状态可切换。
     - `startRecording()` → IDLE→RECORDING。
     - `pauseRecording()` → RECORDING→PAUSED。
     - `resumeRecording()` → PAUSED→RECORDING。
     - `stopRecording()` → POST stop API → SUMMARIZING。
     - `pollSummary()` → `setInterval` 每 1s 轮询 summary API，done 时→DONE，60s 超时→error。
     - `editSegment(id, newText)` / `deleteSegment(id)` → 仅 DONE 状态可用。
     - `clearError()` → 清除全局错误。
2. 编写 13 个测试，覆盖初始状态、语言切换、会话创建、5 种状态转换、非法转换忽略、轮询完成、非 DONE 时编辑/删除被忽略、clearError。

**已创建的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/src/hooks/useSession.js` | 新建 | 全局状态机 Hook（13 个导出） |
| `frontend/src/hooks/useSession.test.js` | 新建 | 13 个测试 |

**验证结果：** ✅ 13/13 passed

**后续开发者注意事项：**
- `createSession` 在 `startRecording` 前自动调用（见 App.jsx 的 `handleStart`）。页面加载时 session 尚未创建，仅在点击"开始"时创建。
- 轮询使用 `sessionIdRef`（useRef）确保 `setInterval` 回调始终能读到最新的 sessionId，避免闭包陷阱。
- 状态转换表（VALID_TRANSITIONS）集中管理，新增状态时需同步更新该表。

---

### ✅ 步骤 5.3 — 搭建页面主布局（左右两栏）

**完成日期：** 2026-06-09

**操作摘要：**

1. 重写 `frontend/src/App.jsx` 为完整的左右两栏布局（Tailwind CSS Flexbox）：
   - **顶部通栏**：应用标题"🐟 小鱼视频转写" + `LanguageSelector` 组件（英语/日语切换按钮，IDLE 外禁用）。
   - **左侧栏**（40%，min-w-[360px]）：预览区（16:9 灰色占位框，IDLE 显示"点击开始录制以预览"，RECORDING/PAUSED 显示预览占位，SUMMARIZING/DONE 分别显示对应状态文本）+ 三个控制按钮（▶ 开始 / ⏸ 暂停 / ⏹ 停止），按设计文档 §4.2 状态表启用/禁用，暂停时按钮文案变为"▶ 继续"。
   - **右侧栏**（flex-1）：上半部分实时转写区（滚动列表，每条使用 `TranscriptionItem` 组件，DONE 时可编辑），下半部分词汇总结区（SUMMARIZING 时显示骨架屏动画 `SkeletonCard`，DONE 时显示 `VocabularyCard` 网格列表）。
   - **底部**：📥 导出 TXT 按钮（仅 DONE 可用，点击触发 Blob 下载）。
   - **全局错误横幅**：红色背景条 + 关闭按钮 ×，5 秒自动消失。
   - **自动轮询**：`useEffect` 监听 status 变为 SUMMARIZING 时启动 `pollSummary`。
2. `LanguageSelector` 内联为 App.jsx 中的私有组件（简单到无需独立文件）。
3. `SkeletonCard` 使用 Tailwind `animate-pulse` 实现骨架屏动画。
4. 编写 10 个测试：标题存在、语言选择器默认英语、非 IDLE 时禁用语言选择器、按钮状态逻辑（3 种场景）、SUMMARIZING 时骨架屏动画、导出按钮 DONE 才可用、IDLE 提示文案。

**已创建/修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/src/App.jsx` | 重写 | 完整左右两栏布局 + 状态驱动 UI + 错误处理 |
| `frontend/src/App.test.jsx` | 新建 | 10 个测试（mock BrowserCheck + fetch） |

**验证结果：** ✅ 10/10 passed

---

### ✅ 步骤 5.4 — 实现词汇卡片组件

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `frontend/src/components/VocabularyCard.jsx`：
   - Props: `word`、`translation`、`example`、`reading`（可选）。
   - 默认折叠态显示原词 + 翻译，日语卡片额外显示假名 reading。
   - 点击卡片展开/收起例句（📖 图标 + 斜体引号格式）。
   - 支持键盘操作（Enter/Space 切换展开）。
   - 使用 Tailwind 卡片样式：圆角、边框、阴影、hover 效果。
2. 编写 6 个测试：word/translation 渲染、reading 存在时显示、reading 缺失时不显示、例句默认隐藏、点击展开/收起、例句格式验证。

**已创建的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/src/components/VocabularyCard.jsx` | 新建 | 可展开词汇卡片组件 |
| `frontend/src/components/VocabularyCard.test.jsx` | 新建 | 6 个测试 |

**验证结果：** ✅ 6/6 passed

---

### ✅ 步骤 5.5 — 实现转写文本编辑组件

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `frontend/src/components/TranscriptionItem.jsx`：
   - Props: `segment`（含 id/startTime/text）、`onEdit`、`onDelete`、`editable`。
   - 显示时间戳（等宽字体 `[HH:MM:SS.mmm]`）+ 文本。
   - 编辑按钮 ✏️ 和删除按钮 🗑 仅在 `editable=true` 时显示（hover 时出现，默认透明）。
   - 点击 ✏️ 进入编辑模式：文本转为 `<input>`，自动聚焦 + 光标移到末尾。
   - Enter 确认修改（调用 `onEdit`），Escape 取消并恢复原文。
   - 空文本不触发 onEdit。
2. 编写 7 个测试：时间戳+文本渲染、非 editable 时图标不可见、editable 时图标可见、进入编辑模式、确认编辑调用 onEdit、取消编辑恢复文本、删除调用 onDelete。

**已创建的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/src/components/TranscriptionItem.jsx` | 新建 | 可编辑转写条目组件 |
| `frontend/src/components/TranscriptionItem.test.jsx` | 新建 | 7 个测试 |

**验证结果：** ✅ 7/7 passed

---

### ✅ 阶段五完成 — 前端基础 UI 与状态机全部就绪

**阶段总结：**
- 浏览器兼容性检测（BrowserCheck）：纯特性检测，不兼容时显示明确中文提示
- 全局状态机（useSession）：13 个导出（5 个状态 + 8 个操作），严格状态转换校验，API 调用 + 轮询
- 页面主布局（App.jsx）：左右两栏，状态驱动 UI（5 种状态 × 4 个区域），骨架屏动画，错误横幅
- 词汇卡片（VocabularyCard）：展开/收起例句，日语假名支持，键盘可访问
- 转写编辑（TranscriptionItem）：原地编辑，Enter 确认 / Escape 取消，hover 显示操作图标
- **测试覆盖：39 个前端测试，全部通过。累计 109 个测试（后端 70 + 前端 39）**

**后续开发者注意事项：**
- App.jsx 的 `handleStart` 中会先 `createSession()` 再 `startRecording()`。当前 createSession 使用真实的 `POST /api/session`，要求后端已启动。测试中通过 mock fetch 规避。
- 预览区当前显示占位文本，实际视频画面在步骤 6.1（useScreenCapture）接入。
- TranscriptionItem 的编辑/删除图标默认透明（`opacity-0 group-hover:opacity-100`），仅在鼠标悬停时显示，减少视觉干扰。
- LanguageSelector 按钮在非 IDLE 时添加 `cursor-not-allowed opacity-50` 样式。
- 骨架屏使用 Tailwind 的 `animate-pulse` 实现，两个占位卡片在 SUMMARIZING 时显示。

---

## 阶段六：前端 — 屏幕采集与 WebSocket 连接

### ✅ 步骤 6.1 — 实现屏幕采集 Hook

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `frontend/src/hooks/useScreenCapture.js`：
   - `startCapture()`：调用 `navigator.mediaDevices.getDisplayMedia({ video: true, audio: true })`，弹出浏览器屏幕选择器。
   - 用户取消（AbortError）→ 返回 null，不设置 error。
   - 浏览器不支持（NotSupportedError）→ 设置中文 error："当前浏览器不支持屏幕分享功能，请使用 Chrome 或 Edge 浏览器"。
   - 其他异常 → 设置通用 error："无法获取屏幕权限，请检查浏览器设置"。
   - 提取音频轨道：若 `getAudioTracks()` 返回空数组 → 设置 warning："未检测到系统音频，请确认勾选了「分享系统音频」"。
   - `stopCapture()`：停止所有轨道（`track.stop()`），清空 mediaStream、warning、error。
   - 使用 `useRef` 保持 stream 引用，防止闭包陷阱。
2. 编写 8 个测试（mock getDisplayMedia）覆盖全部路径。

**已创建的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/src/hooks/useScreenCapture.js` | 新建 | 屏幕采集 Hook（getDisplayMedia 封装） |
| `frontend/src/hooks/useScreenCapture.test.js` | 新建 | 8 个测试 |

**验证结果：** ✅ 8/8 passed

---

### ✅ 步骤 6.2 — 实现 WebSocket 客户端 Hook

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `frontend/src/hooks/useWebSocket.js`，管理后端 WebSocket 连接：
   - **连接管理**：当 `status` 变为 RECORDING/PAUSED 且 `sessionId` 存在时，建立 WebSocket 连接。URL 使用当前 host 动态构建（`ws://host/ws/transcribe/{sessionId}`），适配开发/生产环境。
   - **断线重连**：关闭时若 status 仍在 RECORDING/PAUSED，自动重连，最多 3 次（间隔 2s）。3 次失败后调用 `onError` 提示"连接已断开，请检查网络后刷新页面重试"。
   - **消息收发**：
     - `sendAudio(audioChunk)`：将 ArrayBuffer 编码为 base64 后发送 `{"type":"audio","data":"..."}` 消息。使用分块编码（8KB/chunk）避免大缓冲区调用栈溢出。
     - `sendControl(action)`：发送 `{"type":"control","action":"pause"|"resume"}`。
     - 接收消息：解析 JSON，`type: "transcription"` 时调用 `onTranscription` 回调传递 segment。
   - **心跳机制**：每 30s 发送 `{"type":"ping"}` 保持连接活跃。
   - **状态追踪**：使用 `useRef` 保持 status 最新值，确保 `onclose` 回调读取到正确状态（避免闭包陷阱）。
   - **意图标记**：`intentionalCloseRef` 区分主动关闭和网络断线，防止主动关闭时触发重连。
2. 编写 9 个测试（mock 全局 WebSocket 类）。

**已创建的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/src/hooks/useWebSocket.js` | 新建 | WebSocket 客户端 Hook（连接/重连/心跳/消息收发） |
| `frontend/src/hooks/useWebSocket.test.js` | 新建 | 9 个测试 |

**验证结果：** ✅ 9/9 passed

**实现注意事项：**
- 为兼容 fake timers 测试，心跳 `setInterval` 保持 30000ms。测试中使用 `vi.advanceTimersByTimeAsync(5)` 而非 `runAllTimersAsync` 来避免捕获心跳定时器导致无限循环。
- `onopen` 回调中**不重置** `reconnectCountRef`。重试计数仅在 `disconnect()`（主动关闭）时归零，确保连续掉线能正确触发错误上报。

---

### ✅ 步骤 6.3 — 实现音频采集与发送循环

**完成日期：** 2026-06-09

**操作摘要：**

1. 创建 `frontend/public/audio-processor.js`（AudioWorklet 处理器）：
   - 注册 `pcm-processor`：在专用音频渲染线程运行。
   - `process(inputs)` 从第一个输入通道读取 Float32 采样（范围 [-1, 1]）。
   - 转换为 Int16 PCM 小端序：`clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff`。
   - 通过 `this.port.postMessage(buffer, [buffer])` 将 ArrayBuffer 零拷贝传递到主线程。
   - 缓冲区大小默认 128 samples（由浏览器决定），处理器对任意大小均正确。
   - 始终返回 `true` 保持处理器活跃。

2. 创建 `frontend/src/hooks/useAudioSender.js`，组合 AudioContext + AudioWorklet → WebSocket：
   - **Setup**（status=RECORDING + mediaStream 存在时）：
     - 创建 `AudioContext`，通过 `audioWorklet.addModule('/audio-processor.js')` 加载处理器。
     - 从 mediaStream 创建 `MediaStreamAudioSourceNode` + `AudioWorkletNode('pcm-processor')`。
     - 管道连接：source → worklet →（无输出，仅提取数据）。
     - worklet 的 `port.onmessage` 将 Int16 PCM ArrayBuffer 直接传递给 `sendAudio`（无需额外编码，WebSocket 层负责 base64）。
     - 若 AudioContext 因自动播放策略挂起，调用 `resume()`。
   - **Pause**（status→PAUSED）：调用 `AudioContext.suspend()` 暂停音频处理。
   - **Resume**（PAUSED→RECORDING）：调用 `AudioContext.resume()` 恢复。
   - **Teardown**（离开 RECORDING/PAUSED 或 mediaStream 消失）：断开所有节点 → `AudioContext.close()` → 清理引用。
   - **关键设计决策**：不使用 effect cleanup 函数处理状态转换（React cleanup 在 deps 变化时先销毁再重建，会破坏 pause/resume 转换）。改为在 effect body 中显式判断状态分支处理。仅 unmount 时通过独立的 `useEffect(() => { return () => teardown() }, [teardown])` 清理。

3. 编写 8 个测试（mock AudioContext + AudioWorklet + MediaStream）。

**已创建的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/public/audio-processor.js` | 新建 | AudioWorklet 处理器（Float32→Int16 PCM，专用线程运行） |
| `frontend/src/hooks/useAudioSender.js` | 新建 | 音频管道 Hook（AudioContext→Worklet→WebSocket） |
| `frontend/src/hooks/useAudioSender.test.js` | 新建 | 8 个测试 |

**验证结果：** ✅ 8/8 passed

---

### ✅ 阶段六完成 — 屏幕采集与 WebSocket 连接全部就绪

**阶段总结：**
- 屏幕采集（useScreenCapture）：getDisplayMedia 封装，用户取消/权限拒绝/无音频轨道等全部路径覆盖，中文错误提示
- WebSocket 客户端（useWebSocket）：完整连接生命周期管理，base64 编码发送，断线重连（最多 3 次），心跳保活，状态追踪通过 ref 避免闭包陷阱
- 音频管道（audio-processor.js + useAudioSender）：AudioWorklet（非弃用的 createScriptProcessor）实现 Float32→Int16 PCM 转换，AudioContext 生命周期管理（suspend/resume/close），前端不重采样（由后端 ffmpeg 统一处理）
- 前端不硬编码后端地址：WebSocket URL 从 `window.location.host` 动态构建，适配开发（Vite 代理）和生产（反向代理）环境
- **测试覆盖：25 个前端测试（8 + 9 + 8），全部通过。累计 134 个测试（后端 70 + 前端 64）**

**后续开发者注意事项：**
- `audio-processor.js` 放在 `public/` 目录，Vite dev server 作为静态文件提供服务。AudioWorklet 通过 `/audio-processor.js` URL 加载。生产构建时需确保该文件被复制到构建输出目录。
- `useAudioSender` 的 effect 不使用 React 默认的 cleanup 模式（deps 变化时先 cleanup 再 re-run）。pause/resume 通过显式状态分支处理，teardown 仅在离开活跃状态或 unmount 时触发。这是有意为之——如需修改 effect 逻辑，务必理解这个设计。
- `sendAudio` 中的 base64 编码使用分块方式（8KB/chunk），避免对大 ArrayBuffer 调用 `String.fromCharCode.apply` 导致调用栈溢出。
- `useWebSocket` 的 `onclose` 通过 `statusRef` 读取最新 status（而非闭包中的旧值），确保重连判断基于实时状态。
- 心跳 `setInterval` 在 WebSocket 连接成功后启动，在 onclose 和 disconnect 时清除。测试时需注意 fake timers 与 setInterval 的交互——使用小步长 `advanceTimersByTimeAsync(n)` 而非 `runAllTimersAsync()`。

---

## 阶段七：前端 — 集成与导出

### ✅ 步骤 7.1 — App 顶层集成（串联所有 Hook 和组件）

**完成日期：** 2026-06-09

**操作摘要：**

1. 重写 `frontend/src/App.jsx`，集成所有 4 个 Hook：
   - **useSession**：全局状态 + 操作方法（含新增的 `addSegment` 和 `exportTxt`）
   - **useScreenCapture**：startCapture / stopCapture / mediaStream / error / warning
   - **useWebSocket**：sendAudio / sendControl + onTranscription 回调 + onError 回调
   - **useAudioSender**：自动连接 AudioContext → AudioWorklet → WebSocket 管道
2. 完整交互流程：
   - 点击「开始」→ createSession() → 若成功返回 sid → startCapture() → 若有 stream → startRecording()
   - 点击「暂停/继续」→ pauseRecording()/resumeRecording() + sendControl
   - 点击「停止」→ stopCapture() → stopRecording() → pollSummary() 轮询
   - 轮询到 summary 完成 → DONE → 词汇卡片渲染 + 编辑/导出启用
3. 视频预览：video 元素通过 ref 绑定 mediaStream，autoPlay muted playsInline
4. 错误横幅：合并 sessionError 和 captureError，5s 自动消失，可手动关闭
5. 警告横幅：captureWarning（无系统音频）显示黄色横幅
6. createSession 返回值改为返回 session_id | null，使 handleStart 能判断会话是否创建成功

**修改的关键文件：**

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/src/App.jsx` | 重写 | 集成 4 个 Hook，完整 start/pause/resume/stop 流程，视频预览，错误/警告横幅 |
| `frontend/src/App.test.jsx` | 修改 | 添加 useScreenCapture/useWebSocket/useAudioSender 模块级 mock |
| `frontend/src/hooks/useSession.js` | 修改 | createSession 返回 session_id|null；新增 addSegment；新增 exportTxt |

**验证结果：** App.test.jsx 10/10 passed ✅

---

### ✅ 步骤 7.2 — 实现 TXT 导出功能

**完成日期：** 2026-06-09

**操作摘要：**

1. 在 `useSession.js` 新增 `exportTxt()` 方法：
   - 调用 GET /api/session/{id}/export
   - Blob → createObjectURL → 临时锚点 download=小鱼视频转写_导出.txt → click → revokeObjectURL
   - 失败时设置 error: "导出失败，请稍后重试"
2. App.jsx 的导出按钮改为调用 exportTxt()（之前是内联的 handleExport）
3. 按钮在 DONE 外状态为灰色禁用 + tooltip

**验证结果：** useSession.test.js 17/17 passed (含 2 个新增 exportTxt 测试) ✅

---

### ✅ 步骤 7.3 — 错误处理与用户提示

**完成日期：** 2026-06-09

**操作摘要：**

1. 已有错误处理机制整合（6 种错误场景全覆盖）：
   - 创建会话 API 失败 → "无法创建会话，请检查网络连接后刷新页面重试"
   - 停止转写 API 失败 → "停止失败，请稍后重试"
   - 词汇总结轮询超时（60s）→ "词汇总结生成超时，请刷新页面后重试"
   - WebSocket 断线 3 次重连失败 → "连接已断开，请检查网络后刷新页面重试"
   - 屏幕采集被拒绝 → "无法获取屏幕权限，请检查浏览器设置"
   - 导出失败 → "导出失败，请稍后重试"
2. 错误展示：App 顶部红色横幅 + 关闭按钮（×），5s 自动消失
3. 警告展示（非阻塞）：黄色横幅用于无系统音频提示
4. handleStart 通过 createSession 返回值判断是否继续
5. useWebSocket 未知消息类型打印 console.warn

**验证结果：** App.integration.test.jsx 13/13 passed ✅

---

### ✅ 阶段七完成 — 前端集成与导出全部就绪

**阶段总结：**
- App 顶层集成：4 个 Hook 完整串联，视频预览 + 音频管道 + WebSocket + 状态机全链路贯通
- TXT 导出：封装到 useSession.exportTxt()，Blob 下载模式，完整错误处理
- 错误处理：6 种错误场景全覆盖，红色横幅 + 黄色警告 + 自动消失 + 手动关闭
- 状态安全：createSession 返回会话 ID，允许调用方判断是否成功
- **测试覆盖：新增 19 个前端测试（13 集成 + 4 useSession + 2 addSegment），全部通过。累计 151 个测试（后端 70 + 前端 81）**

**后续开发者注意事项：**
- App.test.jsx 将 useScreenCapture/useWebSocket/useAudioSender 全部 mock 为 no-op，仅测试 UI 布局和按钮状态逻辑。完整交互流程测试在 App.integration.test.jsx 中。
- handleStart 流程：createSession → 检查返回值 → startCapture → 检查 stream → startRecording。任一步骤失败即中止。
- exportTxt 测试使用真实锚点元素（document.createElement）以便 jsdom 的 appendChild 正常工作。
- 错误横幅自动消失使用 setTimeout（5s），在 fake timers 测试中需相应推进时间。
