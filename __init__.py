"""
Travel Assistant — Multi-agent orchestration with Microsoft Agent Framework.

Handoff workflow: a triage agent routes each request to the appropriate
specialist (weather, packing, activities, booking). Specialists can hand
off to each other for multi-topic requests.

5 agents, 12 tools, mock data designed for easy swap to real APIs.
"""

from .runner import run_workflow, run_sync, get_chat_client

__all__ = ["run_workflow", "run_sync", "get_chat_client"]