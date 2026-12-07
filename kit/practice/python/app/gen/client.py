# Generated from api/schema.json by scripts/codegen.py.


def parse_order(raw):
    return {
        "id": str(raw["id"]),
        "total": int(raw["total"]),
        "qty": int(raw["qty"]),
    }
