from datetime import timedelta
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import learning
from app.contest_models import Contest, ContestProblem, VirtualSession
from app.database import Base, get_db
from app.models import Problem, Submission, Testcase as Case, User, utcnow
from app.routers.profile_extra import visible


def test_learning(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    now = utcnow()
    with sessions() as db:
        user = User(id=1, username="learner")
        db.add_all([user, User(id=2, username="other")])
        for i in range(1, 8):
            db.add(Problem(id=i, slug=f"p{i}", title=f"Problem {i}", owner_id=2,
                           visibility="private" if i == 3 else "public", tags_json='["DP Basic"]'))
            if i != 4:
                db.add(Case(problem_id=i, idx=1, in_hash="a", out_hash="b"))
        for i in (1, 2):
            db.add(Contest(id=i, owner_id=2, title="demo", slug=str(i), rule="icpc",
                           start_at=now-timedelta(hours=2), end_at=now+timedelta(hours=1 if i==1 else -1)))
            db.add(ContestProblem(contest_id=i, problem_id=4+i, label="A", position=1))
        db.add(VirtualSession(contest_id=2, user_id=1, start_at=now, end_at=now+timedelta(hours=1)))
        db.add(Submission(user_id=1, problem_id=7, language="cpp17", verdict="AC", created_at=now-timedelta(days=1)))
        db.commit()

    def database():
        with sessions() as db:
            yield db
    app = FastAPI()
    app.dependency_overrides[get_db] = database
    app.include_router(learning.build_router(lambda: user, lambda u: visible(u, False),
                                              lambda u,p,db: p.visibility == "public"))
    monkeypatch.setattr(learning, "get_settings", lambda: SimpleNamespace(anthropic_api_key=""))
    with TestClient(app) as client:
        plan = client.get("/api/learn").json()
        assert plan["tracks"][0]["title"] == "Quy hoạch động cơ bản"
        assert {x["id"] for x in plan["tracks"][0]["items"]} == {1,2,7}
        assert {x["id"] for x in plan["recommendations"]} == {1,2}
        assert not plan["done"]
        pid = plan["daily"]["id"]
        with sessions() as db:
            db.add(Submission(user_id=1, problem_id=pid, language="cpp17", verdict="AC"))
            db.commit()
        done = client.get("/api/learn").json()
        assert done["daily"]["id"] == pid and done["done"] and done["streak"] == 1
        for i in (3, 5, 6):
            assert client.post(f"/api/learn/p{i}/tutor", json={"language":"cpp17"}).status_code == 404
        path = "/api/learn/p1/tutor"
        payload = dict(language="cpp17", question="BFS là gì?", mode="debug", code="int x = a*b;")
        result = client.post(path, json=payload).json()
        assert "hàng đợi" in result["answer"] and "tràn số" in result["answer"]
        assert client.post(path, json=dict(payload,external=True)).status_code == 403
        monkeypatch.setattr(learning, "get_settings", lambda: SimpleNamespace(anthropic_api_key="dummy", anthropic_model="test"))
        def fake(url, json, **kwargs):
            assert "int x" not in str(json) and "learner" not in str(json)
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"content":[{"type":"text","text":"hint"}]})
        monkeypatch.setattr(learning.requests,"post",fake)
        assert client.post(path,json={"language":"cpp17","external":True}).json()["answer"] == "hint"
    engine.dispose()


def test_short_questions():
    from app.study_notes import lookup
    for question, phrase in [("DFS là gì?", "DFS"), ("Giải thích DP", "dp[i]"), ("Lỗi TLE", "phép toán"),
                             ("tìm kiếm nhị phân", "đơn điệu"), ("Tổng tiền tố là gì", "S[0]")]:
        assert phrase in lookup(question, learning.similarities)


def test_affinity():
    scores = learning.similarities({1:"đồ thị", 2:"đồ thị cạnh", 3:"tổng dãy"}, [1])
    assert scores[2] > scores[3]
