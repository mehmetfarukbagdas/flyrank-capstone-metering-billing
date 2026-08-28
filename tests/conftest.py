import os
import sys
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import Base
from app import models  # noqa: F401 registers models on Base
from app.models import Tenant, Plan
from app.config import PLAN_QUOTAS


@pytest.fixture()
def db_session():
    engine = create_engine(
        f"sqlite:///./test_{uuid.uuid4().hex}.db", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    session.add(Plan(id="free", name="Free",
                      api_call_quota=PLAN_QUOTAS["free"]["api_calls"],
                      ai_token_quota=PLAN_QUOTAS["free"]["ai_tokens"]))
    session.add(Plan(id="pro", name="Pro",
                      api_call_quota=PLAN_QUOTAS["pro"]["api_calls"],
                      ai_token_quota=PLAN_QUOTAS["pro"]["ai_tokens"]))
    session.commit()

    db_path = engine.url.database
    yield session
    session.close()
    engine.dispose()
    if db_path and os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture()
def free_tenant(db_session):
    t = Tenant(name="Test Tenant", plan_id="free", subscription_status="active")
    db_session.add(t)
    db_session.commit()
    db_session.refresh(t)
    return t
