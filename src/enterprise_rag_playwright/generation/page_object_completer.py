from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List

from enterprise_rag_playwright.framework.patcher import (
    append_locator,
    append_method,
    ensure_expect_import,
    ensure_locator_import,
    replace_method_body,
)
from enterprise_rag_playwright.generation.prompt_library import METHOD_COMPLETION_SYSTEM, METHOD_COMPLETION_USER_TEMPLATE
from enterprise_rag_playwright.models.domain import LocatorCandidate, PageObjectMethod, StepAction
from enterprise_rag_playwright.providers.base import LLMProvider
from enterprise_rag_playwright.utils.files import read_text


def _default_method_name(step: StepAction) -> str:
    base = step.target or step.expected or step.raw_text
    tokens = re.findall(r"[A-Za-z0-9]+", base)
    if not tokens:
        return f"{step.action}Action"
    camel = "".join(token.capitalize() for token in tokens[:5])
    prefix = {
        "fill": "enter",
        "click": "click",
        "select": "select",
        "navigate": "open",
        "assert_text": "verify",
        "assert_title": "verify",
        "wait": "waitFor",
        "check": "check",
        "uncheck": "uncheck",
    }.get(step.action, "handle")
    return f"{prefix}{camel}"


def _locator_key_for_method(method_name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9]+", "_", method_name).strip("_")
    if not base:
        base = "generatedLocator"
    return base[0].lower() + base[1:] + "Locator"


def _derive_raw_locator(candidate: LocatorCandidate) -> str:
    if candidate.locator and not candidate.locator.startswith("page."):
        return candidate.locator
    summary = candidate.element_summary or {}
    test_id = summary.get("test_id") or ""
    element_id = summary.get("element_id") or ""
    name = summary.get("name") or ""
    css_path = summary.get("css_path") or ""
    if test_id:
        return f"[data-testid='{test_id}']"
    if element_id:
        return f"#{element_id}"
    if name:
        return f"[name='{name}']"
    return css_path


def _pick_storage_locator(locator_candidates: List[LocatorCandidate]) -> str:
    for candidate in locator_candidates:
        raw = _derive_raw_locator(candidate)
        if raw:
            return raw
    return ""


def _best_interaction_locator(locator_candidates: List[LocatorCandidate], locator_module_ref: str = "") -> str:
    if locator_module_ref:
        return f"this.page.locator({locator_module_ref})"
    if not locator_candidates:
        return "this.page"
    candidate = locator_candidates[0].locator
    if candidate.startswith("page."):
        return candidate.replace("page.", "this.page.", 1)
    return f"this.page.locator({json.dumps(candidate)})"


def _target_phrase(step: StepAction) -> str:
    base = (step.target or step.expected or step.raw_text or "").strip()
    base = re.sub(
        r"^(click|tap|press|enter|type|fill|select|choose|verify|assert|check|uncheck|wait for)\s+",
        "",
        base,
        flags=re.IGNORECASE,
    )
    base = re.sub(
        r"\s+(button|link|field|textbox|input|dropdown|combobox|checkbox)$",
        "",
        base,
        flags=re.IGNORECASE,
    )
    base = base.strip(" \t\"'")
    return re.sub(r"\s+", " ", base)


def _target_regex(step: StepAction) -> str:
    phrase = _target_phrase(step)
    if not phrase:
        phrase = step.raw_text or "target"
    return f"/{re.escape(phrase)}/i"


def _heuristic_interaction_locator(step: StepAction) -> str:
    target_regex = _target_regex(step)
    phrase = _target_phrase(step).lower()

    if step.action in {"click", "check", "uncheck"}:
        if any(token in phrase for token in ["link", "menu", "tab"]):
            return f"this.page.getByRole('link', {{ name: {target_regex} }}).first()"
        if any(token in phrase for token in ["checkbox", "remember me", "accept", "agree"]):
            return f"this.page.getByRole('checkbox', {{ name: {target_regex} }}).first()"
        return f"this.page.getByRole('button', {{ name: {target_regex} }}).first()"
    if step.action == "fill":
        return f"this.page.getByRole('textbox', {{ name: {target_regex} }}).first()"
    if step.action == "select":
        return f"this.page.getByRole('combobox', {{ name: {target_regex} }}).first()"
    if step.action == "wait":
        return f"this.page.getByText({target_regex}).first()"
    return "this.page"


