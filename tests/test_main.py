import os
import pytest
import asyncio
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

# Set environment variables for testing (mock key and temporary database)
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_carbon_tracker.db"
os.environ["GEMINI_API_KEY"] = "" # Empty to force fallback check

from backend.database import Base, get_db
from backend.main import app
from backend.gemini_service import GeminiService

# Configure isolated testing database
TEST_DB_FILE = "./test_carbon_tracker.db"
TEST_DATABASE_URL = f"sqlite+aiosqlite:///{TEST_DB_FILE}"

test_engine = create_async_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

# Override the database dependency in FastAPI app
async def override_get_db():
    async with TestingSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

app.dependency_overrides[get_db] = override_get_db

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for each test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest_asyncio.fixture(scope="function", autouse=True)
async def setup_database():
    """Initializes the database schema before each test and cleans up afterward."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    # Delete file if exists
    if os.path.exists(TEST_DB_FILE):
        try:
            os.remove(TEST_DB_FILE)
        except Exception:
            pass

@pytest_asyncio.fixture
async def client():
    """Fixture providing an async client to send requests to the FastAPI application."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

# --- TESTS ---

@pytest.mark.asyncio
async def test_get_stats_empty_db(client: AsyncClient):
    """Verify that calling stats when the database has zero records returns default zero structures."""
    response = await client.get("/api/stats")
    assert response.status_code == 200
    data = response.json()
    assert data["total_entries"] == 0
    assert data["total_carbon_kg"] == 0.0
    assert data["avg_carbon_kg"] == 0.0
    assert data["transportation_carbon_kg"] == 0.0
    assert data["electricity_carbon_kg"] == 0.0
    assert data["diet_carbon_kg"] == 0.0

@pytest.mark.asyncio
async def test_create_footprint_entry_happy_path(client: AsyncClient):
    """Verify standard happy-path creation calculates carbon emissions and stores it correctly."""
    payload = {
        "transportation_miles": 100.0,
        "transportation_type": "gasoline",
        "electricity_kwh": 50.0,
        "heating_source": "gas",
        "food_diet": "balanced"
    }
    response = await client.post("/api/footprint", json=payload)
    assert response.status_code == 201
    
    data = response.json()
    assert "id" in data
    assert "timestamp" in data
    assert data["transportation_miles"] == 100.0
    assert data["transportation_type"] == "gasoline"
    assert data["electricity_kwh"] == 50.0
    assert data["heating_source"] == "gas"
    assert data["food_diet"] == "balanced"
    
    # Calculate expected:
    # transport: 100 * 0.411 = 41.1
    # electricity: 50 * 0.385 = 19.25
    # heating: gas = 8.0
    # food: balanced = 6.0
    # total = 41.1 + 19.25 + 8.0 + 6.0 = 74.35
    assert data["calculated_carbon_kg"] == 74.35

@pytest.mark.asyncio
async def test_create_footprint_entry_validation_errors(client: AsyncClient):
    """Verify Pydantic triggers validation errors on negative input values."""
    # Negative miles
    payload = {
        "transportation_miles": -10.0,
        "transportation_type": "gasoline",
        "electricity_kwh": 50.0,
        "heating_source": "gas",
        "food_diet": "balanced"
    }
    response = await client.post("/api/footprint", json=payload)
    assert response.status_code == 422 # Unprocessable Entity
    
    # Negative kwh
    payload = {
        "transportation_miles": 10.0,
        "transportation_type": "gasoline",
        "electricity_kwh": -5.0,
        "heating_source": "gas",
        "food_diet": "balanced"
    }
    response = await client.post("/api/footprint", json=payload)
    assert response.status_code == 422

    # Invalid enum type
    payload = {
        "transportation_miles": 10.0,
        "transportation_type": "airplane", # Invalid enum choice
        "electricity_kwh": 50.0,
        "heating_source": "gas",
        "food_diet": "balanced"
    }
    response = await client.post("/api/footprint", json=payload)
    assert response.status_code == 422

