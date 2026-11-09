"""Explore report + case matrix helpers (handoff contract before codegen)."""

from __future__ import annotations

import json
import re
from typing import Any

from app.services.ui_automation.ui_lexicon import (
    AUTH_PATH_SEG as _AUTH_PATH_SEG,
    CAPTCHA as _CAPTCHA,
    CAPTCHA_QUERY_PROMPT as _CAPTCHA_QUERY_HINT,
    CAPTCHA_REFRESH as _CAPTCHA_REFRESH,
    LOGIN_BTN as _LOGIN_BTN,
    PASS_FIELD as _PASS_FIELD,
    USER_FIELD as _USER_FIELD,
    norm_ws as _norm_ws,
    path_is_auth as _path_is_auth,
)

_HASH_CLASS = re.compile(r"\.(?:css|sc|jsx|emotion)-[a-zA-Z0-9_-]+")
_DEEP_XPATH = re.compile(r"xpath=", re.I)
_CANVAS = re.compile(r"canvas|webgl|图表|chart", re.I)
_SHADOW = re.compile(r"shadow|iframe", re.I)
_TESTID = re.compile(r"data-testid|getByTestId|\[data-testid", re.I)
_ROLE = re.compile(r"getByRole|role=", re.I)
_PLACEHOLDER = re.compile(r"getByPlaceholder|placeholder", re.I)
_LOCATOR_NAME = re.compile(
    r"""name\s*[:=]\s*['"]([^'"]+)['"]|name\s*=\s*"([^"]+)"|name\s*=\s*'([^']+)'""",
    re.I,
)


def _str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


def _skeleton_steps_for_row(*, start: str, expected: str) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = [
        {
            "action": "goto",
            "target": start or "/",
            "value": start or "/",
            "driver": "playwright",
            "ready": True,
        }
    ]
    exp = (expected or "").strip()
    if exp:
        if re.search(r"url|路径|跳转|/|首页", exp, re.I):
            steps.append(
                {
                    "action": "assert_url",
                    "target": exp,
                    "value": exp,
                    "driver": "playwright",
                    "ready": True,
                }
            )
        else:
            steps.append(
                {
                    "action": "assert_text",
                    "target": exp,
                    "value": exp,
                    "driver": "playwright",
                    "ready": True,
                }
            )
    return steps


def skeletonize_matrix_row(row: dict[str, Any]) -> dict[str, Any]:
    """Keep id/name/start_url/expected; drop prose steps until explore hydrates."""
    out = dict(row)
    start = _str(out.get("start_url") or "/") or "/"
    expected = _str(out.get("expected"))
    out["steps"] = _skeleton_steps_for_row(start=start, expected=expected)
    out["ready"] = False
    out["has_assert"] = any(_str(s.get("action")).startswith("assert") for s in out["steps"])
    return out


def skeletonize_plan_matrix(plan: dict[str, Any]) -> dict[str, Any]:
    out = dict(plan)
    matrix = out.get("matrix") if isinstance(out.get("matrix"), list) else []
    out["matrix"] = [skeletonize_matrix_row(r) for r in matrix if isinstance(r, dict)]
    out["case_scripts"] = []
    return out


def matrix_from_checklist(
    *,
    goal: str,
    start_path: str,
    checklist: list[str],
    case_name: str | None = None,
) -> list[dict[str, Any]]:
    """Synthesize a minimal matrix when the LLM omitted one."""
    name = (case_name or goal or "UI 探索").strip() or "UI 探索"
    row = normalize_matrix_row(
        {
            "id": "UC-001",
            "name": name,
            "start_url": start_path or "/",
            "preconditions": "已配置环境与账号（如需）",
            "steps": [],
            "data": "",
            "expected": "目标步骤完成且关键断言通过",
        },
        index=1,
        default_start=start_path or "/",
    )
    return [skeletonize_matrix_row(row)] if row else []


_MATRIX_ACTIONS = ("goto", "fill", "click", "press", "assert_text", "assert_url", "assert_visible")


def _infer_action_from_text(text: str, *, default_start: str = "/") -> dict[str, Any]:
    """Best-effort convert a prose step into a structured matrix action."""
    t = (text or "").strip()
    low = t.lower()
    if re.search(r"打开|进入|goto|导航|访问", t) and ("/" in t or "页" in t or "url" in low):
        path = default_start
        m = re.search(r"(/[^\s，,；;]+)", t)
        if m:
            path = m.group(1)
        return {"action": "goto", "target": path, "value": path, "driver": "playwright", "ready": False}
    if re.search(r"断言|应|可见|出现|跳转|expected|assert", t, re.I):
        if re.search(r"url|路径|地址|跳转", t, re.I):
            return {"action": "assert_url", "target": "", "value": t, "driver": "playwright", "ready": False}
        return {"action": "assert_text", "target": t, "value": t, "driver": "playwright", "ready": False}
    if re.search(r"点击|单击|点|click|tap", t, re.I):
        return {"action": "click", "target": t, "value": "", "driver": "playwright", "ready": False}
    if re.search(r"输入|填写|填|fill|input", t, re.I):
        driver = "midscene" if _CAPTCHA.search(t) and re.search(r"读|识别|图片|图中", t) else "playwright"
        return {"action": "fill", "target": t, "value": "", "driver": driver, "ready": False}
    if re.search(r"按|press|回车|enter", t, re.I):
        return {"action": "press", "target": "", "value": "Enter", "driver": "playwright", "ready": False}
    return {"action": "click", "target": t, "value": "", "driver": "playwright", "ready": False}


def normalize_matrix_step(raw: Any, *, default_start: str = "/") -> dict[str, Any] | None:
    if isinstance(raw, str) and raw.strip():
        return _infer_action_from_text(raw.strip(), default_start=default_start)
    if not isinstance(raw, dict):
        return None
    action = _str(raw.get("action") or raw.get("kind") or raw.get("操作")).lower()
    if action not in _MATRIX_ACTIONS:
        prose = _str(raw.get("target") or raw.get("name") or raw.get("locate") or raw.get("prompt") or raw.get("text"))
        if prose:
            return _infer_action_from_text(prose, default_start=default_start)
        return None
    target = _str(raw.get("target") or raw.get("locate") or raw.get("prompt") or raw.get("selector") or raw.get("name"))
    value = raw.get("value")
    if value is None:
        value = raw.get("assert") or raw.get("text") or ""
    value = _str(value) if not isinstance(value, (int, float, bool)) else value
    driver = _str(raw.get("driver") or "playwright").lower() or "playwright"
    if driver not in ("playwright", "midscene"):
        driver = "playwright"
    if action == "goto" and not target:
        target = _str(value) or default_start
    step: dict[str, Any] = {
        "action": action,
        "target": target,
        "value": value,
        "driver": driver,
        "ready": bool(raw.get("ready")),
    }
    for key in ("placeholder", "role", "name", "selector", "cli_locator", "prompt", "locate", "captcha"):
        if raw.get(key) is not None and _str(raw.get(key)):
            step[key] = raw[key]
    return step


