import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.database import SessionLocal, Song, ensure_database_exists, init_db


def main():
    hindi_file = PROJECT_ROOT / "data" / "Hindi_songs.csv"
    marathi_file = PROJECT_ROOT / "data" / "Marathi_songs.csv"

    hindi = pd.read_csv(hindi_file)
    marathi = pd.read_csv(marathi_file)

    hindi.columns = hindi.columns.str.strip().str.lower()
    marathi.columns = marathi.columns.str.strip().str.lower()

    songs_data = pd.concat([hindi, marathi], ignore_index=True)

    print("Hindi songs:", len(hindi))
    print("Marathi songs:", len(marathi))
    print("Total new songs:", len(songs_data))

    ensure_database_exists()
    init_db()

    db = SessionLocal()
    try:
        existing_songs = db.query(
            Song.track_id, Song.track_name, Song.track_artist
        ).all()
        existing_ids = {str(song.track_id) for song in existing_songs}
        existing_pairs = {
            (str(song.track_name).strip(), str(song.track_artist).strip())
            for song in existing_songs
        }

        print("Existing songs in database:", len(existing_pairs))

        added = 0
        skipped = 0
        batch = []

        for index, row in songs_data.iterrows():
            song_name = str(row["song_name"]).strip()
            singer = str(row["singer"]).strip()
            language = str(row["language"]).strip()

            pair = (song_name, singer)
            track_id = f"IND_{index + 1}"

            if pair in existing_pairs or track_id in existing_ids:
                skipped += 1
                continue

            new_song = Song(
                track_id=track_id,
                track_name=song_name,
                track_artist=singer,
                genre=language,
                subgenre=None,
                mood=None,
                danceability=float(row["danceability"])
                if pd.notna(row["danceability"])
                else 0.0,
                energy=float(row["energy"]) if pd.notna(row["energy"]) else 0.0,
                acousticness=float(row["acousticness"])
                if pd.notna(row["acousticness"])
                else 0.0,
                instrumentalness=0.0,
                valence=float(row["valence"]) if pd.notna(row["valence"]) else 0.0,
                tempo=float(row["tempo"]) if pd.notna(row["tempo"]) else 0.0,
                popularity=0,
            )

            batch.append(new_song)
            existing_pairs.add(pair)
            existing_ids.add(track_id)
            added += 1

            if len(batch) >= 1000:
                db.bulk_save_objects(batch)
                db.commit()
                batch.clear()
                print(f"Saved {added} new songs...")

        if batch:
            db.bulk_save_objects(batch)
            db.commit()

        print("=" * 32)
        print("IMPORT COMPLETED")
        print("=" * 32)
        print("Songs added:", added)
        print("Songs skipped:", skipped)
        print("Total processed:", len(songs_data))
    finally:
        db.close()


if __name__ == "__main__":
    main()
