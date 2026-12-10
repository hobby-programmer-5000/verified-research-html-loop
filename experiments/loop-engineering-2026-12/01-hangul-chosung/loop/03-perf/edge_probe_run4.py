"""Differential probe (run 4): regex blob path vs naive path, incl. separator edge cases.

Same as edge_probe.py except for the internal contract changed in build run 4: search() no longer maps conjoining
choseong to compatibility letters before matching (D-1(a) compares the query char as written; AC-4 is applied per
char inside _char_pattern and _char_matches), so the naive reference now gets the NFC query chars unmapped.
The alphabet adds U+1112, U+1113 (first code point past the AC-4 range), the compat letter ㅎ and regex
metacharacters (D-4)."""
import random, sys, unicodedata
sys.path.insert(0, "src")
import chosung
rng = random.Random(5)
alpha = list("가각나늘ㄱㄴㄳㅎ\nab .*+?[](){}|^$\\") + [chr(0x1100), chr(0x1112), chr(0x1113), chr(0xD7A3)]
fails = 0
for trial in range(3000):
    items = ["".join(rng.choice(alpha) for _ in range(rng.randint(0, 6))) for _ in range(rng.randint(1, 8))]
    idx = chosung.ChosungIndex(items)
    query = "".join(rng.choice(alpha) for _ in range(rng.randint(1, 3)))
    q = list(unicodedata.normalize("NFC", query))
    got, ref = idx.search(query), idx._search_naive(q)
    if got != ref:
        fails += 1
        print("MISMATCH", ascii(items), ascii(query), got, ref)
print(f"trials=3000 mismatches={fails}")
sys.exit(1 if fails else 0)
