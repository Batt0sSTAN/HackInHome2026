from fastapi import FastAPI

app = FastAPI(
    title = "Material Reservation API",
    version = "1.0.0"
)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "message": "Backend is running"
    }