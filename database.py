"""SQLite layer: schema creation and question-bank loading."""
import glob
import json
import os
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("INTERVIEW_DB", os.path.join(BASE, "interview.db"))
QB_DIR = os.path.join(BASE, "question_bank")
DEFAULT_MARKS = {"easy": 5, "medium": 10, "hard": 15}

SCHEMA = """
CREATE TABLE IF NOT EXISTS subjects(
  id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS questions(
  id INTEGER PRIMARY KEY,
  subject_id INTEGER NOT NULL REFERENCES subjects(id),
  difficulty TEXT NOT NULL CHECK(difficulty IN ('easy','medium','hard')),
  topic TEXT NOT NULL, text TEXT NOT NULL, model_answer TEXT,
  max_marks INTEGER NOT NULL, UNIQUE(subject_id, text));
CREATE TABLE IF NOT EXISTS concepts(
  id INTEGER PRIMARY KEY,
  question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
  name TEXT NOT NULL, keywords TEXT NOT NULL,
  min_match INTEGER NOT NULL DEFAULT 1, weight REAL NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY,
  subject_id INTEGER NOT NULL REFERENCES subjects(id),
  difficulty TEXT NOT NULL, question_ids TEXT NOT NULL,
  current_index INTEGER NOT NULL DEFAULT 0,
  started_at TEXT NOT NULL, finished_at TEXT);
CREATE TABLE IF NOT EXISTS answers(
  id INTEGER PRIMARY KEY,
  session_id INTEGER NOT NULL REFERENCES sessions(id),
  question_id INTEGER NOT NULL REFERENCES questions(id),
  answer_text TEXT, marks REAL NOT NULL, max_marks INTEGER NOT NULL,
  status TEXT NOT NULL, matched TEXT, missed TEXT, flags TEXT);
"""


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        load_question_bank(conn)


def load_question_bank(conn):
    """Idempotent: every question_bank/*.json file is one subject. Re-running updates in place."""
    for path in sorted(glob.glob(os.path.join(QB_DIR, "*.json"))):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        conn.execute("INSERT OR IGNORE INTO subjects(code, name) VALUES(?, ?)",
                     (data["code"], data["name"]))
        conn.execute("UPDATE subjects SET name=? WHERE code=?", (data["name"], data["code"]))
        sid = conn.execute("SELECT id FROM subjects WHERE code=?", (data["code"],)).fetchone()["id"]
        for q in data["questions"]:
            marks = q.get("marks", DEFAULT_MARKS[q["difficulty"]])
            row = conn.execute("SELECT id FROM questions WHERE subject_id=? AND text=?",
                               (sid, q["text"])).fetchone()
            if row:
                qid = row["id"]
                conn.execute("UPDATE questions SET difficulty=?, topic=?, model_answer=?, max_marks=? "
                             "WHERE id=?", (q["difficulty"], q["topic"], q["model_answer"], marks, qid))
                conn.execute("DELETE FROM concepts WHERE question_id=?", (qid,))
            else:
                qid = conn.execute(
                    "INSERT INTO questions(subject_id, difficulty, topic, text, model_answer, max_marks) "
                    "VALUES(?,?,?,?,?,?)",
                    (sid, q["difficulty"], q["topic"], q["text"], q["model_answer"], marks)).lastrowid
            # concept format: [name, [keywords], min_match=1, weight=1]
            for c in q["concepts"]:
                name, kws = c[0], c[1]
                min_match = c[2] if len(c) > 2 else 1
                weight = c[3] if len(c) > 3 else 1
                conn.execute("INSERT INTO concepts(question_id, name, keywords, min_match, weight) "
                             "VALUES(?,?,?,?,?)", (qid, name, json.dumps(kws), min_match, weight))


def get_concepts(conn, question_id):
    rows = conn.execute("SELECT name, keywords, min_match, weight FROM concepts WHERE question_id=? "
                        "ORDER BY id", (question_id,)).fetchall()
    return [{"name": r["name"], "keywords": json.loads(r["keywords"]),
             "min_match": r["min_match"], "weight": r["weight"]} for r in rows]
