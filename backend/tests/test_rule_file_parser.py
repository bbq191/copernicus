"""rule_file_parser：合规规则 CSV/XLSX 解析（从 compliance.py 抽出）。"""

import io

import pytest

from copernicus.exceptions import ComplianceError, DuplicateRuleIdError, RuleFileTooLargeError
from copernicus.services.rule_file_parser import parse_rule_file
from copernicus.services.rule_registry import RuleRegistry


def _csv(text: str) -> bytes:
    return text.encode("utf-8")


class TestParseCsv:
    def test_parses_numbered_rule_and_examples(self):
        rules, examples = parse_rule_file(
            _csv("1不要提到青鸟示例,合格,实际话术示例\n"), "rules.csv"
        )
        assert len(rules) == 1
        assert rules[0].id == 1
        assert rules[0].content == "不要提到青鸟示例"
        assert examples == ["规则1(不要提到青鸟示例...): 实际话术示例"]

    def test_skips_header_row(self):
        rules, _ = parse_rule_file(
            _csv("序号,必备要素,检查结果\n1不要提到青鸟示例,,\n"), "rules.csv"
        )
        assert len(rules) == 1

    def test_stops_at_issues_section(self):
        rules, _ = parse_rule_file(
            _csv("1不要提到青鸟示例,,\n存在的问题,,\n2这条不该被解析,,\n"), "rules.csv"
        )
        assert len(rules) == 1

    def test_falls_back_to_sequential_id_without_leading_number(self):
        rules, _ = parse_rule_file(_csv("不要提到青鸟示例,,\n"), "rules.csv")
        assert rules[0].id == 1
        assert rules[0].content == "不要提到青鸟示例"

    def test_skips_blank_and_placeholder_cells(self):
        _, examples = parse_rule_file(
            _csv("1不要提到青鸟示例,合格,不涉及,None,\n"), "rules.csv"
        )
        assert examples == []

    def test_gbk_encoded_file_decodes(self):
        rules, _ = parse_rule_file("1不要提到青鸟示例".encode("gbk"), "rules.csv")
        assert rules[0].content == "不要提到青鸟示例"

    def test_duplicate_ids_are_rejected_without_renumbering(self):
        first = RuleRegistry.builtin_by_id(12).content
        second = RuleRegistry.builtin_by_id(13).content
        with pytest.raises(DuplicateRuleIdError, match="77") as caught:
            parse_rule_file(_csv(f"77{first}\n77{second}\n"), "rules.csv")
        assert "不会自动改号" in str(caught.value)

    def test_undecodable_bytes_raise_compliance_error(self):
        with pytest.raises(ComplianceError):
            parse_rule_file(b"\xff\xfe\x00\x01", "rules.csv")


class TestFilenameDispatch:
    def test_xlsx_extension_routes_to_xlsx_parser(self):
        # 非法 XLSX 字节内容：若走的是 csv 分支会被当成一行文本静默"解析成功"，
        # 走 xlsx 分支则会在 openpyxl 加载阶段报错——借此确认按扩展名分发正确。
        with pytest.raises(Exception):
            parse_rule_file(b"not a real xlsx", "rules.xlsx")


def _zip_with(name: str, payload: bytes) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, payload)
    return buf.getvalue()


class TestXlsxExpansionLimit:
    """解压上限按实际解压出来的字节算；压缩包中央目录里声明的大小不可信。"""

    def test_real_workbook_still_parses(self):
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.append(["序号", "必备要素", "检查结果"])
        ws.append(["1不要提到青鸟示例", "合格", "实际话术示例"])
        buf = io.BytesIO()
        wb.save(buf)

        rules, examples = parse_rule_file(buf.getvalue(), "rules.xlsx")

        assert [r.content for r in rules] == ["不要提到青鸟示例"]
        assert examples == ["规则1(不要提到青鸟示例...): 实际话术示例"]

    def test_expansion_over_the_limit_is_rejected_by_the_parser_itself(self, monkeypatch):
        from copernicus.services import rule_file_parser

        monkeypatch.setattr(rule_file_parser, "MAX_XLSX_UNPACKED_BYTES", 64 * 1024)
        packed = _zip_with("xl/worksheets/sheet1.xml", b"\x00" * (1024 * 1024))
        assert len(packed) < 64 * 1024

        with pytest.raises(RuleFileTooLargeError):
            parse_rule_file(packed, "rules.xlsx")

    def test_undersized_directory_entry_does_not_hide_an_oversized_expansion(self, monkeypatch):
        import struct
        import zipfile

        from copernicus.services import rule_file_parser

        monkeypatch.setattr(rule_file_parser, "MAX_XLSX_UNPACKED_BYTES", 64 * 1024)
        packed = _zip_with("xl/worksheets/sheet1.xml", b"\x00" * (1024 * 1024))
        start = packed.rfind(b"PK\x01\x02")
        header = bytearray(packed[start:])
        struct.pack_into("<I", header, 24, 1)  # 把声明的解压后大小改成 1 字节
        forged = packed[:start] + bytes(header)
        with zipfile.ZipFile(io.BytesIO(forged)) as archive:
            assert archive.infolist()[0].file_size == 1

        with pytest.raises(zipfile.BadZipFile):  # 声明值与实际内容对不上，压缩包按损坏处理
            parse_rule_file(forged, "rules.xlsx")
