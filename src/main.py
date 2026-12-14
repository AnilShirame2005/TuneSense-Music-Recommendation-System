import os
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from src.database import Like, ListeningHistory, Song, get_db, init_db
from src.recommendation_engine import recommend
from src.youtube_service import find_youtube_video


def _safe_init_db():
    try:
        init_db()
    except Exception as exc:
        print("WARNING: Database initialization deferred:", repr(exc), flush=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    threading.Thread(target=_safe_init_db, daemon=True).start()
    yield


app = FastAPI(
    title="TuneSense AI Music Recommendation System",
    version="1.0",
    lifespan=lifespan,
)


def _get_allowed_origins():
    origins = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://tune-sense-music-recommendation-sys-five.vercel.app",
    ]
    extra = os.getenv("FRONTEND_ORIGINS", "")
    for item in extra.split(","):
        origin = item.strip().rstrip("/")
        if origin and origin not in origins:
            origins.append(origin)
    return origins


app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_origin_regex=r"https://tune-sense-music-recommendation-.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TrackAction(BaseModel):
    user_id: int
    track_id: str


def song_to_dict(song):
    return {
        "track_id": song.track_id,
        "track_name": song.track_name,
        "track_artist": song.track_artist,
        "genre": song.genre,
        "subgenre": song.subgenre,
        "mood": song.mood,
        "popularity": song.popularity,
    }


def find_song(db: Session, name: str):
    return (
        db.query(Song)
        .filter(func.lower(func.trim(Song.track_name)) == name.strip().lower())
        .first()
    )


def get_youtube_video(song_name: str, artist: str = ""):
    """Find a playable YouTube video and log the actual error without exposing keys."""
    try:
        return find_youtube_video(song_name, artist or "")
    except Exception as exc:
        print("YOUTUBE ERROR:", repr(exc), flush=True)
        raise HTTPException(
            status_code=502,
            detail="YouTube search failed. Check API key and quota.",
        ) from exc


@app.get("/")
def home():
    return {
        "message": "TuneSense API is running!",
        "status": "success",
    }


@app.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Database unavailable: {type(exc).__name__}",
        ) from exc


@app.get("/songs")
def get_songs(
    limit: int = 100,
    offset: int = 0,
    category: str | None = None,
    mood: str | None = None,
    db: Session = Depends(get_db),
):
    safe_limit = max(1, min(limit, 200))
    safe_offset = max(0, offset)

    query = db.query(Song)
    if category and category.strip():
        cat = f"%{category.strip().lower()}%"
        query = query.filter(
            func.lower(func.coalesce(Song.genre, "")).like(cat)
            | func.lower(func.coalesce(Song.subgenre, "")).like(cat)
        )
    if mood and mood.strip():
        m = f"%{mood.strip().lower()}%"
        query = query.filter(func.lower(func.coalesce(Song.mood, "")).like(m))

    songs = (
        query.order_by(Song.popularity.desc(), Song.id.asc())
        .offset(safe_offset)
        .limit(safe_limit)
        .all()
    )
    return [song_to_dict(song) for song in songs]


@app.get("/search")
def search_songs(
    query: str,
    category: str | None = None,
    mood: str | None = None,
    db: Session = Depends(get_db),
):
    q = query.strip().lower()
    if not q:
        return []

    pattern = f"%{q}%"
    db_query = db.query(Song).filter(
        func.lower(Song.track_name).like(pattern)
        | func.lower(func.coalesce(Song.track_artist, "")).like(pattern)
    )
    if category and category.strip():
        cat = f"%{category.strip().lower()}%"
        db_query = db_query.filter(
            func.lower(func.coalesce(Song.genre, "")).like(cat)
            | func.lower(func.coalesce(Song.subgenre, "")).like(cat)
        )
    if mood and mood.strip():
        m = f"%{mood.strip().lower()}%"
        db_query = db_query.filter(func.lower(func.coalesce(Song.mood, "")).like(m))

    songs = db_query.limit(50).all()
    return [song_to_dict(song) for song in songs]


@app.post("/history")
def save_history(
    action: TrackAction,
    db: Session = Depends(get_db),
):
    history = ListeningHistory(
        user_id=action.user_id,
        song_id=action.track_id,
        completion_percentage=0,
        completed=False,
        skipped=False,
        liked=False,
    )

    db.add(history)
    db.commit()
    db.refresh(history)

    return {
        "message": "Listening history saved",
        "history_id": history.id,
    }


