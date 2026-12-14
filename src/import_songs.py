import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.database import SessionLocal, Song, ensure_database_exists, init_db


def get_mood(row):
    energy = row["energy"]
    valence = row["valence"]

    if energy >= 0.70 and valence >= 0.60:
        return "Energetic"
    elif energy >= 0.70 and valence < 0.60:
        return "Intense"
    elif energy < 0.50 and valence >= 0.60:
        return "Happy"
    elif energy < 0.50 and valence < 0.40:
        return "Sad"
    elif energy < 0.50:
        return "Relaxing"
    else:
        return "Balanced"


def main():
    csv_file = PROJECT_ROOT / "data" / "cleaned_songs.csv"
    df = pd.read_csv(csv_file)
    print("CSV loaded! Songs found:", len(df))

    df["mood"] = df.apply(get_mood, axis=1)

    ensure_database_exists()
    init_db()

    db = SessionLocal()
    try:
        existing_ids = {row[0] for row in db.query(Song.track_id).all()}
        print("Existing songs in database:", len(existing_ids))

        songs = []
        for _, row in df.iterrows():
            track_id = str(row["track_id"])
            if track_id in existing_ids:
                continue
            existing_ids.add(track_id)
            songs.append(
                Song(
                    track_id=track_id,
                    track_name=str(row["track_name"]),
                    track_artist=str(row["track_artist"]),
                    genre=str(row["playlist_genre"]),
                    subgenre=str(row["playlist_subgenre"]),
                    mood=str(row["mood"]),
                    danceability=float(row["danceability"]),
                    energy=float(row["energy"]),
                    acousticness=float(row["acousticness"]),
                    instrumentalness=float(row["instrumentalness"]),
                    valence=float(row["valence"]),
                    tempo=float(row["tempo"]),
                    popularity=int(row["track_popularity"]),
                )
            )

        batch_size = 2000
        total = len(songs)
        print("New songs to import:", total)

        for start in range(0, total, batch_size):
            batch = songs[start : start + batch_size]
            db.bulk_save_objects(batch)
            db.commit()
            print(f"Imported {min(start + batch_size, total)} / {total} songs")

        print("=" * 60)
        print("ALL SONGS IMPORTED SUCCESSFULLY!")
        print("=" * 60)
    finally:
        db.close()


if __name__ == "__main__":
    main()