def normalize_matrix_row(raw: Any, *, index: int, default_start: str = "/") -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = _str(raw.get("name") or raw.get("title") or raw.get("用例名称"))
    if not name:
        return None
    cid = _str(raw.get("id") or raw.get("ID")) or f"UC-{index:03d}"
    steps_raw = raw.get("steps") or raw.get("操作步骤") or raw.get("操作")
    steps: list[dict[str, Any]] = []
    if isinstance(steps_raw, list):
        for item in steps_raw:
            step = normalize_matrix_step(item, default_start=default_start)
            if step:
                steps.append(step)
    elif isinstance(steps_raw, str) and steps_raw.strip():
        for part in re.split(r"[\n;；]", steps_raw):
            step = normalize_matrix_step(part.strip(), default_start=default_start)
            if step:
                steps.append(step)
    start = _str(raw.get("start_url") or raw.get("start_path") or raw.get("起始URL") or default_start) or "/"
    if not start.startswith("/") and not start.startswith("http"):
        start = "/" + start
    expected = _str(raw.get("expected") or raw.get("预期结果") or raw.get("预期"))
    if expected and not any(s.get("action", "").startswith("assert") for s in steps):
        if re.search(r"url|路径|跳转|/|首页", expected, re.I):
            steps.append(
                {
                    "action": "assert_url",
                    "target": expected,
                    "value": expected,
                    "driver": "playwright",
                    "ready": False,
                }
            )
        else:
            steps.append(
                {
                    "action": "assert_text",
                    "target": expected,
                    "value": expected,
                    "driver": "playwright",
                    "ready": False,
                }
            )
    if not any(s.get("action") == "goto" for s in steps):
        steps.insert(
            0,
            {
                "action": "goto",
                "target": start,
                "value": start,
                "driver": "playwright",
                "ready": True,
            },
        )
    ready = bool(raw.get("ready")) if "ready" in raw else all(
        s.get("ready") or s.get("action", "").startswith("assert") or s.get("action") == "goto"
        for s in steps
    )
    return {
        "id": cid,
        "name": name,
        "start_url": start,
        "preconditions": _str(raw.get("preconditions") or raw.get("前置条件") or raw.get("前置")),
        "steps": steps[:24],
        "data": _str(raw.get("data") or raw.get("测试数据") or raw.get("数据")),
        "expected": expected,
        "ready": ready,
    }


