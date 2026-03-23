"""
Structured Tracing for the travel assistant.

Captures everything the evaluator/judge needs for prompt refinement:
  - User input
  - Each agent's instructions (system prompt)
  - Tool calls: name, arguments, return value
  - Each agent's text output
  - Final workflow output
  - Timing data
  - Handoff chain

Outputs a JSON trace file per run + human-readable console summary.
"""

import json
import logging
import os
from datetime import datetime
from typing import Any

from agent_framework import (
    AgentResponseUpdate,
    WorkflowEvent,
)
from agents.definitions import AGENT_INSTRUCTIONS, AGENT_TOOLS

logger = logging.getLogger("travel_assistant")


def setup_logging(level: int = logging.INFO, log_file: str | None = None) -> None:
    """Configure logging with console and optional file output."""
    # Silence noisy framework loggers
    for noisy in ("agent_framework", "agent_framework_orchestrations", "opentelemetry"):
        logging.getLogger(noisy).setLevel(logging.ERROR)

    logger.propagate = False  # don't leak to root logger / console

    if logger.handlers:
        return

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )

    if log_file:
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        fh = logging.FileHandler(log_file, mode="a", encoding="utf-8")
        fh.setFormatter(formatter)
        logger.addHandler(fh)
        logger.setLevel(level)




