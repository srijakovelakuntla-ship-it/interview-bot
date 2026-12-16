"""Builds the end-of-interview performance report from stored answers."""
from collections import OrderedDict


def _pct(marks, total):
    return round(100 * marks / total, 1) if total else 0.0


def build_report(subject_name, difficulty, rows):
    """rows: dicts with text, topic, difficulty, marks, max_marks, status, matched, missed, flags, model_answer"""
    score = sum(r["marks"] for r in rows)
    max_score = sum(r["max_marks"] for r in rows)
    percent = _pct(score, max_score)
    count = lambda s: sum(r["status"] == s for r in rows)
    skipped = count("skipped") + count("empty")

    topics = OrderedDict()
    for r in rows:
        t = topics.setdefault(r["topic"], [0.0, 0])
        t[0] += r["marks"]
        t[1] += r["max_marks"]
    topic_pct = {t: _pct(m, mx) for t, (m, mx) in topics.items()}

    strengths = [f"Strong command of {t} ({p}%)" for t, p in topic_pct.items() if p >= 75]
    covered = []
    for r in rows:
        covered += [c for c in r["matched"] if c not in covered]
    if not strengths and covered:
        strengths.append("You correctly covered: " + ", ".join(covered[:6]))
    elif covered:
        strengths.append("Concepts you explained well: " + ", ".join(covered[:8]))
    if any(r["status"] in ("correct", "partial") and r["difficulty"] == "hard" for r in rows):
        strengths.append("Able to engage with hard-level questions")
    if not strengths:
        strengths.append("You completed the session - a good starting point to build on")

    missed = []
    for r in rows:
        for c in r["missed"]:
            missed.append({"concept": c, "topic": r["topic"], "question": r["text"]})

    weak_topics = sorted([t for t, p in topic_pct.items() if p < 50], key=lambda t: topic_pct[t])
    improve = [f"{t} ({topic_pct[t]}%)" for t in weak_topics]
    if skipped:
        improve.append(f"{skipped} question(s) skipped - attempt every question, partial credit is possible")
    if any("too_brief" in r["flags"] for r in rows):
        improve.append("Answers were too brief - explain the 'what', 'why' and 'how' in full sentences")
    if any("irrelevant" in r["flags"] for r in rows):
        improve.append("Some answers did not address the question - re-read it before answering")

    if percent >= 85:
        tips = ["Excellent. Move to harder questions and practise explaining answers aloud under time pressure."]
    elif percent >= 65:
        tips = ["Good foundation. Close the gaps listed above, then retake at a higher difficulty."]
    elif percent >= 40:
        tips = ["Fair attempt. Revise the fundamentals of the weak topics, then retake this subject."]
    else:
        tips = ["Start with the basics: study the easy-level concepts first, then retry this subject."]
    for t in weak_topics[:3]:
        tips.append(f"Revise {t}: write one example for each missed concept.")
    tips.append("Practise with a timer and say your answers out loud, as in a real interview.")

    review = [{"question": r["text"], "status": r["status"], "marks": r["marks"], "max_marks": r["max_marks"],
               "model_answer": r["model_answer"]} for r in rows if r["status"] != "correct"]

    return {
        "subject": subject_name, "difficulty": difficulty,
        "total_questions": len(rows), "attempted": len(rows) - skipped,
        "correct": count("correct"), "partial": count("partial"),
        "incorrect": count("incorrect"), "skipped": skipped,
        "score": score, "max_score": max_score, "percent": percent,
        "strengths": strengths, "missed_concepts": missed,
        "improvement_areas": improve or ["No major weak areas detected - keep practising"],
        "suggestions": tips, "review": review,
    }
