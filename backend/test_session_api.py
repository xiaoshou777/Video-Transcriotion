"""Tests for REST API routes (routers/session.py)."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from main import app
from models import SessionState, TranscriptionSegment, VocabularyCard, VocabularySummary
from session_store import session_store


@pytest.fixture
def client() -> TestClient:
    """Return a FastAPI TestClient."""
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clear_store() -> None:
    """Clear the session store before each test."""
    # Reach into the singleton and clear it
    session_store._sessions.clear()


# ---------------------------------------------------------------------------
# Session creation
# ---------------------------------------------------------------------------


class TestCreateSession:
    def test_create_session_en(self, client: TestClient) -> None:
        """POST /api/session with language=en returns 201, status IDLE, language en."""
        resp = client.post("/api/session", json={"language": "en"})
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "IDLE"
        assert data["language"] == "en"
        assert "session_id" in data

    def test_create_session_ja(self, client: TestClient) -> None:
        """POST /api/session with language=ja returns 201."""
        resp = client.post("/api/session", json={"language": "ja"})
        assert resp.status_code == 201
        assert resp.json()["language"] == "ja"

    def test_create_session_invalid_language(self, client: TestClient) -> None:
        """POST /api/session with language=zh returns 422."""
        resp = client.post("/api/session", json={"language": "zh"})
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Stop session
# ---------------------------------------------------------------------------


class TestStopSession:
    def test_stop_nonexistent_session(self, client: TestClient) -> None:
        """POST /api/session/{id}/stop returns 404 for non-existent ID."""
        resp = client.post("/api/session/not-exist/stop")
        assert resp.status_code == 404

    def test_stop_existing_session(self, client: TestClient) -> None:
        """POST /api/session/{id}/stop returns 200 and advances status past IDLE."""
        create_resp = client.post("/api/session", json={"language": "en"})
        session_id = create_resp.json()["session_id"]

        # Verify initial status
        state = session_store.get(session_id)
        assert state is not None
        assert state.status == "IDLE"

        resp = client.post(f"/api/session/{session_id}/stop")
        assert resp.status_code == 200
        assert resp.json()["status"] == "SUMMARIZING"

        # Verify session left IDLE (may be SUMMARIZING or DONE depending on
        # whether the background placeholder task has already completed)
        state = session_store.get(session_id)
        assert state is not None
        assert state.status in ("SUMMARIZING", "DONE")


# ---------------------------------------------------------------------------
# Get summary
# ---------------------------------------------------------------------------


class TestGetSummary:
    def test_get_summary_generating(self, client: TestClient) -> None:
        """After stopping, GET summary returns {"status": "generating"} before
        the background task completes."""
        create_resp = client.post("/api/session", json={"language": "en"})
        session_id = create_resp.json()["session_id"]
        client.post(f"/api/session/{session_id}/stop")

        resp = client.get(f"/api/session/{session_id}/summary")
        assert resp.status_code == 200

        # Background task may have already completed, so accept both states
        data = resp.json()
        assert data["status"] in ("generating", "done")

    def test_get_summary_nonexistent(self, client: TestClient) -> None:
        """GET /api/session/{id}/summary returns 404 for non-existent ID."""
        resp = client.get("/api/session/ghost/summary")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Export transcript
# ---------------------------------------------------------------------------


class TestExportTranscript:
    def test_export_before_done(self, client: TestClient) -> None:
        """GET /api/session/{id}/export returns 400 when status is not DONE."""
        create_resp = client.post("/api/session", json={"language": "en"})
        session_id = create_resp.json()["session_id"]

        resp = client.get(f"/api/session/{session_id}/export")
        assert resp.status_code == 400

    def test_export_after_done(self, client: TestClient) -> None:
        """GET /api/session/{id}/export returns 200 with TXT when status DONE."""
        create_resp = client.post("/api/session", json={"language": "en"})
        session_id = create_resp.json()["session_id"]

        # Manually set session to DONE with segments and summary
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        session_store.update(
            session_id,
            status="DONE",
            segments=[
                TranscriptionSegment(
                    id="seg_001",
                    start_time="00:00:01.000",
                    end_time="00:00:03.500",
                    text="This is a test sentence.",
                    language="en",
                ),
                TranscriptionSegment(
                    id="seg_002",
                    start_time="00:00:04.000",
                    end_time="00:00:06.200",
                    text="Another sentence here.",
                    language="en",
                ),
            ],
            summary=VocabularySummary(
                cards=[
                    VocabularyCard(
                        word="test",
                        translation="测试",
                        example="This is a test sentence.",
                    ),
                    VocabularyCard(
                        word="sentence",
                        translation="句子",
                        example="This is a test sentence.",
                    ),
                ],
                generated_at=now,
            ),
        )

        resp = client.get(f"/api/session/{session_id}/export")
        assert resp.status_code == 200
        content_type = resp.headers.get("content-type", "")
        assert "text/plain" in content_type
        content_disp = resp.headers.get("content-disposition", "")
        assert "attachment" in content_disp

        # Verify TXT content structure — clean prose, no per-line timestamps
        text = resp.text
        assert "小鱼视频转写" in text
        assert "This is a test sentence" in text
        assert "Another sentence here" in text
        # Continuous flowing text: segments joined with spaces
        assert "This is a test sentence. Another sentence here." in text
        # Recording time range is present as metadata
        assert "00:00:01.000" in text
        assert "00:00:06.200" in text
        assert "重要词汇总结" in text
        assert "test" in text
        assert "测试" in text

    def test_export_japanese_with_reading(self, client: TestClient) -> None:
        """Export with Japanese vocab includes reading in output."""
        create_resp = client.post("/api/session", json={"language": "ja"})
        session_id = create_resp.json()["session_id"]

        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        session_store.update(
            session_id,
            status="DONE",
            segments=[
                TranscriptionSegment(
                    id="seg_001",
                    start_time="00:00:01.000",
                    end_time="00:00:03.500",
                    text="毎日日本語を勉強しています。",
                    language="ja",
                ),
            ],
            summary=VocabularySummary(
                cards=[
                    VocabularyCard(
                        word="勉強",
                        reading="べんきょう",
                        translation="学习",
                        example="毎日日本語を勉強しています。",
                    ),
                ],
                generated_at=now,
            ),
        )

        resp = client.get(f"/api/session/{session_id}/export")
        assert resp.status_code == 200
        assert "べんきょう" in resp.text
        assert "学习" in resp.text
