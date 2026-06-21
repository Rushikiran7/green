import os
import json
import logging
import httpx
from typing import List, Dict, Any

logger = logging.getLogger("gemini_service")
logging.basicConfig(level=logging.INFO)

# Gemini configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# Allow overriding model name if necessary
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"

class GeminiService:
    @staticmethod
    def get_fallback_insights(stats: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate high-quality rule-based insights if the Gemini API is unreachable, 
        misconfigured, or times out. This ensures high availability.
        """
        insights = []
        
        # Check transportation
        if stats.get("transportation_carbon_kg", 0) > 10.0:
            insights.append({
                "category": "Transportation",
                "title": "Transition to Public Transit or Carpooling",
                "description": f"Your transportation footprint accounts for {stats['transportation_carbon_kg']:.1f} kg CO2e. Switching some of your single-occupancy vehicle trips to public transit, hybrid/electric vehicles, or carpooling can reduce these emissions by up to 50%.",
                "priority": "High",
                "estimated_kg_saved": round(stats["transportation_carbon_kg"] * 0.4, 1)
            })
        
        # Check energy/electricity
        if stats.get("electricity_carbon_kg", 0) > 15.0:
            insights.append({
                "category": "Energy",
                "title": "Implement Smart Thermostats and LED Lighting",
                "description": f"Your electricity usage is a notable contributor ({stats['electricity_carbon_kg']:.1f} kg CO2e). Adjusting your heating/cooling by 2 degrees and replacing incandescent bulbs with LEDs will save electricity and lower utility bills.",
                "priority": "High",
                "estimated_kg_saved": round(stats["electricity_carbon_kg"] * 0.15, 1)
            })
            
        # Check food diet
        if stats.get("diet_carbon_kg", 0) > 25.0:
            insights.append({
                "category": "Food",
                "title": "Incorporate Plant-Based Meals",
                "description": "Your current food diet footprint is high. Replacing red meat with plant-based alternatives just 3 days a week can significantly lower your personal footprint.",
                "priority": "Medium",
                "estimated_kg_saved": 15.5
            })
            
        # Default helper insight if list is thin
        if len(insights) < 2:
            insights.append({
                "category": "General",
                "title": "Reduce Household Standby Power",
                "description": "Unplug electronics and appliances when not in use. Phantom loads account for up to 10% of standard household energy usage.",
                "priority": "Low",
                "estimated_kg_saved": 5.0
            })
            insights.append({
                "category": "Food",
                "title": "Prevent Food Waste",
                "description": "Food decay in landfills releases methane. Plan meals, freeze leftovers, and compost organic waste to lower indirect greenhouse gas output.",
                "priority": "Medium",
                "estimated_kg_saved": 8.0
            })

        return {"insights": insights}

    @classmethod
    async def generate_insights(cls, stats: Dict[str, Any], entries_summary: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Sends aggregated data asynchronously to Gemini API to get hyper-personalized reduction insights.
        Includes a 6-second timeout and fails back gracefully to static heuristic insights.
        """
        if not GEMINI_API_KEY:
            logger.info("GEMINI_API_KEY environment variable is empty. Returning localized fallback insights.")
            return cls.get_fallback_insights(stats)

        headers = {"Content-Type": "application/json"}
        params = {"key": GEMINI_API_KEY}

        # Formulate instructions and structured payload
        prompt = (
            "You are an expert Sustainability Data Scientist and Carbon Footprint specialist.\n"
            f"Analyze the user's carbon footprint statistics: {json.dumps(stats)}.\n"
            f"The recent log history shows: {json.dumps(entries_summary)}.\n"
            "Provide a prioritized list of hyper-localized and actionable insights on how the user can reduce their emissions.\n"
            "Tailor suggestions specifically to their highest carbon category. If their transportation emissions are highest, prioritize transit suggestions. "
            "If heating/electricity is highest, focus on smart energy habits.\n"
            "Calculate realistic estimated monthly kg CO2e savings. Provide exactly 3 clear, distinct, actionable recommendations."
        )

        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt}
                    ]
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT",
                    "properties": {
                        "insights": {
                            "type": "ARRAY",
                            "items": {
                                "type": "OBJECT",
                                "properties": {
                                    "category": {"type": "STRING", "description": "e.g., Transportation, Energy, Food, Waste"},
                                    "title": {"type": "STRING", "description": "Clear action title"},
                                    "description": {"type": "STRING", "description": "Specific action steps and why it helps"},
                                    "priority": {"type": "STRING", "description": "High, Medium, or Low"},
                                    "estimated_kg_saved": {"type": "NUMBER", "description": "Expected monthly CO2e savings in kg"}
                                },
                                "required": ["category", "title", "description", "priority", "estimated_kg_saved"]
                            }
                        }
                    },
                    "required": ["insights"]
                }
            }
        }

        try:
            async with httpx.AsyncClient() as client:
                # 6 second timeout to remain responsive
                response = await client.post(
                    GEMINI_API_URL,
                    headers=headers,
                    params=params,
                    json=payload,
                    timeout=6.0
                )
                
                if response.status_code != 200:
                    logger.error(f"Gemini API returned status code {response.status_code}: {response.text}")
                    return cls.get_fallback_insights(stats)

                response_data = response.json()
                # Parse candidates from response structure
                candidates = response_data.get("candidates", [])
                if not candidates:
                    logger.warning("No candidates returned from Gemini API.")
                    return cls.get_fallback_insights(stats)

                text_content = candidates[0].get("content", {}).get("parts", [])[0].get("text", "")
                if not text_content:
                    logger.warning("Empty response part text returned from Gemini API.")
                    return cls.get_fallback_insights(stats)

                parsed_json = json.loads(text_content)
                if "insights" in parsed_json and isinstance(parsed_json["insights"], list):
                    return parsed_json
                
                return cls.get_fallback_insights(stats)

        except httpx.TimeoutException:
            logger.error("Gemini API call timed out. Falling back to local heuristics.")
            return cls.get_fallback_insights(stats)
        except Exception as e:
            logger.error(f"Error calling Gemini API: {str(e)}. Falling back to local heuristics.")
            return cls.get_fallback_insights(stats)
