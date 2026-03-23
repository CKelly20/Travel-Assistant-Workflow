# Travel Assistant — Microsoft Agent Framework

Multi-agent travel assistant demonstrating a handoff-based orchestration pattern using the [Microsoft Agent Framework](https://github.com/microsoft/agent-framework).

## Architecture

```
User → TriageAgent ─┬── handoff → WeatherAgent ──┬── handoff → PackingAgent
                    ├── handoff → PackingAgent    └── handoff → ActivitiesAgent
                    ├── handoff → ActivitiesAgent ── handoff → BookingAgent
                    └── handoff → BookingAgent    ── handoff → WeatherAgent
```

The triage agent classifies intent and routes to the appropriate specialist. Specialists can hand off to each other for multi-topic requests. Full conversation history is preserved across all transitions.

## Agents & Tools

| Agent | Tools | Hands off to |
|-------|-------|-------------|
| **TriageAgent** | *(handoff tools auto-registered)* | All specialists |
| **WeatherAgent** | `get_weather`, `get_forecast` | Packing, Activities |
| **PackingAgent** | `get_packing_list`, `check_luggage_restrictions` | — |
| **ActivitiesAgent** | `get_activities`, `get_local_tips` | Booking |
| **BookingAgent** | `search_flights`, `search_hotels`, `book_flight`, `book_hotel` | Weather |

## Setup

```bash
# 1. Install dependencies
pip install --pre agent-framework
pip install -r requirements.txt

# 2. Configure environment
cp .env.sample .env
# Edit .env with your Azure OpenAI credentials

# 3. Run the demo
python -m travel_assistant.demo
```

## Environment Variables

```
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
AZURE_OPENAI_API_KEY=your-key        # or use `az login` (AzureCliCredential)
AZURE_OPENAI_DEPLOYMENT=gpt-4o-mini
```

## Project Structure

```
travel_assistant/
├── demo.py                # Entry point — runs 3 handoff scenarios
├── runner.py              # Builds and runs the workflow, captures traces
├── logger.py              # Structured event tracing + logging
├── mock_data.py           # Mock API responses (designed for easy swap to real APIs)
├── weather_api.py         # Live weather via Open-Meteo (with mock fallback)
├── agents/
│   └── definitions.py     # 5 agents + 12 tools
└── workflows/
    └── handoff.py          # HandoffBuilder — triage routing with directed handoffs
```

## Logs & Traces

Each run produces:
- **`log/travel_assistant.log`** — event log (agent invocations, tool calls, handoffs, timing)
- **`log/traces/trace_handoff_<timestamp>.json`** — full structured trace per run

Trace contents: input, agent system prompts, tool calls with arguments and results, agent outputs, execution order, handoff chain, and timing.

## Key Framework Features Used

| Feature | From | Used for |
|---------|------|----------|
| `HandoffBuilder` | `agent_framework` | Triage → specialist routing with directed handoffs |
| `ChatAgent` | `agent_framework` | Agent creation with tools |
| `@ai_function` | `agent_framework` | Tool registration with auto schema |
| `AzureOpenAIChatClient` | `agent_framework.azure` | Azure OpenAI integration |
| Event streaming | `workflow.run_stream()` | Real-time observability and trace capture |
