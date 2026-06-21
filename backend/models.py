from datetime import datetime
from sqlalchemy import Column, Integer, Float, String, DateTime
from backend.database import Base

class FootprintEntry(Base):
    __tablename__ = "footprint_entries"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    
    # Inputs for Calculator
    transportation_miles = Column(Float, nullable=False, default=0.0)
    transportation_type = Column(String, nullable=False, default="none") # e.g. gasoline, diesel, hybrid, electric, public_transit, none
    
    electricity_kwh = Column(Float, nullable=False, default=0.0)
    heating_source = Column(String, nullable=False, default="none") # e.g. gas, electric, heating_oil, none
    
    food_diet = Column(String, nullable=False, default="balanced") # e.g. vegan, vegetarian, pescatarian, balanced, meat_heavy
    
    # Calculated values
    calculated_carbon_kg = Column(Float, nullable=False, default=0.0)
