const { totalCents } = require('./cart');

function renderCheckout(items) {
  return `<h1>Chekout</h1><p>${totalCents(items) / 100}</p>`;
}

module.exports = { renderCheckout };
