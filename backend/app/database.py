from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


connect_args = (
    {"check_same_thread": False}
    if settings.resolved_database_url.startswith("sqlite")
    else {}
)

engine = create_engine(
    settings.resolved_database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from .models.user import User
    from .models.dataset import Dataset, DatasetColumn, GlossaryTerm
    from .models.conversation import Conversation, Message, QueryLog
    Base.metadata.create_all(bind=engine)