# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

小鱼视频转写 — Web 应用，帮助外语学习者通过屏幕录制实时转写英语/日语视频内容，并在停止后自动生成重要词汇总结。

## 技术栈

| 层 | 选型 |
|---|------|
| 前端 | React 18 + Vite + Tailwind CSS |
| 后端 | FastAPI (Python 3.11+) + Uvicorn |
| ASR | DashScope (阿里云) |
| LLM | DeepSeek API（模型由 `.env` 中 `MODEL_ID` 指定） |
| 配置 | `.env` + Pydantic Settings |
| 存储 | 无持久化，会话数据存内存 `dict` |

## 启动方式

```bash
# 后端
cd backend && uvicorn main:app --port 8000

# 前端 (Vite 自动 proxy /api/* → :8000)
cd frontend && npm run dev
```

## 架构要点

- **WebSocket 长连接**传输音频流（`getDisplayMedia` 采集系统音频 → ffmpeg 转 PCM 16kHz → DashScope 流式识别）
- **状态机**：IDLE → RECORDING → PAUSED → SUMMARIZING → DONE
- **LLM 调用仅一次**：停止转写后，全量文本送 DeepSeek 生成词汇总结（JSON 结构化输出），数量由 AI 自主判断
- **编辑与总结解耦**：手动编辑转写文本不影响已生成的词汇总结
- **无用户系统**：`session_id (UUID)` 隔离不同浏览器 Tab
- **不持久化**：刷新/关闭页面数据即丢失，导出仅支持 TXT

## 关键约束

- 仅支持 Chrome 90+ / Edge 90+（需系统音频分享能力），不兼容浏览器直接提示，不做降级
- 仅输出英语/日语原文，不做中文翻译
- 日语词汇需额外生成假名（reading）
- 暂停时时间戳计时器停止，跳过暂停间隔
- 不做最大录制时长硬限制

## 设计文档

详见 `memory-bank/design-document.md`（功能需求、页面布局、API 设计）和 `memory-bank/tech-stack.md`（技术选型理由）。

## 重要提示

- 写任何代码前必须完整阅读 memory-bank/architecture.md
- 写任何代码前必须完整阅读 memory-bank/design-document.md
- 每完成一个重大功能或里程碑后，必须更新 memory-bank/architecture.md

