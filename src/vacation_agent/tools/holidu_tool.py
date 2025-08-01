"""LangGraph tool interface for Holidu property search."""

import asyncio
from typing import Dict, Any, Optional
from langchain_core.tools import tool

from .holidu import HoliduParser, SearchParams


@tool
def search_holidu_properties(
    destination: str,
    checkin_date: Optional[str] = None,
    checkout_date: Optional[str] = None,
    guests: int = 2,
    property_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Search for vacation rental properties on Holidu.

    Args:
        destination: Where to search for properties (e.g., "Malaga, Spain")
        checkin_date: Check-in date (ISO format: "2025-08-17")
        checkout_date: Check-out date (ISO format: "2025-08-23")
        guests: Number of guests (default: 2)
        property_type: Type of property filter (e.g., "private_pool", "vacation_house", "hot_tub")

    Returns:
        Dictionary containing search results with properties, total count, and metadata
    """

    # Parse dates to datetime objects
    from datetime import datetime

    def parse_date(date_str: Optional[str]) -> Optional[datetime]:
        if not date_str:
            return None

        try:
            return datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            pass

        return None

    # Create search parameters
    params = SearchParams(
        destination=destination,
        checkin_date=parse_date(checkin_date),
        checkout_date=parse_date(checkout_date),
        guests=guests,
        property_type=property_type,
    )

    # Run the async search
    result = asyncio.run(_async_search_properties(params))

    return result.to_dict()


async def _async_search_properties(params: SearchParams) -> Any:
    """Async wrapper for property search."""
    async with HoliduParser(headless=True, debug=True) as parser:
        return await parser.search_properties(params)


# Tool metadata for LangGraph
HOLIDU_TOOLS = [
    search_holidu_properties,
]
