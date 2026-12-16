"""Keyword / concept based answer evaluation.

A question owns a list of *concepts*. Each concept has several alternative keywords
(synonyms, phrasings) and an optional `min_match` (how many of those keywords must
appear before the concept counts as covered). Marks = share of concept weight covered.
Answers are normalised (lower-case, light stemming, typo tolerance) so that wording
differences such as "unique" / "uniquely" or "inheritence" / "inheritance" still match.
"""
import difflib
import re

CORRECT_AT = 0.75   # ratio of concept weight needed for "correct"
PARTIAL_AT = 0.30   # ratio needed for "partial" (1 of 3 concepts counts)
MIN_WORDS = 4       # very short answers cannot score more than BRIEF_CAP
BRIEF_CAP = 0.40
FUZZY_CUTOFF = 0.85


def stem(word: str) -> str:
    """Light suffix stripper, applied to both answers and keywords (repeated until stable)."""
    for _ in range(3):
        new = _stem_once(word)
        if new == word:
            break
        word = new
    return word


def _stem_once(word: str) -> str:
    if len(word) > 5 and word.endswith("ly"):
        word = word[:-2]
    elif len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 4 and word.endswith("ed"):
        word = word[:-2]
    elif len(word) > 4 and word.endswith("es"):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 3 and word.endswith("e"):
        word = word[:-1]
    return word


def tokenize(text: str) -> list:
    return [stem(t) for t in re.findall(r"[a-z0-9]+", (text or "").lower())]


def _token_hit(token: str, answer_tokens: set) -> bool:
    if token in answer_tokens:
        return True
    if len(token) >= 6:  # typo tolerance only for longer words
        return bool(difflib.get_close_matches(token, answer_tokens, n=1, cutoff=FUZZY_CUTOFF))
    return False


def keyword_hit(keyword: str, answer_tokens: set) -> bool:
    """A keyword (single word or phrase) matches if all its words appear in the answer."""
    kt = tokenize(keyword)
    return bool(kt) and all(_token_hit(t, answer_tokens) for t in kt)


def evaluate(answer: str, concepts: list, max_marks: float) -> dict:
    """concepts: [{"name", "keywords": [...], "min_match": 1, "weight": 1.0}, ...]"""
    answer = (answer or "").strip()
    if not answer:
        return _result("empty", 0, max_marks, [], [c["name"] for c in concepts], [],
                       "No answer was given.")

    tokens = set(tokenize(answer))
    total = sum(c.get("weight", 1) for c in concepts) or 1
    got, matched, missed = 0.0, [], []
    for c in concepts:
        hits = sum(keyword_hit(k, tokens) for k in c["keywords"])
        if hits >= c.get("min_match", 1):
            got += c.get("weight", 1)
            matched.append(c["name"])
        else:
            missed.append(c["name"])

    ratio = got / total
    flags = []
    if not matched:
        flags.append("irrelevant")
    if len(re.findall(r"\w+", answer)) < MIN_WORDS and ratio > BRIEF_CAP:
        ratio = BRIEF_CAP
        flags.append("too_brief")

    marks = round(ratio * max_marks * 2) / 2  # nearest half mark
    status = "correct" if ratio >= CORRECT_AT else "partial" if ratio >= PARTIAL_AT else "incorrect"
    return _result(status, marks, max_marks, matched, missed, flags, _comment(status, flags, missed))


def _comment(status, flags, missed):
    if "irrelevant" in flags:
        return "This answer does not address the key ideas the question is looking for."
    parts = {"correct": "Strong answer.", "partial": "Partly right.",
             "incorrect": "Only a small part of the expected answer was covered."}
    text = parts[status]
    if "too_brief" in flags:
        text += " Answer in full sentences - one-liners are capped at 40%."
    if missed:
        text += " Missing: " + ", ".join(missed) + "."
    return text


def _result(status, marks, max_marks, matched, missed, flags, comment):
    return {"status": status, "marks": marks, "max_marks": max_marks,
            "percent": round(100 * marks / max_marks, 1) if max_marks else 0,
            "matched": matched, "missed": missed, "flags": flags, "comment": comment}
