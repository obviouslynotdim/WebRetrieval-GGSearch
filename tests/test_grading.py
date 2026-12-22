import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import grade  # noqa: E402
import merge_grades  # noqa: E402

ARTICLE = {"qid": "q06", "query": "Team Spirit TI12", "title": "<b>Title</b>", "source": "vlr", "date": "2024-01-01",
           "url": "https://example.com", "doc_id": "d1", "site": "VLR.gg", "text": "One.\nTwo."}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(grade, "GRADES", tmp_path / "grades")
    return grade.create_app({"Sao": [ARTICLE, {**ARTICLE, "doc_id": "d2"}], "Soun": [ARTICLE]}).test_client()


def row(**kw):
    return {"qid": "q06", "doc_id": "d1", "rel": "", "judged_by": "", "note": "", **kw}


def test_every_selected_question_has_one_grader():
    grade.check_assignment()


def test_nothing_is_saved_until_someone_grades(client):
    assert client.get("/Sao/1").status_code == 200
    assert not grade.GRADES.exists()


def test_grade_is_saved_per_person_and_can_be_changed(client):
    assert client.post("/Sao/1", data={"rel": "2"}).location == "/Sao/2"
    client.post("/Sao/1", data={"rel": "0", "note": "old news"})
    assert list(grade.load_grades("Sao").values()) == [{"qid": "q06", "doc_id": "d1", "rel": "0", "note": "old news"}]
    assert grade.load_grades("Soun") == {}


def test_bad_requests(client):
    assert client.post("/Sao/1", data={"rel": "3"}).status_code == 400
    assert client.post("/Nobody/1", data={"rel": "2"}).status_code == 404
    assert client.get("/Sao/3").status_code == 404


def test_page_escapes_html_and_preselects_nothing(client):
    page = client.get("/Sao/1").text
    assert "&lt;b&gt;Title" in page
    assert not re.search(r'class="chosen"', page)


def test_merge_fills_only_graded_rows():
    rows = [row(), row(doc_id="d2")]
    changed, problems = merge_grades.merge(rows, {"Sao": {("q06", "d1"): {"rel": "1", "note": "n"}}})
    assert (changed, problems) == (1, [])
    assert rows == [row(rel="1", judged_by="Sao", note="n"), row(doc_id="d2")]


def test_merge_keeps_other_peoples_grades_and_skips_bad_ones():
    rows = [row(rel="2", judged_by="Visal"), row(doc_id="d2")]
    changed, problems = merge_grades.merge(rows, {
        "Sao": {("q06", "d1"): {"rel": "0", "note": ""}, ("q06", "d2"): {"rel": "x", "note": ""}},
        "Soun": {("q06", "d2"): {"rel": "1", "note": ""}}})
    assert changed == 0 and len(problems) == 3
    assert rows[0]["rel"] == "2" and rows[1]["rel"] == ""
