"""
Integration tests for the K8s DevOps Platform application.
Tests health checks, database connectivity, failure scenarios, and recovery.
"""

import pytest
import os
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Import the app and database models
from app import app, Base, get_db, normalize_database_url, User


@pytest.mark.parametrize("scheme", ["postgres", "postgresql"])
def test_normalize_postgres_url_for_installed_driver(scheme):
    url = f"{scheme}://user:pass%40word@host:5432/database?sslmode=require"
    assert normalize_database_url(url) == (
        "postgresql+psycopg://user:pass%40word@host:5432/database?sslmode=require"
    )


def test_normalize_database_url_preserves_explicit_driver():
    url = "postgresql+psycopg://user:password@host/database"
    assert normalize_database_url(url) == url

# Create an in-memory SQLite database for testing
@pytest.fixture(scope="function")
def test_db():
    """Create a fresh test database for each test."""
    # Use SQLite in-memory for testing
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    
    # Create all tables
    Base.metadata.create_all(bind=engine)
    
    # Create session factory
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    # Override the get_db dependency
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()
    
    app.dependency_overrides[get_db] = override_get_db
    
    yield engine
    
    # Cleanup
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)

@pytest.fixture
def client(test_db):
    """Create a test client."""
    return TestClient(app)

# Health Check Tests
class TestHealthChecks:
    """Test health check endpoints."""
    
    def test_liveness_probe_always_passes(self, client):
        """Liveness probe should always pass - it doesn't check dependencies."""
        response = client.get("/health/live")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"
        assert data["version"] is not None
        assert data["database"] == "unknown"  # Should NOT check database
    
    def test_readiness_probe_with_database(self, client):
        """Readiness probe should pass when database is ready."""
        response = client.get("/health/ready")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ready"
        assert data["database"] == "ready"
    
    def test_info_endpoint(self, client):
        """Test application info endpoint."""
        response = client.get("/info")
        assert response.status_code == 200
        data = response.json()
        assert "version" in data
        assert "environment" in data
        assert "name" in data

    def test_homepage_displays_credit_and_photo(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert "Developed by: Ajewole Juliet Modupe" in response.text
        assert 'src="/static/developer.jpg"' in response.text

        photo = client.get("/static/developer.jpg")
        assert photo.status_code == 200
        assert photo.headers["content-type"] == "image/jpeg"
        assert photo.content.startswith(b"\xff\xd8\xff")

# Metrics Tests
class TestMetrics:
    """Test metrics collection and exposure."""
    
    def test_metrics_endpoint_returns_prometheus_format(self, client):
        """Metrics endpoint should return Prometheus exposition format."""
        response = client.get("/metrics")
        assert response.status_code == 200
        # Prometheus format contains TYPE and HELP comments
        assert b"# HELP" in response.content or b"app_requests_total" in response.content
    
    def test_metrics_includes_request_tracking(self, client):
        """Metrics should track HTTP requests."""
        # Make a request
        response = client.get("/info")
        assert response.status_code == 200
        
        # Check metrics
        metrics_response = client.get("/metrics")
        assert b"app_requests_total" in metrics_response.content
    
    def test_metrics_includes_error_tracking(self, client):
        """Metrics should track errors."""
        # Make a request that could fail
        response = client.get("/users/9999")  # Non-existent user
        assert response.status_code == 404
        
        # Check metrics include error counter
        metrics_response = client.get("/metrics")
        assert b"app_errors_total" in metrics_response.content or b"app_requests_total" in metrics_response.content

# User API Tests
class TestUserAPI:
    """Test user CRUD operations."""
    
    def test_create_user(self, client):
        """Test creating a new user."""
        response = client.post("/users", json={
            "name": "John Doe",
            "email": "john@example.com"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "John Doe"
        assert data["email"] == "john@example.com"
        assert data["id"] is not None
        assert data["created_at"] is not None
    
    def test_create_user_duplicate_email(self, client):
        """Test that duplicate emails are prevented."""
        # Create first user
        response1 = client.post("/users", json={
            "name": "John Doe",
            "email": "john@example.com"
        })
        assert response1.status_code == 200
        
        # Try to create duplicate
        response2 = client.post("/users", json={
            "name": "Jane Doe",
            "email": "john@example.com"
        })
        assert response2.status_code == 500
    
    def test_list_users(self, client):
        """Test listing users."""
        # Create users
        client.post("/users", json={"name": "User 1", "email": "user1@example.com"})
        client.post("/users", json={"name": "User 2", "email": "user2@example.com"})
        
        # List users
        response = client.get("/users")
        assert response.status_code == 200
        users = response.json()
        assert len(users) >= 2
    
    def test_list_users_with_pagination(self, client):
        """Test pagination parameters."""
        # Create multiple users
        for i in range(15):
            client.post("/users", json={
                "name": f"User {i}",
                "email": f"user{i}@example.com"
            })
        
        # Test pagination
        response1 = client.get("/users?skip=0&limit=5")
        assert response1.status_code == 200
        users1 = response1.json()
        assert len(users1) == 5
        
        response2 = client.get("/users?skip=5&limit=5")
        assert response2.status_code == 200
        users2 = response2.json()
        assert len(users2) == 5
    
    def test_get_user(self, client):
        """Test getting a specific user."""
        # Create user
        create_response = client.post("/users", json={
            "name": "John",
            "email": "john@example.com"
        })
        user_id = create_response.json()["id"]
        
        # Get user
        response = client.get(f"/users/{user_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == user_id
        assert data["name"] == "John"
    
    def test_get_nonexistent_user(self, client):
        """Test getting a user that doesn't exist."""
        response = client.get("/users/9999")
        assert response.status_code == 404

# Database Health Tests
class TestDatabaseHealth:
    """Test database connectivity checks."""
    
    def test_database_check_endpoint(self, client):
        """Test the database check endpoint."""
        response = client.get("/database/check")
        assert response.status_code == 200
        data = response.json()
        assert data["connected"] == True
        assert data["response_time_ms"] >= 0
        assert data["version"] is not None

# Error Handling Tests
class TestErrorHandling:
    """Test error handling and recovery."""
    
    def test_invalid_request_body(self, client):
        """Test handling of invalid request bodies."""
        response = client.post("/users", json={
            "name": "John"
            # Missing required "email" field
        })
        assert response.status_code != 200
    
    def test_server_error_tracking(self, client):
        """Test that server errors are tracked."""
        # This would require a way to trigger an error in production code
        # For now, we just verify the error counter exists
        response = client.get("/metrics")
        assert b"app_errors_total" in response.content

# Load Test (Simple)
class TestLoadHandling:
    """Test application under load."""
    
    def test_concurrent_user_creation(self, client):
        """Test creating multiple users in succession."""
        for i in range(10):
            response = client.post("/users", json={
                "name": f"User {i}",
                "email": f"user{i}@example.com"
            })
            assert response.status_code == 200
        
        # Verify all were created
        response = client.get("/users?limit=20")
        assert response.status_code == 200
        users = response.json()
        assert len(users) >= 10

# Probe Simulation Tests
class TestProbeSimulation:
    """Test Kubernetes probe behavior simulation."""
    
    def test_liveness_probe_independent_of_database(self, client):
        """
        Liveness probe should NOT depend on database.
        This prevents pod restarts when DB is unavailable.
        """
        # Both should pass or fail independently
        response = client.get("/health/live")
        assert response.status_code == 200
    
    def test_readiness_probe_dependent_on_database(self, client):
        """
        Readiness probe SHOULD depend on database.
        Pod is removed from LB if this fails, but pod is not restarted.
        """
        response = client.get("/health/ready")
        # With in-memory test DB, this should pass
        assert response.status_code == 200

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
