from eval import section_recall


def test_counts_sections_by_doc_and_title():
    q = [{"id": "X", "answerable": True, "evidence": [{"doc": "a.md", "section": "Experiments"},
                                                      {"doc": "b.md", "section": "Experiments"}]},
         {"id": "Y", "answerable": False, "evidence": []}]
    answers = [{"id": "X", "rep": 1, "contexts": [{"doc": "a.md", "content": "Experiments\n본문"}]},
               {"id": "Y", "rep": 1, "contexts": []}]
    out = section_recall.measure(q, answers)
    assert (out["sections_got"], out["sections_need"], out["complete"], out["questions"]) == (1, 2, 0, 1)
    assert out["items"][0]["missing"] == ["b.md / Experiments"]
