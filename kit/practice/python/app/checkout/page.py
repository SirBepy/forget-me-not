from app.checkout.cart import total_cents


def render_checkout(items):
    return f"<h1>Chekout</h1><p>{total_cents(items) / 100}</p>"
