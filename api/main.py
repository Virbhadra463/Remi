from fastapi import FastAPI

app = FastAPI(title="Trip Photo Finder")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
