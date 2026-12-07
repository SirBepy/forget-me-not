const { renderCheckout } = require('./checkout/page');

function main() {
  return renderCheckout([{ name: 'Mug', cents: 900 }]);
}

module.exports = { main };
