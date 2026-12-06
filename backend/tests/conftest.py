import os
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
from fastapi.testclient import TestClient
import pytest
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Organization, Role, User
from app.security import hash_password


@pytest.fixture(autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    one, two = Organization(name="One"), Organization(name="Two")
    db.add_all([one, two]); db.flush()
    db.add_all([User(organization_id=one.id, email="admin@one.test", full_name="Admin One", password_hash=hash_password("password"), role=Role.organization_admin), User(organization_id=two.id, email="admin@two.test", full_name="Admin Two", password_hash=hash_password("password"), role=Role.organization_admin)])
    db.commit(); db.close()
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def client():
    with TestClient(app) as value:
        yield value


def token(client, email):
    return client.post("/api/v1/auth/login", json={"email": email, "password": "password"}).json()["access_token"]

