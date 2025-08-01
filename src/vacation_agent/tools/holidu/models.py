"""Data models for Holidu properties and search results."""

import logging
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime


class SearchParams(BaseModel):
    """Parameters for searching Holidu properties."""

    destination: str = Field(..., description="Destination to search for")
    checkin_date: Optional[datetime] = Field(
        None, description="Check-in date as datetime object"
    )
    checkout_date: Optional[datetime] = Field(
        None, description="Check-out date as datetime object"
    )
    guests: int = Field(2, description="Number of guests")
    property_type: Optional[str] = Field(None, description="Property type filter")


class Property(BaseModel):
    """A vacation rental property from Holidu."""

    id: Optional[str] = Field(None, description="Property identifier")
    title: str = Field(..., description="Property title")
    location: str = Field(..., description="Property location")

    # Pricing information
    price_per_night: Optional[str] = Field(None, description="Price per night")
    total_price: Optional[str] = Field(None, description="Total price for stay")
    original_price: Optional[str] = Field(
        None, description="Original price before discount"
    )
    discount_badge: Optional[str] = Field(
        None, description="Discount badge (e.g., 'First booking deal')"
    )

    # Rating and reviews
    rating: Optional[float] = Field(None, description="Property rating")
    rating_text: Optional[str] = Field(
        None, description="Rating text (e.g., 'Fantastic')"
    )
    review_count: Optional[int] = Field(None, description="Number of reviews")
    location_rating: Optional[str] = Field(
        None, description="Location rating with description"
    )

    # Property details
    max_guests: Optional[int] = Field(None, description="Maximum number of guests")
    bedrooms: Optional[int] = Field(None, description="Number of bedrooms")
    bathrooms: Optional[int] = Field(None, description="Number of bathrooms")
    area_sqm: Optional[int] = Field(None, description="Area in square meters")
    property_type: Optional[str] = Field(None, description="Type of property")

    # Location and distance
    distance_to_center: Optional[str] = Field(
        None, description="Distance to city/town center"
    )
    distance_to_coast: Optional[str] = Field(
        None, description="Distance to coast/beach"
    )

    # Amenities and features
    amenities: List[str] = Field(default_factory=list, description="Property amenities")
    features: List[str] = Field(
        default_factory=list, description="Property features (WiFi, AC, etc.)"
    )

    # Tags and badges
    tags: List[str] = Field(
        default_factory=list, description="Property tags (Great for kids, etc.)"
    )
    special_badges: List[str] = Field(
        default_factory=list, description="Special badges (Star Host, etc.)"
    )

    # Additional info
    image_url: Optional[str] = Field(None, description="Main property image URL")
    availability_notice: Optional[str] = Field(
        None, description="Availability notice (high demand, etc.)"
    )
    cancellation_policy: Optional[str] = Field(None, description="Cancellation policy")
    provider: Optional[str] = Field(None, description="Property provider/host name")

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return self.model_dump(exclude_none=True)

    def get_booking_url(
        self, search_params: Optional["SearchParams"] = None
    ) -> Optional[str]:
        """Generate a booking URL from the property details link.

        Converts /d/ (details) URL to /c/ (booking) URL with search parameters.
        """
        if not self.id:
            return None

        try:
            from urllib.parse import urlparse, parse_qs, urlencode
            import re

            # Extract property ID from the details URL
            # Example: /d/56728775?... -> 56728775
            property_id_match = re.search(r"/d/(\d+)", self.id)
            if not property_id_match:
                return None

            property_id = property_id_match.group(1)

            # Parse existing URL to get parameters
            parsed = urlparse(self.id)
            existing_params = parse_qs(parsed.query)

            # Build booking URL parameters
            booking_params = {"exactPrice": "t", "selectedPriceRateType": "DEFAULT"}

            # Copy relevant parameters from the details URL
            param_mapping = {
                "checkin": "checkin",
                "checkout": "checkout",
                "adults": "adults",
                "children": "children",
                "childrenAges": "childrenAges",
                "searchTerm": "searchTerm",
                "locale": "locale",
                "currency": "currency",
                "searchId": "searchId",
                "selectedPriceRateId": "selectedPriceRateId",
            }

            for url_param, booking_param in param_mapping.items():
                if url_param in existing_params and existing_params[url_param]:
                    booking_params[booking_param] = existing_params[url_param][0]

            # Add search parameters if provided
            if search_params:
                if search_params.checkin_date:
                    booking_params["checkin"] = search_params.checkin_date.strftime(
                        "%Y-%m-%d"
                    )
                if search_params.checkout_date:
                    booking_params["checkout"] = search_params.checkout_date.strftime(
                        "%Y-%m-%d"
                    )
                if search_params.guests:
                    booking_params["adults"] = str(search_params.guests)
                if search_params.destination:
                    booking_params["searchTerm"] = search_params.destination

            # Build the booking URL
            query_string = urlencode(booking_params)
            booking_url = f"https://www.holidu.ca/c/{property_id}?{query_string}"

            return booking_url

        except Exception as e:
            logging.debug(f"Error generating booking URL: {e}")
            return None


class SearchResult(BaseModel):
    """Result of a property search."""

    properties: List[Property] = Field(
        default_factory=list, description="Found properties"
    )
    total_results: int = Field(0, description="Total number of results")
    search_params: SearchParams = Field(..., description="Search parameters used")
    timestamp: datetime = Field(
        default_factory=datetime.now, description="Search timestamp"
    )
    success: bool = Field(True, description="Whether search was successful")
    error_message: Optional[str] = Field(
        None, description="Error message if search failed"
    )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result = self.model_dump(exclude_none=True)

        # Add computed fields like booking URLs
        if "properties" in result:
            for prop_dict in result["properties"]:
                # Create a temporary Property object to generate booking URL
                temp_prop = Property(**prop_dict)
                booking_url = temp_prop.get_booking_url(self.search_params)
                if booking_url:
                    prop_dict["booking_url"] = booking_url

        return result
