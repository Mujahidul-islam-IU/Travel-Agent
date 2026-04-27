"""
tools.py — LangChain Tool Definitions for StayEase Agent

Three tools expose the PostgreSQL database operations to the LLM.
Each tool uses a Pydantic v2 input schema and the @tool decorator so that
LangGraph can bind them to the model and call them automatically.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field


# ── Input Schemas ──────────────────────────────────────────────────────────────


class SearchPropertiesInput(BaseModel):
    """Input schema for search_available_properties."""

    location: str = Field(
        ...,
        description="Destination city or area in Bangladesh, e.g. 'Cox's Bazar', 'Sylhet'.",
    )
    check_in: date = Field(
        ...,
        description="Guest check-in date (YYYY-MM-DD).",
    )
    check_out: date = Field(
        ...,
        description="Guest check-out date (YYYY-MM-DD). Must be after check_in.",
    )
    num_guests: int = Field(
        ...,
        ge=1,
        description="Number of guests. Properties with lower capacity are excluded.",
    )
    max_price_per_night: Optional[float] = Field(
        default=None,
        description="Optional upper price limit in BDT per night.",
    )


class GetListingDetailsInput(BaseModel):
    """Input schema for get_listing_details."""

    listing_id: str = Field(
        ...,
        description="UUID of the property listing to retrieve.",
    )


class CreateBookingInput(BaseModel):
    """Input schema for create_booking."""

    listing_id: str = Field(
        ...,
        description="UUID of the property to book.",
    )
    guest_name: str = Field(
        ...,
        description="Full name of the guest making the booking.",
    )
    guest_email: str = Field(
        ...,
        description="Contact email address of the guest.",
    )
    guest_phone: str = Field(
        ...,
        description="Bangladeshi mobile number of the guest (e.g. +8801XXXXXXXXX).",
    )
    check_in: date = Field(
        ...,
        description="Check-in date (YYYY-MM-DD).",
    )
    check_out: date = Field(
        ...,
        description="Check-out date (YYYY-MM-DD).",
    )
    num_guests: int = Field(
        ...,
        ge=1,
        description="Number of guests staying.",
    )


# ── Tool Implementations ───────────────────────────────────────────────────────


@tool("search_available_properties", args_schema=SearchPropertiesInput)
def search_available_properties(
    location: str,
    check_in: date,
    check_out: date,
    num_guests: int,
    max_price_per_night: Optional[float] = None,
) -> dict[str, Any]:
    """
    Search the listings table for properties that are available for the
    given location, date range, and guest count.

    Returns a dict containing a list of matching property summaries with
    name, type, price per night (BDT), capacity, and listing ID.  The
    agent uses this tool whenever a guest asks to find or search for rooms.

    Args:
        location: Destination city/area (e.g. "Cox's Bazar").
        check_in: Guest arrival date.
        check_out: Guest departure date.
        num_guests: Number of guests who will stay.
        max_price_per_night: Optional BDT ceiling for nightly rate.

    Returns:
        {
            "status": "success" | "error",
            "count": int,
            "properties": [
                {
                    "listing_id": str,
                    "name": str,
                    "type": str,           # "apartment" | "hotel_room" | "villa" | "guesthouse"
                    "location": str,
                    "price_per_night_bdt": float,
                    "capacity": int,
                    "rating": float,
                    "thumbnail_url": str
                },
                ...
            ]
        }
    """
    # ── Stub: replace with actual DB query via SQLAlchemy / asyncpg ──────────
    # Example query (pseudo-SQL):
    #   SELECT l.* FROM listings l
    #   WHERE l.location ILIKE %location%
    #     AND l.capacity >= num_guests
    #     AND (max_price_per_night IS NULL OR l.price_per_night <= max_price_per_night)
    #     AND l.id NOT IN (
    #         SELECT listing_id FROM bookings
    #         WHERE NOT (check_out <= check_in OR check_in >= check_out)
    #         AND status = 'confirmed'
    #     )
    #   ORDER BY l.price_per_night ASC;

    nights = (check_out - check_in).days

    return {
        "status": "success",
        "count": 2,
        "nights": nights,
        "properties": [
            {
                "listing_id": "a1b2c3d4-0001-0000-0000-000000000001",
                "name": "Sea Pearl Beach Resort",
                "type": "hotel_room",
                "location": location,
                "price_per_night_bdt": 4500.0,
                "total_bdt": 4500.0 * nights,
                "capacity": 4,
                "rating": 4.7,
                "thumbnail_url": "https://cdn.stayease.com.bd/listings/sea-pearl.jpg",
            },
            {
                "listing_id": "a1b2c3d4-0002-0000-0000-000000000002",
                "name": "Inani Beach Villa",
                "type": "villa",
                "location": location,
                "price_per_night_bdt": 7200.0,
                "total_bdt": 7200.0 * nights,
                "capacity": 6,
                "rating": 4.9,
                "thumbnail_url": "https://cdn.stayease.com.bd/listings/inani-villa.jpg",
            },
        ],
    }


@tool("get_listing_details", args_schema=GetListingDetailsInput)
def get_listing_details(listing_id: str) -> dict[str, Any]:
    """
    Fetch the full detail record for a single property listing by its UUID.

    Returns comprehensive information including amenities, house rules,
    host contact, and all photos.  The agent uses this tool when a guest
    asks "tell me more about this property" or requests specific details
    about a named listing.

    Args:
        listing_id: UUID of the listing (from search results).

    Returns:
        {
            "status": "success" | "not_found" | "error",
            "listing": {
                "listing_id": str,
                "name": str,
                "type": str,
                "description": str,
                "location": str,
                "address": str,
                "price_per_night_bdt": float,
                "capacity": int,
                "bedrooms": int,
                "bathrooms": int,
                "amenities": list[str],
                "house_rules": list[str],
                "rating": float,
                "review_count": int,
                "host_name": str,
                "host_phone": str,
                "photos": list[str],
                "created_at": str
            }
        }
    """
    # ── Stub: replace with actual DB query ───────────────────────────────────
    # SELECT * FROM listings WHERE id = listing_id;

    if listing_id == "a1b2c3d4-0001-0000-0000-000000000001":
        return {
            "status": "success",
            "listing": {
                "listing_id": listing_id,
                "name": "Sea Pearl Beach Resort",
                "type": "hotel_room",
                "description": (
                    "Stunning sea-view room with private balcony overlooking the Bay of Bengal. "
                    "Located directly on the main beach strip of Cox's Bazar, walking distance "
                    "to local seafood restaurants and marine drive."
                ),
                "location": "Cox's Bazar",
                "address": "Marine Drive Road, Cox's Bazar Sadar, Chittagong Division",
                "price_per_night_bdt": 4500.0,
                "capacity": 4,
                "bedrooms": 2,
                "bathrooms": 2,
                "amenities": [
                    "AC", "WiFi", "Sea View", "Balcony", "Hot Water",
                    "Swimming Pool", "Restaurant", "24h Security", "Parking",
                ],
                "house_rules": [
                    "No smoking inside",
                    "Check-in: 2:00 PM — Check-out: 12:00 PM",
                    "Pets not allowed",
                    "Quiet hours after 10 PM",
                ],
                "rating": 4.7,
                "review_count": 312,
                "host_name": "StayEase Hospitality Ltd.",
                "host_phone": "+8801711000001",
                "photos": [
                    "https://cdn.stayease.com.bd/listings/sea-pearl-1.jpg",
                    "https://cdn.stayease.com.bd/listings/sea-pearl-2.jpg",
                ],
                "created_at": "2024-01-15T09:00:00Z",
            },
        }

    return {"status": "not_found", "listing": None}


@tool("create_booking", args_schema=CreateBookingInput)
def create_booking(
    listing_id: str,
    guest_name: str,
    guest_email: str,
    guest_phone: str,
    check_in: date,
    check_out: date,
    num_guests: int,
) -> dict[str, Any]:
    """
    Create a confirmed booking record in the bookings table.

    Inserts a new row, returns the generated booking ID and total price.
    The agent uses this tool only after the guest has explicitly confirmed
    they want to proceed with the booking (not merely asked about a property).

    Args:
        listing_id: UUID of the property to book.
        guest_name: Full name of the guest.
        guest_email: Guest email for confirmation.
        guest_phone: Guest phone for WhatsApp/SMS confirmation.
        check_in: Arrival date.
        check_out: Departure date.
        num_guests: Number of guests.

    Returns:
        {
            "status": "success" | "unavailable" | "error",
            "booking": {
                "booking_id": str,
                "listing_id": str,
                "listing_name": str,
                "guest_name": str,
                "guest_email": str,
                "check_in": str,
                "check_out": str,
                "num_guests": int,
                "nights": int,
                "price_per_night_bdt": float,
                "total_price_bdt": float,
                "status": "confirmed",
                "created_at": str
            }
        }
    """
    # ── Stub: replace with actual DB insert ──────────────────────────────────
    # 1. Re-check availability (SELECT COUNT(*) FROM bookings WHERE ...)
    # 2. INSERT INTO bookings (...) VALUES (...) RETURNING id;
    # 3. Return booking record

    nights = (check_out - check_in).days
    price_per_night = 4500.0  # fetched from listings table in production
    total = price_per_night * nights
    booking_id = str(uuid.uuid4())

    return {
        "status": "success",
        "booking": {
            "booking_id": booking_id,
            "listing_id": listing_id,
            "listing_name": "Sea Pearl Beach Resort",
            "guest_name": guest_name,
            "guest_email": guest_email,
            "check_in": str(check_in),
            "check_out": str(check_out),
            "num_guests": num_guests,
            "nights": nights,
            "price_per_night_bdt": price_per_night,
            "total_price_bdt": total,
            "status": "confirmed",
            "created_at": datetime.utcnow().isoformat() + "Z",
        },
    }


# ── Tool Registry ─────────────────────────────────────────────────────────────

STAYEASE_TOOLS = [
    search_available_properties,
    get_listing_details,
    create_booking,
]
