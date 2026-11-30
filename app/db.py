"""SQLAlchemy Engine un sesiju rūpnīca (PPA 2.2. "SQLAlchemy piekļuves konvencijas").

- viens Engine ar savienojumu pūlu katram Gunicorn procesam;
- lasīšanai:      with Sesija() as s: ...
- izmaiņām:       with Sesija.begin() as s: ...   (COMMIT bloka beigās, ROLLBACK izņēmuma gadījumā)
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config.config import Config

engine = create_engine(
    Config.db_url(),
    pool_size=10,
    max_overflow=10,
    pool_pre_ping=True,   # pārbauda savienojumu pirms izmantošanas
    pool_recycle=3600,    # MySQL wait_timeout aizsardzība
    future=True,
)

Sesija = sessionmaker(bind=engine, expire_on_commit=False)
