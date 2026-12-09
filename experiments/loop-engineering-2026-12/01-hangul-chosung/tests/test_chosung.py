"""Spec tests for chosung search. Each test name carries the spec ID it covers.

The oracle derives expectations from the installed unicodedata (UCD), never
from the module's own constants.
"""
import random
import signal
import sys
import unicodedata as ud
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chosung import CHOSEONG_COMPAT, ChosungIndex, choseong  # noqa: E402

# Independent oracle: compat letters whose NFKD is a single modern choseong.
ORACLE_COMPAT = {}
for _c in range(0x3131, 0x3164):
    _d = ud.normalize("NFKD", chr(_c))
    if len(_d) == 1 and 0x1100 <= ord(_d) <= 0x1112:
        ORACLE_COMPAT[ord(_d)] = chr(_c)


def oracle_choseong(ch):
    if not ("가" <= ch <= "힣"):
        return None
    return ORACLE_COMPAT[ord(ud.normalize("NFD", ch)[0])]


def oracle_char_match(q, t):
    if q == t:
        return True
    if 0x1100 <= ord(q) <= 0x1112:
        q = ORACLE_COMPAT[ord(q)]
    return q in ORACLE_COMPAT.values() and oracle_choseong(t) == q


def oracle_search(items, query):
    out = []
    for i, item in enumerate(items):
        s = ud.normalize("NFC", item)
        if query == "" or any(
            all(oracle_char_match(q, s[k + j]) for j, q in enumerate(query))
            for k in range(len(s) - len(query) + 1)
        ):
            out.append(i)
    return out


class TestSpec(unittest.TestCase):
    # Watchdog: a search that never returns fails its test after WATCHDOG_S seconds instead of hanging the suite.
    WATCHDOG_S = 20.0

    def setUp(self):
        if hasattr(signal, "setitimer"):
            def on_timeout(signum, frame):
                raise TimeoutError(f"test did not finish within {self.WATCHDOG_S} s")
            self._previous_handler = signal.signal(signal.SIGALRM, on_timeout)
            signal.setitimer(signal.ITIMER_REAL, self.WATCHDOG_S)

    def tearDown(self):
        if hasattr(signal, "setitimer"):
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, self._previous_handler)

    def test_ac1_choseong_all_11172_syllables(self):
        for cp in range(0xAC00, 0xD7A4):
            self.assertEqual(choseong(chr(cp)), oracle_choseong(chr(cp)), hex(cp))

    def test_ac1_non_syllables_have_no_choseong(self):
        for ch in ("꯿", "힤", "a", "1", "ㄱ", "ᄀ", " ", "😀"):
            self.assertIsNone(choseong(ch), repr(ch))

    def test_ac2_exactly_19_compat_letters_in_order(self):
        self.assertEqual(len(CHOSEONG_COMPAT), 19)
        self.assertEqual(list(CHOSEONG_COMPAT), [ORACLE_COMPAT[0x1100 + i] for i in range(19)])

    def test_ac3_non_choseong_compat_letters_are_literal(self):
        idx = ChosungIndex(["각", "ㄳ", "곬", "ㅀ", "랗"])
        self.assertEqual(idx.search("ㄳ"), [1])
        self.assertEqual(idx.search("ㅀ"), [3])

    def test_ac4_conjoining_choseong_in_query(self):
        idx = ChosungIndex(["강하늘", "나무"])
        self.assertEqual(idx.search("ᄀᄒ"), [0])
        self.assertEqual(idx.search("ᄂ"), [0, 1])  # 늘 also has choseong ㄴ (D-2)
        self.assertEqual(idx.search("ᄂᄆ"), [1])

    def test_ac5_nfd_haystack_is_normalized(self):
        idx = ChosungIndex([ud.normalize("NFD", "강하늘"), "바다"])
        self.assertEqual(idx.search("ㄱㅎ"), [0])
        self.assertEqual(idx.search("하늘"), [0])

    def test_d1_mixed_query_syllable_and_choseong(self):
        idx = ChosungIndex(["강하늘", "각하", "강호"])
        self.assertEqual(idx.search("강ㅎ"), [0, 2])

    def test_d2_contiguous_substring_any_position(self):
        idx = ChosungIndex(["강하늘", "윤강후", "가나하", "ㄱㅎ"])
        self.assertEqual(idx.search("ㄱㅎ"), [0, 1, 3])

    def test_d2_multi_hit_search_advances_past_each_hit(self):
        idx = ChosungIndex(["가", "나", "가가", "다가", "가"])
        self.assertEqual(idx.search("ㄱ"), [0, 2, 3, 4])

    def test_d3_empty_query_matches_all_in_order(self):
        idx = ChosungIndex(["b", "a", ""])
        self.assertEqual(idx.search(""), [0, 1, 2])

    def test_d4_non_hangul_literal_case_sensitive(self):
        idx = ChosungIndex(["Seoul 서울", "seoul", "SEOUL123"])
        self.assertEqual(idx.search("Seoul"), [0])
        self.assertEqual(idx.search("123"), [2])
        self.assertEqual(idx.search("ㅅㅇ"), [0])

    def test_query_longer_than_item_and_no_match(self):
        idx = ChosungIndex(["가", "나다"])
        self.assertEqual(idx.search("ㄱㄴㄷ"), [])
        self.assertEqual(idx.search("ㅋ"), [])

    def test_invalid_inputs_raise_type_error(self):
        with self.assertRaises(TypeError):
            ChosungIndex(["ok", 3])
        with self.assertRaises(TypeError):
            ChosungIndex(["ok"]).search(None)

    def test_differential_random_vs_oracle(self):
        rng = random.Random(20261209)
        alphabet = [chr(c) for c in range(0xAC00, 0xD7A4, 97)] + list(CHOSEONG_COMPAT) + list("ㄳㅀab ")
        items = ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 8))) for _ in range(400)]
        idx = ChosungIndex(items)
        for _ in range(300):
            q = "".join(rng.choice(alphabet + list(CHOSEONG_COMPAT) * 3) for _ in range(rng.randint(0, 3)))
            self.assertEqual(idx.search(q), oracle_search(items, q), repr(q))

    def test_d4_newline_in_items_and_query_differential(self):
        # Exercises the path taken when the query itself contains the item separator.
        rng = random.Random(1209)
        alphabet = [chr(c) for c in range(0xAC00, 0xD7A4, 131)] + list(CHOSEONG_COMPAT) + list("ab\n")
        items = ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 7))) for _ in range(300)]
        idx = ChosungIndex(items)
        self.assertEqual(idx.search("\n"), oracle_search(items, "\n"))
        for _ in range(300):
            k = rng.randint(1, 3)
            q = list("".join(rng.choice(alphabet) for _ in range(k)))
            q[rng.randrange(k)] = "\n"
            q = "".join(q)
            self.assertEqual(idx.search(q), oracle_search(items, q), repr(q))
        idx2 = ChosungIndex(["가\n나", "가", "나\n", "x\n가나다"])
        self.assertEqual(idx2.search("ㄱ\nㄴ"), [0])
        self.assertEqual(idx2.search("\nㄱㄴㄷ"), [3])
        self.assertEqual(idx2.search("ㄴ\n"), [2])


if __name__ == "__main__":
    unittest.main()
