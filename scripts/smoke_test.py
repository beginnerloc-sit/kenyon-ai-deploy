"""End-to-end check of the Company Policy System. Runs inside the litellm container.

Sends a message with company data through the gateway and checks that:
  - the policy checklist is shown,
  - company name, client, quotation and PO numbers were masked before reaching the AI,
  - the real values were put back in the reply, with no placeholders left.
"""
import json, os, re, sys, urllib.request

BASE = "http://localhost:4000"
KEY = os.environ["LITELLM_MASTER_KEY"]
headers = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}

models = [m["id"] for m in json.load(urllib.request.urlopen(urllib.request.Request(BASE + "/v1/models", headers=headers), timeout=30))["data"]]
model = os.environ.get("TEST_MODEL") or next((m for m in models if "mini" in m), models[0])

values = ["Kenyon Pte Ltd", "QT-2026-204", "PO-2026-0042", "Apple Inc"]
body = {"model": model, "stream": True, "messages": [{"role": "user", "content":
        "Repeat these four lines exactly, then say OK:\n" + "\n".join(values)}]}
req = urllib.request.Request(BASE + "/v1/chat/completions", data=json.dumps(body).encode(), headers=headers)
text = ""
with urllib.request.urlopen(req, timeout=120) as r:
    for raw in r:
        line = raw.decode().strip()
        if not line.startswith("data: ") or line == "data: [DONE]":
            continue
        try:
            delta = json.loads(line[6:])["choices"][0]["delta"].get("content")
        except (KeyError, IndexError, ValueError):
            continue
        text += delta or ""

checks = [
    ("policy checklist shown", "Company policy check" in text),
    ("company data masked before the AI", bool(re.search(r"masked:.*company name", text))),
    ("real values restored in the reply", all(v in text for v in values)),
    ("no placeholders left", not re.search(r"<(COMPANY|CLIENT|QUOTATION|PURCHASE_ORDER)_\d+>", text)),
]
for label, ok in checks:
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
if not all(ok for _, ok in checks):
    print(f"\n  model: {model}\n  reply was:\n" + "\n".join("    " + l for l in text.splitlines()))
    sys.exit(1)
