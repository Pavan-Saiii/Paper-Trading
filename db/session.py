from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from core.config import DATABASE_URL

engine = create_engine(DATABASE_URL)


def get_db():
    with Session(engine) as session:
        yield session