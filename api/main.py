from fastapi import FastAPI

from api.downloads import router as download_router
from api.gallery import router as gallery_router
from api.search_routes import router
from api.videos import router as video_router

app = FastAPI(title="Remi")
app.include_router(router)
app.include_router(gallery_router)
app.include_router(download_router)
app.include_router(video_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
