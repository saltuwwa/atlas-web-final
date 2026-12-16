import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from api.auth import router as auth
from api.planner import router as planner
from api.google import router as google
from scout.api import router as scout

app=FastAPI(title="Scholarship planner")


@app.middleware("http")
async def vercel_oidc(request: Request, call_next):
    # On Vercel, functions receive a short-lived OIDC token per request. The LLM gateway
    # transport reads it from the environment, so keep the latest one there.
    token = request.headers.get("x-vercel-oidc-token")
    if token and os.getenv("VERCEL"):
        os.environ["VERCEL_OIDC_TOKEN"] = token
    return await call_next(request)


app.include_router(auth)
app.include_router(planner)
app.include_router(scout)
app.include_router(google)
app.mount("/",StaticFiles(directory=Path(__file__).resolve().parent/"web",html=True))
