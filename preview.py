"""Optional local preview with SQLite when PostgreSQL is unavailable."""
import os
from pathlib import Path
from secrets import token_hex
os.chdir(Path(__file__).resolve().parent)
os.environ["DATABASE_URL"]="sqlite:///preview.db"
os.environ["JWT_SECRET"]=token_hex(32)
from models import Base,engine
from sqlalchemy import event
@event.listens_for(engine,"connect")
def foreign_keys(connection, record):
    connection.execute("PRAGMA foreign_keys=ON")
Base.metadata.create_all(engine)
if __name__=="__main__":
    import seed
    import uvicorn
    uvicorn.run("main:app",host="127.0.0.1",port=8000)
