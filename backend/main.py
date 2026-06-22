import asyncio
import logging
import shutil
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Configure logging to stderr so all errors are visible in the terminal
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stderr,
)

from routers.session import router as session_router
from routers.websocket import router as websocket_router

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan — validate configuration & prerequisites on startup
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Startup/shutdown handler — validates config & system prerequisites."""
    # 1. Validate .env configuration
    try:
        from config import settings  # noqa: F401 — triggers Pydantic validation

        logger.info("Configuration loaded successfully")
        logger.info("  MODEL_ID: %s", settings.model_id)
        logger.info("  BASE_URL: %s", settings.base_url)
        logger.info(
            "  API_KEY: %s...",
            settings.api_key[:10] if len(settings.api_key) > 10 else "***",
        )
        logger.info(
            "  DASHSCOPE_API_KEY: %s...",
            settings.dashscope_api_key[:10]
            if len(settings.dashscope_api_key) > 10
            else "***",
        )
    except Exception as exc:
        logger.critical("Configuration validation failed: %s", exc)
        print(
            "\n❌ 配置错误：无法加载 .env 文件或缺少必需的配置项。\n"
            "   请确认项目根目录存在 .env 文件，并包含以下字段：\n"
            "   - API_KEY\n"
            "   - MODEL_ID\n"
            "   - BASE_URL\n"
            "   - DASHSCOPE_API_KEY\n",
            file=sys.stderr,
        )
        raise

    # 2. Check ffmpeg is installed (critical for audio pipeline)
    _ffmpeg_path = shutil.which("ffmpeg")
    if _ffmpeg_path is None:
        print(
            "\n❌ 环境错误：未检测到 ffmpeg。\n"
            "   ffmpeg 是音频转码的必要工具，实时转写功能依赖它。\n\n"
            "   Windows 安装方法：\n"
            "   1. 下载 ffmpeg: https://ffmpeg.org/download.html\n"
            "   2. 解压到某个目录（如 C:\\ffmpeg）\n"
            "   3. 将 bin 目录添加到系统 PATH 环境变量\n"
            "   4. 重新打开终端，运行 ffmpeg -version 验证\n\n"
            "   或使用 winget: winget install ffmpeg\n\n"
            "   安装完成后请重启后端服务。\n",
            file=sys.stderr,
        )
        raise RuntimeError("ffmpeg not found in PATH")
    logger.info("  ffmpeg: %s", _ffmpeg_path)

    # 3. Check audio-processor.js exists (required by frontend AudioWorklet)
    import os
    _processor_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "frontend", "public", "audio-processor.js",
    )
    if not os.path.isfile(_processor_path):
        logger.warning(
            "audio-processor.js not found at %s — frontend audio pipeline will fail",
            _processor_path,
        )

    yield  # Application runs here
    logger.info("Application shutting down")


app = FastAPI(
    title="小鱼视频转写",
    version="1.0.0",
    lifespan=lifespan,
)

# ---------------------------------------------------------------------------
# CORS — allow all origins in development; restrict in production
# ---------------------------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(session_router, prefix="/api")
app.include_router(websocket_router)  # WS routes already have /ws prefix


@app.get("/api/health")
async def health():
    return {"status": "ok"}
