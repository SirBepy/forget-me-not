function refundCents(order, items) {
  return items.reduce((sum, item) => sum + item.cents, 0) - order.discountCents;
}

module.exports = { refundCents };
