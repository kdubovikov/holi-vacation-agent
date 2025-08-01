"""Test script for Holidu search tools."""

import asyncio
from datetime import datetime
from tools.holidu_tool import search_holidu_properties


def test_search():
    """Test the Holidu search functionality."""
    print("Testing Holidu search tool (debug mode)...")
    
    # Test search with dates using different formats
    result = search_holidu_properties.invoke({
        "destination": "Munich",
        "checkin_date": "2025-08-10",  # ISO format
        "checkout_date": "2025-08-16"   # ISO format
    })
    
    print(f"Search completed: {result['success']}")
    print(f"Total results: {result['total_results']}")
    
    if result['properties']:
        print("\nFirst property (full data):")
        first_property = result['properties'][0]
        for key, value in first_property.items():
            print(f"  {key}: {value}")
        
        print("\n" + "="*50)
        print("Summary of all properties:")
        for i, prop in enumerate(result['properties'][:3]):  # Show first 3
            print(f"\nProperty {i+1}:")
            print(f"  Title: {prop['title']}")
            print(f"  Location: {prop['location']}")
            print(f"  Total Price: {prop.get('total_price', 'N/A')}")
            print(f"  Rating: {prop.get('rating', 'N/A')}")
            print(f"  Max Guests: {prop.get('max_guests', 'N/A')}")
            print(f"  Bedrooms: {prop.get('bedrooms', 'N/A')}")
            print(f"  Distance to Center: {prop.get('distance_to_center', 'N/A')}")
            print(f"  Features: {prop.get('features', [])}")
            print(f"  Tags: {prop.get('tags', [])}")
            print(f"  Booking URL: {prop.get('booking_url', 'N/A')}")
    
    if not result['success']:
        print(f"Error: {result.get('error_message', 'Unknown error')}")


if __name__ == "__main__":
    test_search()