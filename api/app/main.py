from fastapi import FastAPI

app = FastAPI(title="Tailor API")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
