"""Flask API for the technical interview chatbot.  Run:  python app.py"""
import json
import random
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, request

import database as db
from evaluator import evaluate
from report import build_report

app = Flask(__name__)
db.init_db()

RANK = {"easy": 0, "medium": 1, "hard": 2}
LEVELS = {"easy", "medium", "hard", "mixed"}
MAX_QUESTIONS = 10


def error(msg, code=400):
    return jsonify({"error": msg}), code


def public_question(conn, qid, index, total):
    q = conn.execute("SELECT id, difficulty, topic, text, max_marks FROM questions WHERE id=?",
                     (qid,)).fetchone()
    return {"id": q["id"], "number": index + 1, "total": total, "difficulty": q["difficulty"],
            "topic": q["topic"], "text": q["text"], "max_marks": q["max_marks"]}


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/subjects")
def subjects():
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT s.code, s.name, "
            "SUM(q.difficulty='easy') AS easy, SUM(q.difficulty='medium') AS medium, "
            "SUM(q.difficulty='hard') AS hard FROM subjects s "
            "LEFT JOIN questions q ON q.subject_id=s.id GROUP BY s.id ORDER BY s.name").fetchall()
    return jsonify([dict(r) for r in rows])


@app.post("/api/start")
def start():
    body = request.get_json(silent=True) or {}
    code, level = body.get("subject"), body.get("difficulty", "mixed")
    if level not in LEVELS:
        return error("Difficulty must be easy, medium, hard or mixed.")
    with db.get_conn() as conn:
        subj = conn.execute("SELECT id, name FROM subjects WHERE code=?", (code,)).fetchone()
        if not subj:
            return error("Unknown subject.", 404)
        sql, args = "SELECT id, difficulty FROM questions WHERE subject_id=?", [subj["id"]]
        if level != "mixed":
            sql, args = sql + " AND difficulty=?", args + [level]
        pool = conn.execute(sql, args).fetchall()
        if not pool:
            return error("No questions available for that choice.", 404)
        count = body.get("count") or len(pool)
        count = max(1, min(int(count), len(pool), MAX_QUESTIONS))
        chosen = sorted(random.sample(list(pool), count), key=lambda r: RANK[r["difficulty"]])
        ids = [r["id"] for r in chosen]
        sid = conn.execute(
            "INSERT INTO sessions(subject_id, difficulty, question_ids, started_at) VALUES(?,?,?,?)",
            (subj["id"], level, json.dumps(ids), datetime.now(timezone.utc).isoformat())).lastrowid
        return jsonify({"session_id": sid, "subject": subj["name"], "difficulty": level,
                        "total": len(ids), "question": public_question(conn, ids[0], 0, len(ids))})


@app.post("/api/answer")
def answer():
    body = request.get_json(silent=True) or {}
    text = (body.get("answer") or "").strip()
    skip = bool(body.get("skip"))
    if not text and not skip:
        return error("Type an answer, or press Skip to move on.")
    with db.get_conn() as conn:
        sess = conn.execute("SELECT * FROM sessions WHERE id=?", (body.get("session_id"),)).fetchone()
        if not sess:
            return error("Session not found.", 404)
        ids = json.loads(sess["question_ids"])
        idx = sess["current_index"]
        if idx >= len(ids):
            return error("This interview is already finished.")
        q = conn.execute("SELECT * FROM questions WHERE id=?", (ids[idx],)).fetchone()
        concepts = db.get_concepts(conn, q["id"])
        if skip and not text:
            res = evaluate("", concepts, q["max_marks"])
            res.update(status="skipped", comment="Skipped. Review the model answer below.")
        else:
            res = evaluate(text, concepts, q["max_marks"])
        conn.execute(
            "INSERT INTO answers(session_id, question_id, answer_text, marks, max_marks, status, "
            "matched, missed, flags) VALUES(?,?,?,?,?,?,?,?,?)",
            (sess["id"], q["id"], text, res["marks"], q["max_marks"], res["status"],
             json.dumps(res["matched"]), json.dumps(res["missed"]), json.dumps(res["flags"])))
        idx += 1
        finished = idx >= len(ids)
        conn.execute("UPDATE sessions SET current_index=?, finished_at=? WHERE id=?",
                     (idx, datetime.now(timezone.utc).isoformat() if finished else None, sess["id"]))
        totals = conn.execute(
            "SELECT SUM(marks) AS got, SUM(max_marks) AS mx FROM answers WHERE session_id=?",
            (sess["id"],)).fetchone()
        res["model_answer"] = q["model_answer"]
        return jsonify({
            "evaluation": res, "finished": finished,
            "score": totals["got"], "max_so_far": totals["mx"],
            "next_question": None if finished else public_question(conn, ids[idx], idx, len(ids))})


@app.get("/api/report/<int:session_id>")
def report(session_id):
    with db.get_conn() as conn:
        sess = conn.execute(
            "SELECT s.*, sub.name AS subject_name FROM sessions s "
            "JOIN subjects sub ON sub.id=s.subject_id WHERE s.id=?", (session_id,)).fetchone()
        if not sess:
            return error("Session not found.", 404)
        if not sess["finished_at"]:
            return error("Interview not finished yet.")
        rows = conn.execute(
            "SELECT q.text, q.topic, q.difficulty, q.model_answer, a.* FROM answers a "
            "JOIN questions q ON q.id=a.question_id WHERE a.session_id=? ORDER BY a.id",
            (session_id,)).fetchall()
        rows = [dict(r, matched=json.loads(r["matched"]), missed=json.loads(r["missed"]),
                     flags=json.loads(r["flags"])) for r in rows]
    return jsonify(build_report(sess["subject_name"], sess["difficulty"], rows))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
