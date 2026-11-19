"""Export functional test cases to Excel (.xlsx) or XMind Zen (.xmind)."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from typing import Iterable

from openpyxl import Workbook

from app.models.functional.testcase import TestCase, TestCaseStep
from app.schemas.ai.ai_gen import GeneratedCase, GeneratedCaseStep

STEPS_EXPECTED_PLACEHOLDER = "—"

XLSX_HEADERS = [
    "ID",
    "用例编码",
    "标题",
    "模块",
    "优先级",
    "状态",
    "类型",
    "前置条件",
    "测试数据",
    "步骤",
    "总体期望",
    "关联需求ID",
]


def _sorted_steps(case: TestCase) -> list[TestCaseStep]:
    return sorted(case.steps, key=lambda s: (s.order, s.id))


def format_steps_text(case: TestCase) -> str:
    steps = _sorted_steps(case)
    if not steps:
        return ""
    lines: list[str] = []
    for i, st in enumerate(steps, start=1):
        action = (st.action or "").strip()
        expected = (st.expected or "").strip()
        if expected and expected != STEPS_EXPECTED_PLACEHOLDER:
            lines.append(f"{i}. {action}\n   期望：{expected}")
        else:
            lines.append(f"{i}. {action}")
    return "\n\n".join(lines)


def format_steps_text_generated(steps: list[GeneratedCaseStep]) -> str:
    if not steps:
        return ""
    ordered = sorted(steps, key=lambda s: s.order)
    with_action = [(st.action or "").strip() for st in ordered if (st.action or "").strip()]
    if not with_action:
        return ""
    if len(with_action) == 1:
        st = next(st for st in ordered if (st.action or "").strip())
        expected = (st.expected or "").strip()
        if not expected or expected == STEPS_EXPECTED_PLACEHOLDER:
            return with_action[0]
    lines: list[str] = []
    n = 0
    for st in ordered:
        action = (st.action or "").strip()
        if not action:
            continue
        n += 1
        expected = (st.expected or "").strip()
        if expected and expected != STEPS_EXPECTED_PLACEHOLDER:
            lines.append(f"{n}. {action}\n   期望：{expected}")
        else:
            lines.append(f"{n}. {action}")
    return "\n\n".join(lines)


def build_xlsx_bytes(cases: Iterable[TestCase]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "用例"
    ws.append(XLSX_HEADERS)
    for c in cases:
        ws.append(
            [
                c.id,
                c.case_code or "",
                c.title or "",
                (c.module or "").strip(),
                c.priority or "",
                c.status or "",
                c.case_type or "",
                c.precondition or "",
                c.test_data or "",
                format_steps_text(c),
                c.overall_expected or "",
                c.requirement_id if c.requirement_id is not None else "",
            ]
        )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_xlsx_bytes_from_generated(cases: Iterable[GeneratedCase]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "用例"
    ws.append(XLSX_HEADERS)
    for c in cases:
        ws.append(
            [
                "",
                "",
                c.title or "",
                (c.module or "").strip(),
                c.priority or "",
                "",
                c.case_type or "",
                c.precondition or "",
                c.test_data or "",
                format_steps_text_generated(list(c.steps)),
                c.overall_expected or "",
                "",
            ]
        )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _topic(title: str, children: list[dict] | None = None) -> dict:
    node: dict = {"id": str(uuid.uuid4()), "title": title}
    if children:
        node["children"] = {"attached": children}
    return node


def _link_xmind_topics(topics: list[dict]) -> list[dict]:
    if not topics:
        return []
    chain: list[dict] = []
    for t in topics:
        node = dict(t)
        node.pop("children", None)
        chain.append(node)
    for i in range(len(chain) - 1):
        chain[i]["children"] = {"attached": [chain[i + 1]]}
    return [chain[0]]


def _xmind_case_children(
    *,
    case_code: str | None,
    priority: str | None,
    status: str | None,
    case_type: str | None,
    precondition: str | None,
    test_data: str | None,
    steps_text: str,
    overall_expected: str | None,
) -> list[dict]:
    kids: list[dict] = []
    code = (case_code or "").strip()
    if code:
        kids.append(_topic(f"用例编码: {code}"))
    meta_parts = [
        f"优先级: {priority or '—'}",
        f"状态: {status or '—'}",
        f"类型: {case_type or '—'}",
    ]
    kids.append(_topic(" · ".join(meta_parts)))
    if (precondition or "").strip():
        kids.append(_topic(f"前置条件: {precondition.strip()}"))
    if (test_data or "").strip():
        kids.append(_topic(f"测试数据: {test_data.strip()}"))
    if steps_text.strip():
        kids.append(_topic(f"步骤:\n{steps_text.strip()}"))
    if (overall_expected or "").strip():
        kids.append(_topic(f"总体期望: {overall_expected.strip()}"))
    return _link_xmind_topics(kids)


def _xmind_workbook_bytes(root_title: str, module_topics: list[dict]) -> bytes:
    sheet = {
        "id": str(uuid.uuid4()),
        "title": root_title,
        "rootTopic": _topic(root_title, module_topics),
    }
    content = json.dumps([sheet], ensure_ascii=False)
    meta = json.dumps({"creator": {"name": "Raina TestHub"}}, ensure_ascii=False)
    manifest = """<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<manifest xmlns="urn:xmind:xmap:xmlns:manifest:1.0" password-hint="">
  <file-entry full-path="content.json" media-type="application/json"/>
  <file-entry full-path="metadata.json" media-type="application/json"/>
