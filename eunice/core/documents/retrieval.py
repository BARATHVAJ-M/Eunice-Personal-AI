"""Scoring, Filename Matching & Containment Filtering for Study Vault RAG."""
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")

_MULTI_FILE_INTENT_RE = re.compile(
    r"\b(all\s+(?:\d+\s+)?(?:pdfs?|files?|notes|documents?|docs|modules?|chapters?)|every\s+(?:pdf|file|document)|across\s+(?:all|the)\s+(?:pdfs?|files?|notes|documents?))\b",
    re.IGNORECASE,
)

_GENERIC_FILE_STEMS = frozenset({
    "notes", "note", "file", "files", "document", "documents", "doc", "docs",
    "study", "exam", "exams", "summary", "summaries", "report", "reports",
    "paper", "papers", "chapter", "chapters", "module", "modules",
    "lecture", "lectures", "handout", "handouts", "syllabus", "book", "text", "readme",
})


def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    if not vec1 or not vec2 or len(vec1) != len(vec2):
        return 0.0
    dot = sum(float(a) * float(b) for a, b in zip(vec1, vec2))
    norm1 = sum(float(a) * float(a) for a in vec1) ** 0.5
    norm2 = sum(float(b) * float(b) for b in vec2) ** 0.5
    return dot / (norm1 * norm2) if norm1 and norm2 else 0.0


def keyword_overlap_score(query_text: Optional[str], doc_text: str) -> float:
    if not query_text or not doc_text:
        return 0.0
    q_tokens = set(_TOKEN_RE.findall(query_text.lower()))
    d_tokens = set(_TOKEN_RE.findall(doc_text.lower()))
    if not q_tokens or not d_tokens:
        return 0.0
    return len(q_tokens & d_tokens) / len(q_tokens)


def filter_contained_matches(
    matched_with_spans: List[Tuple[Dict[str, Any], List[Tuple[int, int]]]]
) -> List[Dict[str, Any]]:
    all_spans = [
        (f_idx, span[0], span[1])
        for f_idx, (_, spans) in enumerate(matched_with_spans)
        for span in spans
    ]
    kept: List[Dict[str, Any]] = []
    for f_idx, (file_row, spans) in enumerate(matched_with_spans):
        has_uncontained_span = False
        for s_start, s_end in spans:
            s_len = s_end - s_start
            contained = any(
                o_idx != f_idx
                and o_start <= s_start
                and s_end <= o_end
                and (o_end - o_start) > s_len
                for o_idx, o_start, o_end in all_spans
            )
            if not contained:
                has_uncontained_span = True
                break
        if has_uncontained_span:
            kept.append(file_row)
    return kept


def match_query_files(query: str, files: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Matches files explicitly named in query (Stage 1 exact path/filename, Stage 2 distinctive stem)."""
    q_lower = re.sub(r"\s+", " ", (query or "").strip().lower())
    if not q_lower or not files:
        return []

    stage1_matches: List[Tuple[Dict[str, Any], List[Tuple[int, int]]]] = []
    for f in files:
        rel = str(f.get("relative_path") or "")
        if not rel:
            continue
        rel_lower = rel.lower()
        fname_lower = Path(rel).name.lower()
        candidates = {fname_lower, rel_lower, rel_lower.replace("/", "\\")}
        spans: List[Tuple[int, int]] = []
        for c in candidates:
            if not c:
                continue
            pattern = rf"(?<![a-z0-9_/\\]){re.escape(c)}(?![a-z0-9_/\\])(?!\.[a-z0-9_])"
            for m in re.finditer(pattern, q_lower):
                spans.append((m.start(), m.end()))
        if spans:
            stage1_matches.append((f, spans))

    if stage1_matches:
        return filter_contained_matches(stage1_matches)

    if _MULTI_FILE_INTENT_RE.search(query or ""):
        return []

    stage2_matches: List[Tuple[Dict[str, Any], List[Tuple[int, int]]]] = []
    for f in files:
        rel = str(f.get("relative_path") or "")
        stem_lower = Path(rel).stem.strip().lower()
        if len(stem_lower) < 4 or stem_lower.isdigit():
            continue
        tokens = [t for t in re.split(r"[\s_\-]+", stem_lower) if t]
        has_distinctive_token = any(t not in _GENERIC_FILE_STEMS and len(t) >= 3 for t in tokens)
        if not has_distinctive_token:
            continue
        pattern = rf"(?<![a-z0-9_/\\]){re.escape(stem_lower)}(?![a-z0-9_/\\])(?!\.[a-z0-9_])"
        spans = [(m.start(), m.end()) for m in re.finditer(pattern, q_lower)]
        if spans:
            stage2_matches.append((f, spans))

    return filter_contained_matches(stage2_matches) if stage2_matches else []
