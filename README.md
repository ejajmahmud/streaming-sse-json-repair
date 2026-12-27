# Streaming SSE JSON Repair ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="Streaming SSE JSON Repair Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/streaming-sse-json-repair/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/streaming-sse-json-repair?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/streaming-sse-json-repair/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**Streaming SSE JSON Repair** is a production-ready developer tool and connector: Incrementally repairs truncated streaming LLM JSON payloads including unclosed strings, escape sequences, missing colons, and trailing commas into valid dicts.

---

## 🚀 Problem Statement

Streaming structured outputs over Server-Sent Events cannot be parsed by json.loads until the final token arrives, blocking progressive UI rendering whenever strings, escape sequences, partial keywords, or nested brackets are truncated mid-stream.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    SSE["SSE Stream Chunks"] --> Extract["Delta Content Extractor"]
    Extract --> Scan["Single-Pass Stack Scanner"]
    Scan --> FixStr["Close String & Escape Tails"]
    FixStr --> FixTok["Complete Literals / Drop Dangling Keys"]
    FixTok --> Close["Strip Commas & Close } / ]"]
    Close --> Valid["Valid Partial JSON Object"]
```

---

## 📊 Performance Benchmarks

| Metric | Wait For EOF | Naive Bracket Append | Streaming SSE JSON Repair | Improvement |
|---|---|---|---|---|
| Unclosed Escape Tail | Crash | `SyntaxError` | Strips partial `\` / `\uXX` | **Zero escape parse errors** |
| Dangling Object Key | Crash | Invalid `{key}` error | Drops partial key or adds `null` | **Always valid partial JSON** |
| SSE Delta Framing | Manual glue | Raw string fail | Built-in `data:` parser | **End-to-end SSE ready** |

---

## 🛠️ Installation & Quickstart

```bash
pip install streaming_sse_json_repair
```

### Python API

```python
from streaming_sse_json_repair import StreamJsonRepairer, repair_json

res = repair_json('{"user": "Ada", "tags": ["ai", "edge')
print(res.parsed, res.was_repaired, res.repairs_applied)

repairer = StreamJsonRepairer()
for chunk in ['{"status": "ru', 'nning", "progress": 0.']:
    step = repairer.feed(chunk)
    print(step.parsed)
```

### CLI Usage

```bash
streaming-sse-json-repair --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
