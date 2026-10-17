from fastapi import FastAPI

app = FastAPI(title="Sales analyst")


@app.get("/health")
def health():
    return {"status": "ok"}
