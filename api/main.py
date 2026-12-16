from fastapi import FastAPI

from api.search_routes import router

app = FastAPI(title="Remi")
app.include_router(router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
