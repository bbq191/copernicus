import asyncio
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fastapi import HTTPException

from copernicus.error_handlers import register_error_handlers
from copernicus.routers.compliance import limited_router as compliance_limited_router
from copernicus.routers.compliance import router as compliance_router
from copernicus.schemas.compliance import (
    ComplianceReport,
    ComplianceResponse,
    ComplianceRule,
    CustomRuleCreate,
    Violation,
)
from copernicus.services.rule_store import RuleStore


def _violation(rule_id: int, ts: int, **kw) -> Violation:
    return Violation(
        rule_id=rule_id,
        rule_content="规则",
        reason="原因",
        confidence=0.9,
        timestamp_ms=ts,
        **kw,
    )


def _response(violations: list[Violation]) -> dict:
    resp = ComplianceResponse(
        rules=[ComplianceRule(id=1, content="规则")],
        report=ComplianceReport(
            total_rules=1, total_segments_checked=1, violations=violations
        ),
        processing_time_ms=1.0,
    )
    return resp.model_dump(mode="json")


@pytest.fixture
def api(mock_task_store: MagicMock, tmp_path) -> TestClient:
    app = FastAPI()
    app.state.task_store = mock_task_store
    app.state.rule_store = RuleStore(tmp_path / "rules")
    app.include_router(compliance_router)
    app.include_router(compliance_limited_router)
    register_error_handlers(app)
    return TestClient(app)


_TRANSCRIPT = '[{"text": "你好"}]'


class TestSubmitComplianceAudit:
    def test_rules_file_takes_the_csv_path(self, api, mock_task_store):
        mock_task_store.submit_compliance_audit.return_value = "task-1"
        r = api.post(
            "/api/v1/tasks/compliance_audit",
            data={"transcript": _TRANSCRIPT},
            files={"rules_file": ("r.csv", b"1,content", "text/csv")},
        )
        assert r.status_code == 202
        kwargs = mock_task_store.submit_compliance_audit.call_args.kwargs
        assert kwargs["rules_filename"] == "r.csv" and kwargs["use_rule_library"] is False

    def test_no_file_and_no_library_flag_is_422(self, api):
        r = api.post("/api/v1/tasks/compliance_audit", data={"transcript": _TRANSCRIPT})
        assert r.status_code == 422

    def test_library_flag_without_any_enabled_rule_is_422(self, api):
        r = api.post(
            "/api/v1/tasks/compliance_audit",
            data={"transcript": _TRANSCRIPT, "use_rule_library": "true"},
        )
        assert r.status_code == 422

    def test_library_flag_with_an_enabled_rule_submits(self, api, mock_task_store):
        app: FastAPI = api.app
        app.state.rule_store.create_rule(
            CustomRuleCreate(
                title="t", content="c", category="forbidden_phrase", check_mode="semantic"
            )
        )
        mock_task_store.submit_compliance_audit.return_value = "task-2"

        r = api.post(
            "/api/v1/tasks/compliance_audit",
            data={"transcript": _TRANSCRIPT, "use_rule_library": "true"},
        )
        assert r.status_code == 202
        kwargs = mock_task_store.submit_compliance_audit.call_args.kwargs
        assert kwargs["use_rule_library"] is True

    def test_disabled_only_library_is_422(self, api):
        app: FastAPI = api.app
        rule = app.state.rule_store.create_rule(
            CustomRuleCreate(
                title="t", content="c", category="forbidden_phrase", check_mode="semantic"
            )
        )
        from copernicus.schemas.compliance import CustomRuleUpdate

        app.state.rule_store.update_rule(rule.id, CustomRuleUpdate(enabled=False))

        r = api.post(
            "/api/v1/tasks/compliance_audit",
            data={"transcript": _TRANSCRIPT, "use_rule_library": "true"},
        )
        assert r.status_code == 422

    def test_rules_file_wins_over_library_flag(self, api, mock_task_store):
        app: FastAPI = api.app
        app.state.rule_store.create_rule(
            CustomRuleCreate(
                title="t", content="c", category="forbidden_phrase", check_mode="semantic"
            )
        )
        mock_task_store.submit_compliance_audit.return_value = "task-3"

        r = api.post(
            "/api/v1/tasks/compliance_audit",
            data={"transcript": _TRANSCRIPT, "use_rule_library": "true"},
            files={"rules_file": ("r.csv", b"1,content", "text/csv")},
        )
        assert r.status_code == 202
        kwargs = mock_task_store.submit_compliance_audit.call_args.kwargs
        assert kwargs["use_rule_library"] is False  # 提供了文件，库开关不生效

    def test_duplicate_csv_ids_are_422_and_do_not_submit(self, api, mock_task_store):
        from copernicus.services.rule_registry import RuleRegistry

        first = RuleRegistry.builtin_by_id(12).content
        second = RuleRegistry.builtin_by_id(13).content
        payload = f"77{first}\n77{second}\n".encode()
        response = api.post(
            "/api/v1/tasks/compliance_audit",
            data={"transcript": _TRANSCRIPT},
            files={"rules_file": ("rules.csv", payload, "text/csv")},
        )
        assert response.status_code == 422
        assert response.status_code != 500
        body = response.json()
        assert body["code"] == "duplicate_rule_id"
        assert "77" in body["detail"]
        assert "不会自动改号" in body["detail"]
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_duplicate_library_ids_are_422_and_do_not_submit(self, api, mock_task_store, tmp_path):
        import json

        store = api.app.state.rule_store
        first = store.create_rule(
            CustomRuleCreate(title="甲", content="第一条", category="behavioral", check_mode="exact")
        )
        second = store.create_rule(
            CustomRuleCreate(title="乙", content="第二条", category="behavioral", check_mode="semantic")
        )
        path = tmp_path / "rules" / f"{second.id}.json"
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved["id"] = first.id
        path.write_text(json.dumps(saved), encoding="utf-8")

        response = api.post(
            "/api/v1/tasks/compliance_audit",
            data={"transcript": _TRANSCRIPT, "use_rule_library": "true"},
        )
        assert response.status_code == 422
        assert response.json()["code"] == "duplicate_rule_id"
        assert str(first.id) in response.json()["detail"]
        mock_task_store.submit_compliance_audit.assert_not_called()


