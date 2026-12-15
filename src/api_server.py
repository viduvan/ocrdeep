"""FastAPI application entry point: `uvicorn src.api_server:app`."""
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from src.logging_setup import setup_logging

setup_logging()

from src.api.routes import bol, cccd, dkkd, invoice, system, trade  # noqa: E402
from src.api.uploads import TEMP_ROOT  # noqa: E402

app = FastAPI(
    title="Local Vision OCR API",
    description="FastAPI wrapper for local Vision OCR",
    version="1.0.0",
)
for module in (system, invoice, cccd, bol, dkkd, trade):
    app.include_router(module.router)


@app.on_event("startup")
def on_startup() -> None:
    TEMP_ROOT.mkdir(exist_ok=True)


def custom_openapi():
    if not app.openapi_schema:
        app.openapi_schema = get_openapi(
            title="Local Vision OCR API",
            version="1.0.0",
            description="FastAPI wrapper for local Vision OCR engine",
            routes=app.routes,
        )
    return app.openapi_schema


app.openapi = custom_openapi


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("src.api_server:app", host="0.0.0.0", port=8000, reload=False)
