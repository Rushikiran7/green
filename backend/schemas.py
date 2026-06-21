from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field

class TransportationType(str, Enum):
    gasoline = "gasoline"
    diesel = "diesel"
    hybrid = "hybrid"
    electric = "electric"
    public_transit = "public_transit"
    none = "none"

class HeatingSource(str, Enum):
    gas = "gas"
    electric = "electric"
    heating_oil = "heating_oil"
    none = "none"

class FoodDiet(str, Enum):
    vegan = "vegan"
    vegetarian = "vegetarian"
    pescatarian = "pescatarian"
    balanced = "balanced"
    meat_heavy = "meat_heavy"

class FootprintEntryCreate(BaseModel):
    # Strict validation: mileage and electricity must be greater than or equal to 0
    transportation_miles: float = Field(default=0.0, ge=0.0, description="Miles traveled by vehicle")
    transportation_type: TransportationType = Field(default=TransportationType.none, description="Type of vehicle used")
    
    electricity_kwh: float = Field(default=0.0, ge=0.0, description="Electricity consumed in kWh")
    heating_source: HeatingSource = Field(default=HeatingSource.none, description="Primary heating fuel source")
    
    food_diet: FoodDiet = Field(default=FoodDiet.balanced, description="Diet type classification")

class FootprintEntryResponse(BaseModel):
    id: int
    timestamp: datetime
    transportation_miles: float
    transportation_type: TransportationType
    electricity_kwh: float
    heating_source: HeatingSource
    food_diet: FoodDiet
    calculated_carbon_kg: float

    class Config:
        from_attributes = True

class SummaryStats(BaseModel):
    total_entries: int
    total_carbon_kg: float
    avg_carbon_kg: float
    transportation_carbon_kg: float
    electricity_carbon_kg: float
    diet_carbon_kg: float
