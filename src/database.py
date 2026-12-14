import os
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit, urlunsplit

import certifi
import pymysql
from dotenv import load_dotenv
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    String,
    create_engine,
)
from sqlalchemy.orm import declarative_base, sessionmaker

# Load .env locally without overriding platform environment variables (e.g. Render).
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
load_dotenv(ENV_FILE, override=False)


def _build_database_config():
    """Normalize DATABASE_URL and extract PyMySQL SSL settings cleanly."""
    raw_url = os.getenv("DATABASE_URL", "").strip()
    if not raw_url:
        raise RuntimeError(
            "DATABASE_URL environment variable is missing. "
            "Set it in .env locally or in your Render environment variables."
        )

    if raw_url.startswith("mysql://"):
        raw_url = raw_url.replace("mysql://", "mysql+pymysql://", 1)

    parts = urlsplit(raw_url)
    query_params = parse_qs(parts.query)

    ssl_requested = any(
        key in query_params
        for key in ("ssl_verify_cert", "ssl_verify_identity", "ssl-mode", "ssl_ca")
    ) or any(
        host_hint in (parts.hostname or "").lower()
        for host_hint in ("tidbcloud.com", "aivencloud.com")
    )

    # Strip SSL query params that PyMySQL does not accept directly as URL kwargs.
    filtered_query = "&".join(
        f"{k}={v[0]}"
        for k, v in query_params.items()
        if k not in ("ssl_verify_cert", "ssl_verify_identity", "ssl-mode", "ssl_ca")
    )
    clean_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, filtered_query, parts.fragment)
    )

    connect_args = {"connect_timeout": 30}
    if ssl_requested:
        connect_args["ssl"] = {
            "ca": certifi.where(),
            "check_hostname": True,
        }

    return clean_url, connect_args, parts


DATABASE_URL, CONNECT_ARGS, _DB_PARTS = _build_database_config()

engine = create_engine(
    DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    pool_recycle=240,
    pool_size=5,
    max_overflow=5,
    connect_args=CONNECT_ARGS,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    email = Column(String(150), unique=True, nullable=False)
    password = Column(String(255), nullable=False)


class Song(Base):
    __tablename__ = "songs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    track_id = Column(String(100), unique=True, nullable=False)
    track_name = Column(String(255), nullable=False)
    track_artist = Column(String(255))
    genre = Column(String(100))
    subgenre = Column(String(100))
    mood = Column(String(50))
    danceability = Column(Float)
    energy = Column(Float)
    acousticness = Column(Float)
    instrumentalness = Column(Float)
    valence = Column(Float)
    tempo = Column(Float)
    popularity = Column(Integer)


class ListeningHistory(Base):
    __tablename__ = "listening_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False)
    song_id = Column(String(100), nullable=False)
    played_at = Column(DateTime, default=datetime.utcnow)
    completion_percentage = Column(Float, default=0)
    completed = Column(Boolean, default=False)
    skipped = Column(Boolean, default=False)
    liked = Column(Boolean, default=False)


class Like(Base):
    __tablename__ = "likes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False)
    song_id = Column(String(100), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


def ensure_database_exists():
    """Create the target database if it does not already exist (for initial setup)."""
    db_name = (_DB_PARTS.path or "").lstrip("/")
    if not db_name:
        return

    ssl_arg = CONNECT_ARGS.get("ssl")
    conn = pymysql.connect(
        host=_DB_PARTS.hostname,
        port=_DB_PARTS.port or 3306,
        user=unquote(_DB_PARTS.username or ""),
        password=unquote(_DB_PARTS.password or ""),
        ssl=ssl_arg,
        connect_timeout=30,
    )
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}`")
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Create missing tables safely without crashing module import."""
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
