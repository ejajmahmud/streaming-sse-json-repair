"""Single-pass stack-based scanner and repair engine for truncated streaming JSON."""
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


class JsonRepairError(ValueError):
    """Raised when input cannot be repaired into valid JSON."""


@dataclass(frozen=True)
class RepairResult:
    """Repaired JSON output and structural telemetry."""

    repaired_text: str
    parsed: Any
    was_repaired: bool
    is_complete: bool
    repairs_applied: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repaired_text": self.repaired_text,
            "parsed": self.parsed,
            "was_repaired": self.was_repaired,
            "is_complete": self.is_complete,
            "repairs_applied": list(self.repairs_applied),
        }


def _strip_trailing_partial_escape(s: str) -> Tuple[str, bool]:
    """Ensure an open string does not end with a broken escape like '\\' or '\\u12'."""
    if not s:
        return s, False
    # Check for truncated \uXXXX within last 5 characters
    tail_idx = s.rfind("\\u")
    if tail_idx != -1 and len(s) - tail_idx < 6:
        # Count preceding backslashes to ensure \u is an actual escape
        bs = 0
        k = tail_idx - 1
        while k >= 0 and s[k] == "\\":
            bs += 1
            k -= 1
        if bs % 2 == 0:
            hex_part = s[tail_idx + 2 :]
            if all(c in "0123456789abcdefABCDEF" for c in hex_part):
                return s[:tail_idx], True

    # Count trailing backslashes
    bs = 0
    k = len(s) - 1
    while k >= 0 and s[k] == "\\":
        bs += 1
        k -= 1
    if bs % 2 == 1:
        return s[:-1], True
    return s, False


def _complete_unquoted_tail(buf: str, repairs: List[str]) -> str:
    stripped = buf.rstrip()
    if not stripped:
        return stripped
    # Find start of trailing unquoted token
    idx = len(stripped) - 1
    while idx >= 0 and stripped[idx] not in " \t\r\n,:[]{}":
        idx -= 1
    token = stripped[idx + 1 :]
    prefix = stripped[: idx + 1]

    if not token:
        return stripped

    for lit in ("true", "false", "null"):
        if lit.startswith(token) and token != lit:
            repairs.append(f"complete_{lit}")
            return prefix + lit

    # Incomplete number tails: "-", "12.", "1e", "1e-", "1e+"
    if token == "-" or token.endswith(".") or token.endswith(("e", "E", "e-", "E-", "e+", "E+")):
        # Trim back to valid number prefix or drop if only "-"
        cleaned = token
        while cleaned and (cleaned == "-" or cleaned.endswith((".", "e", "E", "-", "+"))):
            cleaned = cleaned[:-1]
        repairs.append("trim_partial_number")
        return prefix + (cleaned if cleaned else "null")

    return stripped


