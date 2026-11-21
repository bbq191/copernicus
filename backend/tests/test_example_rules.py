"""内置示例规则的完整正文往返，以及普通文本不被短词改写。"""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from openpyxl import load_workbook

from copernicus.config import Settings
from copernicus.exceptions import DuplicateRuleIdError
from copernicus.schemas.compliance import (
    ComplianceReport,
    ComplianceResponse,
    ComplianceRule,
    CustomRule,
    Violation,
)
from copernicus.schemas.evaluation import EvaluationResult
from copernicus.services.compliance import ComplianceService, _parse_violations
from copernicus.services.compliance_export import _violation_row, build_compliance_xlsx
from copernicus.services.compliance_filters import ExactMatchValidator
from copernicus.services.evaluator import build_reduce_prompt
from copernicus.services.hotword_replacer import HotwordReplacerService
from copernicus.services.rule_registry import EXAMPLE_DISCLAIMER, RuleRegistry, _BUILTIN_RULES
from copernicus.services.template_manager import TemplateManager
from copernicus.routers.compliance import compliance_trends


def _uploaded(builtin_id: int, as_id: int) -> ComplianceRule:
    builtin = RuleRegistry.builtin_by_id(builtin_id)
    return ComplianceRule(id=as_id, content=builtin.content)


def test_builtin_ids_stay_stable_and_are_labeled_as_examples():
    assert [rule.id for rule in _BUILTIN_RULES] == list(range(1, 14))
    assert all("虚构" in rule.content for rule in _BUILTIN_RULES)
    assert "不是法律判断" in EXAMPLE_DISCLAIMER


def test_old_numeric_id_without_example_token_stays_readable():
    """旧任务若只保存了无法对上示例词的正文，仍按原编号返回语义规则，而不是报错。"""
    rules = RuleRegistry().enrich([ComplianceRule(id=4, content="历史任务中的自定义句子")])
    assert rules[0].id == 4
    assert rules[0].check_mode == "semantic"
    assert "基于规则原文" in rules[0].description
    assert rules[0].evidence_sources == ["transcript"]
    assert rules[0].impl_id is None


def test_full_example_text_roundtrip_keeps_metadata():
    registry = RuleRegistry()
    rules = registry.enrich(
        [ComplianceRule(id=rule.id, content=rule.content) for rule in _BUILTIN_RULES]
    )
    assert len(rules) == 13
    for got, builtin in zip(rules, _BUILTIN_RULES, strict=True):
        assert got.id == builtin.id
        assert got.impl_id == builtin.id
        assert got.category == builtin.category
        assert got.check_mode == builtin.check_mode
        assert got.evidence_sources == builtin.evidence_sources
        assert got.keywords == builtin.keywords
        assert got.severity_default == builtin.severity_default
        assert got.description == builtin.description
    groups = RuleRegistry.group_by_source(rules)
    assert {rule.id for rule in groups["ocr"]} == {3, 7}
    assert 4 in {rule.id for rule in groups["mixed"]}


def test_ordinary_text_is_not_rewritten_by_a_short_example_word():
    rules = RuleRegistry().enrich([
        ComplianceRule(id=99, content="【人工合成】允许使用青鸟描述颜色"),
        ComplianceRule(id=12, content="【人工合成】必须记录日期"),
    ])
    assert rules[0].id == 99
    assert rules[0].check_mode == "semantic"
    assert rules[0].keywords == []
    assert rules[0].impl_id is None
    assert rules[1].id == 12
    assert rules[1].check_mode == "semantic"
    assert rules[1].content == "【人工合成】必须记录日期"
    parsed = _parse_violations(
        json.dumps([{"rule_id": 12, "reason": "记录", "confidence": 0.9, "severity": "low"}]),
        [ComplianceRule(id=rule.id, content=rule.content) for rule in rules],
    )
    assert parsed[0].rule_content == "【人工合成】必须记录日期"


def test_explicit_example_with_another_id_still_uses_builtin_pattern():
    builtin = RuleRegistry.builtin_by_id(12)
    rules = RuleRegistry().enrich([ComplianceRule(id=99, content=builtin.content)])
    assert rules[0].id == 99
    assert rules[0].impl_id == 12
    assert rules[0].check_mode == "exact"
    assert rules[0].keywords == builtin.keywords
    found = ExactMatchValidator().apply([], rules, "这里出现了青鸟")
    assert found[0].rule_id == 99
    assert "青鸟" in found[0].reason


def test_saved_report_keeps_historical_rule_text(tmp_path):
    snapshot = "【历史快照】当时保存的规则正文"
    violation = Violation(rule_id=4, rule_content=snapshot, reason="当时的理由", confidence=0.9)
    assert snapshot in _violation_row(1, violation)
    response = ComplianceResponse(
        rules=[ComplianceRule(id=4, content="现在的示例正文")],
        report=ComplianceReport(
            total_rules=1,
            total_segments_checked=1,
            violations=[violation],
            summary="快照摘要",
        ),
        processing_time_ms=1,
    )
    (tmp_path / "report.xlsx").write_bytes(build_compliance_xlsx(response))
    book = load_workbook(tmp_path / "report.xlsx")
    found = any(cell.value == snapshot for row in book["违规明细"].iter_rows() for cell in row)
    assert found

    class _Persistence:
        def scan_compliance_reports(self):
            return [("task", {"report": {"compliance_score": 90, "violations": [
                {"rule_id": 4, "rule_content": snapshot, "status": "pending", "severity": "low"},
            ]}})]

    class _Store:
        persistence = _Persistence()

    import asyncio
    trends = asyncio.run(compliance_trends(_Store()))
    assert trends["top_rules"][0]["rule_content"] == snapshot


