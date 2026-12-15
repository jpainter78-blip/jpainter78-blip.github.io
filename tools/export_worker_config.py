#!/usr/bin/env python3
"""Write tools/worker/forms-config.json (field definitions) for the production form Worker from data/forms.json."""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sitelib import *
forms = json.loads((DATA / "forms.json").read_text(encoding="utf-8"))["forms"]
keep = [{"id": f["id"], "title": f["h1"], "routing": f.get("routing", {"email": True, "sierra": True}), "fields": [{k: x.get(k) for k in ("name", "label", "type", "required", "options", "allow_other")} for x in f["fields"]]} for f in forms]
(ROOT / "tools" / "worker" / "forms-config.json").write_text(json.dumps(keep, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("wrote tools/worker/forms-config.json for", [f["id"] for f in keep])
