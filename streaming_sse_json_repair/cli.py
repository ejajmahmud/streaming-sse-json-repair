"""CLI entrypoint for streaming-sse-json-repair."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import JsonRepairError, StreamJsonRepairer, extract_sse_content, repair_json


def _run_demo() -> Dict[str, Any]:
    sse = "\n".join([
        'data: {"choices":[{"delta":{"content":"{\\"task\\": \\"deploy\\", "}}]}',
        'data: {"choices":[{"delta":{"content":"\\"steps\\": [\\"build\\", \\"te"}}]}',
        'data: {"choices":[{"delta":{"content":"st\\"], \\"ok\\": tr"}}]}',
    ])
    repairer = StreamJsonRepairer()
    res = repairer.feed_sse(sse)
    return {"demo": True, "extracted": repairer.buffer, "result": res.to_dict()}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="streaming-sse-json-repair",
        description="Repair truncated streaming LLM JSON and SSE delta payloads.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in truncated SSE JSON repair demo")
    parser.add_argument("--input", type=str, help="Path to truncated JSON or SSE text file")
    parser.add_argument("--sse", action="store_true", help="Treat --input file as raw SSE data: stream")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    if args.demo:
        out = _run_demo()
    elif args.input:
        try:
            raw = Path(args.input).read_text(encoding="utf-8")
            content = extract_sse_content(raw) if args.sse else raw
            out = repair_json(content).to_dict()
        except (OSError, JsonRepairError) as exc:
            print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
            return 1
    else:
        parser.error("Provide --demo or --input <path>")
        return 2

    if args.json or args.demo or args.input:
        print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
