// Generated from api/schema.json by scripts/codegen.js.

/** @typedef {{ id: string, total: number, qty: number }} Order */

function parseOrder(raw) {
  return {
    id: String(raw.id),
    total: Number(raw.total),
    qty: Number(raw.qty),
  };
}

module.exports = { parseOrder };
