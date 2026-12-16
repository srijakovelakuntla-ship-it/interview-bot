# Mock Interview Bot

Flask + SQLite + vanilla JS chatbot that runs subject-wise mock technical interviews,
scores answers by concept/keyword matching and produces a feedback report.

## Install and run
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py                   # open http://127.0.0.1:5000
```
The database (`interview.db`) is created and filled from `question_bank/*.json` on startup.

## Test
```bash
pytest -v
```

## Add a subject or question
Drop a JSON file in `question_bank/` (copy an existing one) and restart. Concept format:
`["Name", ["keyword", "phrase", ...], min_match = 1, weight = 1]`.
Editing an existing question's text creates a new question; editing anything else updates it in place.
