from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from routers import router
from scout.api import router as scout

app=FastAPI(title="Scholarship planner")
app.include_router(router)
app.include_router(scout)
app.mount("/",StaticFiles(directory="static",html=True))
