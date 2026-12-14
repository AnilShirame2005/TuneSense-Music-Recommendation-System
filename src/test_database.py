import sys
from pathlib import Path

from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.database import engine

try:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    print("=" * 32)
    print("MySQL connection successful!")
    print("=" * 32)
except Exception as error:
    print("=" * 32)
    print("MySQL connection failed!")
    print("=" * 32)
    print(error)
