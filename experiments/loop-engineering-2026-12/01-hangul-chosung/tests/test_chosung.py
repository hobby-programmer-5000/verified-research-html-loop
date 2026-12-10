"""Spec tests for chosung search. Each test name carries the spec ID it covers.

The oracle derives expectations from the installed unicodedata (UCD), never
from the module's own constants.
"""
import _thread
import faulthandler
import random
import signal
import sys
import threading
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
        if q == t:  # AC-4: same meaning as the compat letter, which matches itself by D-1(a)
            return True
    return q in ORACLE_COMPAT.values() and oracle_choseong(t) == q


def oracle_search(items, query):
    query = ud.normalize("NFC", query)  # D-5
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
    # Works on Windows too (SIGALRM is POSIX-only): a timer thread calls _thread.interrupt_main(SIGINT), and this
    # test's SIGINT handler turns that into TimeoutError in the main thread. A real Ctrl-C (timer not fired) still
    # raises KeyboardInterrupt. Backstop: if the main thread is stuck where the interrupt cannot land (inside C
    # code), faulthandler dumps the stacks and ends the process with a non-zero exit after twice the limit.
    WATCHDOG_S = 20.0

    def setUp(self):
        fired = threading.Event()

        def on_sigint(signum, frame):
            if fired.is_set():
                raise TimeoutError(f"test did not finish within {self.WATCHDOG_S} s")
            raise KeyboardInterrupt

        def expire():
            fired.set()
            _thread.interrupt_main(signal.SIGINT)

        self._previous_handler = signal.signal(signal.SIGINT, on_sigint)
        self._timer = threading.Timer(self.WATCHDOG_S, expire)
        self._timer.daemon = True
        self._timer.start()
        faulthandler.dump_traceback_later(2 * self.WATCHDOG_S, exit=True)

    def tearDown(self):
        faulthandler.cancel_dump_traceback_later()
        self._timer.cancel()
        self._timer.join()  # an interrupt sent just before cancel() is handled here, by this test's handler
        signal.signal(signal.SIGINT, self._previous_handler)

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

    # ---- run 4: B-6 clean-room findings (D-1(a) defect, AC-4 upper bound, D-4 metacharacters, D-5 query NFC) ----

    def test_d1a_standalone_conjoining_choseong_item_matches_itself(self):
        # D-1(a) compares the query char as written; AC-4 adds the compat letter and its syllables.
        idx = ChosungIndex(["\u1100", "ㄱ", "가", "\u1102", "x", "a\u1100b"])
        self.assertEqual(idx.search("\u1100"), [0, 1, 2, 5])
        self.assertEqual(idx.search("ㄱ"), [1, 2])          # AC-4 is about the query only
        self.assertEqual(idx.search("a\u1100b"), [5])
        self.assertEqual(idx.search("\u1102"), [3])
        self.assertEqual(ChosungIndex(["\u1112"]).search("\u1112"), [0])  # last code point of the range
        # Same rules on the naive path, taken when the query contains the item separator "\n".
        nl = ChosungIndex(["ㄱ\n", "\u1100\n", "가\n", "x\n"])
        self.assertEqual(nl.search("\u1100\n"), [0, 1, 2])
        self.assertEqual(nl.search("ㄱ\n"), [0, 2])
        for q in ("\u1100", "ㄱ", "a\u1100b", "\u1102"):
            self.assertEqual(idx.search(q), oracle_search(["\u1100", "ㄱ", "가", "\u1102", "x", "a\u1100b"], q), repr(q))

    def test_ac4_range_upper_bound_u1113_is_literal(self):
        # U+1113 is the first code point past U+1100..U+1112: compared as is (D-4), never mapped (AC-4).
        idx = ChosungIndex(["\u1113", "가", "ㄱ", "\u1112", "하", "\u10ff"])
        self.assertEqual(idx.search("\u1113"), [0])
        self.assertEqual(idx.search("\u10ff"), [5])
        self.assertEqual(idx.search("\u1112"), [3, 4])

    def test_d4_regex_metacharacters_are_literal(self):
        items = ["a.b", "axb", "(", "[x]", "x", "\\", "a+b", "aab", "^$", "|", "{1}", "?", "*", "ab", "a\tb", "ㄱ.ㄴ", "가나"]
        idx = ChosungIndex(items)
        expected = {"a.b": [0], ".": [0, 15], "(": [2], "[x]": [3], "[": [3], "\\": [5], "a+b": [6], "+": [6],
                    "^": [8], "$": [8], "^$": [8], "|": [9], "{1}": [10], "?": [11], "*": [12], "\t": [14],
                    "ㄱ.ㄴ": [15], ".ㄴ": [15], "a*": [], "x]": [3]}
        for q, want in expected.items():
            self.assertEqual(idx.search(q), want, repr(q))
            self.assertEqual(idx.search(q), oracle_search(items, q), repr(q))

    def test_d5_query_is_nfc_normalized(self):
        idx = ChosungIndex(["강하늘", "하", "바다"])
        self.assertEqual(idx.search(ud.normalize("NFD", "하늘")), [0])
        self.assertEqual(idx.search(ud.normalize("NFD", "하")), [0, 1])
        self.assertEqual(idx.search(ud.normalize("NFD", "강") + "ㅎ"), [0])

    def test_differential_conjoining_metachar_newline_alphabet_vs_oracle(self):
        # Exercises both search paths (regex blob and, with a newline in the query, the naive scan) on
        # conjoining choseong U+1100..U+1113 (and U+10FF), regex metacharacters and compat letters.
        rng = random.Random(20261211)
        alphabet = ([chr(c) for c in range(0xAC00, 0xD7A4, 389)] + list(CHOSEONG_COMPAT[:5]) + list("ㄳ")
                    + [chr(c) for c in range(0x10FF, 0x1114)] + list(".^$*+?{}[]\\|()-a\n"))
        items = ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 7))) for _ in range(400)]
        idx = ChosungIndex(items)
        for _ in range(600):
            q = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 3)))
            self.assertEqual(idx.search(q), oracle_search(items, q), repr(q))


    # ---- run 4 iteration 2: clean-room run 4 test gaps (empty index, '-' in D-4) ----

    def test_d3_empty_index_returns_empty_list(self):
        idx = ChosungIndex([])
        self.assertEqual(len(idx), 0)
        for q in ("", "ㄱ", "a", "\n", "\u1100"):
            self.assertEqual(idx.search(q), [], repr(q))

    def test_d4_hyphen_is_literal(self):
        items = ["a-b", "ab", "가-나", "-", "a]b", "ㄱ-ㄴ"]
        idx = ChosungIndex(items)
        for q, want in {"-": [0, 2, 3, 5], "a-b": [0], "ㄱ-ㄴ": [2, 5], "-ㄴ": [2, 5], "]": [4]}.items():
            self.assertEqual(idx.search(q), want, repr(q))
            self.assertEqual(idx.search(q), oracle_search(items, q), repr(q))

    # ---- run 4 iteration 3: clean-room run 4 iteration 2 (regex block bounds) ----

    def test_d1b_block_bounds_for_every_choseong(self):
        # First and last syllable of each block match its letter; the neighbours just outside do not (D-1(b), AC-1).
        for i, letter in enumerate(CHOSEONG_COMPAT):
            lo = 0xAC00 + i * 588
            items = [chr(lo), chr(lo + 587), chr(lo - 1), chr(lo + 588), "x" + chr(lo + 587) + "y"]
            idx = ChosungIndex(items)
            self.assertEqual(idx.search(letter), [0, 1, 4], letter)
            self.assertEqual(idx.search(chr(0x1100 + i)), [0, 1, 4], letter)
            self.assertEqual(idx.search(letter), oracle_search(items, letter), letter)
            self.assertEqual(idx.search("x" + letter + "y"), [4], letter)

if __name__ == "__main__":
    unittest.main()
