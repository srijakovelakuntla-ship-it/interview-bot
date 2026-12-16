import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from evaluator import evaluate

PK = [
    {"name": "Uniqueness", "keywords": ["unique", "distinct"]},
    {"name": "Not NULL", "keywords": ["null", "not null"]},
    {"name": "Identifies a row", "keywords": ["identify", "row", "record"]},
]


def test_full_marks_in_own_words():
    r = evaluate("It is a column that uniquely identifies every record, and it can never be null.", PK, 5)
    assert r["marks"] == 5 and r["status"] == "correct" and not r["missed"]


def test_partial_when_concept_missing():
    r = evaluate("A primary key makes each value unique in the table.", PK, 6)
    assert 0 < r["marks"] < 6 and r["status"] == "partial"
    assert "Not NULL" in r["missed"]


def test_synonyms_and_typos_accepted():
    oop = [{"name": "Inheritance", "keywords": ["inheritance"]}]
    assert evaluate("Child classes get features through inheritence from a parent class", oop, 4)["marks"] == 4


def test_empty_answer():
    r = evaluate("   ", PK, 5)
    assert r["status"] == "empty" and r["marks"] == 0


def test_irrelevant_answer():
    r = evaluate("I like pizza and cricket very much", PK, 5)
    assert r["marks"] == 0 and "irrelevant" in r["flags"]


def test_one_liner_is_capped():
    r = evaluate("unique null row", PK, 10)
    assert r["marks"] <= 4 and "too_brief" in r["flags"]


def test_min_match_requires_multiple_keywords():
    c = [{"name": "Lower layers", "keywords": ["physical", "data link", "network"], "min_match": 2}]
    assert evaluate("It starts with the physical layer in the stack", c, 4)["marks"] == 0
    assert evaluate("The physical layer and the network layer are the lower ones", c, 4)["marks"] == 4


def test_phrase_keywords():
    c = [{"name": "Complexity", "keywords": ["log n"]}]
    assert evaluate("Binary search takes O(log n) time overall", c, 2)["marks"] == 2
