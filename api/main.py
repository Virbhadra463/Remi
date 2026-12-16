from fastapi import FastAPI

app = FastAPI(title="Remi")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
