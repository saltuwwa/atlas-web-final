from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from api.auth import router as auth
from api.planner import router as planner
from api.google import router as google
from scout.api import router as scout

app=FastAPI(title="Scholarship planner")
app.include_router(auth)
app.include_router(planner)
app.include_router(scout)
app.include_router(google)
app.mount("/",StaticFiles(directory=Path(__file__).resolve().parent/"web",html=True))
