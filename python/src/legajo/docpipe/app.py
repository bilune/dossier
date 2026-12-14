"""Document pipeline service. Only the health endpoint exists until document intake lands."""

from fastapi import FastAPI

app = FastAPI(title="legajo document pipeline")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
