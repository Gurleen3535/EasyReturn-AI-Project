# This file initializes the SQLite database and prepares sample e-commerce order records.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import DB_PATH
from src.database import create_database, get_all_orders

if __name__ == "__main__":
    create_database()
    print("Database created at:", DB_PATH)
    print("Sample orders inserted:", len(get_all_orders()))
