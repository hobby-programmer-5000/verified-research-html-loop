"""Local probe: verify Hangul decomposition arithmetic against the installed UCD."""
import sys
import unicodedata as u

S, L, V, T = 0xAC00, 19, 21, 28
N = V * T
print("python", sys.version.split()[0], "unidata_version", u.unidata_version)
bad = 0
for cp in range(S, S + L * N):
    i = cp - S
    exp = chr(0x1100 + i // N) + chr(0x1161 + (i % N) // T) + (chr(0x11A7 + i % T) if i % T else "")
    bad += u.normalize("NFD", chr(cp)) != exp
print("syllables", L * N, "hex_last", hex(S + L * N - 1), "NFD mismatches", bad)
cho = [c for c in range(0x3131, 0x3164) if len(d := u.normalize("NFKD", chr(c))) == 1 and 0x1100 <= ord(d) <= 0x1112]
print("compat->choseong count", len(cho))
nfd = u.normalize("NFD", "강하늘")
print("NFD len", len(nfd), "NFC roundtrip", u.normalize("NFC", nfd) == "강하늘")


# --- run2: NormalizationTest.txt (Unicode Consortium test data, dev 19.0) for every syllable ---
def _cps(field):
    return "".join(chr(int(x, 16)) for x in field.split())


part, rows = None, {}
with open("sources/NormalizationTest.txt", encoding="utf-8") as fh:
    for line in fh:
        if line.startswith("@Part"):
            part = line.split()[0]
            continue
        body = line.split("#", 1)[0].strip()
        if part != "@Part1" or not body:
            continue
        c1, c2, c3, c4, c5 = (_cps(f) for f in body.split(";")[:5])
        if len(c1) == 1 and 0xAC00 <= ord(c1) <= 0xD7A3:
            rows[c1] = (c2, c3)

formula_mismatch = nfc_data_mismatch = nfc_local_mismatch = 0
for cp in range(0xAC00, 0xD7A4):
    s = chr(cp)
    c2, c3 = rows.get(s, (None, None))
    idx = cp - 0xAC00
    expect = chr(0x1100 + idx // 588) + chr(0x1161 + (idx % 588) // 28) + (chr(0x11A7 + idx % 28) if idx % 28 else "")
    formula_mismatch += c3 != expect
    nfc_data_mismatch += c2 != s
    nfc_local_mismatch += c3 is None or u.normalize("NFC", c3) != s
print(f"NormalizationTest Part1 syllable rows {len(rows)} of 11172")
print(f"NFD column vs L/V/T formula mismatches {formula_mismatch}")
print(f"NFC column == source mismatches {nfc_data_mismatch}")
print(f"local toNFC(NFD column) == source mismatches {nfc_local_mismatch}")

# --- run2: dev UnicodeData.txt (src-1) vs local UCD 15.1 for every jamo the brief relies on ---
dev = {}
with open("sources/UnicodeData.txt", encoding="utf-8") as fh:
    for line in fh:
        f = line.split(";")
        dev[int(f[0], 16)] = f[5]
ranges = list(range(0x1100, 0x1113)) + list(range(0x1161, 0x1176)) + list(range(0x11A8, 0x11C3)) + list(range(0x3131, 0x3164))
decomp_mismatch = sum(dev.get(cp, "") != u.decomposition(chr(cp)) for cp in ranges)
print(f"dev UnicodeData vs local decomposition, {len(ranges)} jamo code points: mismatches {decomp_mismatch}")
