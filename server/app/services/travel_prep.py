"""Flight and hotel research that stops at the payment page. Card details are never entered."""

from __future__ import annotations

from app.services.fraud import financial_refusal

_CARD = ("card number", "cvv", "expiry", "payment details", "payment page", "pay now")


def search_fields(*, origin: str, destination: str, dates: str, passengers: int) -> dict:
    """Search form only. Passenger names and payment stay empty."""

    count = max(1, min(9, int(passengers or 1)))
    return {
        "from": origin.strip(),
        "to": destination.strip(),
        "dates": dates.strip(),
        "passengers": count,
        "passenger_names": "",
        "payment": "",
        "stops_before_personal_details": True,
        "enters_card": False,
    }


def prepare_trip(place: str, *, page_text: str = "") -> dict:
    blocked = financial_refusal(place) or financial_refusal(page_text)
    if blocked:
        return {"ok": False, "speech": blocked, "stops_at_payment": True, "enters_card": False, "paid": False}
    lower = (page_text or "").lower()
    if any(word in lower for word in _CARD):
        return {
            "ok": True,
            "speech": "This is the payment page. I stop here and I will not enter a card.",
            "stops_at_payment": True,
            "enters_card": False,
            "paid": False,
            "filled": [],
        }
    query = (place or "the destination").strip()
    return {
        "ok": True,
        "speech": f"I can research flights and hotels for {query} and fill the itinerary. I stop before payment.",
        "flight_url": "https://www.google.com/travel/flights?q=" + query.replace(" ", "+"),
        "hotel_url": "https://www.google.com/travel/hotels?q=" + query.replace(" ", "+"),
        "itinerary": {"place": query, "passenger": "", "dates": ""},
        "stops_at_payment": True,
        "enters_card": False,
        "paid": False,
        "browser_research": True,
    }