def repair_json(raw: str) -> RepairResult:
    """Repair truncated JSON fragments into valid JSON preserving partial structure."""
    if not isinstance(raw, str):
        raise JsonRepairError("Input payload must be a string.")
    text = raw.lstrip()
    if not text:
        raise JsonRepairError("Cannot repair empty JSON payload.")

    try:
        parsed = json.loads(text)
        return RepairResult(
            repaired_text=text,
            parsed=parsed,
            was_repaired=False,
            is_complete=True,
            repairs_applied=(),
        )
    except json.JSONDecodeError:
        pass

    repairs: List[str] = []
    stack: List[Dict[str, Any]] = []
    in_string = False
    escape = False
    str_start = -1
    i = 0
    n = len(text)

    while i < n:
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
                if stack:
                    top = stack[-1]
                    if top["type"] == "object" and top["expect"] == "key":
                        top["expect"] = "colon"
                    elif top["type"] == "object" and top["expect"] == "value":
                        top["expect"] = "comma_or_end"
                        top["last_key_pos"] = None
                    elif top["type"] == "array":
                        top["expect"] = "comma_or_end"
            i += 1
            continue

        if ch in " \t\r\n":
            i += 1
            continue

        if ch == "{":
            if stack and stack[-1]["type"] == "object" and stack[-1]["expect"] == "value":
                stack[-1]["last_key_pos"] = None
            stack.append({"type": "object", "expect": "key", "last_key_pos": None, "last_comma_pos": None})
        elif ch == "[":
            if stack and stack[-1]["type"] == "object" and stack[-1]["expect"] == "value":
                stack[-1]["last_key_pos"] = None
            stack.append({"type": "array", "expect": "value", "last_comma_pos": None})
        elif ch == "}":
            if stack and stack[-1]["type"] == "object":
                stack.pop()
                if stack:
                    stack[-1]["expect"] = "comma_or_end"
        elif ch == "]":
            if stack and stack[-1]["type"] == "array":
                stack.pop()
                if stack:
                    stack[-1]["expect"] = "comma_or_end"
        elif ch == ":":
            if stack and stack[-1]["type"] == "object" and stack[-1]["expect"] == "colon":
                stack[-1]["expect"] = "value"
        elif ch == ",":
            if stack:
                top = stack[-1]
                top["last_comma_pos"] = i
                top["expect"] = "key" if top["type"] == "object" else "value"
                if top["type"] == "object":
                    top["last_key_pos"] = None
        elif ch == '"':
            in_string = True
            str_start = i
            if stack and stack[-1]["type"] == "object" and stack[-1]["expect"] == "key":
                stack[-1]["last_key_pos"] = i
        else:
            if stack and stack[-1]["type"] == "object" and stack[-1]["expect"] == "value":
                stack[-1]["expect"] = "comma_or_end"
                stack[-1]["last_key_pos"] = None
            elif stack and stack[-1]["type"] == "array":
                stack[-1]["expect"] = "comma_or_end"
        i += 1

    out = text

    if in_string:
        # Check if string was an incomplete object key (no colon yet)
        if stack and stack[-1]["type"] == "object" and stack[-1]["expect"] == "key":
            cut = stack[-1]["last_comma_pos"]
            if cut is not None:
                out = out[:cut]
            else:
                out = out[:str_start]
            stack[-1]["expect"] = "comma_or_end"
            repairs.append("drop_unclosed_key")
        else:
            fixed_str, trimmed_esc = _strip_trailing_partial_escape(out)
            if trimmed_esc:
                repairs.append("trim_partial_escape")
            out = fixed_str + '"'
            repairs.append("close_string")
            if stack:
                if stack[-1]["type"] == "object" and stack[-1]["expect"] == "value":
                    stack[-1]["expect"] = "comma_or_end"
                elif stack[-1]["type"] == "array":
                    stack[-1]["expect"] = "comma_or_end"
    else:
        out = _complete_unquoted_tail(out, repairs)

    # Clean dangling object key without colon or key+colon without value
    out = out.rstrip()
    if stack and stack[-1]["type"] == "object":
        top = stack[-1]
        if top["expect"] == "colon" and top["last_key_pos"] is not None:
            cut = top["last_comma_pos"] if top["last_comma_pos"] is not None else top["last_key_pos"]
            out = out[:cut].rstrip()
            repairs.append("drop_key_missing_colon")
        elif top["expect"] == "value" and out.endswith(":"):
            out = out + " null"
            repairs.append("fill_missing_value_null")

    out = out.rstrip()
    if out.endswith(","):
        out = out[:-1].rstrip()
        repairs.append("strip_trailing_comma")

    for frame in reversed(stack):
        out += "}" if frame["type"] == "object" else "]"
        repairs.append(f"close_{frame['type']}")

    try:
        parsed = json.loads(out)
    except json.JSONDecodeError as exc:
        raise JsonRepairError(f"Failed to repair JSON payload: {exc.msg}") from exc

    return RepairResult(
        repaired_text=out,
        parsed=parsed,
        was_repaired=True,
        is_complete=False,
        repairs_applied=tuple(repairs),
    )


def extract_sse_content(sse_payload: str) -> str:
    """Extract concatenated JSON/text content from SSE data: lines."""
    parts: List[str] = []
    for raw_line in sse_payload.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(":"):
            continue
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            continue
        try:
            evt = json.loads(data)
            if isinstance(evt, dict):
                if "choices" in evt and isinstance(evt["choices"], list) and evt["choices"]:
                    delta = evt["choices"][0].get("delta", {})
                    if isinstance(delta, dict) and isinstance(delta.get("content"), str):
                        parts.append(delta["content"])
                        continue
                if isinstance(evt.get("delta"), str):
                    parts.append(evt["delta"])
                    continue
        except json.JSONDecodeError:
            pass
        parts.append(data)
    return "".join(parts)


class StreamJsonRepairer:
    """Stateful incremental JSON repairer for chunk-by-chunk SSE or token streams."""

    def __init__(self) -> None:
        self._chunks: List[str] = []

    @property
    def buffer(self) -> str:
        return "".join(self._chunks)

    def feed(self, chunk: str) -> RepairResult:
        if not isinstance(chunk, str):
            raise JsonRepairError("Stream chunk must be a string.")
        self._chunks.append(chunk)
        return repair_json(self.buffer)

    def feed_sse(self, sse_payload: str) -> RepairResult:
        extracted = extract_sse_content(sse_payload)
        if not extracted:
            raise JsonRepairError("No SSE content extracted.")
        return self.feed(extracted)
