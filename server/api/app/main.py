from fastapi import FastAPI
from app.routers import leads

app = FastAPI(
    title="LeadFlow API",
    version="0.1.0",
    description="Normalization, AI Fit Scoring & Lead Routing Engine",
)

app.include_router(leads.router)

@app.get("/")
async def root():
    return {"message": "Hello FastAPI"}

