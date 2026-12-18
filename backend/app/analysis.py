"""Aggregate measurements and bounded, administrator-only code comparison."""
import gzip
import re
from itertools import combinations

from sqlalchemy import func, select

from app.models import Submission as S, SubmissionCode, User


def distribution(values, own):
    if own is None or not values:
        return None
    width = max(1, (max(values + [own]) + 8) // 8)
    counts = [0] * 8
    for value in values:
        counts[value // width] += 1
    return {"value": own, "width": width, "counts": counts,
            "better": round(100 * sum(v > own for v in values) / len(values), 1)}


def performance(db, s, released):
    rows = db.execute(select(S.time_ms, S.memory_kb).where(
        S.problem_id == s.problem_id, S.language == s.language, S.verdict == "AC",
        S.id != s.id, S.time_ms.is_not(None), S.memory_kb.is_not(None),
        S.total_tests == s.total_tests, released).order_by(S.id.desc()).limit(500)).all()
    return {"count": len(rows),
            "time": distribution([r.time_ms for r in rows], s.time_ms),
            "memory": distribution([r.memory_kb for r in rows], s.memory_kb)}


KEYWORDS = set("if else elif for while break continue return def in import from using namespace int char "
               "float double long void class public static new bool true false try catch switch case".split())
TOKEN = re.compile(r"[a-zA-Z_]\w*|\d+|==|!=|<=|>=|&&|\|\||<<|>>|[^\s]")


def fingerprints(source, language):
    # Preserve identifier reuse patterns even if variable names differ.
    names = {}
    tokens = []
    source = re.sub(r"#[^\n]*" if language == "python3" else r"//[^\n]*|/\*[\s\S]*?\*/", " ", source)
    for match in TOKEN.finditer(source):
        word = match.group()
        if word.isidentifier() and word not in KEYWORDS:
            word = names.setdefault(word, len(names))
        tokens.append(word)
        if len(tokens) >= 4000:
            break
    if len(tokens) < 40:
        return set()
    return {hash(tuple(tokens[i:i+8])) for i in range(len(tokens)-7)}


def review(db, contest_id, problem_id):
    latest = select(func.max(S.id)).where(S.contest_id == contest_id, S.problem_id == problem_id,
        S.verdict == "AC").group_by(S.user_id)
    query = select(S.id, S.language, User.username, SubmissionCode.code_gz).join(
        User, User.id == S.user_id).join(SubmissionCode, SubmissionCode.submission_id == S.id
        ).where(S.id.in_(latest)).order_by(S.id.desc()).limit(101)
    samples = []
    total = 0
    for row in db.execute(query).yield_per(1):
        total += 1
        if total > 100:
            break
        marks = fingerprints(gzip.decompress(row.code_gz).decode(errors="replace")[:64000], row.language)
        if marks:
            samples.append((row.id, row.language, row.username, marks))
    pairs = []
    for a, b in combinations(samples, 2):
        if a[1] != b[1]:
            continue
        shared = len(a[3] & b[3])
        similarity = shared / (len(a[3]) + len(b[3]) - shared)
        if similarity >= .65:
            pairs.append(dict(a=a[0], b=b[0], left=a[2], right=b[2], language=a[1],
                              percent=round(100 * similarity, 1)))
    pairs.sort(key=lambda p: -p["percent"])
    return dict(pairs=pairs[:30], compared=len(samples), limited=total > 100, matches=len(pairs))
