"""纯文本评估入口的请求体上限：超限请求必须在读取过程中就被拒绝，而不是读完才判断。"""

import asyncio

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from copernicus.error_handlers import register_error_handlers
from copernicus.routers.evaluation import (
    _MAX_TRANSCRIPT_BYTES,
    limited_router as evaluation_limited_router,
    router as evaluation_router,
)


class _CountingRequest:
    """记录流上实际被取走的字节数。"""

    def __init__(self, total: int, chunk: int = 64 * 1024) -> None:
        self._total, self._chunk, self.consumed = total, chunk, 0
        self.headers: dict[str, str] = {}  # 未声明 Content-Length

    async def stream(self):
        remaining = self._total
        while remaining > 0:
            size = min(self._chunk, remaining)
            self.consumed += size
            yield b"a" * size
            remaining -= size


class TestTranscriptBodyLimit:
    @pytest.fixture
    def client(self, mock_task_store) -> TestClient:
        app = FastAPI()
        app.state.task_store = mock_task_store
        app.include_router(evaluation_router)
        app.include_router(evaluation_limited_router)
        register_error_handlers(app)
        return TestClient(app)

    def test_oversized_body_is_413_and_not_submitted(self, client, mock_task_store):
        r = client.post(
            "/api/v1/evaluate/transcript/async",
            content=b"a" * (_MAX_TRANSCRIPT_BYTES + 1),
            headers={"content-type": "text/plain"},
        )
        assert r.status_code == 413
        mock_task_store.submit_text_evaluation.assert_not_called()

    def test_oversized_body_is_rejected_before_it_is_fully_read(self, mock_task_store):
        from copernicus.routers.evaluation import submit_transcript_evaluation_task

        request = _CountingRequest(total=_MAX_TRANSCRIPT_BYTES * 8)
        with pytest.raises(HTTPException) as exc:
            asyncio.run(submit_transcript_evaluation_task(request, store=mock_task_store))

        assert exc.value.status_code == 413
        # 取走的字节数刚过上限就停止，远小于请求体总长
        assert _MAX_TRANSCRIPT_BYTES < request.consumed <= _MAX_TRANSCRIPT_BYTES + request._chunk

    def test_body_at_the_limit_is_accepted(self, client, mock_task_store):
        mock_task_store.submit_text_evaluation.return_value = "c" * 32
        body = "好" * 100  # 300 字节，远低于上限
        r = client.post(
            "/api/v1/evaluate/transcript/async", content=body.encode(), headers={"content-type": "text/plain"}
        )
        assert r.status_code == 202
        assert mock_task_store.submit_text_evaluation.call_args.args[0] == body
