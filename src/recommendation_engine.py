import threading

import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import StandardScaler
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.database import ListeningHistory, Song

FEATURES = [
    "danceability",
    "energy",
    "acousticness",
    "instrumentalness",
    "valence",
    "tempo",
]

_cache_lock = threading.Lock()
_catalog_cache = None


def clear_catalog_cache():
    """Reset the in-memory song catalog cache (useful after re-seeding)."""
    global _catalog_cache
    with _cache_lock:
        _catalog_cache = None


def _get_catalog_data(db: Session):
    """Load and scale the song catalog once and reuse it across requests."""
    global _catalog_cache
    if _catalog_cache is not None:
        return _catalog_cache

    with _cache_lock:
        if _catalog_cache is not None:
            return _catalog_cache

        songs = db.query(
            Song.track_id,
            Song.track_name,
            Song.track_artist,
            Song.genre,
            Song.subgenre,
            Song.mood,
            Song.danceability,
            Song.energy,
            Song.acousticness,
            Song.instrumentalness,
            Song.valence,
            Song.tempo,
            Song.popularity,
        ).all()

        if not songs:
            return None

        data = pd.DataFrame(
            [
                {
                    "track_id": s.track_id,
                    "track_name": s.track_name,
                    "track_artist": s.track_artist,
                    "genre": s.genre,
                    "subgenre": s.subgenre,
                    "mood": s.mood,
                    "danceability": s.danceability,
                    "energy": s.energy,
                    "acousticness": s.acousticness,
                    "instrumentalness": s.instrumentalness,
                    "valence": s.valence,
                    "tempo": s.tempo,
                    "popularity": s.popularity,
                }
                for s in songs
            ]
        )

        if data.empty:
            return None

        for feature in FEATURES:
            data[feature] = pd.to_numeric(
                data[feature], errors="coerce"
            ).fillna(0)

        data["popularity"] = pd.to_numeric(
            data["popularity"], errors="coerce"
        ).fillna(0)

        scaler = StandardScaler()
        matrix = scaler.fit_transform(data[FEATURES])

        track_to_index = {
            str(tid): idx
            for idx, tid in enumerate(data["track_id"].astype(str))
        }
        track_to_genre = {
            str(tid): genre.lower()
            for tid, genre in zip(data["track_id"], data["genre"])
            if isinstance(genre, str) and genre.strip()
        }

        _catalog_cache = (data, matrix, track_to_index, track_to_genre)
        return _catalog_cache


def recommend(
    db: Session,
    user_id: int,
    current_song_name: str,
    selected_category=None,
    selected_mood=None,
    number_of_recommendations=5,
    exclude_track_ids=None,
):
    excluded_ids = {
        str(track_id)
        for track_id in (exclude_track_ids or [])
        if track_id is not None and str(track_id).strip()
    }

    current_song = (
        db.query(Song)
        .filter(
            func.lower(func.trim(Song.track_name))
            == current_song_name.strip().lower()
        )
        .first()
    )

    if current_song is None:
        print("Song not found:", current_song_name)
        return []

    excluded_ids.add(str(current_song.track_id))

    catalog = _get_catalog_data(db)
    if catalog is None:
        return []

    base_data, matrix, track_to_index, track_to_genre = catalog

    current_index = track_to_index.get(str(current_song.track_id))
    if current_index is None:
        return []

    similarities = cosine_similarity(
        matrix[current_index].reshape(1, -1),
        matrix,
    )[0]

    data = base_data[
        [
            "track_id",
            "track_name",
            "track_artist",
            "genre",
            "subgenre",
            "mood",
            "popularity",
        ]
    ].copy()
    data["similarity"] = similarities

    # Exclude every track already played in this queue.
    data = data[~data["track_id"].astype(str).isin(excluded_ids)].copy()
    if data.empty:
        return []

    history = (
        db.query(ListeningHistory)
        .filter(ListeningHistory.user_id == user_id)
        .all()
    )

    listened_ids = {str(h.song_id) for h in history}

    data["history_score"] = data["track_id"].apply(
        lambda track_id: -0.20 if str(track_id) in listened_ids else 0.05
    )

    preferred_genres = {
        track_to_genre[str(item.song_id)]
        for item in history
        if str(item.song_id) in track_to_genre
    }

    data["genre_score"] = data["genre"].apply(
        lambda value: 0.20
        if isinstance(value, str) and value.lower() in preferred_genres
        else 0.0
    )

    if selected_category:
        category = selected_category.lower()
        matches = (
            data["genre"].fillna("").str.lower().str.contains(category, regex=False)
            | data["subgenre"].fillna("").str.lower().str.contains(category, regex=False)
        )
        data["category_score"] = np.where(matches, 0.30, -0.10)
    else:
        data["category_score"] = 0.0

    if selected_mood:
        mood = selected_mood.lower()
        matches = data["mood"].fillna("").str.lower().str.contains(mood, regex=False)
        data["mood_score"] = np.where(matches, 0.30, -0.05)
    else:
        data["mood_score"] = 0.0

    max_popularity = max(float(data["popularity"].max()), 1.0)
    data["popularity_score"] = (data["popularity"] / max_popularity) * 0.10

    data["final_score"] = (
        data["similarity"] * 0.55
        + data["genre_score"] * 0.15
        + data["mood_score"] * 0.10
        + data["category_score"] * 0.10
        + data["history_score"] * 0.05
        + data["popularity_score"] * 0.05
    )

    result = (
        data.sort_values("final_score", ascending=False)
        .head(number_of_recommendations)[
            [
                "track_id",
                "track_name",
                "track_artist",
                "genre",
                "subgenre",
                "mood",
                "similarity",
                "final_score",
            ]
        ]
        .copy()
    )

    result = result.astype(object).where(pd.notna(result), None)
    return result.to_dict(orient="records")