class TestViolationIds:
    def test_ids_assigned_and_unique_even_for_same_time_and_rule(self):
        # 旧的 violationKey = timestamp_ms-rule_id 在此场景会冲突
        report = ComplianceReport(
            total_rules=1,
            total_segments_checked=1,
            violations=[_violation(1, 1000), _violation(1, 1000)],
        )
        ids = [v.id for v in report.violations]
        assert all(ids)
        assert len(set(ids)) == 2

    def test_existing_ids_preserved(self):
        report = ComplianceReport(
            total_rules=1,
            total_segments_checked=1,
            violations=[_violation(1, 1000, id="custom")],
        )
        assert report.violations[0].id == "custom"

    def test_legacy_data_without_ids_gets_deterministic_ids(self):
        raw = _response([_violation(1, 1), _violation(2, 2)])
        for v in raw["report"]["violations"]:
            v.pop("id")
        first = ComplianceResponse.model_validate(raw)
        second = ComplianceResponse.model_validate(raw)
        assert [v.id for v in first.report.violations] == [
            v.id for v in second.report.violations
        ]


class TestUpdateViolationStatuses:
    def _setup(self, store: MagicMock, violations: list[Violation]) -> None:
        store.persistence.load_json.return_value = _response(violations)

    def _saved(self, store: MagicMock) -> ComplianceResponse:
        saved = store.persistence.save_json.call_args.args[2]
        return saved

    def test_update_by_violation_id(self, api, mock_task_store):
        self._setup(mock_task_store, [_violation(1, 1000), _violation(2, 2000)])

        r = api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"violation_id": "v0002", "status": "confirmed"}]},
        )

        assert r.status_code == 200
        assert r.json() == {"ok": True, "updated": 1, "missing": [], "compliance_score": 94.0}
        statuses = [v.status for v in self._saved(mock_task_store).report.violations]
        assert statuses == ["pending", "confirmed"]

    def test_legacy_index_still_supported(self, api, mock_task_store):
        self._setup(mock_task_store, [_violation(1, 1000), _violation(2, 2000)])

        r = api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"index": 0, "status": "rejected"}]},
        )

        assert r.json()["updated"] == 1
        statuses = [v.status for v in self._saved(mock_task_store).report.violations]
        assert statuses == ["rejected", "pending"]

    def test_unknown_targets_reported_as_missing(self, api, mock_task_store):
        self._setup(mock_task_store, [_violation(1, 1000)])

        r = api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={
                "updates": [
                    {"violation_id": "nope", "status": "confirmed"},
                    {"index": 99, "status": "confirmed"},
                ]
            },
        )

        assert r.json() == {
            "ok": True, "updated": 0, "missing": ["nope", "99"], "compliance_score": 97.0
        }

    def test_update_requires_a_target(self, api, mock_task_store):
        self._setup(mock_task_store, [_violation(1, 1000)])

        r = api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"status": "confirmed"}]},
        )

        assert r.status_code == 422

    def test_missing_compliance_json_is_404(self, api, mock_task_store):
        mock_task_store.persistence.load_json.return_value = None

        r = api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"violation_id": "v0001", "status": "confirmed"}]},
        )

        assert r.status_code == 404


