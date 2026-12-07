const fs = require('fs');

const cast = { string: 'String', number: 'Number' };
const fields = Object.entries(require('../api/schema.json').Order);
const typedef = fields.map(([name, type]) => `${name}: ${type}`).join(', ');
const body = fields.map(([name, type]) => `    ${name}: ${cast[type]}(raw.${name}),`).join('\n');

fs.writeFileSync(
  `${__dirname}/../src/gen/client.js`,
  `// Generated from api/schema.json by scripts/codegen.js.

/** @typedef {{ ${typedef} }} Order */

function parseOrder(raw) {
  return {
${body}
  };
}

module.exports = { parseOrder };
`,
);
