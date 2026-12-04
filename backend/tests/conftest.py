from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import asyncio

import pytest
from fastapi.testclient import TestClient

from copernicus.services.pipeline import PipelineService
from copernicus.services.task_store import TaskStore


@pytest.fixture(autouse=True)
def isolated_upload_dir(tmp_path, monkeypatch):
    """表单上传会先落盘到 upload_dir/.incoming：测试不能写进真实的 uploads 目录。"""
    from copernicus.config import settings

    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")


@pytest.fixture
def mock_client() -> MagicMock:
    return MagicMock()


@pytest.fixture
def mock_pipeline() -> MagicMock:
    """Create a mocked PipelineService for router tests."""
    pipeline = MagicMock(spec=PipelineService)
    pipeline.asr = MagicMock()
    pipeline.llm_reachable = AsyncMock(return_value=True)
    return pipeline


@pytest.fixture
def mock_task_store() -> MagicMock:
    """Create a mocked TaskStore for task router tests."""
    store = MagicMock(spec=TaskStore)
    store.lookup_by_hash.return_value = None
    store.submit_transcript.return_value = "test-task-id"
    store.submit_standard_minutes.return_value = "test-task-id"
    store.get.return_value = None
    store.persistence.persist_media.return_value = Path("/tmp/test.wav")
    return store


@pytest.fixture
def test_app(mock_pipeline: MagicMock, mock_task_store: MagicMock):
    """Create a test FastAPI app with mocked dependencies."""
    from fastapi import FastAPI
    from copernicus.routers.transcription import router as transcription_router
    from copernicus.routers.task import limited_router as task_limited_router
    from copernicus.routers.task import router as task_router

    app = FastAPI()
    app.state.pipeline = mock_pipeline
    app.state.task_store = mock_task_store
    app.include_router(transcription_router)
    app.include_router(task_router)
    app.include_router(task_limited_router)
    return app


@pytest.fixture
def client(test_app) -> TestClient:
    return TestClient(test_app)


def call_asgi(
    app, path: str, headers: dict[str, str], body_chunks, method: str = "POST"
) -> tuple[int, bytes, dict]:
    """直接按 ASGI 协议调用 app，用于 TestClient 无法表达的请求（例如不带 Content-Length 的流式请求体）。

    body_chunks 是惰性的字节串序列；返回 (状态码, 响应体, 实际取走的消息数与字节数)。
    """
    chunks = iter(body_chunks)
    pulled = {"messages": 0, "bytes": 0}
    response = {"status": None, "body": b""}
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": ("testclient", 123),
        "server": ("testserver", 80),
    }

    async def receive():
        try:
            chunk = next(chunks)
        except StopIteration:
            # 请求体发完后按 ASGI 约定先给一个空的结束消息，之后才是断开
            return {"type": "http.request", "body": b"", "more_body": False}
        pulled["messages"] += 1
        pulled["bytes"] += len(chunk)
        return {"type": "http.request", "body": chunk, "more_body": True}

    async def send(message):
        if message["type"] == "http.response.start":
            response["status"] = message["status"]
        elif message["type"] == "http.response.body":
            response["body"] += message.get("body", b"")

    asyncio.run(app(scope, receive, send))
    return response["status"], response["body"], pulled