def test_custom_rule_library_does_not_adopt_example_mode():
    from copernicus.schemas.compliance import CustomRule

    saved = CustomRule(
        id=12,
        title="已保存",
        content="【人工合成】允许使用青鸟描述颜色",
        category="behavioral",
        check_mode="semantic",
        evidence_sources=["transcript"],
        keywords=[],
        description="保持原检查方式",
        severity_default="low",
        enabled=True,
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    converted = RuleRegistry.from_custom_rules([saved])
    assert converted[0].id == 12
    assert converted[0].check_mode == "semantic"
    assert converted[0].impl_id is None


def test_templates_load_default_reload_and_outer_result():
    templates = Path(__file__).resolve().parents[1] / "templates"
    manager = TemplateManager(templates)
    loaded = {item["id"]: item for item in manager.get_all_metadata()}
    assert set(loaded) == {"universal", "brief_summary", "weekly", "daily_evening", "official"}
    assert manager.get_prompt("missing-template") == manager.get_prompt("universal")
    assert "不要加标题" in manager.get_prompt("brief_summary")
    assert manager.reload() == 5
    prompt = build_reduce_prompt(manager.get_prompt("brief_summary"))
    assert "formatted_content" in prompt
    result = EvaluationResult(title="外层标题", formatted_content="只有正文")
    assert result.title == "外层标题"
    assert result.formatted_content == "只有正文"


def _saved_rule(rule_id: int, content: str, mode: str) -> CustomRule:
    return CustomRule(
        id=rule_id,
        title="已保存",
        content=content,
        category="behavioral",
        check_mode=mode,
        evidence_sources=["transcript"],
        keywords=[],
        description="保持原检查方式",
        severity_default="low",
        enabled=True,
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )


@pytest.mark.asyncio
async def test_duplicate_exact_examples_stop_before_model_and_filters(monkeypatch):
    filters_called = False

    def _filters(*_args, **_kwargs):
        nonlocal filters_called
        filters_called = True
        raise AssertionError("过滤器不应运行")

    monkeypatch.setattr("copernicus.services.compliance.run_filters", _filters)
    client = MagicMock()
    client.chat = AsyncMock(side_effect=AssertionError("模型不应被调用"))
    service = ComplianceService(client, Settings(_env_file=None, llm_base_url="http://localhost:11434"))
    rules = [_uploaded(12, 77), _uploaded(13, 77)]

    with pytest.raises(DuplicateRuleIdError, match="77") as caught:
        await service.audit(rules, [{"text_corrected": "青鸟 蓝灯水平", "timestamp_ms": 0, "end_ms": 1}])

    assert "不会自动改号" in str(caught.value)
    assert [rule.id for rule in rules] == [77, 77]
    client.chat.assert_not_called()
    assert filters_called is False


@pytest.mark.asyncio
async def test_duplicate_exact_and_fallback_stop_before_model_and_filters(monkeypatch):
    filters_called = False

    def _filters(*_args, **_kwargs):
        nonlocal filters_called
        filters_called = True
        raise AssertionError("过滤器不应运行")

    monkeypatch.setattr("copernicus.services.compliance.run_filters", _filters)
    client = MagicMock()
    client.chat = AsyncMock(side_effect=AssertionError("模型不应被调用"))
    service = ComplianceService(client, Settings(_env_file=None, llm_base_url="http://localhost:11434"))
    rules = [_uploaded(12, 77), ComplianceRule(id=77, content="【人工合成】必须记录日期")]

    with pytest.raises(DuplicateRuleIdError, match="77"):
        await service.audit(rules, [{"text_corrected": "青鸟", "timestamp_ms": 0, "end_ms": 1}])

    client.chat.assert_not_called()
    assert filters_called is False


def test_rule_library_selection_rejects_duplicate_ids():
    builtin = RuleRegistry.builtin_by_id(12)
    rules = [
        _saved_rule(77, builtin.content, "exact"),
        _saved_rule(77, "【人工合成】必须记录日期", "semantic"),
    ]
    with pytest.raises(DuplicateRuleIdError, match="77"):
        RuleRegistry.from_custom_rules(rules)
    assert [rule.id for rule in rules] == [77, 77]


def test_template_reload_reads_a_synthetic_file_change(tmp_path):
    path = tmp_path / "note.md"
    path.write_text("---\nid: note\nname: 合成\n---\n第一版正文\n", encoding="utf-8")
    manager = TemplateManager(tmp_path)
    assert manager.get_prompt("note") == "第一版正文"
    path.write_text("---\nid: note\nname: 合成\n---\n第二版正文\n", encoding="utf-8")
    assert manager.get_prompt("note") == "第一版正文"
    assert manager.reload() == 1
    assert manager.get_prompt("note") == "第二版正文"


def test_hotwords_default_off_until_a_file_is_configured(tmp_path, monkeypatch):
    monkeypatch.delenv("HOTWORDS_FILE", raising=False)
    monkeypatch.delenv("HOTWORD_REPLACER_ENABLED", raising=False)
    settings = Settings(_env_file=None)
    assert settings.hotwords_file is None
    assert HotwordReplacerService(settings)._lazy_init() is False
    missing = Settings(_env_file=None, hotwords_file=tmp_path / "missing.txt")
    assert HotwordReplacerService(missing)._lazy_init() is False
    path = tmp_path / "hotwords.txt"
    path.write_text("# 虚构\n青鸟\n轻鸟->青鸟\n", encoding="utf-8")
    enabled = Settings(_env_file=None, hotwords_file=path)
    service = HotwordReplacerService(enabled)
    assert service._lazy_init() is True
    assert "青鸟" in service.get_asr_hotwords()
