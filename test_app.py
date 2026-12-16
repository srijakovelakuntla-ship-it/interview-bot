import os, sys, tempfile
os.environ["INTERVIEW_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import app as appmod

client = appmod.app.test_client()


def test_subjects_loaded():
    data = client.get("/api/subjects").get_json()
    assert {s["code"] for s in data} == {"dbms", "os", "cn", "dsa", "oop", "python_java"}
    assert all(s["easy"] and s["medium"] and s["hard"] for s in data)


def test_full_flow_and_score_math():
    s = client.post("/api/start", json={"subject": "dbms", "difficulty": "easy"}).get_json()
    sid, total = s["session_id"], s["total"]
    assert total == 2

    # empty answer rejected, does not advance
    assert client.post("/api/answer", json={"session_id": sid, "answer": ""}).status_code == 400

    r = client.post("/api/answer", json={"session_id": sid, "answer": "I like cricket and pizza"}).get_json()
    assert r["evaluation"]["marks"] == 0 and not r["finished"]
    r = client.post("/api/answer", json={"session_id": sid, "skip": True}).get_json()
    assert r["finished"] and r["evaluation"]["status"] == "skipped"

    rep = client.get(f"/api/report/{sid}").get_json()
    assert rep["total_questions"] == 2 and rep["skipped"] == 1 and rep["incorrect"] == 1
    assert rep["score"] == 0 and rep["max_score"] == 10 and rep["percent"] == 0
    assert client.post("/api/answer", json={"session_id": sid, "skip": True}).status_code == 400


def test_mixed_orders_by_difficulty_and_validates_input():
    s = client.post("/api/start", json={"subject": "os", "difficulty": "mixed"}).get_json()
    assert s["total"] == 6 and s["question"]["difficulty"] == "easy"
    assert client.post("/api/start", json={"subject": "nope"}).status_code == 404
    assert client.post("/api/start", json={"subject": "os", "difficulty": "insane"}).status_code == 400
    assert client.get("/api/report/999").status_code == 404
