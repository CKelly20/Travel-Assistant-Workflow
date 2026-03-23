"""
Travel Assistant Demo - Microsoft Agent Framework

Demonstrates a handoff-based multi-agent workflow:
  - A triage agent classifies each request and routes it to the right specialist
  - Specialists (weather, packing, activities, booking) handle their domain
  - Specialists can hand off to each other for multi-topic requests

Three scenarios are run to show different routing paths through the agent graph.
Each run produces a JSON trace in log/traces/ and appends to the event log.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from runner import run_workflow


def header(title: str) -> None:
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80 + "\n")


async def main() -> None:
    log_file = "travel_assistant/log/travel_assistant.log"
    trace_dir = "travel_assistant/log/traces"

    header("TRAVEL ASSISTANT - MICROSOFT AGENT FRAMEWORK DEMO")
    print("Workflow:    Handoff (triage -> specialist routing)")
    print(f"Event log:   {log_file}")
    print(f"JSON traces: {trace_dir}/\n")

    # header("1. Weather Request  [triage -> weather_agent]")
    # print("User: 'What's the weather like in Tokyo?'\n")
    # await run_workflow(
    #     "What's the weather like in Tokyo?",
    #     log_file=log_file,
    #     trace_dir=trace_dir,
    # )

    # header("2. Booking Request  [triage -> booking_agent]")
    # print("User: 'Find me flights from Dublin to Barcelona on 2026-04-10'\n")
    # await run_workflow(
    #     "Find me flights from Dublin to Barcelona on 2026-04-10",
    #     log_file=log_file,
    #     trace_dir=trace_dir,
    # )

    # header("3. Multi-Topic Request  [triage -> weather_agent -> packing_agent]")
    # print("User: 'What's the weather in Reykjavik and what should I pack for hiking?'\n")
    # await run_workflow(
    #     "What's the weather in Reykjavik and what should I pack for hiking?",
    #     log_file=log_file,
    #     trace_dir=trace_dir,
    # )

    await run_workflow(
        "What's the weather like in Tokyo right now?",
        log_file=log_file,
        trace_dir=trace_dir,
    )

    await run_workflow(
        "What's the weather in Barcelona and what should I pack?",
        log_file=log_file,
        trace_dir=trace_dir,
    )

    header("DEMO COMPLETE")


if __name__ == "__main__":
    asyncio.run(main())
