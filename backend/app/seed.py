from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from app.database import Base, SessionLocal, engine
from app.models import Conversation, Criterion, Evaluation, Message, Organization, Role, User
from app.security import hash_password


ORGS = ["Acme Support Labs", "Northstar Commerce", "BluePeak Services"]
ROLES = list(Role)


def run():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    if db.scalar(select(Organization.id).limit(1)):
        print("Seed data already exists")
        return
    now = datetime.now(timezone.utc)
    organizations = [Organization(name=name) for name in ORGS]
    db.add_all(organizations)
    db.flush()
    users = [User(organization_id=None, email="superadmin@sentinel.test", full_name="Platform Admin", password_hash=hash_password("Demo123!"), role=Role.super_admin)]
    db.add(users[0])
    for org_index, org in enumerate(organizations):
        for index in range(7):
            role = [Role.organization_admin, Role.quality_manager, Role.reviewer, Role.support_agent][index % 4]
            prefix = "admin" if index == 0 else f"user{index + 1}"
            user = User(organization_id=org.id, email=f"{prefix}@{['acme','northstar','bluepeak'][org_index]}.test", full_name=f"Demo {prefix.title()}", password_hash=hash_password("Demo123!"), role=role)
            users.append(user)
    db.add_all(users)
    db.flush()
    criterion_names = [("Response accuracy", 30), ("Policy compliance", 30), ("Communication quality", 15), ("Problem resolution", 15), ("Knowledge grounding", 10)]
    for org_index, org in enumerate(organizations):
        for name, weight in criterion_names:
            db.add(Criterion(organization_id=org.id, name=name, description=f"Evaluate {name.lower()} using authorized evidence.", weight=weight, mandatory=name == "Policy compliance"))
        for index in range(34 if org_index == 0 else 33):
            convo = Conversation(organization_id=org.id, external_id=f"{org_index + 1}-{index + 1:04}", channel=["chat", "email", "phone"][index % 3], subject=["Refund request", "Delivery question", "Account access"][index % 3], assigned_agent_id=users[1 + org_index * 7 + (index % 7)].id, status="evaluated" if index < 10 else "pending", started_at=now - timedelta(days=index))
            convo.messages = [Message(speaker="customer", content="Please help me with this issue.", sent_at=convo.started_at), Message(speaker="agent", content="I checked our support policy and can help with the approved next step.", sent_at=convo.started_at + timedelta(minutes=2))]
            db.add(convo)
            db.flush()
            if index < 10:
                score = 92 - index * 3
                db.add(Evaluation(organization_id=org.id, conversation_id=convo.id, status="completed", overall_score=score, potential_violation=index in (6, 9), result={"summary": "Seeded evidence-based evaluation"}, latency_ms=500 + index * 30, input_tokens=700, output_tokens=250, estimated_cost=0.0025))
    db.commit()
    db.close()
    print("Seeded 3 organizations, 22 users, 100 conversations, 15 criteria, and 30 evaluations")


if __name__ == "__main__":
    run()

