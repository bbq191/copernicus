"""路由层的请求体上限：超限请求在 multipart 解析把整个请求体落盘之前就被拒绝，且不再继续读取。"""

import io
import itertools
import struct
import zipfile

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from unittest.mock import MagicMock

from copernicus.body_limit import body_limited
from copernicus.error_handlers import register_error_handlers
from copernicus.routers import compliance, evaluation, task
from tests.conftest import call_asgi

_AUDIT_PATH = "/api/v1/tasks/compliance_audit"
_MEDIA_FORM_PATHS = ["/api/v1/tasks/standard_minutes", "/api/v1/tasks/transcript"]
_CHUNK = 64 * 1024


@pytest.fixture
def app(mock_task_store: MagicMock) -> FastAPI:
    """只挂路由，不配规则库：用于请求体上限的测试。"""
    app = FastAPI()
    app.state.task_store = mock_task_store
    app.state.rule_store = MagicMock()
    app.include_router(compliance.router)
    app.include_router(compliance.limited_router)
    app.include_router(evaluation.router)
    app.include_router(evaluation.limited_router)
    app.include_router(task.router)
    app.include_router(task.limited_router)
    register_error_handlers(app)
    return app


def _audit_body_limit() -> int:
    from copernicus.routers.compliance import (
        _MAX_RULES_FILE_BYTES,
        _MAX_TRANSCRIPT_BYTES,
        _MULTIPART_OVERHEAD_BYTES,
    )

    return _MAX_RULES_FILE_BYTES + _MAX_TRANSCRIPT_BYTES + _MULTIPART_OVERHEAD_BYTES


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
        status, body, pulled = call_asgi(
            app, _AUDIT_PATH, {**self.MULTIPART, "content-length": str(_audit_body_limit() + 1)},
            [b"x" * _CHUNK] * 10,
        )

        assert status == 413
        assert pulled == {"messages": 0, "bytes": 0}
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_undeclared_oversize_stops_being_read_right_after_the_limit(self, app, mock_task_store):
        # 没有 Content-Length：请求体一直有下一块，服务端必须在刚过上限时停止读取
        head = (
            '--limit\r\nContent-Disposition: form-data; name="rules_file"; filename="rules.csv"\r\n'
            "Content-Type: text/csv\r\n\r\n"
        ).encode()
        status, body, pulled = call_asgi(
            app, _AUDIT_PATH, self.MULTIPART, itertools.chain([head], iter(lambda: b"x" * _CHUNK, b""))
        )

        assert status == 413
        assert _audit_body_limit() < pulled["bytes"] <= _audit_body_limit() + _CHUNK
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_request_within_the_limit_reaches_the_endpoint(self, app, mock_task_store):
        mock_task_store.submit_compliance_audit.return_value = "c" * 32
        payload = _multipart("limit", {"transcript": b'[{"text": "hello"}]'}, {"rules_file": b"1,rule\n"})

        status, _, _ = call_asgi(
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


class TestMediaFormBodyLimit:
    """音视频表单入口：请求体超过上传限额加余量时，在 multipart 落盘之前就被路由层拒绝。"""

    MULTIPART = {"content-type": "multipart/form-data; boundary=limit"}
    UPLOAD_HEAD = (
        '--limit\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
        "Content-Type: audio/wav\r\n\r\n"
    ).encode()

    @pytest.fixture
    def small_limit(self, monkeypatch) -> int:
        from copernicus.config import settings

        monkeypatch.setattr(settings, "max_upload_size_mb", 1)  # 上限按运行配置在每次请求时读取
        return 1024 * 1024 + task._MULTIPART_OVERHEAD_BYTES

    @pytest.mark.parametrize("path", _MEDIA_FORM_PATHS)
    def test_declared_oversize_is_rejected_without_reading_the_body(self, app, mock_task_store, small_limit, path):
        status, _, pulled = call_asgi(
            app, path, {**self.MULTIPART, "content-length": str(small_limit + 1)},
            [b"x" * _CHUNK] * 10,
        )

        assert status == 413
        assert pulled == {"messages": 0, "bytes": 0}
        mock_task_store.submit_standard_minutes.assert_not_called()
        mock_task_store.submit_transcript.assert_not_called()

    @pytest.mark.parametrize("path", _MEDIA_FORM_PATHS)
    def test_undeclared_oversize_stops_being_read_right_after_the_limit(
        self, app, mock_task_store, small_limit, path
    ):
        status, _, pulled = call_asgi(
            app, path, self.MULTIPART, itertools.chain([self.UPLOAD_HEAD], iter(lambda: b"x" * _CHUNK, b""))
        )

        assert status == 413
        assert small_limit < pulled["bytes"] <= small_limit + _CHUNK
        mock_task_store.submit_standard_minutes.assert_not_called()
        mock_task_store.submit_transcript.assert_not_called()

    @pytest.mark.parametrize("path", _MEDIA_FORM_PATHS)
    def test_request_within_the_limit_reaches_the_endpoint(self, app, mock_task_store, small_limit, path):
        payload = (
            self.UPLOAD_HEAD
            + b"RIFF" * 100
            + "\r\n--limit--\r\n".encode()
        )

        status, _, _ = call_asgi(
            app, path, {**self.MULTIPART, "content-length": str(len(payload))}, [payload]
        )

        assert status == 202

    def test_the_limit_follows_the_configured_upload_size(self):
        from copernicus.config import settings

        assert task._upload_body_limit() == settings.max_upload_size_bytes + task._MULTIPART_OVERHEAD_BYTES

    def test_media_form_endpoints_live_on_the_limited_router(self):
        limited_paths = {route.path for route in task.limited_router.routes}
        plain_paths = {route.path for route in task.router.routes}
        assert set(_MEDIA_FORM_PATHS) <= limited_paths
        assert not set(_MEDIA_FORM_PATHS) & plain_paths
        assert all(route.max_body_bytes is task._upload_body_limit for route in task.limited_router.routes)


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


class TestBodyLimited:
    def test_limit_applies_to_a_plain_endpoint(self):
        router = APIRouter(route_class=body_limited(1000))

        @router.post("/limited")
        async def limited() -> dict:
            return {"ok": True}

        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)

        assert client.post("/limited", content=b"a" * 1000).status_code == 200
        assert client.post("/limited", content=b"a" * 1001).status_code == 413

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


