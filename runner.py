"""
Travel Assistant main runner.

Runs the handoff workflow: a triage agent routes each user request to the
appropriate specialist (weather, packing, activities, booking). Specialists
can hand off to each other for multi-topic requests.

Each run produces a structured JSON trace in the log/traces/ directory
and appends events to the log file.
"""

import asyncio
import logging
import os
import sys
from typing import Any, cast

from agent_framework import AgentResponse, AgentResponseUpdate, Message, WorkflowEvent
from agent_framework.azure import AzureOpenAIChatClient
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

from agents import create_packing_agent
from logger import WorkflowTracer, setup_logging
from workflows import build_handoff_workflow

load_dotenv()


def _safe_console_text(text: str) -> str:
    encoding = sys.stdout.encoding or "utf-8"
    return text.encode(encoding, errors="replace").decode(encoding, errors="replace")


def _asks_for_packing(user_request: str) -> bool:
    request = user_request.lower()
    return any(keyword in request for keyword in ("pack", "packing", "luggage"))


async def _run_packing_followup(
    *,
    chat_client: AzureOpenAIChatClient,
    user_request: str,
    weather_summary: str,
    tracer: WorkflowTracer,
    stream: bool,
) -> str:
    packing_agent = create_packing_agent(chat_client)
    continuation_prompt = (
        "Continue this multi-agent travel request as the packing specialist.\n\n"
        f"Original user request:\n{user_request}\n\n"
        "Weather summary from weather_agent:\n"
        f"{weather_summary}\n\n"
        "Use the weather summary above as your source of conditions and answer the packing part only."
    )

    if stream:
        print("\n  -> handing off: weather_agent -> packing_agent\n", flush=True)

    tracer.record_handoff("weather_agent", "packing_agent")
    tracer.start_agent("packing_agent")

    last_response_id: str | None = None
    response_stream = packing_agent.run(continuation_prompt, stream=True)

    async for update in response_stream:
        tracer.capture_agent_update("packing_agent", update)
        if stream:
            if not update.text:
                continue
            rid = update.response_id
            if rid != last_response_id:
                if last_response_id is not None:
                    print()
                author = update.author_name or "packing_agent"
                print(f"\n[{author}]: ", end="", flush=True)
                last_response_id = rid
            print(_safe_console_text(update.text), end="", flush=True)

    final_response = await response_stream.get_final_response()
    tracer.finish_agent("packing_agent")

    if stream:
        print()

    return final_response.text or tracer.get_trace()["agents"].get("packing_agent", {}).get("output", "")


def get_chat_client() -> AzureOpenAIChatClient:
    """
    Create an AzureOpenAIChatClient from environment variables.

    Supports API key auth (AZURE_OPENAI_API_KEY) or Azure CLI credential (az login).
    """
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
    api_key = os.getenv("AZURE_OPENAI_API_KEY", "")
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")

    if api_key:
        return AzureOpenAIChatClient(
            api_key=api_key,
            endpoint=endpoint,
            deployment_name=deployment,
        )

    return AzureOpenAIChatClient(
        credential=AzureCliCredential(),
        endpoint=endpoint,
        deployment_name=deployment,
    )


async def run_workflow(
    user_request: str,
    stream: bool = True,
    log_file: str | None = None,
    trace_dir: str = "travel_assistant/log/traces",
) -> dict[str, Any]:
    """
    Run a travel assistant handoff workflow with structured tracing.

    Args:
        user_request: The user's travel question.
        stream: If True, print agent responses as they stream in real-time.
        log_file: Optional path for the event log file.
        trace_dir: Directory to save JSON trace files.

    Returns:
        The full trace dict (also saved to trace_dir as JSON).
    """
    setup_logging(level=logging.INFO, log_file=log_file)

    chat_client = get_chat_client()
    workflow = build_handoff_workflow(chat_client)
    tracer = WorkflowTracer(user_input=user_request, mode="handoff")

    final_output = ""
    last_response_id: str | None = None

    async for event in workflow.run(user_request, stream=True):
        tracer.capture(event)

        if stream and isinstance(event, WorkflowEvent) and event.type == "handoff_sent":
            src = getattr(event.data, "source", "?")
            tgt = getattr(event.data, "target", "?")
            print(f"\n  -> handing off: {src} -> {tgt}\n", flush=True)

        if stream and isinstance(event, WorkflowEvent) and event.type in ("output", "data"):
            data = event.data

            if isinstance(data, AgentResponseUpdate):
                if not data.text:
                    continue
                rid = data.response_id
                if rid != last_response_id:
                    if last_response_id is not None:
                        print()
                    author = data.author_name or "agent"
                    print(f"\n[{author}]: ", end="", flush=True)
                    last_response_id = rid
                print(_safe_console_text(data.text), end="", flush=True)

            elif isinstance(data, AgentResponse):
                if data.text:
                    final_output = data.text

            elif isinstance(data, list):
                messages = cast(list[Message], data)
                final_output = "\n\n".join(
                    f"[{m.author_name or m.role}]: {m.text}" for m in messages if m.text
                )

            elif isinstance(data, str):
                final_output = data

    weather_summary = tracer.get_agent_output("weather_agent")
    has_packing_output = bool(tracer.get_agent_output("packing_agent").strip())
    if _asks_for_packing(user_request) and weather_summary.strip() and not has_packing_output:
        final_output = await _run_packing_followup(
            chat_client=chat_client,
            user_request=user_request,
            weather_summary=weather_summary,
            tracer=tracer,
            stream=stream,
        )

    if stream:
        print("\n")

    tracer.set_final_output(final_output)
    tracer.save(trace_dir)

    logging.getLogger("travel_assistant").info(tracer.summary())

    return tracer.get_trace()


def run_sync(
    user_request: str,
    stream: bool = True,
    log_file: str | None = None,
    trace_dir: str = "traces",
) -> dict[str, Any]:
    """Synchronous wrapper around run_workflow."""
    return asyncio.run(run_workflow(user_request, stream, log_file, trace_dir))
