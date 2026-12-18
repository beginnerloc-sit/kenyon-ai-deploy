"""Create (and optionally reset) LiteLLM guardrails from seed/guardrails.json.

Runs inside the litellm container: python sync_guardrails.py <seed.json> [--reset]
  default : create guardrails that are missing; report ones that differ from the kit
  --reset : also overwrite guardrails that differ, so they match the kit exactly
  --export: print the current guardrails as seed JSON (to save dashboard changes)
"""
import json, os, sys, urllib.request

BASE = "http://localhost:4000"
KEY = os.environ["LITELLM_MASTER_KEY"]


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"{}")


def clean(params):
    return {k: v for k, v in (params or {}).items() if v is not None}


def current():
    return {g["guardrail_name"]: g for g in call("GET", "/v2/guardrails/list").get("guardrails", [])
            if g.get("guardrail_definition_location", "db") == "db"}


if "--export" in sys.argv:
    rows = [{"guardrail_name": n, "litellm_params": clean(g.get("litellm_params")),
             "guardrail_info": g.get("guardrail_info") or {}} for n, g in sorted(current().items())]
    print(json.dumps(rows, indent=2, ensure_ascii=False))
    sys.exit(0)

seed = json.load(open(sys.argv[1]))
reset = "--reset" in sys.argv
have = current()
created = updated = same = 0
differs = []
for g in seed:
    name = g["guardrail_name"]
    if name not in have:
        call("POST", "/guardrails", {"guardrail": g})
        created += 1
        print(f"  + created  {name}")
        continue
    live = have[name]
    if clean(live.get("litellm_params")) == g["litellm_params"] and (live.get("guardrail_info") or {}) == g["guardrail_info"]:
        same += 1
    elif reset:
        call("PATCH", f"/guardrails/{live['guardrail_id']}", {"litellm_params": g["litellm_params"], "guardrail_info": g["guardrail_info"]})
        updated += 1
        print(f"  ~ reset    {name}")
    else:
        differs.append(name)
extra = sorted(set(have) - {g["guardrail_name"] for g in seed})
print(f"  guardrails: {created} created, {updated} reset, {same} unchanged")
if differs:
    print("  ! changed in the dashboard (kept as is): " + ", ".join(differs))
    print("    keep them:   ./kenyon save-settings      use the kit's:  ./kenyon apply --reset-guardrails")
if extra:
    print("  ! only in the dashboard, not in the kit: " + ", ".join(extra) + "  (./kenyon save-settings to keep)")
