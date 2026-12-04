"""路由层的请求体上限：超限请求在 multipart 解析把整个请求体落盘之前就被拒绝，且不再继续读取。"""

import asyncio

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from unittest.mock import MagicMock

from copernicus.body_limit import limit_route_body
from copernicus.error_handlers import register_error_handlers
from copernicus.routers import compliance, evaluation

_AUDIT_PATH = "/api/v1/tasks/compliance_audit"
_CHUNK = 64 * 1024


@pytest.fixture
def app(mock_task_store: MagicMock) -> FastAPI:
    app = FastAPI()
    app.state.task_store = mock_task_store
    app.state.rule_store = MagicMock()
    app.include_router(compliance.router)
    app.include_router(evaluation.router)
    register_error_handlers(app)
    return app


def _audit_body_limit() -> int:
    from copernicus.routers.compliance import (
        _MAX_RULES_FILE_BYTES,
        _MAX_TRANSCRIPT_BYTES,
        _MULTIPART_OVERHEAD_BYTES,
    )

    return _MAX_RULES_FILE_BYTES + _MAX_TRANSCRIPT_BYTES + _MULTIPART_OVERHEAD_BYTES


def _call_asgi(app: FastAPI, path: str, headers: dict[str, str], body_chunks) -> tuple[int, bytes, dict]:
    """直接按 ASGI 协议调用 app。body_chunks 是惰性的字节串序列，记录实际被取走的量。"""
    chunks = iter(body_chunks)
    pulled = {"messages": 0, "bytes": 0}
    response = {"status": None, "body": b""}
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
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


def _multipart(boundary: str, fields: dict[str, bytes], files: dict[str, bytes]) -> bytes:
    parts = []
    for name, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
            + value
            + b"\r\n"
        )
    for name, value in files.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="rules.csv"\r\n'
            "Content-Type: text/csv\r\n\r\n".encode()
            + value
            + b"\r\n"
        )
    return b"".join(parts) + f"--{boundary}--\r\n".encode()


class TestAuditBodyLimit:
    MULTIPART = {"content-type": "multipart/form-data; boundary=limit"}

    def test_declared_oversize_is_rejected_without_reading_the_body(self, app, mock_task_store):
        status, body, pulled = _call_asgi(
            app, _AUDIT_PATH, {**self.MULTIPART, "content-length": str(_audit_body_limit() + 1)},
            [b"x" * _CHUNK] * 10,
        )

        assert status == 413
        assert pulled == {"messages": 0, "bytes": 0}
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_undeclared_oversize_stops_being_read_right_after_the_limit(self, app, mock_task_store):
        # 没有 Content-Length：请求体一直有下一块，服务端必须在刚过上限时停止读取
        status, body, pulled = _call_asgi(app, _AUDIT_PATH, self.MULTIPART, iter(lambda: b"x" * _CHUNK, b""))

        assert status == 413
        assert _audit_body_limit() < pulled["bytes"] <= _audit_body_limit() + _CHUNK
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_request_within_the_limit_reaches_the_endpoint(self, app, mock_task_store):
        mock_task_store.submit_compliance_audit.return_value = "c" * 32
        payload = _multipart("limit", {"transcript": b'[{"text": "hello"}]'}, {"rules_file": b"1,rule\n"})

        status, _, _ = _call_asgi(
            app, _AUDIT_PATH,
            {**self.MULTIPART, "content-length": str(len(payload))},
            [payload],
        )

        assert status == 202
        mock_task_store.submit_compliance_audit.assert_called_once()

    def test_oversize_via_test_client_is_413(self, app, mock_task_store):
        client = TestClient(app)
        r = client.post(
            _AUDIT_PATH,
            data={"transcript": '[{"text": "hello"}]'},
            files={"rules_file": ("rules.csv", b"1,rule\n" * 400_000, "text/csv")},
        )

        assert r.status_code == 413
        mock_task_store.submit_compliance_audit.assert_not_called()


class TestEvaluationBodyLimit:
    def test_invalid_utf_8_transcript_is_422_not_500(self, app, mock_task_store):
        r = TestClient(app).post(
            "/api/v1/evaluate/transcript/async", content=b"\xff\xfe\x00", headers={"content-type": "text/plain"}
        )

        assert r.status_code == 422
        mock_task_store.submit_text_evaluation.assert_not_called()

    def test_oversized_text_form_is_413_and_not_submitted(self, app, mock_task_store):
        from copernicus.routers.evaluation import _MAX_TEXT_BYTES, _MULTIPART_OVERHEAD_BYTES

        r = TestClient(app).post(
            "/api/v1/evaluate/text/async",
            data={"text": "a" * (_MAX_TEXT_BYTES + _MULTIPART_OVERHEAD_BYTES + 1)},
        )

        assert r.status_code == 413
        mock_task_store.submit_text_evaluation.assert_not_called()


class TestLimitRouteBody:
    def test_unknown_route_is_an_error_at_import_time(self):
        router = APIRouter(prefix="/api/v1")

        @router.post("/known")
        async def known() -> dict:
            return {}

        with pytest.raises(LookupError):
            limit_route_body(router, "/unknown", 1024)

    def test_other_routes_on_the_same_router_are_not_limited(self, app):
        # /evaluate/transcript/async 的上限是 500 KB；同一 router 上的 /templates 不受影响
        app.state.template_manager = MagicMock()
        client = TestClient(app)
        assert client.get("/api/v1/templates").status_code == 200

    def test_endpoints_are_still_registered_with_their_paths(self, app):
        paths = app.openapi()["paths"]
        assert _AUDIT_PATH in paths
        assert "/api/v1/evaluate/text/async" in paths
        assert "/api/v1/evaluate/transcript/async" in paths
