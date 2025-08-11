from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes import auth_router, services_router, metrics_router, batch_router
from src.core.config import settings

app = FastAPI(
    title="Neonomaly API",
    description="API for anomaly detection in server metrics",
    version="0.1.0",
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace with specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth_router, prefix="/api")
app.include_router(services_router, prefix="/api")
app.include_router(metrics_router, prefix="/api")
app.include_router(batch_router, prefix="/api")

@app.get("/")
async def root():
    return {"message": "Welcome to Neonomaly API"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}