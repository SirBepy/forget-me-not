from app.checkout.page import render_checkout


def main():
    return render_checkout([{"name": "Mug", "cents": 900}])
