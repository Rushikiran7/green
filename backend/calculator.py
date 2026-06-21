from backend.schemas import FootprintEntryCreate, TransportationType, HeatingSource, FoodDiet

# Emission Factors (in kg CO2e)
EMISSION_FACTORS = {
    "transportation": {
        TransportationType.gasoline: 0.411,       # kg per mile
        TransportationType.diesel: 0.475,         # kg per mile
        TransportationType.hybrid: 0.200,         # kg per mile
        TransportationType.electric: 0.080,       # kg per mile (grid average charging)
        TransportationType.public_transit: 0.100, # kg per mile
        TransportationType.none: 0.0
    },
    "electricity": 0.385,  # kg per kWh
    "heating": {
        HeatingSource.gas: 8.0,          # kg CO2e per log/day proxy
        HeatingSource.electric: 3.0,     # kg CO2e per log/day proxy
        HeatingSource.heating_oil: 12.0, # kg CO2e per log/day proxy
        HeatingSource.none: 0.0
    },
    "food": {
        FoodDiet.vegan: 2.5,        # kg CO2e per day proxy
        FoodDiet.vegetarian: 3.8,   # kg CO2e per day proxy
        FoodDiet.pescatarian: 4.5,  # kg CO2e per day proxy
        FoodDiet.balanced: 6.0,     # kg CO2e per day proxy
        FoodDiet.meat_heavy: 9.5    # kg CO2e per day proxy
    }
}

def calculate_footprint(entry: FootprintEntryCreate) -> float:
    """
    Calculate carbon footprint in kilograms of CO2 equivalent (kg CO2e).
    """
    transport_emissions = entry.transportation_miles * EMISSION_FACTORS["transportation"].get(entry.transportation_type, 0.0)
    electricity_emissions = entry.electricity_kwh * EMISSION_FACTORS["electricity"]
    heating_emissions = EMISSION_FACTORS["heating"].get(entry.heating_source, 0.0)
    food_emissions = EMISSION_FACTORS["food"].get(entry.food_diet, 6.0)
    
    total = transport_emissions + electricity_emissions + heating_emissions + food_emissions
    return round(total, 2)
