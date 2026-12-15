"""2선 규칙 게이트 (문서 05 A1~A7·D1, 문서 09 S09, 문서 11 GAT-01~07).

LLM 판정 전에 결정론적 규칙으로 걸러낸다. 결과는 gate별 PASS/FAIL + 사유 목록.
- COMPLIANCE: 대가성 문구 존재·위치, AI 활용 고지, 금칙어, 링크 화이트리스트, 이미지 라이선스
- ORIGINALITY: 자사 아카이브 대비 n-gram 유사도(임계 0.85, 개발용 — 운영 시 임베딩으로 교체)
- QA: 출처 수, 구조(H2 수), YMYL 키워드 플래그(정보 제공)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

LINK_RE = re.compile(r"https?://[^\s)\]>\"']+")
H2_RE = re.compile(r"^##\s+\S", re.MULTILINE)
IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")


@dataclass
class GateResult:
    gate: str
    result: str = "PASS"
    reasons: list[str] = field(default_factory=list)
    flags: dict[str, Any] = field(default_factory=dict)
    score: float | None = None

    def fail(self, reason: str) -> None:
        self.result = "FAIL"
        self.reasons.append(reason)

    def as_dict(self) -> dict[str, Any]:
        return {"gate": self.gate, "result": self.result, "reasons": self.reasons,
                "flags": self.flags, "score": self.score}


def _first_paragraph_end(body: str) -> int:
    """제목(# 줄)과 빈 줄을 건너뛴 첫 문단의 끝 위치."""
    lines = body.splitlines(keepends=True)
    pos, started = 0, False
    for ln in lines:
        stripped = ln.strip()
        if not started:
            if stripped and not stripped.startswith("#"):
                started = True
            pos += len(ln)
            continue
        if not stripped:
            return pos
        pos += len(ln)
    return pos


def disclosure_position(title: str, body: str, phrases: list[str]) -> str:
    """'title' | 'first_paragraph' | 'later' | 'none' — 문서 05 A3."""
    if any(p in title for p in phrases):
        return "title"
    idx = min((body.find(p) for p in phrases if p in body), default=-1)
    if idx < 0:
        return "none"
    return "first_paragraph" if idx < _first_paragraph_end(body) else "later"


def domain_allowed(url: str, whitelist: list[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in (w.lower().lstrip("*.") for w in whitelist))


def ngrams(text: str, n: int = 3) -> set[str]:
    t = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()
    t = t.replace(" ", "")
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


def similarity(a: str, b: str) -> float:
    """문자 3-gram Jaccard. 한국어(띄어쓰기 변동)에도 견고한 개발용 근사치."""
    ga, gb = ngrams(a), ngrams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def compliance_gate(*, title: str, body: str, has_affiliate: bool, images: list[dict] | None,
                    disclosure_phrases: list[str], ai_phrases: list[str], blocklist: list[str],
                    link_whitelist: list[str], require_ai_disclosure: bool = True) -> GateResult:
    g = GateResult("COMPLIANCE")
    pos = disclosure_position(title, body, disclosure_phrases)
    g.flags["disclosure_position"] = pos
    if has_affiliate:
        if pos == "none":
            g.fail("대가성 문구 없음(제휴 링크 포함)")
        elif pos == "later":
            g.fail("대가성 문구가 첫 문단 이후에 위치 — 제목 또는 첫 문단 이전으로 이동")
    has_ai = any(p in body for p in ai_phrases)
    g.flags["ai_disclosure"] = has_ai
    if require_ai_disclosure and not has_ai:
        g.fail("AI 활용 고지 블록 없음")
    hits = sorted({w for w in blocklist if w and w in (title + "\n" + body)})
    if hits:
        g.fail(f"금칙어·과장 표현: {', '.join(hits)}")
    if link_whitelist:
        bad = sorted({u for u in LINK_RE.findall(body) if not domain_allowed(u, link_whitelist)})
        if bad:
            g.fail(f"화이트리스트 밖 링크: {', '.join(bad[:5])}")
    img_refs = IMG_RE.findall(body)
    meta = {(i.get("src") or i.get("path") or ""): i for i in (images or [])}
    missing = []
    for src in img_refs:
        m = meta.get(src)
        if not m or not m.get("license") or not m.get("source"):
            missing.append(src)
    for src, m in meta.items():
        if src not in img_refs and (not m.get("license") or not m.get("source")):
            missing.append(src)
    g.flags["license_meta_complete"] = not missing
    if missing:
        g.fail(f"이미지 라이선스 메타 누락: {', '.join(sorted(set(missing))[:5])}")
    return g


def originality_gate(*, body: str, archive: list[tuple[str, str]], threshold: float) -> GateResult:
    g = GateResult("ORIGINALITY")
    best, best_id = 0.0, None
    for aid, text in archive:
        s = similarity(body, text)
        if s > best:
            best, best_id = s, aid
    g.score = round(best, 4)
    g.flags["most_similar"] = best_id
    if best >= threshold:
        g.fail(f"자사 아카이브 {best_id}와 유사도 {best:.2f} ≥ {threshold}")
    return g


def qa_gate(*, body: str, sources: list[str] | None, min_sources: int, min_h2: int = 3,
            ymyl_keywords: list[str] | None = None, check_structure: bool = True) -> GateResult:
    g = GateResult("QA")
    src = [s for s in (sources or []) if s]
    g.flags["source_count"] = len(src)
    if len(src) < min_sources:
        g.fail(f"1차 출처 {len(src)}개 < {min_sources}개")
    if check_structure:
        h2 = len(H2_RE.findall(body))
        g.flags["h2_count"] = h2
        if h2 < min_h2:
            g.fail(f"H2 {h2}개 < {min_h2}개")
    ymyl = sorted({k for k in (ymyl_keywords or []) if k and k in body})
    g.flags["ymyl_hits"] = ymyl
    g.flags["is_ymyl"] = bool(ymyl)
    return g


def run_rule_gates(cfg: Any, *, title: str, body: str, has_affiliate: bool, sources: list[str] | None,
                   images: list[dict] | None, archive: list[tuple[str, str]],
                   content_type: str = "blog") -> dict[str, GateResult]:
    gc = cfg.runtime["gates"]
    return {
        "COMPLIANCE": compliance_gate(
            title=title, body=body, has_affiliate=has_affiliate, images=images,
            disclosure_phrases=gc["disclosure_phrases"], ai_phrases=gc["ai_disclosure_phrases"],
            blocklist=cfg.knowledge_lines("blocklist_file"),
            link_whitelist=cfg.knowledge_lines("link_whitelist_file")),
        "ORIGINALITY": originality_gate(body=body, archive=archive, threshold=float(gc["similarity_threshold"])),
        "QA": qa_gate(body=body, sources=sources, min_sources=int(gc["min_sources"]),
                      ymyl_keywords=cfg.knowledge_lines("ymyl_keywords_file"),
                      check_structure=content_type in ("blog", "tistory")),
    }