def _deterministic_payload(
    step: StepAction,
    existing_method: PageObjectMethod | None,
    locator_candidates: List[LocatorCandidate],
    locator_module_ref: str = "",
) -> dict:
    method_name = existing_method.method_name if existing_method else _default_method_name(step)
    locator_value = _pick_storage_locator(locator_candidates)
    locator_key = _locator_key_for_method(method_name)
    interaction_expr = _best_interaction_locator(locator_candidates, locator_module_ref)

    if step.action == "navigate":
        expected_title = (step.expected or "").strip()
        body_lines = [
            "{",
            "    await this.page.goto(url);",
            "    await this.page.waitForLoadState('domcontentloaded');",
        ]
        if expected_title:
            body_lines.append(
                f"    await expect(this.page).toHaveTitle(new RegExp({json.dumps(expected_title)}, 'i'));"
            )
        body_lines.append("  }")
        return {
            "locator_key": locator_key,
            "locator_value": locator_value,
            "method_name": method_name,
            "method_body": "\n".join(body_lines),
            "explanation": "Deterministic navigate method generated without needing a specific element locator.",
        }

    if step.action == "assert_title":
        expected = step.expected or step.raw_text
        return {
            "locator_key": locator_key,
            "locator_value": locator_value,
            "method_name": method_name,
            "method_body": "\n".join([
                "{",
                f"    await expect(this.page).toHaveTitle(new RegExp({json.dumps(expected)}, 'i'));",
                "  }",
            ]),
            "explanation": "Deterministic title assertion method generated from step semantics.",
        }

    if step.action == "assert_text":
        expected = step.expected or step.raw_text
        body = "\n".join([
            "{",
            "    const actualText = expectedText ?? '';",
            f"    await expect({interaction_expr}).toContainText(actualText || {json.dumps(expected)});",
            "  }",
        ])
        return {
            "locator_key": locator_key,
            "locator_value": locator_value,
            "method_name": method_name,
            "method_body": body,
            "explanation": "Deterministic text assertion method generated from step semantics.",
        }

    if locator_candidates:
        if step.action == "click":
            method_body = "\n".join(["{", f"    await {interaction_expr}.click();", "  }"])
        elif step.action == "fill":
            method_body = "\n".join(["{", f"    await {interaction_expr}.fill(value);", "  }"])
        elif step.action == "select":
            method_body = "\n".join(["{", f"    await {interaction_expr}.selectOption({{ label: value }});", "  }"])
        elif step.action == "wait":
            method_body = "\n".join(["{", f"    await {interaction_expr}.waitFor();", "  }"])
        elif step.action == "check":
            method_body = "\n".join(["{", f"    await {interaction_expr}.check();", "  }"])
        elif step.action == "uncheck":
            method_body = "\n".join(["{", f"    await {interaction_expr}.uncheck();", "  }"])
        else:
            method_body = "\n".join(["{", "    // Unsupported step for deterministic generation", "  }"])
        return {
            "locator_key": locator_key,
            "locator_value": locator_value,
            "method_name": method_name,
            "method_body": method_body,
            "explanation": "Deterministic method generated from top-ranked live DOM locator candidate.",
        }

    heuristic_expr = _heuristic_interaction_locator(step)
    if step.action == "click":
        method_body = "\n".join(["{", f"    const target = {heuristic_expr};", "    await target.click();", "  }"])
    elif step.action == "fill":
        method_body = "\n".join(["{", f"    const target = {heuristic_expr};", "    await target.fill(value);", "  }"])
    elif step.action == "select":
        method_body = "\n".join(["{", f"    const target = {heuristic_expr};", "    await target.selectOption({ label: value });", "  }"])
    elif step.action == "wait":
        method_body = "\n".join(["{", f"    const target = {heuristic_expr};", "    await target.waitFor();", "  }"])
    elif step.action == "check":
        method_body = "\n".join(["{", f"    const target = {heuristic_expr};", "    await target.check();", "  }"])
    elif step.action == "uncheck":
        method_body = "\n".join(["{", f"    const target = {heuristic_expr};", "    await target.uncheck();", "  }"])
    else:
        method_body = "\n".join(["{", f"    // Heuristic fallback generated for step: {step.raw_text}", "  }"])
    return {
        "locator_key": locator_key,
        "locator_value": "",
        "method_name": method_name,
        "method_body": method_body,
        "explanation": "Heuristic method generated from step text because no live DOM locator candidate was available.",
    }


def complete_or_create_method(
    provider: LLMProvider,
    step: StepAction,
    class_name: str,
    page_object_file: Path,
    locator_file: Path,
    existing_method: PageObjectMethod | None,
    locator_candidates: List[LocatorCandidate],
) -> dict:
    style_context = read_text(page_object_file)[:4000]
    method_signature = (
        f"async {existing_method.method_name}({', '.join(existing_method.parameters)})"
        if existing_method else f"async {_default_method_name(step)}(value)"
    )
    comments = existing_method.comments if existing_method else []

    locator_key = _locator_key_for_method(existing_method.method_name if existing_method else _default_method_name(step))
    raw_locator_value = _pick_storage_locator(locator_candidates)
    locator_module_ref = ""
    if raw_locator_value:
        append_locator(locator_file, locator_key, raw_locator_value, comment=f"Generated for step: {step.raw_text}")
        locator_export = ensure_locator_import(page_object_file, locator_file)
        locator_module_ref = f"{locator_export}.{locator_key}"

    payload = None
    if locator_candidates:
        for _ in range(3):
            try:
                payload = provider.complete_json(
                    METHOD_COMPLETION_SYSTEM,
                    METHOD_COMPLETION_USER_TEMPLATE.format(
                        style_context=style_context,
                        class_name=class_name,
                        method_signature=method_signature,
                        step_json=json.dumps(step.to_dict(), indent=2),
                        locator_json=json.dumps([item.to_dict() for item in locator_candidates], indent=2),
                        comments="\n".join(comments),
                    ),
                )
                if payload:
                    break
            except Exception:
                payload = None

    if not payload:
        payload = _deterministic_payload(step, existing_method, locator_candidates, locator_module_ref=locator_module_ref)

    payload["locator_key"] = locator_key
    payload["locator_value"] = raw_locator_value or payload.get("locator_value", "")
    method_name = existing_method.method_name if existing_method else payload["method_name"]
    method_body = payload["method_body"]

    if "expect(" in method_body:
        ensure_expect_import(page_object_file)
    if existing_method:
        replace_method_body(page_object_file, existing_method.method_name, method_body)
    else:
        if step.action in {"fill", "select"}:
            params = ["value"]
        elif step.action == "assert_text":
            params = ["expectedText"]
        elif step.action == "navigate":
            params = ["url"]
        else:
            params = []
        append_method(page_object_file, method_name, params, method_body)

    payload["method_name"] = method_name
    return payload
