import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
fields = json.loads((ROOT / "api" / "schema.json").read_text())["Order"]
body = "".join(f'        "{name}": {kind}(raw["{name}"]),\n' for name, kind in fields.items())
(ROOT / "app" / "gen" / "client.py").write_text(
    "# Generated from api/schema.json by scripts/codegen.py.\n\n\n"
    "def parse_order(raw):\n    return {\n" + body + "    }\n"
)