@app.get("/history/{user_id}")
def get_history(
    user_id: int,
    db: Session = Depends(get_db),
):
    history = (
        db.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user_id)
        .order_by(ListeningHistory.played_at.desc())
        .limit(50)
        .all()
    )

    song_ids = {item.song_id for item in history}
    song_map = {}
    if song_ids:
        songs = db.query(Song).filter(Song.track_id.in_(song_ids)).all()
        song_map = {s.track_id: s for s in songs}

    return [
        {
            "song_id": item.song_id,
            "track_name": song_map[item.song_id].track_name
            if item.song_id in song_map
            else None,
            "track_artist": song_map[item.song_id].track_artist
            if item.song_id in song_map
            else None,
            "genre": song_map[item.song_id].genre
            if item.song_id in song_map
            else None,
            "mood": song_map[item.song_id].mood
            if item.song_id in song_map
            else None,
            "played_at": item.played_at,
            "completion_percentage": item.completion_percentage,
            "completed": item.completed,
            "skipped": item.skipped,
            "liked": item.liked,
        }
        for item in history
    ]


@app.post("/like")
def like_song(
    action: TrackAction,
    db: Session = Depends(get_db),
):
    existing = (
        db.query(Like)
        .filter(
            Like.user_id == action.user_id,
            Like.song_id == action.track_id,
        )
        .first()
    )

    if existing:
        return {"message": "Song already liked"}

    new_like = Like(
        user_id=action.user_id,
        song_id=action.track_id,
    )

    db.add(new_like)
    db.commit()

    return {"message": "Song liked successfully"}


@app.get("/likes/{user_id}")
def get_likes(
    user_id: int,
    db: Session = Depends(get_db),
):
    likes = (
        db.query(Like)
        .filter(Like.user_id == user_id)
        .order_by(Like.created_at.desc())
        .limit(100)
        .all()
    )

    song_ids = {item.song_id for item in likes}
    song_map = {}
    if song_ids:
        songs = db.query(Song).filter(Song.track_id.in_(song_ids)).all()
        song_map = {s.track_id: s for s in songs}

    return [
        {
            "song_id": item.song_id,
            "track_id": item.song_id,
            "track_name": song_map[item.song_id].track_name
            if item.song_id in song_map
            else None,
            "track_artist": song_map[item.song_id].track_artist
            if item.song_id in song_map
            else None,
            "genre": song_map[item.song_id].genre
            if item.song_id in song_map
            else None,
            "mood": song_map[item.song_id].mood
            if item.song_id in song_map
            else None,
            "created_at": item.created_at,
        }
        for item in likes
    ]


@app.get("/play-song")
def play_song(
    current_song: str,
    db: Session = Depends(get_db),
):
    song = find_song(db, current_song)

    if not song:
        raise HTTPException(
            status_code=404,
            detail="Song not found in the database",
        )

    video = get_youtube_video(
        song.track_name,
        song.track_artist or "",
    )

    if not video:
        raise HTTPException(
            status_code=404,
            detail="No playable YouTube video found",
        )

    return {
        "song": song_to_dict(song),
        "video": video,
    }


@app.get("/recommendations")
def get_recommendations(
    user_id: int,
    current_song: str,
    category: str | None = None,
    mood: str | None = None,
    db: Session = Depends(get_db),
):
    results = recommend(
        db=db,
        user_id=user_id,
        current_song_name=current_song,
        selected_category=category,
        selected_mood=mood,
        number_of_recommendations=1,
    )

    if not results:
        raise HTTPException(
            status_code=404,
            detail="No different recommendation found",
        )

    return results[:1]


@app.get("/next-song")
def get_next_song(
    user_id: int,
    current_song: str,
    exclude_track_id: str | None = None,
    category: str | None = None,
    mood: str | None = None,
    db: Session = Depends(get_db),
):
    results = recommend(
        db=db,
        user_id=user_id,
        current_song_name=current_song,
        selected_category=category,
        selected_mood=mood,
        number_of_recommendations=10,
    )

    candidates = [
        item
        for item in results
        if str(item.get("track_id")) != str(exclude_track_id)
    ]

    if not candidates:
        raise HTTPException(
            status_code=404,
            detail="No different next song found",
        )

    for song in candidates[:3]:
        video = get_youtube_video(
            song.get("track_name", ""),
            song.get("track_artist", ""),
        )
        if video:
            return {
                "song": song,
                "video": video,
            }

    raise HTTPException(
        status_code=404,
        detail="No playable video found for the next song",
    )