@pytest.mark.asyncio
async def test_get_footprint_history_list(client: AsyncClient):
    """Verify retrieval of list of entries in reverse chronological order."""
    # Insert two entries
    await client.post("/api/footprint", json={
        "transportation_miles": 10.0,
        "transportation_type": "gasoline",
        "electricity_kwh": 10.0,
        "heating_source": "gas",
        "food_diet": "balanced"
    })
    await client.post("/api/footprint", json={
        "transportation_miles": 20.0,
        "transportation_type": "electric",
        "electricity_kwh": 0.0,
        "heating_source": "none",
        "food_diet": "vegan"
    })
    
    response = await client.get("/api/footprint")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    # The last posted one comes first due to sorting order (descending)
    assert data[0]["transportation_type"] == "electric"
    assert data[1]["transportation_type"] == "gasoline"

@pytest.mark.asyncio
async def test_get_stats_aggregated(client: AsyncClient):
    """Verify correct sum breakdowns are calculated for different footprint categories."""
    # Entry 1: gasoline (100 miles * 0.411 = 41.1), electricity (100 kwh * 0.385 = 38.5), gas (8.0), balanced (6.0)
    # Entry 1 total = 93.6
    await client.post("/api/footprint", json={
        "transportation_miles": 100.0,
        "transportation_type": "gasoline",
        "electricity_kwh": 100.0,
        "heating_source": "gas",
        "food_diet": "balanced"
    })
    # Entry 2: electric (50 miles * 0.08 = 4.0), electricity (0 kwh), none heating (0.0), vegan (2.5)
    # Entry 2 total = 6.5
    await client.post("/api/footprint", json={
        "transportation_miles": 50.0,
        "transportation_type": "electric",
        "electricity_kwh": 0.0,
        "heating_source": "none",
        "food_diet": "vegan"
    })
    
    response = await client.get("/api/stats")
    assert response.status_code == 200
    data = response.json()
    assert data["total_entries"] == 2
    assert data["total_carbon_kg"] == 100.1 # 93.6 + 6.5
    assert data["avg_carbon_kg"] == 50.05
    assert data["transportation_carbon_kg"] == 45.1 # 41.1 + 4.0
    assert data["electricity_carbon_kg"] == 46.5 # 38.5 (electricity) + 8.0 (heating) + 0.0
    assert data["diet_carbon_kg"] == 8.5 # 6.0 + 2.5

@pytest.mark.asyncio
async def test_insights_fallback_without_api_key(client: AsyncClient):
    """Verify fallback insights are returned when GEMINI_API_KEY environment variable is empty."""
    # Pre-populate data
    await client.post("/api/footprint", json={
        "transportation_miles": 100.0,
        "transportation_type": "gasoline",
        "electricity_kwh": 100.0,
        "heating_source": "gas",
        "food_diet": "balanced"
    })
    
    response = await client.get("/api/insights")
    assert response.status_code == 200
    data = response.json()
    assert "insights" in data
    assert len(data["insights"]) > 0
    for insight in data["insights"]:
        assert "category" in insight
        assert "title" in insight
        assert "description" in insight
        assert "priority" in insight
        assert "estimated_kg_saved" in insight

@pytest.mark.asyncio
async def test_insights_mock_timeout_error(client: AsyncClient, monkeypatch):
    """Verify grace fallback triggers correctly when Gemini API raises a Timeout or Exception."""
    import httpx
    async def mock_post(*args, **kwargs):
        raise httpx.TimeoutException("Connection timed out")
        
    # Set the key to something so it attempts the request
    os.environ["GEMINI_API_KEY"] = "dummy_key"
    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)
    
    response = await client.get("/api/insights")
    assert response.status_code == 200 # Should fall back successfully instead of failing
    data = response.json()
    assert "insights" in data
    assert len(data["insights"]) > 0
    # Clean up environment key
    os.environ["GEMINI_API_KEY"] = ""
