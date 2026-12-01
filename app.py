"""
FastAPI application for Kubernetes DevOps Platform.
Demonstrates health checks, database connectivity, and observability patterns.
"""

import os
import logging
import time
from pathlib import Path
from typing import Optional
from datetime import datetime

from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, Column, Integer, String, DateTime, event, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool, QueuePool
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from pydantic import BaseModel
# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def normalize_database_url(url: str) -> str:
    for scheme in ("postgres://", "postgresql://"):
        if url.startswith(scheme):
            return "postgresql+psycopg://" + url[len(scheme):]
    return url

# Environment variables
DATABASE_URL = normalize_database_url(os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://user:password@localhost:5432/k8sdevops"
))
APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

# Create FastAPI app
app = FastAPI(title="K8s DevOps Platform API", version=APP_VERSION)
STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Database setup
engine = create_engine(
    DATABASE_URL,
    poolclass=QueuePool if "localhost" not in DATABASE_URL else NullPool,
    echo=False,
    pool_pre_ping=True,  # Verify connections before using them
    pool_recycle=3600,   # Recycle connections after 1 hour
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Prometheus metrics
REQUEST_COUNT = Counter(
    "app_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)
REQUEST_DURATION = Histogram(
    "app_request_duration_seconds",
    "HTTP request duration",
    ["method", "endpoint"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
)
DATABASE_CONNECTIONS = Gauge(
    "app_database_connections_active",
    "Active database connections"
)
API_ERRORS = Counter(
    "app_errors_total",
    "Total API errors",
    ["error_type"]
)

# Database models
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    email = Column(String, unique=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

# Pydantic models
class UserBase(BaseModel):
    name: str
    email: str

class UserCreate(UserBase):
    pass

class UserResponse(UserBase):
    id: int
    created_at: datetime
    
    class Config:
        from_attributes = True

class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    database: str
    timestamp: datetime

class DatabaseCheckResponse(BaseModel):
    connected: bool
    response_time_ms: float
    version: Optional[str] = None

# Database dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Health check endpoints
@app.get("/", response_class=FileResponse, include_in_schema=False)
async def home():
    return FileResponse(STATIC_DIR / "index.html")

@app.get("/health/live", response_model=HealthResponse)
async def liveness_probe():
    """
    Liveness probe: indicates if the application is running.
    Kubernetes will restart the pod if this fails.
    
    Should NOT depend on external services like the database.
    It should only verify that the application process itself is functioning.
    """
    return HealthResponse(
        status="alive",
        version=APP_VERSION,
        environment=ENVIRONMENT,
        database="unknown",  # Don't check DB in liveness probe
        timestamp=datetime.utcnow()
    )

@app.get("/health/ready", response_model=HealthResponse)
async def readiness_probe(db: Session = Depends(get_db)):
    """
    Readiness probe: indicates if the application is ready to serve traffic.
    Kubernetes will remove the pod from the load balancer if this fails.
    
    This checks external dependencies like the database.
    If this fails, Kubernetes removes traffic but does NOT restart the pod.
    """
    try:
        # Verify database connectivity and schema
        db.execute(text("SELECT 1"))
        if not inspect(db.get_bind()).has_table("users"):
            logger.warning("Users table not found - database not initialized")
            raise Exception("Users table not found")
        db_status = "ready"
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        API_ERRORS.labels(error_type="readiness_check").inc()
        raise HTTPException(status_code=503, detail="Application not ready - dependency check failed")
    
    return HealthResponse(
        status="ready",
        version=APP_VERSION,
        environment=ENVIRONMENT,
        database=db_status,
        timestamp=datetime.utcnow()
    )

@app.get("/info")
async def info():
    """Return application information."""
    return {
        "name": "K8s DevOps Platform API",
        "version": APP_VERSION,
        "environment": ENVIRONMENT,
    }

# User endpoints with metrics
@app.post("/users", response_model=UserResponse)
async def create_user(user: UserCreate, db: Session = Depends(get_db)):
    """Create a new user."""
    start_time = time.time()
    try:
        db_user = User(name=user.name, email=user.email)
        db.add(db_user)
        db.commit()
        db.refresh(db_user)
        
        REQUEST_COUNT.labels(method="POST", endpoint="/users", status=201).inc()
        REQUEST_DURATION.labels(method="POST", endpoint="/users").observe(time.time() - start_time)
        
        return db_user
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating user: {e}")
        API_ERRORS.labels(error_type="user_creation").inc()
        REQUEST_COUNT.labels(method="POST", endpoint="/users", status=500).inc()
        raise HTTPException(status_code=500, detail="Failed to create user")

@app.get("/users", response_model=list[UserResponse])
async def list_users(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    """List all users with pagination."""
    start_time = time.time()
    try:
        users = db.query(User).offset(skip).limit(limit).all()
        REQUEST_COUNT.labels(method="GET", endpoint="/users", status=200).inc()
        REQUEST_DURATION.labels(method="GET", endpoint="/users").observe(time.time() - start_time)
        return users
    except Exception as e:
        logger.error(f"Error listing users: {e}")
        API_ERRORS.labels(error_type="user_list").inc()
        REQUEST_COUNT.labels(method="GET", endpoint="/users", status=500).inc()
        raise HTTPException(status_code=500, detail="Failed to list users")

@app.get("/users/{user_id}", response_model=UserResponse)
async def get_user(user_id: int, db: Session = Depends(get_db)):
    """Get a specific user."""
    start_time = time.time()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            REQUEST_COUNT.labels(method="GET", endpoint="/users/{user_id}", status=404).inc()
            raise HTTPException(status_code=404, detail="User not found")
        
        REQUEST_COUNT.labels(method="GET", endpoint="/users/{user_id}", status=200).inc()
        REQUEST_DURATION.labels(method="GET", endpoint="/users/{user_id}").observe(time.time() - start_time)
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user: {e}")
        API_ERRORS.labels(error_type="user_get").inc()
        REQUEST_COUNT.labels(method="GET", endpoint="/users/{user_id}", status=500).inc()
        raise HTTPException(status_code=500, detail="Failed to get user")

@app.get("/database/check", response_model=DatabaseCheckResponse)
async def check_database(db: Session = Depends(get_db)):
    """Check database connectivity and version."""
    start_time = time.time()
    try:
        version_query = "SELECT sqlite_version()" if db.get_bind().dialect.name == "sqlite" else "SELECT version()"
        version = db.execute(text(version_query)).scalar_one()
        response_time = (time.time() - start_time) * 1000
        
        REQUEST_COUNT.labels(method="GET", endpoint="/database/check", status=200).inc()
        
        return DatabaseCheckResponse(
            connected=True,
            response_time_ms=response_time,
            version=version
        )
    except SQLAlchemyError as e:
        logger.error(f"Database connection failed: {e}")
        API_ERRORS.labels(error_type="database_check").inc()
        REQUEST_COUNT.labels(method="GET", endpoint="/database/check", status=503).inc()
        raise HTTPException(status_code=503, detail="Database unreachable")
    except Exception as e:
        logger.error(f"Database check error: {e}")
        API_ERRORS.labels(error_type="database_check").inc()
        REQUEST_COUNT.labels(method="GET", endpoint="/database/check", status=500).inc()
        raise HTTPException(status_code=500, detail="Database check failed")

# Metrics endpoint
@app.get("/metrics")
async def metrics():
    """
    Prometheus metrics endpoint.
    Returns metrics in Prometheus exposition format.
    """
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )

@app.get("/metrics-json")
async def metrics_json():
    """Return metrics in JSON format for debugging."""
    return JSONResponse(
        content={
            "message": "Use /metrics for Prometheus exposition format",
            "available_metrics": [
                "app_requests_total",
                "app_request_duration_seconds",
                "app_database_connections_active",
                "app_errors_total"
            ]
        }
    )

# Startup and shutdown events
@app.on_event("startup")
async def startup_event():
    """Initialize database on startup."""
    logger.info(f"Starting K8s DevOps Platform API v{APP_VERSION}")
    logger.info(f"Environment: {ENVIRONMENT}")
    logger.info(f"Database URL: {DATABASE_URL.split('@')[1] if '@' in DATABASE_URL else 'local'}")
    
    # Create tables
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables initialized")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")

@app.on_event("shutdown")
async def shutdown_event():
    """Clean up on shutdown."""
    logger.info("Shutting down K8s DevOps Platform API")
    engine.dispose()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