</manifest>
"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("content.json", content.encode("utf-8"))
        zf.writestr("metadata.json", meta.encode("utf-8"))
        zf.writestr(
            "manifest.json",
            json.dumps(
                {"file-entries": {"content.json": {}, "metadata.json": {}}},
                ensure_ascii=False,
            ).encode("utf-8"),
        )
        zf.writestr("META-INF/manifest.xml", manifest.encode("utf-8"))
    return buf.getvalue()


def build_xmind_bytes(cases: Iterable[TestCase]) -> bytes:
    by_module: dict[str, list[TestCase]] = {}
    for c in cases:
        key = (c.module or "").strip() or "未分类"
        by_module.setdefault(key, []).append(c)

    module_topics: list[dict] = []
    for module_name, module_cases in by_module.items():
        case_topics: list[dict] = []
        for c in module_cases:
            kids = _xmind_case_children(
                case_code=c.case_code,
                priority=c.priority,
                status=c.status,
                case_type=c.case_type,
                precondition=c.precondition,
                test_data=c.test_data,
                steps_text=format_steps_text(c),
                overall_expected=c.overall_expected,
            )
            case_topics.append(_topic(c.title or f"用例#{c.id}", kids))
        module_topics.append(_topic(module_name, case_topics))

    return _xmind_workbook_bytes("用例导出", module_topics)


def build_xmind_bytes_from_generated(cases: Iterable[GeneratedCase]) -> bytes:
    by_module: dict[str, list[GeneratedCase]] = {}
    for c in cases:
        key = (c.module or "").strip() or "未分类"
        by_module.setdefault(key, []).append(c)

    module_topics: list[dict] = []
    for module_name, module_cases in by_module.items():
        case_topics: list[dict] = []
        for idx, c in enumerate(module_cases):
            kids = _xmind_case_children(
                case_code=None,
                priority=c.priority,
                status=None,
                case_type=c.case_type,
                precondition=c.precondition,
                test_data=c.test_data,
                steps_text=format_steps_text_generated(list(c.steps)),
                overall_expected=c.overall_expected,
            )
            case_topics.append(_topic(c.title or f"用例#{idx + 1}", kids))
        module_topics.append(_topic(module_name, case_topics))

    return _xmind_workbook_bytes("用例草稿", module_topics)