class TestReviewTrailAndScore:
    def _saved(self, store: MagicMock) -> ComplianceResponse:
        return store.persistence.save_json.call_args.args[2]

    def test_confirm_records_time_and_note(self, api, mock_task_store):
        mock_task_store.persistence.load_json.return_value = _response([_violation(1, 1000)])

        api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"violation_id": "v0001", "status": "confirmed", "note": " 已核实原文 "}]},
        )

        v = self._saved(mock_task_store).report.violations[0]
        assert v.status == "confirmed"
        assert v.reviewed_at is not None
        assert v.review_note == "已核实原文"

    def test_back_to_pending_clears_trail(self, api, mock_task_store):
        reviewed = _violation(
            1, 1000, status="rejected", reviewed_at="2026-01-01T00:00:00+00:00", review_note="误报"
        )
        mock_task_store.persistence.load_json.return_value = _response([reviewed])

        api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"violation_id": "v0001", "status": "pending"}]},
        )

        v = self._saved(mock_task_store).report.violations[0]
        assert v.reviewed_at is None and v.review_note is None

    def test_rejected_violation_no_longer_deducts_score(self, api, mock_task_store):
        mock_task_store.persistence.load_json.return_value = _response(
            [_violation(1, 1000, severity="high"), _violation(2, 2000, severity="medium")]
        )

        r = api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"violation_id": "v0001", "status": "rejected"}]},
        )

        assert r.json()["compliance_score"] == 92.0  # 仅剩 medium 扣 8 分
        assert self._saved(mock_task_store).report.compliance_score == 92.0

    def test_note_length_limited(self, api, mock_task_store):
        mock_task_store.persistence.load_json.return_value = _response([_violation(1, 1000)])
        r = api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"violation_id": "v0001", "status": "rejected", "note": "x" * 501}]},
        )
        assert r.status_code == 422


class TestAssignment:
    def _saved(self, store: MagicMock) -> ComplianceResponse:
        return store.persistence.save_json.call_args.args[2]

    def test_assign_without_status_does_not_touch_review_state(self, api, mock_task_store):
        mock_task_store.persistence.load_json.return_value = _response([_violation(1, 1000)])

        r = api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"violation_id": "v0001", "assignee": "张三", "due_at": "2026-01-01T00:00:00+00:00"}]},
        )

        assert r.status_code == 200
        v = self._saved(mock_task_store).report.violations[0]
        assert v.assignee == "张三" and v.due_at == "2026-01-01T00:00:00+00:00"
        assert v.status == "pending" and v.reviewed_at is None  # 没碰复核状态

    def test_empty_string_clears_assignment(self, api, mock_task_store):
        mock_task_store.persistence.load_json.return_value = _response(
            [_violation(1, 1000, assignee="张三", due_at="2026-01-01T00:00:00+00:00")]
        )

        api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"violation_id": "v0001", "assignee": "", "due_at": ""}]},
        )

        v = self._saved(mock_task_store).report.violations[0]
        assert v.assignee is None and v.due_at is None

    def test_resending_same_status_does_not_bump_reviewed_at(self, api, mock_task_store):
        """指派等场景会把当前状态原样回传，状态没变时不该刷新复核时间（否则看起来像刚刚复核过）。"""
        mock_task_store.persistence.load_json.return_value = _response(
            [_violation(1, 1000, status="confirmed", reviewed_at="2026-01-01T00:00:00+00:00")]
        )

        api.patch(
            "/api/v1/tasks/t/compliance/violations",
            json={"updates": [{"violation_id": "v0001", "status": "confirmed", "assignee": "张三"}]},
        )

        v = self._saved(mock_task_store).report.violations[0]
        assert v.reviewed_at == "2026-01-01T00:00:00+00:00"
        assert v.assignee == "张三"


