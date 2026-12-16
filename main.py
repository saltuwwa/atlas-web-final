from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from routers import router

app=FastAPI(title="Scholarship planner")

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # FastAPI's default response can echo a submitted password in "input".
    detail = [{"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
              for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


app.include_router(router)
app.mount("/",StaticFiles(directory="static",html=True))
