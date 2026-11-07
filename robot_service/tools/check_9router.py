"""Probe local 9Router models. Uses existing Codex credentials without logging them."""
import concurrent.futures
import json
from pathlib import Path
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request


DEFAULT_MODELS = (
    "ds/deepseek-v4-flash", "cx/gpt-6.1-sol",
    "ag/claude-opus-5-5-high", "ag/gemini-3.8-flash-high",
)


def probe(base, headers, model):
    results = []
    for mode in ("response", "stream", "tools"):
        payload = {
            "model": model, "messages": [{"role": "user", "content": "Reply exactly CONNECTION_OK."}],
            "max_tokens": 512, "stream": mode == "stream",
        }
        if mode == "tools":
            payload.update(
                messages=[{"role": "user", "content": "Call connection_check with status OK."}],
                tools=[{"type": "function", "function": {
                    "name": "connection_check", "description": "Check connection",
                    "parameters": {"type": "object", "properties": {
                        "status": {"type": "string", "enum": ["OK"]}}, "required": ["status"]},
                }}],
                tool_choice="auto",
            )
        start = time.monotonic()
        result = {"model": model, "check": mode}
        try:
            request = urllib.request.Request(base + "/chat/completions", headers=headers,
                                             data=json.dumps(payload).encode())
            with urllib.request.urlopen(request, timeout=45) as response:
                result["http"] = response.status
                if mode == "stream":
                    content, done, finished = "", False, False
                    for line in response:
                        line = line.decode().strip()
                        if line == "data: [DONE]":
                            done = True
                            break
                        if line.startswith("data: "):
                            chunk = json.loads(line[6:])
                            for choice in chunk.get("choices", []):
                                content += choice.get("delta", {}).get("content") or ""
                                finished |= choice.get("finish_reason") is not None
                    result.update(content=content[:200], done=done, finished=finished)
                    valid = (done or finished) and content.strip().strip('`"\n .') == "CONNECTION_OK"
                else:
                    data = json.load(response)
                    result["returned_model"] = data.get("model")
                    message = data.get("choices", [{}])[0].get("message", {})
                    if mode == "tools":
                        calls = message.get("tool_calls") or []
                        valid = any(c.get("function", {}).get("name") == "connection_check"
                                    and json.loads(c["function"]["arguments"]) == {"status": "OK"}
                                    for c in calls)
                    else:
                        valid = (message.get("content") or "").strip() == "CONNECTION_OK"
                result["status"] = "PASS" if valid else "CHANGES_REQUIRED"
        except urllib.error.HTTPError as exc:
            result.update(status="CHANGES_REQUIRED", http=exc.code)
            error = exc.read(8192).decode(errors="replace")
            for value in headers.values():
                if value and value != "application/json":
                    error = error.replace(value, "[REDACTED]").replace(value.removeprefix("Bearer "), "[REDACTED]")
            result["error"] = error[:1000]
        except (OSError, ValueError, KeyError, IndexError) as exc:
            result.update(status="CHANGES_REQUIRED", error=type(exc).__name__)
        result["seconds"] = round(time.monotonic() - start, 2)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        if mode == "response" and result["status"] != "PASS":
            break
    return len(results) == 3 and all(r["status"] == "PASS" for r in results)


def main():
    config = tomllib.loads((Path.home() / ".codex/config.toml").read_text(encoding="utf-8"))
    provider = config["model_providers"]["9router"]
    base = provider["base_url"].rstrip("/")
    url = urllib.parse.urlsplit(base)
    if url.scheme != "http" or url.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("Only local HTTP 9Router endpoints allowed")
    headers = {**provider.get("http_headers", {}), "Content-Type": "application/json"}
    models = sys.argv[1:] or DEFAULT_MODELS
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda model: probe(base, headers, model), models))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
