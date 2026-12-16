from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from routers import router
from scout.api import router as scout
from gcal import router as google

app=FastAPI(title="Scholarship planner")
app.include_router(router)
app.include_router(scout)
app.include_router(google)
app.mount("/",StaticFiles(directory="static",html=True))
