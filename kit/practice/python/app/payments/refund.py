def refund_cents(order, items):
    return sum(item["cents"] for item in items) - order["discount_cents"]
