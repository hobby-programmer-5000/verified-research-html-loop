"""Differential probe: regex blob path vs naive path, incl. separator edge cases."""
import random, sys
sys.path.insert(0, "src")
import chosung
rng = random.Random(5)
alpha = list("가각나늘ㄱㄴㄳ\nab ") + [chr(0x1100), chr(0xD7A3)]
fails = 0
for trial in range(3000):
    items = ["".join(rng.choice(alpha) for _ in range(rng.randint(0, 6))) for _ in range(rng.randint(1, 8))]
    idx = chosung.ChosungIndex(items)
    query = "".join(rng.choice(alpha) for _ in range(rng.randint(1, 3)))
    q = [chosung._normalize_query_char(c) for c in __import__("unicodedata").normalize("NFC", query)]
    got, ref = idx.search(query), idx._search_naive(q)
    if got != ref:
        fails += 1
        print("MISMATCH", repr(items), repr(query), got, ref)
print(f"trials=3000 mismatches={fails}")
sys.exit(1 if fails else 0)