class WorkflowTracer:
    """
    Captures a structured trace of a workflow run.

    Hooks into the framework's streaming events to extract:
    - Tool calls from Content objects (name + arguments + result)
    - Agent text output from AgentResponseUpdate.text
    - Handoffs from HandoffSentEvent
    - Timing from ExecutorInvoked/Completed events
    """

    def __init__(self, user_input: str, mode: str) -> None:
        self.trace: dict[str, Any] = {
            "timestamp": datetime.now().isoformat(),
            "mode": mode,
            "input": user_input,
            "agents": {},
            "execution_order": [],
            "handoffs": [],
            "final_output": "",
            "duration_ms": None,
        }
        self._current_agent: str | None = None
        self._response_buffers: dict[str, list[str]] = {}
        self._start_time = datetime.now()
        self._agent_start_times: dict[str, datetime] = {}
        self._seen_tool_calls: set[str] = set()  # dedupe by call_id
        self.event_count = 0

    def _ensure_agent(self, name: str) -> None:
        """Ensure an agent entry exists in the trace."""
        if name and name not in self.trace["agents"]:
            self.trace["agents"][name] = {
                "instructions": AGENT_INSTRUCTIONS.get(name, ""),
                "tools_available": AGENT_TOOLS.get(name, []),
                "tool_calls": [],
                "output": "",
                "duration_ms": None,
            }

    def start_agent(self, name: str) -> None:
        """Mark an agent as active for manual continuation flows."""
        self._current_agent = name
        self._agent_start_times[name] = datetime.now()
        self._ensure_agent(name)
        if name not in self.trace["execution_order"]:
            self.trace["execution_order"].append(name)

    def finish_agent(self, name: str) -> None:
        """Flush buffered output and duration for a manually-run agent."""
        start = self._agent_start_times.pop(name, None)
        dur = round((datetime.now() - start).total_seconds() * 1000) if start else None
        if name in self.trace["agents"]:
            if dur and dur > 10:
                self.trace["agents"][name]["duration_ms"] = dur
            if name in self._response_buffers:
                text = "".join(self._response_buffers.pop(name))
                if text.strip():
                    self.trace["agents"][name]["output"] = text

    def record_handoff(self, source: str, target: str) -> None:
        """Append a handoff entry while preserving the existing trace schema."""
        self.trace["handoffs"].append({"from": str(source), "to": str(target)})

    def capture_agent_update(self, agent_name: str, data: AgentResponseUpdate) -> None:
        """Capture streaming text and tool activity from a direct agent run."""
        self._ensure_agent(agent_name)
        text = getattr(data, "text", "") or ""
        if text:
            if agent_name not in self._response_buffers:
                self._response_buffers[agent_name] = []
            self._response_buffers[agent_name].append(text)

        for content in (data.contents or []):
            name = getattr(content, "name", None)
            arguments = getattr(content, "arguments", None)
            result = getattr(content, "result", None)
            call_id = getattr(content, "call_id", None)

            if name and isinstance(name, str) and name.strip():
                dedup_key = f"{agent_name}:{call_id or name}"
                if dedup_key not in self._seen_tool_calls:
                    self._seen_tool_calls.add(dedup_key)
                    tool_entry = {
                        "tool": name,
                        "arguments": _safe_serialise(arguments),
                        "result": None,
                        "timestamp": datetime.now().isoformat(),
                    }
                    self.trace["agents"][agent_name]["tool_calls"].append(tool_entry)

            if result is not None:
                for tc in reversed(self.trace["agents"][agent_name]["tool_calls"]):
                    if tc["result"] is None:
                        tc["result"] = _safe_serialise(result)
                        break

    def capture(self, event: Any) -> None:
        """Process a single workflow event and extract useful data."""
        self.event_count += 1

        if not isinstance(event, WorkflowEvent):
            return

        # ── Agent invoked ──
        if event.type == "executor_invoked":
            executor_id = event.executor_id
            self._current_agent = executor_id
            self._agent_start_times[executor_id or "?"] = datetime.now()
            if executor_id:
                self._ensure_agent(executor_id)
                if executor_id not in self.trace["execution_order"]:
                    self.trace["execution_order"].append(executor_id)

        # ── Agent completed ──
        elif event.type == "executor_completed":
            executor_id = event.executor_id
            start = self._agent_start_times.pop(executor_id or "?", None)
            dur = round((datetime.now() - start).total_seconds() * 1000) if start else None
            if executor_id and executor_id in self.trace["agents"]:
                if dur and dur > 10:
                    self.trace["agents"][executor_id]["duration_ms"] = dur
                # Flush buffered streaming text
                if executor_id in self._response_buffers:
                    text = "".join(self._response_buffers.pop(executor_id))
                    if text.strip():
                        self.trace["agents"][executor_id]["output"] = text

        # ── Handoff ──
        elif event.type == "handoff_sent":
            source = getattr(event.data, "source", None)
            target = getattr(event.data, "target", None)
            self.trace["handoffs"].append({"from": str(source), "to": str(target)})

        # ── Agent streaming update ──
        # This is where the good stuff is: text chunks, tool calls, tool results
        elif event.type in ("data", "output"):
            data = event.data
            executor_id = event.executor_id or self._current_agent

            if isinstance(data, AgentResponseUpdate):
                # Buffer streaming text
                text = getattr(data, "text", "") or ""
                if text and executor_id:
                    if executor_id not in self._response_buffers:
                        self._response_buffers[executor_id] = []
                    self._response_buffers[executor_id].append(text)

                # Scan contents for tool calls and results
                for content in (data.contents or []):
                    name = getattr(content, "name", None)
                    arguments = getattr(content, "arguments", None)
                    result = getattr(content, "result", None)
                    call_id = getattr(content, "call_id", None)

                    # Tool call: name is a non-empty string
                    if name and isinstance(name, str) and name.strip():
                        dedup_key = f"{executor_id}:{call_id or name}"
                        if dedup_key not in self._seen_tool_calls:
                            self._seen_tool_calls.add(dedup_key)
                            self._ensure_agent(executor_id or "unknown")
                            tool_entry = {
                                "tool": name,
                                "arguments": _safe_serialise(arguments),
                                "result": None,
                                "timestamp": datetime.now().isoformat(),
                            }
                            if executor_id and executor_id in self.trace["agents"]:
                                self.trace["agents"][executor_id]["tool_calls"].append(tool_entry)

                    # Tool result: result is not None
                    if result is not None and executor_id and executor_id in self.trace["agents"]:
                        for tc in reversed(self.trace["agents"][executor_id]["tool_calls"]):
                            if tc["result"] is None:
                                tc["result"] = _safe_serialise(result)
                                break

    def set_final_output(self, output: str) -> None:
        """Set the final workflow output text."""
        self.trace["duration_ms"] = round(
            (datetime.now() - self._start_time).total_seconds() * 1000
        )
        # Flush remaining buffers into agent outputs
        for agent_name, chunks in self._response_buffers.items():
            if agent_name in self.trace["agents"] and not self.trace["agents"][agent_name]["output"]:
                text = "".join(chunks)
                if text.strip():
                    self.trace["agents"][agent_name]["output"] = text
        self._response_buffers.clear()

        # Use the provided output, or fall back to the last agent's output
        if output:
            self.trace["final_output"] = output
        else:
            for name in reversed(self.trace["execution_order"]):
                agent_output = self.trace["agents"].get(name, {}).get("output", "")
                if agent_output:
                    self.trace["final_output"] = agent_output
                    break

        # Remove agents that didn't do anything
        inactive = [
            name for name, agent in self.trace["agents"].items()
            if not agent["output"] and not agent["tool_calls"] and not agent["duration_ms"]
        ]
        for name in inactive:
            del self.trace["agents"][name]
            if name in self.trace["execution_order"]:
                self.trace["execution_order"].remove(name)

    def save(self, trace_dir: str = "traces") -> str:
        """Save the trace as a JSON file. Returns the file path."""
        os.makedirs(trace_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        mode = self.trace["mode"]
        filename = f"{trace_dir}/trace_{mode}_{ts}.json"
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(self.trace, f, indent=2, ensure_ascii=False, default=str)
        logger.info("📄 Trace saved: %s", filename)
        return filename

    def get_trace(self) -> dict[str, Any]:
        return self.trace

    def get_agent_output(self, name: str) -> str:
        """Return current output for an agent, including any unflushed stream buffer."""
        agent_output = self.trace["agents"].get(name, {}).get("output", "")
        if agent_output:
            return agent_output
        if name in self._response_buffers:
            return "".join(self._response_buffers[name])
        return ""

    def print_summary(self) -> None:
        """Print a compact run summary to console."""
        t = self.trace
        agents = " → ".join(t["execution_order"])
        dur = t.get("duration_ms", "?")
        print(f"  [ {agents} | {dur}ms ]\n")

    def summary(self) -> str:
        return (
            f"Events: {self.event_count} | "
            f"Agents: {' → '.join(self.trace['execution_order'])} | "
            f"Duration: {self.trace.get('duration_ms', '?')}ms"
        )


# ─── Helpers ───

def _safe_serialise(obj: Any) -> Any:
    if obj is None:
        return None
    if isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, dict):
        return {k: _safe_serialise(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_safe_serialise(v) for v in obj]
    try:
        return json.loads(str(obj))
    except (json.JSONDecodeError, TypeError):
        return str(obj)


def _truncate(text: str, max_len: int = 100) -> str:
    text = text.replace("\n", " ").strip()
    return text[:max_len] + "…" if len(text) > max_len else text


# ─── Backward compat alias ───
WorkflowEventLogger = WorkflowTracer
