function totalCents(items) {
  return items.reduce((sum, item) => sum + item.cents, 0);
}

module.exports = { totalCents };
