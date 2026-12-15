"""규칙 게이트 테스트 (QA-01, GAT-01~07)"""
from aicompany.gates import disclosure_position, run_rule_gates, similarity

PH = ["쿠팡 파트너스 활동의 일환으로"]


def _run(cfg, post, **kw):
    args = dict(title=post["title"], body=post["body"], has_affiliate=True, sources=post["sources"],
                images=post["images"], archive=[])
    args.update(kw)
    return run_rule_gates(cfg, **args)


def test_good_post_passes(cfg, good_post):
    res = _run(cfg, good_post)
    assert {k: v.result for k, v in res.items()} == {"COMPLIANCE": "PASS", "ORIGINALITY": "PASS", "QA": "PASS"}, \
        {k: v.reasons for k, v in res.items()}


def test_disclosure_position():
    assert disclosure_position("제목", "# t\n\n첫 문단 쿠팡 파트너스 활동의 일환으로 ...\n\n둘째", PH) == "first_paragraph"
    assert disclosure_position("제목", "# t\n\n첫 문단\n\n둘째 쿠팡 파트너스 활동의 일환으로", PH) == "later"
    assert disclosure_position("제목", "본문", PH) == "none"


def test_late_disclosure_fails(cfg, good_post):
    body = good_post["body"].replace("이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다. ", "")
    body += "\n이 포스팅은 쿠팡 파트너스 활동의 일환으로 수수료를 받습니다.\n"
    res = _run(cfg, {**good_post, "body": body})
    assert res["COMPLIANCE"].result == "FAIL"
    assert any("첫 문단 이후" in r for r in res["COMPLIANCE"].reasons)


def test_bad_link_blocklist_license(cfg, good_post):
    body = good_post["body"] + "\n무조건 이득! https://evil.example.com/x\n"
    res = _run(cfg, {**good_post, "body": body, "images": [{"src": "img/rice.png"}]})
    reasons = " ".join(res["COMPLIANCE"].reasons)
    assert "evil.example.com" in reasons and "무조건" in reasons and "라이선스" in reasons


def test_originality_threshold(cfg, good_post):
    res = _run(cfg, good_post, archive=[("T-OLD", good_post["body"])])
    assert res["ORIGINALITY"].result == "FAIL" and res["ORIGINALITY"].score >= 0.85
    assert similarity("완전히 다른 내용의 글입니다", good_post["body"]) < 0.3


def test_qa_sources_and_ymyl(cfg, good_post):
    res = _run(cfg, {**good_post, "sources": [], "body": good_post["body"] + "\n대출 금리 비교\n"})
    assert res["QA"].result == "FAIL"
    assert res["QA"].flags["is_ymyl"] is True
