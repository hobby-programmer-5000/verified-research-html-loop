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
