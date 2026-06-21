import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import List

from backend.database import engine, Base, get_db
from backend.models import FootprintEntry
from backend.schemas import FootprintEntryCreate, FootprintEntryResponse, SummaryStats, TransportationType, HeatingSource, FoodDiet
from backend.calculator import calculate_footprint, EMISSION_FACTORS
from backend.gemini_service import GeminiService

# Database initialization during startup via lifespan
@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        # Create database tables if they do not exist
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Cleanup connection pools on shutdown
    await engine.dispose()

app = FastAPI(
    title="Personal Carbon Footprint Tracker & Insights Engine",
    description="Track and reduce your personal greenhouse gas footprint with AI recommendation insights.",
    version="1.0.0",
    lifespan=lifespan
)

# API Endpoint: Create a footprint entry
@app.post("/api/footprint", response_model=FootprintEntryResponse, status_code=status.HTTP_201_CREATED)
async def create_entry(entry_in: FootprintEntryCreate, db: AsyncSession = Depends(get_db)):
    try:
        # Calculate carbon footprint
        carbon_kg = calculate_footprint(entry_in)
        
        # Save to database
        db_entry = FootprintEntry(
            transportation_miles=entry_in.transportation_miles,
            transportation_type=entry_in.transportation_type.value,
            electricity_kwh=entry_in.electricity_kwh,
            heating_source=entry_in.heating_source.value,
            food_diet=entry_in.food_diet.value,
            calculated_carbon_kg=carbon_kg
        )
        db.add(db_entry)
        await db.commit()
        await db.refresh(db_entry)
        return db_entry
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to record footprint entry: {str(e)}"
        )

# API Endpoint: Retrieve all footprint entries
@app.get("/api/footprint", response_model=List[FootprintEntryResponse])
async def get_entries(db: AsyncSession = Depends(get_db)):
    try:
        stmt = select(FootprintEntry).order_by(FootprintEntry.timestamp.desc())
        result = await db.execute(stmt)
        return result.scalars().all()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve history: {str(e)}"
        )

# API Endpoint: Get summary stats
@app.get("/api/stats", response_model=SummaryStats)
async def get_stats(db: AsyncSession = Depends(get_db)):
    try:
        stmt = select(FootprintEntry)
        result = await db.execute(stmt)
        entries = result.scalars().all()
        
        total_entries = len(entries)
        if total_entries == 0:
            return SummaryStats(
                total_entries=0,
                total_carbon_kg=0.0,
                avg_carbon_kg=0.0,
                transportation_carbon_kg=0.0,
                electricity_carbon_kg=0.0,
                diet_carbon_kg=0.0
            )
        
        total_carbon = sum(e.calculated_carbon_kg for e in entries)
        
        # Calculate categorical split
        transport_total = 0.0
        electricity_total = 0.0
        diet_total = 0.0
        
        for e in entries:
            # Reconstruct breakdown for analysis
            trans_factor = EMISSION_FACTORS["transportation"].get(TransportationType(e.transportation_type), 0.0)
            transport_total += e.transportation_miles * trans_factor
            
            # Combine electricity and heating as household/energy emissions
            elec_val = e.electricity_kwh * EMISSION_FACTORS["electricity"]
            heat_val = EMISSION_FACTORS["heating"].get(HeatingSource(e.heating_source), 0.0)
            electricity_total += (elec_val + heat_val)
            
            diet_total += EMISSION_FACTORS["food"].get(FoodDiet(e.food_diet), 6.0)
            
        return SummaryStats(
            total_entries=total_entries,
            total_carbon_kg=round(total_carbon, 2),
            avg_carbon_kg=round(total_carbon / total_entries, 2),
            transportation_carbon_kg=round(transport_total, 2),
            electricity_carbon_kg=round(electricity_total, 2),
            diet_carbon_kg=round(diet_total, 2)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to calculate stats: {str(e)}"
        )

# API Endpoint: Generate personalized insights
@app.get("/api/insights")
async def get_insights(db: AsyncSession = Depends(get_db)):
    try:
        # Retrieve stats
        stats = await get_stats(db)
        
        # Retrieve last 5 records as context for Gemini
        stmt = select(FootprintEntry).order_by(FootprintEntry.timestamp.desc()).limit(5)
        result = await db.execute(stmt)
        entries = result.scalars().all()
        
        entries_summary = [
            {
                "date": e.timestamp.strftime("%Y-%m-%d"),
                "miles": e.transportation_miles,
                "trans_type": e.transportation_type,
                "kwh": e.electricity_kwh,
                "heating": e.heating_source,
                "diet": e.food_diet,
                "carbon_kg": e.calculated_carbon_kg
            }
            for e in entries
        ]
        
        insights = await GeminiService.generate_insights(stats.model_dump(), entries_summary)
        return insights
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate insights: {str(e)}"
        )

# Serve Frontend SPA
@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    frontend_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "index.html"))
    if not os.path.exists(frontend_path):
        return HTMLResponse(
            content="<h1>Frontend file not found</h1><p>Ensure the frontend/index.html is created.</p>",
            status_code=status.HTTP_404_NOT_FOUND
        )
    return FileResponse(frontend_path)
