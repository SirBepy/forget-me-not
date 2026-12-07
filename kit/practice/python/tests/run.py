import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.checkout.cart import total_cents  # noqa: E402

assert total_cents([{"cents": 2}, {"cents": 3}]) == 5
print("1 test passed")