def normalize_matrix(
    raw: Any,
    *,
    goal: str = "",
    start_path: str = "/",
    checklist: list[str] | None = None,
    case_name: str | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for i, item in enumerate(raw, start=1):
            row = normalize_matrix_row(item, index=i, default_start=start_path)
            if row:
                rows.append(row)
    if rows:
        return rows[:30]
    return matrix_from_checklist(
        goal=goal,
        start_path=start_path,
        checklist=list(checklist or []),
        case_name=case_name,
    )


def ensure_plan_matrix(plan: dict[str, Any], *, synthesize_if_empty: bool = True) -> dict[str, Any]:
    """Normalize matrix rows. Explore-first plans pass synthesize_if_empty=False."""
    out = dict(plan)
    goal = _str(out.get("goal"))
    start = _str(out.get("start_path")) or "/"
    checklist = out.get("checklist") if isinstance(out.get("checklist"), list) else []
    case_name = _str(out.get("case_name")) or None
    raw = out.get("matrix")
    if isinstance(raw, list) and not raw and not synthesize_if_empty:
        out["matrix"] = []
        return out
    if raw is None and not synthesize_if_empty:
        out["matrix"] = []
        return out
    out["matrix"] = normalize_matrix(
        raw,
        goal=goal,
        start_path=start,
        checklist=[_str(x) for x in checklist],
        case_name=case_name,
    )
    if not out.get("case_name") and out["matrix"]:
        out["case_name"] = out["matrix"][0].get("name")
    return out


def _selector_blob(step: dict[str, Any]) -> str:
    parts = [
        step.get("selector"),
        step.get("locate"),
        step.get("placeholder"),
        step.get("name"),
        step.get("role"),
        step.get("prompt"),
        step.get("reason"),
        step.get("value"),
        step.get("action"),
        step.get("kind"),
    ]
    return " ".join(_str(p) for p in parts if p is not None)


def infer_driver(step: dict[str, Any]) -> tuple[str, str | None, str | None]:
    """Return (driver, reason, prompt). Playwright-first; Midscene only when unstable."""
    explicit = _str(step.get("driver")).lower()
    if explicit in ("playwright", "midscene"):
        reason = _str(step.get("reason")) or None
        prompt = _str(step.get("prompt") or step.get("locate")) or None
        return explicit, reason, prompt

    kind = _str(step.get("kind") or step.get("action")).lower()
    blob = _selector_blob(step)
    captcha = bool(step.get("captcha")) or bool(_CAPTCHA.search(blob))

    if kind in ("ai_act", "ai_tap", "ai_input", "ai_assert", "ai_query", "fill_captcha"):
        if captcha or kind == "fill_captcha":
            return (
                "midscene",
                "captcha-image: not machine-readable via locator",
                _str(step.get("prompt") or step.get("locate")) or "验证码图片中的字符",
            )
        return (
            "midscene",
            _str(step.get("reason")) or "unstable-dom: midscene action",
            _str(step.get("prompt") or step.get("locate")) or None,
        )

    if captcha and kind in ("fill", "input"):
        # Input box itself stays Playwright when we have a locator; read-image is midscene.
        if step.get("placeholder") or _TESTID.search(blob) or _ROLE.search(blob):
            return "playwright", None, None
        return (
            "midscene",
            "captcha-image: not machine-readable via locator",
            _str(step.get("locate")) or "验证码输入框",
        )

    if _CANVAS.search(blob):
        return "midscene", "canvas: target not in a11y tree", _str(step.get("locate")) or None
    if _SHADOW.search(blob) and not (_TESTID.search(blob) or _ROLE.search(blob)):
        return "midscene", "closed-shadow-or-iframe", _str(step.get("locate")) or None

    selector = _str(step.get("selector"))
    if selector and _HASH_CLASS.search(selector) and not (_TESTID.search(selector) or _ROLE.search(selector)):
        return "midscene", "unstable-dom: hash-class/xpath-only", _str(step.get("locate")) or selector
    if selector.startswith("xpath=") or (selector and _DEEP_XPATH.search(selector) and selector.count("/") > 6):
        if not (_TESTID.search(blob) or _ROLE.search(blob) or step.get("placeholder")):
            return "midscene", "unstable-dom: hash-class/xpath-only", _str(step.get("locate")) or selector

    if kind in ("goto", "press", "wait_for", "assert_visible", "assert_text", "assert_url", "done", "screenshot"):
        return "playwright", None, None

    if (
        step.get("placeholder")
        or step.get("role")
        or _TESTID.search(blob)
        or _ROLE.search(blob)
        or _PLACEHOLDER.search(blob)
        or (selector and not _HASH_CLASS.search(selector))
    ):
        return "playwright", None, None

    locate = _str(step.get("locate") or step.get("prompt"))
    if locate and not selector and not step.get("placeholder") and not step.get("role"):
        return "midscene", "snapshot: no usable semantic locator", locate

    return "playwright", None, None


def annotate_step(step: dict[str, Any], *, case_id: str = "UC-001", index: int = 1) -> dict[str, Any]:
    out = dict(step)
    driver, reason, prompt = infer_driver(out)
    out["driver"] = driver
    if reason:
        out["reason"] = reason
    elif "reason" in out and not _str(out.get("reason")):
        out.pop("reason", None)
    if prompt:
        out["prompt"] = prompt
    out.setdefault("case_id", case_id)
    out.setdefault("index", index)
    intent = _str(out.get("intent") or out.get("action") or out.get("kind"))
    if intent:
        out["intent"] = intent
    return out


def annotate_steps(
    steps: list[dict[str, Any]] | None,
    *,
    matrix: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    case_id = "UC-001"
    if matrix and isinstance(matrix[0], dict) and matrix[0].get("id"):
        case_id = str(matrix[0]["id"])
    out: list[dict[str, Any]] = []
    for i, raw in enumerate(steps or [], start=1):
        if not isinstance(raw, dict):
            continue
        out.append(annotate_step(raw, case_id=case_id, index=i))
    return out


def _locator_tier(step: dict[str, Any]) -> int | None:
    blob = _selector_blob(step)
    if _TESTID.search(blob):
        return 1
    if _ROLE.search(blob) or step.get("role"):
        return 2
    selector = _str(step.get("selector"))
    if selector.startswith("#") or re.search(r"\[id=", selector):
        return 3
    if step.get("placeholder") or _PLACEHOLDER.search(blob) or (selector and not selector.startswith("xpath=")):
        return 4
    if selector.startswith("xpath=") or "xpath=" in selector.lower():
        return 5
    return None


def build_explore_report(
    *,
    plan: dict[str, Any],
    steps: list[dict[str, Any]] | None,
    script: str = "",
    engine: str = "",
) -> dict[str, Any]:
    """Build the explore handoff report (matrix + per-step driver)."""
    plan = ensure_plan_matrix(plan)
    matrix = plan.get("matrix") if isinstance(plan.get("matrix"), list) else []
    annotated = annotate_steps(steps, matrix=matrix)
    midscene_items = [
        {
            "index": s.get("index"),
            "intent": s.get("intent") or s.get("action"),
            "reason": s.get("reason"),
            "prompt": s.get("prompt") or s.get("locate"),
        }
        for s in annotated
        if s.get("driver") == "midscene"
    ]
    report_steps: list[dict[str, Any]] = []
    for s in annotated:
        entry: dict[str, Any] = {
            "case_id": s.get("case_id"),
            "index": s.get("index"),
            "intent": s.get("intent") or s.get("action") or s.get("kind"),
            "driver": s.get("driver") or "playwright",
            "action": s.get("action") or s.get("kind"),
            "selector": s.get("selector") or s.get("placeholder") or "",
            "value": s.get("value"),
            "assert": s.get("assert"),
            "status": s.get("status"),
        }
        tier = _locator_tier(s)
        if tier is not None and entry["driver"] == "playwright":
            entry["locator_tier"] = tier
        if s.get("reason"):
            entry["reason"] = s["reason"]
        if s.get("prompt"):
            entry["prompt"] = s["prompt"]
        if s.get("captcha"):
            entry["captcha"] = True
        report_steps.append(entry)

    mapping = [{"id": r.get("id"), "title": r.get("name")} for r in matrix if isinstance(r, dict)]
    captcha_steps = [s for s in annotated if s.get("captcha") or _CAPTCHA.search(_selector_blob(s))]
    captcha_meta = None
    if captcha_steps:
        captcha_meta = {
            "image_how": "未知（探索未探测到专用验证码图 locator）",
            "length": None,
            "charset": None,
            "refresh": "未知",
            "fail_text": "未知",
            "success_url": "未知",
            "note": "位数/字符集/失败文案以实际页面为准；生成代码时用 aiQuery 读图 + Playwright fill",
        }

    return {
        "case_name": _str(plan.get("case_name")) or (matrix[0].get("name") if matrix else "UI 探索"),
        "goal": _str(plan.get("goal")),
        "start_path": _str(plan.get("start_path")) or "/",
        "engine": engine or _str(plan.get("engine")),
        "matrix": matrix,
        "mapping": mapping,
        "steps": report_steps,
        "midscene_checklist": midscene_items,
        "captcha": captcha_meta,
        "blockers": [],
        "testid_suggestions": [],
        "has_script": bool((script or "").strip()),
        "summary": {
            "total_steps": len(report_steps),
            "playwright_steps": sum(1 for s in report_steps if s.get("driver") == "playwright"),
            "midscene_steps": len(midscene_items),
        },
    }


def _trace_label_blob(item: dict[str, Any]) -> str:
    return " ".join(
        _str(item.get(k))
        for k in ("name", "locate", "placeholder", "prompt", "selector", "cli_locator", "reason", "target")
    )


def _is_captcha_refresh_click(item: dict[str, Any]) -> bool:
    if _str(item.get("reason")) == "captcha_retry_refresh":
        return True
    kind = _str(item.get("kind") or item.get("action"))
    if kind not in ("click", "tap"):
        return False
    return bool(_CAPTCHA_REFRESH.search(_trace_label_blob(item)))


def _control_visible_names(item: dict[str, Any]) -> list[str]:
    """Control identity labels only — never reason/prompt prose."""
    names: list[str] = []
    for key in ("name",):
        val = _str(item.get(key))
        if val:
            names.append(val)
    for key in ("cli_locator", "selector"):
        loc = _str(item.get(key))
        if not loc:
            continue
        m = _LOCATOR_NAME.search(loc)
        if m:
            picked = next((g for g in m.groups() if g), "")
            if picked:
                names.append(picked)
    return names


def _is_login_click(item: dict[str, Any]) -> bool:
    kind = _str(item.get("kind") or item.get("action"))
    if kind not in ("click", "tap"):
        return False
    if _is_captcha_refresh_click(item):
        return False
    for name in _control_visible_names(item):
        if _LOGIN_BTN.search(_norm_ws(name)):
            return True
    return False


def _is_captcha_fill_item(item: dict[str, Any]) -> bool:
    kind = _str(item.get("kind") or item.get("action"))
    if item.get("captcha") or kind == "fill_captcha" or item.get("explore_captcha_read"):
        return True
    if kind in ("fill", "input", "ai_input", "ai_query"):
        return bool(_CAPTCHA.search(_trace_label_blob(item)))
    return False


def _is_auth_credential_fill(item: dict[str, Any]) -> bool:
    """Username / password / captcha fills used to infer login boundary."""
    if _is_captcha_fill_item(item):
        return True
    kind = _str(item.get("kind") or item.get("action"))
    if kind not in ("fill", "input", "ai_input", "fill_captcha"):
        return False
    blob = _trace_label_blob(item)
    return bool(_USER_FIELD.search(blob) or _PASS_FIELD.search(blob))


def _boundary_by_path_leave(collapsed: list[dict[str, Any]], *, after: int = -1) -> int:
    """Inclusive end of auth segment: index before first non-auth path after auth path."""
    saw_auth_path = False
    for i, it in enumerate(collapsed):
        path = _str(it.get("path"))
        if not path:
            continue
        if _path_is_auth(path):
            saw_auth_path = True
            continue
        if saw_auth_path and i > after and i > 0:
            return i - 1
    return -1


def _login_boundary_index(collapsed: list[dict[str, Any]]) -> int:
    """Inclusive end index of the auth/login segment, or -1 if none / no post-login tail.

    Prefer the first explicit login control click; else path leaving auth; else
    last credential/captcha fill when non-auth steps follow.
    """
    if not collapsed:
        return -1
    for i, it in enumerate(collapsed):
        if _is_login_click(it) and i < len(collapsed) - 1:
            return i

    last_auth = max(
        (i for i, it in enumerate(collapsed) if _is_auth_credential_fill(it)),
        default=-1,
    )
    leave = _boundary_by_path_leave(collapsed, after=last_auth)
    if leave >= 0 and leave < len(collapsed) - 1:
        return leave

    if last_auth < 0 or last_auth >= len(collapsed) - 1:
        return -1
    for j in range(last_auth + 1, len(collapsed)):
        if not _is_auth_credential_fill(collapsed[j]) and not _is_login_click(collapsed[j]):
            return last_auth
    return -1


def _fill_field_key(item: dict[str, Any]) -> str:
    if _is_captcha_fill_item(item):
        return "captcha"
    blob = _trace_label_blob(item)
    if _USER_FIELD.search(blob):
        return "username"
    if _PASS_FIELD.search(blob):
        return "password"
    return (
        f"fill:{_str(item.get('placeholder')) or _str(item.get('name')) or _str(item.get('locate')) or _str(item.get('selector')) or 'field'}"
    )


def _collapse_trace_for_bind(trace: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Collapse explore noise into a codegen-friendly path.

    Drops captcha-refresh retries, repeated midscene noops, duplicate field fills
    (last wins), and repeated login clicks (keep first auth-segment login).
    """
    filtered: list[dict[str, Any]] = []
    seen_mid: set[str] = set()
    for raw in trace or []:
        if not isinstance(raw, dict):
            continue
        if raw.get("status") == "error":
            continue
        kind = _str(raw.get("kind") or raw.get("action"))
        if kind in ("", "done"):
            continue
        if _is_captcha_refresh_click(raw):
            continue
        driver = _str(raw.get("driver") or "playwright").lower()
        if driver == "midscene" and not raw.get("explore_captcha_read") and not _is_captcha_fill_item(raw):
            prompt = _str(raw.get("prompt") or raw.get("locate") or raw.get("selector"))
            key = f"mid::{prompt}"
            if key in seen_mid:
                continue
            seen_mid.add(key)
        filtered.append(raw)

    if not filtered:
        return []

    first_login = next((i for i, it in enumerate(filtered) if _is_login_click(it)), -1)
    last_captcha = max((i for i, it in enumerate(filtered) if _is_captcha_fill_item(it)), default=-1)
    auth_end = max(first_login, last_captcha)

    head: list[dict[str, Any]] = []
    fills: dict[str, dict[str, Any]] = {}
    fill_order: list[str] = []
    captcha_item: dict[str, Any] | None = None
    login_item: dict[str, Any] | None = None
    other_auth: list[dict[str, Any]] = []
    tail: list[dict[str, Any]] = []
    saw_goto = False

    for i, item in enumerate(filtered):
        kind = _trace_action_kind(item)
        if auth_end >= 0 and i > auth_end:
            if _is_login_click(item) or _is_captcha_fill_item(item) or _is_captcha_refresh_click(item):
                continue
            tail.append(item)
            continue
        if kind == "goto":
            if not saw_goto:
                head.append(item)
                saw_goto = True
            continue
        if _is_captcha_fill_item(item):
            # Prefer fill_captcha / captcha fill over bare ai_query for codegen
            if item.get("explore_captcha_read") and kind == "ai_query" and captcha_item:
                continue
            captcha_item = item
            continue
        if _is_login_click(item):
            # Keep the first login control in the auth segment only.
            if login_item is None:
                login_item = item
            continue
        if kind in ("fill", "input"):
            key = _fill_field_key(item)
            if key not in fills:
                fill_order.append(key)
            fills[key] = item
            continue
        other_auth.append(item)

    out: list[dict[str, Any]] = []
    out.extend(head)
    for key in fill_order:
        if key == "captcha":
            continue
        out.append(fills[key])
    if captcha_item is not None:
        out.append(captcha_item)
    out.extend(other_auth)
    if login_item is not None:
        out.append(login_item)
    out.extend(tail)
    return out


def _trace_action_kind(item: dict[str, Any]) -> str:
    kind = _str(item.get("kind") or item.get("action"))
    if kind == "fill_captcha":
        return "fill"
    if kind in ("tap", "ai_tap"):
        return "click"
    if kind in ("input", "ai_input"):
        return "fill"
    return kind


def _is_durable_step_locator(step: dict[str, Any], *, kind: str = "") -> bool:
    """True when the step has a non-snapshot-ref locator (or midscene/goto/captcha)."""
    from app.services.ui_automation.playwright_cli_session import is_snapshot_ref_locator

    action = kind or _str(step.get("action"))
    if action == "goto" or action.startswith("assert"):
        return True
    if step.get("captcha") or action == "fill_captcha":
        return True
    driver = _str(step.get("driver")).lower() or "playwright"
    if driver == "midscene" and (step.get("prompt") or step.get("locate")):
        return True
    cli = _str(step.get("cli_locator"))
    if cli and not is_snapshot_ref_locator(cli):
        return True
    if step.get("placeholder") or step.get("name"):
        return True
    if step.get("role") and step.get("name"):
        return True
    sel = _str(step.get("selector"))
    if not sel or sel.startswith("xpath="):
        return False
    if is_snapshot_ref_locator(sel):
        return False
    return True


def _apply_trace_to_step(step: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    out = dict(step)
    kind = _trace_action_kind(item)
    if kind:
        out["action"] = kind if kind != "fill_captcha" else "fill"
    if item.get("driver"):
        out["driver"] = _str(item.get("driver")).lower() or out.get("driver") or "playwright"
    for key in (
        "placeholder",
        "role",
        "name",
        "selector",
        "cli_locator",
        "prompt",
        "locate",
        "captcha",
        "value",
        "path",
    ):
        if item.get(key) is not None and _str(item.get(key)):
            out[key] = item[key]
    # Never keep a live snapshot ref as the saved selector when we recovered fields
    from app.services.ui_automation.playwright_cli_session import is_snapshot_ref_locator

    if is_snapshot_ref_locator(_str(out.get("selector"))) and (
        out.get("cli_locator") or out.get("role") or out.get("placeholder") or out.get("name")
    ):
        if out.get("cli_locator"):
            out["selector"] = out["cli_locator"]
        elif out.get("placeholder"):
            out["selector"] = f"placeholder={out['placeholder']}"
        elif out.get("role") and out.get("name"):
            out["selector"] = f"role={out['role']}[name=\"{out['name']}\"]"
    target = (
        _str(item.get("cli_locator"))
        or (
            _str(out.get("selector"))
            if not is_snapshot_ref_locator(_str(out.get("selector")))
            else ""
        )
        or _str(item.get("placeholder"))
        or _str(item.get("locate"))
        or _str(item.get("prompt"))
        or _str(item.get("name"))
        or _str(out.get("target"))
    )
    if kind == "goto":
        target = _str(item.get("path") or item.get("value") or target)
        out["value"] = target
    if target:
        out["target"] = target
    if kind == "fill" and item.get("value") is not None and not out.get("value"):
        out["value"] = item.get("value")
    if item.get("captcha") or kind == "fill_captcha":
        out["captcha"] = True
    out["ready"] = _is_durable_step_locator(out, kind=kind or _str(out.get("action")))
    return out


def _trace_item_to_step(item: dict[str, Any]) -> dict[str, Any] | None:
    """Convert one explore trace row into a ready matrix step for codegen."""
    kind = _trace_action_kind(item)
    if kind in ("", "done", "ai_query"):
        # ai_query is folded into fill_captcha
        if item.get("explore_captcha_read") and not item.get("captcha"):
            return {
                "action": "fill",
                "driver": "midscene",
                "prompt": _str(item.get("prompt") or _CAPTCHA_QUERY_HINT),
                "locate": _str(item.get("locate") or item.get("prompt")),
                "captcha": True,
                "ready": True,
                "target": _str(item.get("prompt") or "验证码图片"),
            }
        if kind == "ai_query":
            return None
        return None
    step: dict[str, Any] = {
        "action": "fill" if kind == "fill_captcha" else kind,
        "driver": _str(item.get("driver") or "playwright").lower() or "playwright",
    }
    if kind == "fill_captcha" or item.get("captcha"):
        step["action"] = "fill"
        step["captcha"] = True
        step["kind"] = "fill_captcha"
    for key in (
        "placeholder",
        "role",
        "name",
        "selector",
        "cli_locator",
        "prompt",
        "locate",
        "value",
        "path",
    ):
        if item.get(key) is not None and _str(item.get(key)):
            step[key] = item[key]
    from app.services.ui_automation.playwright_cli_session import is_snapshot_ref_locator

    if is_snapshot_ref_locator(_str(step.get("selector"))) and (
        step.get("cli_locator") or step.get("role") or step.get("placeholder") or step.get("name")
    ):
        if step.get("cli_locator"):
            step["selector"] = step["cli_locator"]
        elif step.get("placeholder"):
            step["selector"] = f"placeholder={step['placeholder']}"
        elif step.get("role") and step.get("name"):
            step["selector"] = f"role={step['role']}[name=\"{step['name']}\"]"
    if kind == "goto":
        path = _str(item.get("path") or item.get("value") or "/")
        step["target"] = path
        step["value"] = path
    else:
        sel = _str(step.get("selector"))
        step["target"] = (
            _str(item.get("cli_locator"))
            or (sel if sel and not is_snapshot_ref_locator(sel) else "")
            or _str(item.get("placeholder"))
            or _str(item.get("locate"))
            or _str(item.get("name"))
            or _str(item.get("prompt"))
            or kind
        )
    if item.get("value") is not None and kind in ("fill", "fill_captcha", "press"):
        step["value"] = item.get("value")
    step["ready"] = _is_durable_step_locator(step, kind=kind)
    return step


def _collapsed_to_steps(collapsed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for item in collapsed:
        if item.get("explore_captcha_read") and item.get("kind") == "ai_query":
            continue
        step = _trace_item_to_step(item)
        if step:
            steps.append(step)
    return steps


def _finalize_hydrated_row(raw: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    row = dict(raw)
    expected = _str(row.get("expected"))
    out_steps = list(steps)
    if expected and not any(_str(s.get("action")).startswith("assert") for s in out_steps):
        out_steps.extend(_skeleton_steps_for_row(start="", expected=expected)[1:])
    for s in out_steps:
        # Preserve False from bind; recompute when unset
        if s.get("ready") is not False:
            s["ready"] = _is_durable_step_locator(s)
    row["steps"] = out_steps[:40]
    interactive = [
        s
        for s in out_steps
        if _str(s.get("action")) not in ("",)
        and not _str(s.get("action")).startswith("assert")
    ]
    row["ready"] = bool(interactive) and all(bool(s.get("ready")) for s in interactive)
    row["has_assert"] = any(_str(s.get("action")).startswith("assert") for s in out_steps)
    return row


def _row_needs_login_prefix(row: dict[str, Any], index: int) -> bool:
    """Non-login cases need login steps prepended for independent dry-run.

    Skeleton matrices often copy plan start_path (/login) onto every row, so do not
    use start_url alone to skip the prefix — rely on case name / index.
    """
    if index <= 0:
        return False
    name = _str(row.get("name"))
    # Dedicated login cases are self-contained
    if re.search(r"登录|login|sign\s*in", name, re.I):
        return False
    return True


def _login_prefix_steps(collapsed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Auth segment through the login boundary (inclusive)."""
    if not collapsed:
        return []
    boundary = _login_boundary_index(collapsed)
    if boundary < 0:
        # Username/password fills without a detected post-login tail
        fills = [
            it
            for it in collapsed
            if _trace_action_kind(it) in ("fill", "fill_captcha", "input", "goto")
            or _is_captcha_fill_item(it)
        ]
        return _collapsed_to_steps(fills[:6]) if fills else []
    return _collapsed_to_steps(collapsed[: boundary + 1])


def _merge_login_prefix(login_steps: list[dict[str, Any]], case_steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not login_steps:
        return case_steps
    # Drop leading goto from case if login already navigates
    rest = list(case_steps)
    while rest and _str(rest[0].get("action")) == "goto":
        rest = rest[1:]
    return list(login_steps) + rest


def _split_even(items: list[dict[str, Any]], n: int) -> list[list[dict[str, Any]]]:
    if n <= 0:
        return []
    if not items:
        return [[] for _ in range(n)]
    if n == 1:
        return [list(items)]
    size = max(1, len(items) // n)
    chunks: list[list[dict[str, Any]]] = []
    for i in range(n):
        start = i * size
        end = len(items) if i == n - 1 else min(len(items), (i + 1) * size)
        chunks.append(items[start:end])
    return chunks


def _path_first_segment(path: str) -> str:
    """First non-empty path segment for business-area cuts (empty for auth paths)."""
    raw = _str(path).split("?")[0].split("#")[0]
    if not raw:
        return ""
    if not raw.startswith("/"):
        raw = "/" + raw
    parts = [p for p in raw.split("/") if p]
    if not parts:
        return ""
    if parts[0].lower() in _AUTH_PATH_SEG:
        return ""
    return parts[0].lower()


def _segment_label_from_path(
    chunk: list[dict[str, Any]],
    *,
    fallback: str = "后续操作",
) -> str:
    """Name a segment from path first-segment — never raw control labels."""
    for item in chunk:
        seg = _path_first_segment(_str(item.get("path")))
        if seg:
            return seg[:80]
    return fallback


def _chunk_interactive_count(chunk: list[dict[str, Any]]) -> int:
    n = 0
    for item in chunk:
        kind = _trace_action_kind(item)
        if kind in ("", "done", "goto"):
            continue
        n += 1
    return n


def _merge_tiny_segments(
    segments: list[tuple[str, list[dict[str, Any]]]],
    *,
    min_interactive: int = 2,
) -> list[tuple[str, list[dict[str, Any]]]]:
    """Merge segments with too few interactive steps into the previous one."""
    if not segments:
        return []
    out: list[tuple[str, list[dict[str, Any]]]] = [segments[0]]
    for label, chunk in segments[1:]:
        if _chunk_interactive_count(chunk) < min_interactive and out:
            prev_label, prev_chunk = out[-1]
            out[-1] = (prev_label, list(prev_chunk) + list(chunk))
        else:
            out.append((label, chunk))
    if len(out) >= 2 and _chunk_interactive_count(out[0][1]) < min_interactive:
        (_, c0), (l1, c1) = out[0], out[1]
        out = [(l1, list(c0) + list(c1))] + out[2:]
    return out


def _cap_segments(
    segments: list[tuple[str, list[dict[str, Any]]]],
    *,
    max_n: int = 5,
    fallback: str = "后续操作",
) -> list[tuple[str, list[dict[str, Any]]]]:
    """Keep at most max_n segments; merge overflow into the last (never collapse to 1)."""
    if len(segments) <= max_n:
        return segments
    head = list(segments[: max_n - 1])
    merged_items: list[dict[str, Any]] = []
    for _, chunk in segments[max_n - 1 :]:
        merged_items.extend(chunk)
    head.append((_segment_label_from_path(merged_items, fallback=fallback), merged_items))
    return head


def _split_tail_segments(
    tail: list[dict[str, Any]],
    labels: list[str] | None = None,
    *,
    fallback_name: str = "登录后业务流",
) -> list[tuple[str, list[dict[str, Any]]]]:
    """Split post-login trace by first-path-segment changes only (no CRUD keyword cuts).

    ``labels`` ignored (no checklist 1:1). SPA with no path change → one segment.
    """
    if not tail:
        return []
    del labels  # checklist must not drive even splits

    cut_idxs = [0]
    last_seg = _path_first_segment(_str(tail[0].get("path")))
    for i, item in enumerate(tail):
        if i == 0:
            continue
        path = _str(item.get("path"))
        seg = _path_first_segment(path)
        if seg and seg != last_seg:
            if i - cut_idxs[-1] >= 1:
                cut_idxs.append(i)
            last_seg = seg
        elif seg:
            last_seg = seg

    cut_idxs = sorted(set(cut_idxs))
    segments: list[tuple[str, list[dict[str, Any]]]] = []
    for j, start in enumerate(cut_idxs):
        end = cut_idxs[j + 1] if j + 1 < len(cut_idxs) else len(tail)
        chunk = tail[start:end]
        if chunk:
            segments.append(
                (_segment_label_from_path(chunk, fallback=fallback_name), chunk)
            )
    segments = _cap_segments(segments, max_n=5, fallback=fallback_name)
    segments = _merge_tiny_segments(segments)
    if len(segments) >= 2:
        return segments
    if segments:
        return [(fallback_name, list(segments[0][1]))]
    return [(fallback_name, list(tail))]


def _trace_summary_for_derive(collapsed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compact indexed actions for post-explore LLM case splitting."""
    out: list[dict[str, Any]] = []
    for i, item in enumerate(collapsed):
        kind = _trace_action_kind(item)
        if kind in ("", "done"):
            continue
        row: dict[str, Any] = {"i": i, "kind": kind}
        for key in ("path", "placeholder", "role", "name", "locate", "selector", "cli_locator", "prompt", "value"):
            if item.get(key) is not None and _str(item.get(key)):
                val = item.get(key)
                if key == "value" and len(_str(val)) > 40:
                    val = _str(val)[:40]
                row[key] = val
        if item.get("captcha") or item.get("explore_captcha_read"):
            row["captcha"] = True
        out.append(row)
    return out[:80]


def _is_mega_single_case(rows: list[dict[str, Any]], collapsed: list[dict[str, Any]]) -> bool:
    """True when a single LLM case looks broken (covers most of the trace with <3 acts)."""
    if len(rows) != 1 or not collapsed:
        return False
    steps = rows[0].get("steps") if isinstance(rows[0].get("steps"), list) else []
    n_steps = len([s for s in steps if isinstance(s, dict) and _str(s.get("action"))])
    n_collapsed = len(collapsed)
    if n_collapsed <= 1:
        return False
    # Short-step blob covering most of the explore — force fallback
    if n_steps >= 3:
        return False
    return n_steps >= max(1, int(n_collapsed * 0.8))


def _post_login_collapsed(collapsed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    boundary = _login_boundary_index(collapsed)
    if boundary < 0 or boundary >= len(collapsed) - 1:
        return list(collapsed)
    return list(collapsed[boundary + 1 :])


def _distinct_path_segments(items: list[dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for it in items:
        seg = _path_first_segment(_str(it.get("path")))
        if seg:
            out.add(seg)
    return out


def _row_looks_like_login(row: dict[str, Any]) -> bool:
    name = _norm_ws(_str(row.get("name")))
    return bool(_LOGIN_BTN.search(name))


def _row_interactive_count(row: dict[str, Any]) -> int:
    steps = row.get("steps") if isinstance(row.get("steps"), list) else []
    n = 0
    for s in steps:
        if not isinstance(s, dict):
            continue
        action = _str(s.get("action"))
        if not action or action == "goto" or action.startswith("assert"):
            continue
        n += 1
    return n


def _row_name_is_control_label(row: dict[str, Any]) -> bool:
    """True when case name equals a step control name/placeholder (over-split smell)."""
    name = _norm_ws(_str(row.get("name"))).lower()
    if not name:
        return False
    for s in row.get("steps") or []:
        if not isinstance(s, dict):
            continue
        for key in ("name", "placeholder"):
            label = _norm_ws(_str(s.get(key))).lower()
            if label and label == name:
                return True
    return False


def _is_under_split_matrix(rows: list[dict[str, Any]], collapsed: list[dict[str, Any]]) -> bool:
    """True when LLM kept too few cases while post-login trace spans multiple path modules."""
    if not rows or not collapsed:
        return False
    n = len(rows)
    if n > 2:
        return False
    if n == 2 and not _row_looks_like_login(rows[0]):
        return False
    tail = _post_login_collapsed(collapsed)
    if not tail:
        return False
    return len(_distinct_path_segments(tail)) >= 2


def _is_over_split_matrix(rows: list[dict[str, Any]], collapsed: list[dict[str, Any]]) -> bool:
    """True when LLM produced tiny / control-named cases (structural over-split)."""
    if not rows or len(rows) < 2:
        return False
    biz_rows = [r for r in rows if isinstance(r, dict) and not _row_looks_like_login(r)]
    if not biz_rows:
        return False
    short = 0
    for r in biz_rows:
        n_int = _row_interactive_count(r)
        if n_int < 2:
            return True
        if _row_name_is_control_label(r):
            return True
        if n_int < 3:
            short += 1
    tail = _post_login_collapsed(collapsed)
    path_n = max(1, len(_distinct_path_segments(tail)))
    if len(biz_rows) > path_n * 2 and short >= max(1, len(biz_rows) // 2):
        return True
    return False


def _fallback_matrix_from_trace(
    *,
    trace: list[dict[str, Any]] | None,
    goal: str = "",
    start_path: str = "/",
    case_name: str | None = None,
    checklist: list[str] | None = None,
) -> list[dict[str, Any]]:
    """No LLM / LLM fail: login + path-module business segments (coarse, no CRUD cuts)."""
    collapsed = _collapse_trace_for_bind(trace)
    if not collapsed:
        return []
    steps_all = _collapsed_to_steps(collapsed)
    name0 = _str(case_name) or _str(goal) or "探索脚本"
    del checklist  # never 1:1 checklist → matrix
    boundary = _login_boundary_index(collapsed)

    def _single() -> list[dict[str, Any]]:
        return [
            _finalize_hydrated_row(
                {
                    "id": "TC-001",
                    "name": name0[:80],
                    "start_url": start_path or "/",
                    "expected": "",
                },
                steps_all,
            )
        ]

    def _rows_from_segments(
        segments: list[tuple[str, list[dict[str, Any]]]],
        *,
        start_idx: int = 1,
        needs_auth: bool = False,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for offset, (label, chunk) in enumerate(segments):
            steps = _collapsed_to_steps(chunk)
            if not steps:
                continue
            idx = start_idx + offset
            row = _finalize_hydrated_row(
                {
                    "id": f"TC-{idx:02d}",
                    "name": _str(label)[:80] or f"用例{idx}",
                    "start_url": start_path or "/",
                    "expected": "",
                },
                steps,
            )
            if needs_auth:
                row["needs_auth"] = True
            out.append(row)
        return out

    if boundary < 0 or boundary >= len(collapsed) - 1:
        # No clear login boundary: optional path-module cuts, else one E2E case
        if len(collapsed) >= 4:
            segments = _split_tail_segments(
                collapsed, None, fallback_name=name0[:80] or "探索脚本"
            )
            rows = _rows_from_segments(segments, start_idx=1, needs_auth=False)
            if rows:
                return rows
        return _single()

    head = collapsed[: boundary + 1]
    tail = collapsed[boundary + 1 :]
    login_steps = _collapsed_to_steps(head)
    rows: list[dict[str, Any]] = [
        _finalize_hydrated_row(
            {
                "id": "TC-01",
                "name": "登录成功",
                "start_url": start_path or "/",
                "expected": "",
            },
            login_steps,
        )
    ]

    # Hollow guard: do not invent a goal-named business case from a 0–1 step tail.
    if _chunk_interactive_count(tail) < 2:
        if login_steps and _chunk_interactive_count(head) >= 1:
            return rows
        return _single()

    biz_label = (
        _str(case_name)
        or _str(goal)
        or "登录后业务流"
    )[:80]
    # Path-module cuts only; SPA → one business E2E named from case/goal.
    segments = _split_tail_segments(tail, None, fallback_name=biz_label)
    if not segments and tail:
        segments = [(biz_label, list(tail))]
    elif len(segments) == 1:
        segments = [(biz_label or segments[0][0], segments[0][1])]

    rows.extend(_rows_from_segments(segments, start_idx=2, needs_auth=True))
    return rows if len(rows) >= 2 else (_single() if not rows else rows)


def _apply_login_prefix_to_matrix(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mark business cases as needs_auth; do not prepend login steps (reuse storageState)."""
    out: list[dict[str, Any]] = []
    for i, raw in enumerate(rows):
        row = dict(raw)
        if _row_needs_login_prefix(row, i):
            row["needs_auth"] = True
        out.append(row)
    return out


def warn_if_login_stuck(
    trace: list[dict[str, Any]] | None,
    *,
    matrix: list[dict[str, Any]] | None = None,
    single_case: bool = False,
) -> str | None:
    """User-facing hint when explore barely left auth / produced only a login case."""
    if single_case:
        return None
    collapsed = _collapse_trace_for_bind(trace)
    if not collapsed:
        return None
    boundary = _login_boundary_index(collapsed)
    thin_tail = False
    if boundary >= 0 and boundary < len(collapsed) - 1:
        thin_tail = _chunk_interactive_count(collapsed[boundary + 1 :]) < 2
    elif boundary >= 0:
        thin_tail = True
    rows = [r for r in (matrix or []) if isinstance(r, dict)]
    only_login = bool(rows) and all(_row_looks_like_login(r) for r in rows)
    if not thin_tail and not only_login:
        return None
    return (
        "提示：探索似乎未进入业务页（登录后有效操作很少，或仅生成了登录用例）。"
        "请确认账号密码与验证码是否正确后重试；也可写成「账号密码 user pass」。"
    )


def derive_matrix_from_explore(
    *,
    prompt: str = "",
    goal: str = "",
    trace: list[dict[str, Any]] | None,
    llm: Any = None,
    start_path: str = "/",
    checklist: list[str] | None = None,
    case_name: str | None = None,
    model: str | None = None,
) -> list[dict[str, Any]]:
    """After one explore: split collapsed trace into multiple ready matrix rows."""
    collapsed = _collapse_trace_for_bind(trace)
    if not collapsed:
        return []

    summary = _trace_summary_for_derive(collapsed)
    rows: list[dict[str, Any]] = []

    if llm is not None and summary:
        try:
            from app.services.ui_automation.ui_ai_explorer import _extract_json

            messages = [
                {
                    "role": "system",
                    "content": (
                        "你是 UI 测试用例拆分助手。根据一次界面探索的操作轨迹，拆成可独立执行的端到端用例。"
                        "只输出 JSON 对象，键 matrix(array)。每项："
                        "id(string 如 TC-01), name(string), expected(string 可断言终态), "
                        "step_indexes(array of int，对应输入 trace 摘要里的 i)。"
                        "规则："
                        "checklist 只是探索检查点，禁止一项 checklist 对应一条 matrix；"
                        "每条（登录除外）须为可独立理解的完整业务闭环，交互 step_indexes 建议 ≥2；"
                        "禁止单步用例、禁止仅填一个字段、禁止仅点确认/提交成案；"
                        "登录相关操作归 TC-01；后续用例不要重复登录步（系统会自动补登录）；"
                        "按轨迹中真实出现的导航/路径模块划分业务区，不要臆造模块名；"
                        "名称用业务结果语义，不要用控件裸文案（如字段 placeholder、确定按钮）；"
                        "索引必须来自输入，优先连续索引。"
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "user_prompt": (prompt or "")[:800],
                            "goal": goal or "",
                            "checklist": list(checklist or [])[:20],
                            "start_path": start_path or "/",
                            "trace": summary,
                        },
                        ensure_ascii=False,
                    ),
                },
            ]
            raw = llm.chat_complete(messages, model=model, db=None, cfg=llm, scene="UI 探索后拆用例")
            data = _extract_json(raw)
            matrix_raw = []
            if isinstance(data, dict):
                matrix_raw = data.get("matrix") or data.get("cases") or []
            if isinstance(matrix_raw, list):
                for idx, item in enumerate(matrix_raw, start=1):
                    if not isinstance(item, dict):
                        continue
                    name = _str(item.get("name") or item.get("title"))
                    if not name:
                        continue
                    cid = _str(item.get("id")) or f"TC-{idx:02d}"
                    indexes = item.get("step_indexes") or item.get("steps") or []
                    picked: list[dict[str, Any]] = []
                    if isinstance(indexes, list) and indexes and all(isinstance(x, int) for x in indexes):
                        for i in indexes:
                            if 0 <= i < len(collapsed):
                                step = _trace_item_to_step(collapsed[i])
                                if step:
                                    picked.append(step)
                    elif isinstance(indexes, list):
                        for part in indexes:
                            if isinstance(part, int) and 0 <= part < len(collapsed):
                                step = _trace_item_to_step(collapsed[part])
                                if step:
                                    picked.append(step)
                            elif isinstance(part, dict):
                                # Allow {i: n} or full step dict
                                if isinstance(part.get("i"), int) and 0 <= int(part["i"]) < len(collapsed):
                                    step = _trace_item_to_step(collapsed[int(part["i"])])
                                    if step:
                                        picked.append(step)
                                else:
                                    step = normalize_matrix_step(part, default_start=start_path or "/")
                                    if step:
                                        step["ready"] = True
                                        picked.append(step)
                    if not picked:
                        continue
                    expected = _str(item.get("expected"))
                    rows.append(
                        _finalize_hydrated_row(
                            {
                                "id": cid,
                                "name": name[:80],
                                "start_url": _str(item.get("start_url") or start_path) or "/",
                                "expected": expected,
                                "preconditions": _str(item.get("preconditions")),
                            },
                            picked,
                        )
                    )
        except Exception:  # noqa: BLE001
            rows = []

    if rows and (
        _is_mega_single_case(rows, collapsed)
        or _is_under_split_matrix(rows, collapsed)
        or _is_over_split_matrix(rows, collapsed)
    ):
        rows = []

    if not rows:
        rows = _fallback_matrix_from_trace(
            trace=trace,
            goal=goal,
            start_path=start_path or "/",
            case_name=case_name,
            checklist=list(checklist or []),
        )
    return _apply_login_prefix_to_matrix(rows)


def hydrate_matrix_from_trace(
    matrix: list[dict[str, Any]] | None,
    trace: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """After explore: hydrate each matrix row from case_id-tagged (or split) trace."""
    rows_in = [r for r in (matrix or []) if isinstance(r, dict)]
    if not rows_in:
        return []

    by_case: dict[str, list[dict[str, Any]]] = {}
    for raw in trace or []:
        if not isinstance(raw, dict):
            continue
        cid = _str(raw.get("case_id"))
        if not cid:
            continue
        by_case.setdefault(cid, []).append(raw)

    if by_case:
        out: list[dict[str, Any]] = []
        for i, raw in enumerate(rows_in):
            cid = _str(raw.get("id"))
            items = by_case.get(cid) or []
            if not items:
                out.append(skeletonize_matrix_row(raw))
                continue
            steps = _collapsed_to_steps(_collapse_trace_for_bind(items))
            if not steps:
                out.append(skeletonize_matrix_row(raw))
                continue
            row = _finalize_hydrated_row(raw, steps)
            if _row_needs_login_prefix(raw, i):
                row["needs_auth"] = True
            out.append(row)
        return out

    # No case_id tags: single row gets full trace; multi-row splits at login then distributes tail.
    collapsed = _collapse_trace_for_bind(trace)
    if not collapsed:
        return [skeletonize_matrix_row(r) for r in rows_in]

    if len(rows_in) == 1:
        return [_finalize_hydrated_row(rows_in[0], _collapsed_to_steps(collapsed))]

    last_login = max((i for i, it in enumerate(collapsed) if _is_login_click(it)), default=-1)
    if last_login < 0:
        chunks = _split_even(collapsed, len(rows_in))
        return [
            _finalize_hydrated_row(raw, _collapsed_to_steps(chunk))
            if chunk
            else skeletonize_matrix_row(raw)
            for raw, chunk in zip(rows_in, chunks)
        ]

    head = collapsed[: last_login + 1]
    tail = collapsed[last_login + 1 :]
    login_steps = _collapsed_to_steps(head)
    out = [_finalize_hydrated_row(rows_in[0], login_steps)]
    rest = rows_in[1:]
    if not rest:
        return out
    if not tail:
        out.extend(skeletonize_matrix_row(r) for r in rest)
        return out
    for i, (raw, chunk) in enumerate(zip(rest, _split_even(tail, len(rest))), start=1):
        steps = _collapsed_to_steps(chunk)
        if not steps:
            out.append(skeletonize_matrix_row(raw))
            continue
        row = _finalize_hydrated_row(raw, steps)
        if _row_needs_login_prefix(raw, i):
            row["needs_auth"] = True
        out.append(row)
    return out


def bind_trace_to_matrix(
    matrix: list[dict[str, Any]] | None,
    trace: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Fill matrix step targets from explore trace (deduped). Marks row.ready.

    Prefer hydrate_matrix_from_trace for post-explore codegen (skeleton → code).
    """
    # If matrix rows look like skeletons (only goto/assert), hydrate from full trace.
    rows_in = [r for r in (matrix or []) if isinstance(r, dict)]
    if rows_in:
        interactive = 0
        for r in rows_in:
            for s in r.get("steps") or []:
                if isinstance(s, dict):
                    a = _str(s.get("action"))
                    if a and a not in ("goto",) and not a.startswith("assert"):
                        interactive += 1
        if interactive <= 1:
            return hydrate_matrix_from_trace(matrix, trace)
    collapsed = _collapse_trace_for_bind(trace)
    rows: list[dict[str, Any]] = []
    cursor = 0
    for raw in matrix or []:
        if not isinstance(raw, dict):
            continue
        row = dict(raw)
        steps_out: list[dict[str, Any]] = []
        for step in row.get("steps") or []:
            if not isinstance(step, dict):
                continue
            action = _str(step.get("action"))
            if action.startswith("assert") or action == "goto":
                bound = dict(step)
                if action == "goto":
                    bound["ready"] = True
                    if not bound.get("target"):
                        bound["target"] = bound.get("value") or row.get("start_url") or "/"
                else:
                    # Asserts are codegen-ready from plan text; no locator bind required.
                    bound["ready"] = True
                steps_out.append(bound)
                continue
            if cursor < len(collapsed):
                item = collapsed[cursor]
                # Prefer matching action kinds; otherwise take next interactive step.
                while cursor < len(collapsed):
                    item = collapsed[cursor]
                    tkind = _trace_action_kind(item)
                    if tkind == action or (
                        action in ("fill", "click", "press") and tkind in ("fill", "click", "press", "goto")
                    ):
                        if tkind == "goto" and action != "goto":
                            cursor += 1
                            continue
                        steps_out.append(_apply_trace_to_step(step, item))
                        cursor += 1
                        break
                    cursor += 1
                else:
                    unbound = dict(step)
                    unbound["ready"] = False
                    steps_out.append(unbound)
            else:
                unbound = dict(step)
                unbound["ready"] = False
                steps_out.append(unbound)
        row["steps"] = steps_out
        interactive = [s for s in steps_out if _str(s.get("action")) not in ("goto",) and not _str(s.get("action")).startswith("assert")]
        row["ready"] = bool(steps_out) and all(
            s.get("ready") for s in steps_out if not _str(s.get("action")).startswith("assert")
        ) and (
            not interactive or any(s.get("ready") for s in interactive)
        )
        # Require at least one assert per case for dry-run gate
        row["has_assert"] = any(_str(s.get("action")).startswith("assert") for s in steps_out)
        rows.append(row)
    return rows


def matrix_bind_issues(matrix: list[dict[str, Any]] | None) -> list[str]:
    """Human-readable reasons the matrix cannot drive a passing dry-run.

    Requires at least one ready case with asserts (typically the primary path).
    Unbound secondary cases are skipped by codegen and do not alone fail the gate.
    """
    issues: list[str] = []
    rows = [r for r in (matrix or []) if isinstance(r, dict)]
    if not rows:
        return ["用例矩阵为空"]
    ready_rows = [r for r in rows if r.get("ready")]
    if not ready_rows:
        first = rows[0]
        cid = _str(first.get("id") or first.get("name") or "UC-001")
        unbound = []
        for step in first.get("steps") or []:
            if not isinstance(step, dict):
                continue
            action = _str(step.get("action"))
            if action.startswith("assert") or action == "goto":
                continue
            if not step.get("ready"):
                unbound.append(f"{action} {step.get('target') or ''}".strip())
        if unbound:
            issues.append(f"{cid}: 步骤未绑定 locator（{unbound[0]}）")
        else:
            issues.append(f"{cid}: 用例未就绪")
        return issues
    for row in ready_rows:
        cid = _str(row.get("id") or row.get("name") or "?")
        steps = row.get("steps") or []
        has_assert = any(
            _str(s.get("action")).startswith("assert") for s in steps if isinstance(s, dict)
        )
        if not has_assert:
            issues.append(f"{cid}: 缺少 assert_text/assert_url")
    return issues[:12]
