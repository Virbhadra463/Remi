from fastapi import FastAPI

from api.gallery import router as gallery_router
from api.search_routes import router

app = FastAPI(title="Remi")
app.include_router(router)
app.include_router(gallery_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