class TestTodos:
    def test_lists_pending_violations_assigned_to_the_given_person_sorted_by_due_at(
        self, api, mock_task_store
    ):
        mock_task_store.persistence.scan_compliance_reports.return_value = [
            (
                "task-a",
                _response(
                    [
                        _violation(1, 1000, assignee="张三", due_at="2026-02-01T00:00:00+00:00"),
                        _violation(2, 2000, assignee="张三"),  # 无截止时间，排最后
                        _violation(3, 3000, assignee="李四", due_at="2026-01-01T00:00:00+00:00"),
                        _violation(4, 4000, assignee="张三", status="confirmed", due_at="2026-01-01T00:00:00+00:00"),
                    ]
                ),
            ),
            (
                "task-b",
                _response(
                    [_violation(5, 5000, assignee="张三", due_at="2026-01-15T00:00:00+00:00")]
                ),
            ),
        ]

        r = api.get("/api/v1/compliance/todos", params={"assignee": "张三"})

        assert r.status_code == 200
        todos = r.json()
        # 排除掉指派给"李四"的、以及已 confirmed 的；剩下 3 条按 due_at 升序，无截止时间排最后
        assert [(t["task_id"], t["id"]) for t in todos] == [
            ("task-b", "v0001"),  # due 2026-01-15
            ("task-a", "v0001"),  # due 2026-02-01
            ("task-a", "v0002"),  # 无截止时间
        ]

    def test_no_match_returns_empty_list(self, api, mock_task_store):
        mock_task_store.persistence.scan_compliance_reports.return_value = []
        r = api.get("/api/v1/compliance/todos", params={"assignee": "张三"})
        assert r.json() == []


class TestComplianceTrends:
    def _response_with_score(self, violations: list[Violation], score: float) -> dict:
        data = _response(violations)
        data["report"]["compliance_score"] = score
        return data

    def test_aggregates_rule_hits_severity_and_average_score_excluding_rejected(
        self, api, mock_task_store
    ):
        mock_task_store.persistence.scan_compliance_reports.return_value = [
            (
                "task-a",
                self._response_with_score(
                    [
                        _violation(1, 1000, severity="high"),
                        _violation(1, 2000, severity="high"),
                        _violation(2, 3000, severity="low", status="rejected"),
                    ],
                    70.0,
                ),
            ),
            (
                "task-b",
                self._response_with_score([_violation(1, 4000, severity="high")], 90.0),
            ),
        ]

        r = api.get("/api/v1/compliance/analytics/trends")

        assert r.status_code == 200
        body = r.json()
        assert body["total_tasks"] == 2
        assert body["avg_compliance_score"] == 80.0
        # 规则 2 的那条已被驳回，不计入命中排行
        assert body["top_rules"] == [{"rule_id": 1, "rule_content": "规则", "count": 3}]
        assert body["severity_counts"] == {"high": 3}

    def test_no_tasks_returns_zero_without_crashing(self, api, mock_task_store):
        mock_task_store.persistence.scan_compliance_reports.return_value = []
        r = api.get("/api/v1/compliance/analytics/trends")
        assert r.json() == {
            "total_tasks": 0, "avg_compliance_score": None, "top_rules": [], "severity_counts": {}
        }


