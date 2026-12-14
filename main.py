from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from routers import router

app=FastAPI(title="Scholarship planner")
app.include_router(router)
app.mount("/",StaticFiles(directory="static",html=True))
