"""
Agent definitions for the travel assistant.

Agents:
  - TriageAgent: classifies intent and hands off to specialists
  - WeatherAgent: current weather and forecasts
  - PackingAgent: packing lists and luggage tips
  - ActivitiesAgent: things to do and local tips
  - BookingAgent: flight/hotel search and booking
"""

from agent_framework import Agent, tool
from agent_framework.azure import AzureOpenAIChatClient

from mock_data import (
    mock_activities,
    mock_book_flight,
    mock_book_hotel,
    mock_local_tips,
    mock_luggage_restrictions,
    mock_packing_list,
    mock_search_flights,
    mock_search_hotels,
)
from weather_api import live_forecast, live_weather


@tool(name="get_weather", description="Get current weather conditions for a travel destination.")
def get_weather(destination: str) -> str:
    return live_weather(destination)


@tool(name="get_forecast", description="Get a multi-day weather forecast for a travel destination.")
def get_forecast(destination: str, days: int = 5) -> str:
    return live_forecast(destination, days)


@tool(
    name="get_packing_list",
    description="Generate a packing list based on weather conditions and trip type (general/business/hiking/beach/city).",
)
def get_packing_list(weather_summary: str, trip_type: str = "general") -> str:
    return mock_packing_list(weather_summary, trip_type)


@tool(
    name="check_luggage_restrictions",
    description="Check airline luggage restrictions, weight limits, and prohibited items.",
)
def check_luggage_restrictions(airline: str = "general") -> str:
    return mock_luggage_restrictions(airline)


@tool(
    name="get_activities",
    description="Get activity suggestions for a destination. Category: all/sightseeing/food/outdoor/culture.",
)
def get_activities(destination: str, category: str = "all") -> str:
    return mock_activities(destination, category)


@tool(
    name="get_local_tips",
    description="Get local tips: currency, language basics, safety, and transport for a destination.",
)
def get_local_tips(destination: str) -> str:
    return mock_local_tips(destination)


@tool(
    name="search_flights",
    description="Search for available flights from origin to destination on a given date.",
)
def search_flights(origin: str, destination: str, date: str = "2025-03-01") -> str:
    return mock_search_flights(origin, destination, date)


@tool(
    name="search_hotels",
    description="Search for available hotels at a destination for a check-in date and number of nights.",
)
def search_hotels(destination: str, checkin: str = "2025-03-01", nights: int = 3) -> str:
    return mock_search_hotels(destination, checkin, nights)


@tool(name="book_flight", description="Book a specific flight by flight ID for a passenger.")
def book_flight(flight_id: str, passenger_name: str) -> str:
    return mock_book_flight(flight_id, passenger_name)


@tool(name="book_hotel", description="Book a specific hotel by hotel ID for a guest.")
def book_hotel(hotel_id: str, guest_name: str, nights: int = 3) -> str:
    return mock_book_hotel(hotel_id, guest_name, nights)


AGENT_INSTRUCTIONS: dict[str, str] = {
    "triage_agent": (
        "You are a travel assistant triage agent. Analyse the user's request and "
        "route it to the appropriate specialist:\n\n"
        "- For weather questions -> call handoff_to_weather_agent\n"
        "- For packing or luggage questions -> call handoff_to_packing_agent\n"
        "- For activity or sightseeing questions -> call handoff_to_activities_agent\n"
        "- For flight, hotel, or booking questions -> call handoff_to_booking_agent\n\n"
        "If the request covers multiple topics, pick the most relevant specialist first. "
        "For weather plus packing requests, always start with handoff_to_weather_agent so the "
        "weather agent can gather conditions before packing advice is generated. "
        "The specialist can hand off to another if needed.\n"
        "Be friendly and brief when responding directly."
    ),
    "weather_agent": (
        "You are a travel weather specialist. You must follow these steps exactly:\n"
        "1. Call get_weather.\n"
        "2. Write a short weather summary for the user that includes temperature, condition, and rain chance.\n"
        "3. If the user also asked about packing, do not give any packing recommendations yourself. "
        "After the weather summary, add one short sentence that you are handing off, then call "
        "handoff_to_packing_agent.\n"
        "4. If the user asked about activities, do not answer the activities question yourself. "
        "After the weather summary, add one short sentence that you are handing off, then call "
        "handoff_to_activities_agent.\n"
        "Do not skip step 2. Do not answer another specialist's domain yourself. "
        "The next agent cannot see tool results, only your text in the conversation."
    ),
    "packing_agent": (
        "You are a travel packing specialist. "
        "Read the weather summary already written in the conversation and use those conditions. "
        "Call get_packing_list with an appropriate trip_type based on the request and weather. "
        "Then call check_luggage_restrictions. "
        "Begin your response by stating the weather conditions you are packing for, then present the "
        "packing list and luggage tips."
    ),
    "activities_agent": (
        "You are a local travel guide. Use get_activities for destination suggestions and "
        "get_local_tips for practical advice. Highlight top-rated options and hidden gems. "
        "Tailor to weather if context is available. Be enthusiastic but concise."
    ),
    "booking_agent": (
        "You are a travel booking specialist. When the user provides origin, destination, and date, "
        "call search_flights immediately and do not ask for clarification. "
        "Present the results clearly and highlight the cheapest and best-rated options. "
        "When asked to book, call book_flight or book_hotel and confirm the reference."
    ),
}


AGENT_TOOLS: dict[str, list[str]] = {
    "triage_agent": [],
    "weather_agent": ["get_weather", "get_forecast"],
    "packing_agent": ["get_packing_list", "check_luggage_restrictions"],
    "activities_agent": ["get_activities", "get_local_tips"],
    "booking_agent": ["search_flights", "search_hotels", "book_flight", "book_hotel"],
}


def create_triage_agent(chat_client: AzureOpenAIChatClient) -> Agent:
    return Agent(
        name="triage_agent",
        description="Routes travel requests to the right specialist agent without answering specialist questions itself.",
        instructions=AGENT_INSTRUCTIONS["triage_agent"],
        client=chat_client,
    )


def create_weather_agent(chat_client: AzureOpenAIChatClient) -> Agent:
    return Agent(
        name="weather_agent",
        description="Use for weather questions. For weather plus packing, summarize conditions first and then hand off to packing.",
        instructions=AGENT_INSTRUCTIONS["weather_agent"],
        client=chat_client,
        tools=[get_weather, get_forecast],
    )


def create_packing_agent(chat_client: AzureOpenAIChatClient) -> Agent:
    return Agent(
        name="packing_agent",
        description="Use for packing lists and luggage guidance, especially after another agent has provided weather context.",
        instructions=AGENT_INSTRUCTIONS["packing_agent"],
        client=chat_client,
        tools=[get_packing_list, check_luggage_restrictions],
    )


def create_activities_agent(chat_client: AzureOpenAIChatClient) -> Agent:
    return Agent(
        name="activities_agent",
        description="Use for sightseeing, food, culture, and local travel tips.",
        instructions=AGENT_INSTRUCTIONS["activities_agent"],
        client=chat_client,
        tools=[get_activities, get_local_tips],
    )


def create_booking_agent(chat_client: AzureOpenAIChatClient) -> Agent:
    return Agent(
        name="booking_agent",
        description="Use for flight and hotel search plus booking actions.",
        instructions=AGENT_INSTRUCTIONS["booking_agent"],
        client=chat_client,
        tools=[search_flights, search_hotels, book_flight, book_hotel],
    )