def _zip_with(name: str, payload: bytes) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, payload)
    return buf.getvalue()


class TestUnparsableRulesFilesAre422:
    """解析器对损坏文件抛出的异常类型很分散，不能有任何一种漏成 500。"""

    def test_overlong_rule_number_in_csv(self, api_with_rules, mock_task_store):
        r = api_with_rules.post(
            _AUDIT_PATH,
            data={"transcript": '[{"text": "hello"}]'},
            files={"rules_file": ("rules.csv", b"9" * 5000 + b" rule\n", "text/csv")},
        )

        assert r.status_code == 422
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_xlsx_with_broken_xml(self, api_with_rules, mock_task_store):
        broken = _zip_with("xl/workbook.xml", b"<workbook><sheet ")
        r = api_with_rules.post(
            _AUDIT_PATH,
            data={"transcript": '[{"text": "hello"}]'},
            files={"rules_file": ("rules.xlsx", broken, "application/octet-stream")},
        )

        assert r.status_code == 422
        assert "无法解析" in r.json()["detail"]

    def test_xlsx_that_expands_beyond_the_limit_is_413(self, api_with_rules, mock_task_store, monkeypatch):
        from copernicus.services import rule_file_parser

        monkeypatch.setattr(rule_file_parser, "MAX_XLSX_UNPACKED_BYTES", 64 * 1024)
        # 压缩后只有几 KB，解压后是 1 MB 的零
        packed = _zip_with("xl/worksheets/sheet1.xml", b"\x00" * (1024 * 1024))
        assert len(packed) < 64 * 1024

        r = api_with_rules.post(
            _AUDIT_PATH,
            data={"transcript": '[{"text": "hello"}]'},
            files={"rules_file": ("rules.xlsx", packed, "application/octet-stream")},
        )

        assert r.status_code == 413
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_xlsx_that_undersells_its_expansion_is_still_rejected(
        self, api_with_rules, mock_task_store, monkeypatch
    ):
        """中央目录里的解压后大小可以随手改小；解压上限按实际读出的字节算，不看这个声明值。"""
        from copernicus.services import rule_file_parser

        monkeypatch.setattr(rule_file_parser, "MAX_XLSX_UNPACKED_BYTES", 64 * 1024)
        packed = _zip_with("xl/worksheets/sheet1.xml", b"\x00" * (1024 * 1024))
        with zipfile.ZipFile(io.BytesIO(packed)) as archive:
            info = archive.infolist()[0]
        assert info.file_size > 64 * 1024  # 真实解压量确实超限
        forged = _rewrite_central_directory_size(packed, uncompressed=1)

        r = api_with_rules.post(
            _AUDIT_PATH,
            data={"transcript": '[{"text": "hello"}]'},
            files={"rules_file": ("rules.xlsx", forged, "application/octet-stream")},
        )

        assert r.status_code == 422  # 声明值对不上，压缩包本身被判定为损坏；不会走到解析成功
        assert "无法解析" in r.json()["detail"]
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_non_object_transcript_entries_are_422(self, api_with_rules, mock_task_store):
        r = api_with_rules.post(
            _AUDIT_PATH,
            data={"transcript": '["plain text"]'},
            files={"rules_file": ("rules.csv", b"1,rule\n", "text/csv")},
        )

        assert r.status_code == 422
        assert "JSON objects" in r.json()["detail"]
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_deeply_nested_transcript_json_is_422_not_500(self, api_with_rules, mock_task_store):
        r = api_with_rules.post(
            _AUDIT_PATH,
            data={"transcript": "[" * 100_000 + "]" * 100_000},
            files={"rules_file": ("rules.csv", b"1,rule\n", "text/csv")},
        )

        assert r.status_code == 422
        assert "nested" in r.json()["detail"]
        mock_task_store.submit_compliance_audit.assert_not_called()


def _rewrite_central_directory_size(packed: bytes, *, uncompressed: int) -> bytes:
    """只改中央目录里“解压后大小”这一个字段，压缩数据本身保持不变。"""
    start = packed.rfind(b"PK\x01\x02")
    assert start > 0
    header = bytearray(packed[start:])
    struct.pack_into("<I", header, 24, uncompressed)
    return packed[:start] + bytes(header)


@pytest.fixture
def api_with_rules(mock_task_store: MagicMock, tmp_path) -> TestClient:
    """与实际应用一致地挂上全部合规路由，并配上真实的规则库。"""
    from copernicus.services.rule_store import RuleStore

    app = FastAPI()
    app.state.task_store = mock_task_store
    app.state.rule_store = RuleStore(tmp_path / "rules")
    app.include_router(compliance.router)
    app.include_router(compliance.limited_router)
    register_error_handlers(app)
    return TestClient(app)
