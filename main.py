import os

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from routers import router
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


app.include_router(router)
app.include_router(scout)
app.mount("/",StaticFiles(directory="static",html=True))