class TestExport:
    def test_export_xlsx_contains_sheets_and_review_info(self, api, mock_task_store):
        import io

        from openpyxl import load_workbook

        mock_task_store.persistence.load_json.return_value = _response(
            [_violation(1, 1000, status="confirmed", review_note="属实", original_text="原文")]
        )

        r = api.get("/api/v1/tasks/abcdef123456/compliance/export")

        assert r.status_code == 200
        assert "compliance_abcdef12.xlsx" in r.headers["content-disposition"]
        wb = load_workbook(io.BytesIO(r.content))
        assert wb.sheetnames == ["概览", "违规明细"]
        detail = wb["违规明细"]
        header = [c.value for c in detail[1]]
        row = dict(zip(header, [c.value for c in detail[2]]))
        assert row["复核状态"] == "已确认"
        assert row["复核备注"] == "属实"
        assert row["原文"] == "原文"

    def test_export_neutralizes_formula_injection(self, api, mock_task_store):
        import io

        from openpyxl import load_workbook

        mock_task_store.persistence.load_json.return_value = _response(
            [_violation(1, 1000, original_text="=HYPERLINK(\"http://evil\")")]
        )

        r = api.get("/api/v1/tasks/t/compliance/export")

        cell = load_workbook(io.BytesIO(r.content))["违规明细"]["G2"]
        assert cell.data_type != "f"
        assert cell.value.startswith("=HYPERLINK")

    def test_export_missing_report_404(self, api, mock_task_store):
        mock_task_store.persistence.load_json.return_value = None
        assert api.get("/api/v1/tasks/t/compliance/export").status_code == 404


class TestRulesFileLimits:
    _OVER = 2 * 1024 * 1024 + 1

    def test_oversized_rules_file_is_413(self, api, mock_task_store):
        r = api.post(
            "/api/v1/tasks/compliance_audit",
            data={"transcript": _TRANSCRIPT},
            files={"rules_file": ("rules.csv", b"1,content\n" * 300_000, "text/csv")},
        )
        assert r.status_code == 413
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_unknown_length_reads_only_up_to_the_limit(self, api, mock_task_store):
        """声明长度未知时也只读到上限 +1 字节，超限部分不进内存。"""
        from copernicus.routers.compliance import _MAX_RULES_FILE_BYTES, submit_compliance_audit

        class _EndlessUpload:
            size = None  # 声明长度未知
            filename = "rules.csv"
            requested: list[int] = []

            async def read(self, n: int = -1) -> bytes:
                self.requested.append(n)
                return b"x" * n

        upload = _EndlessUpload()
        with pytest.raises(HTTPException) as exc:
            asyncio.run(
                submit_compliance_audit(
                    rules_file=upload, use_rule_library=False, transcript=_TRANSCRIPT,
                    parent_task_id=None, store=mock_task_store, rule_store=api.app.state.rule_store,
                )
            )
        assert exc.value.status_code == 413
        assert upload.requested == [_MAX_RULES_FILE_BYTES + 1]
        mock_task_store.submit_compliance_audit.assert_not_called()

    def test_declared_oversize_is_rejected_before_reading(self, api, mock_task_store):
        from copernicus.routers.compliance import submit_compliance_audit

        class _NeverRead:
            size = 2 * 1024 * 1024 + 1
            filename = "rules.csv"

            async def read(self, n: int = -1) -> bytes:
                raise AssertionError("超限文件不应被读取")

        with pytest.raises(HTTPException) as exc:
            asyncio.run(
                submit_compliance_audit(
                    rules_file=_NeverRead(), use_rule_library=False, transcript=_TRANSCRIPT,
                    parent_task_id=None, store=mock_task_store, rule_store=api.app.state.rule_store,
                )
            )
        assert exc.value.status_code == 413

    def test_corrupt_xlsx_is_422_not_500(self, api, mock_task_store):
        r = api.post(
            "/api/v1/tasks/compliance_audit",
            data={"transcript": _TRANSCRIPT},
            files={"rules_file": ("rules.xlsx", b"PK\x03\x04 truncated", "application/octet-stream")},
        )
        assert r.status_code == 422
        assert "无法解析" in r.json()["detail"]
        mock_task_store.submit_compliance_audit.assert_not_called()
