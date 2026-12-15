"""Normalize Antigravity hook and stream-json tool calls. Hooks use macOS Python 3.9."""

from __future__ import annotations

from collections.abc import Iterator

TRIAL_FLAGS = [
    "--mode",
    "accept-edits",
    "--sandbox",
    "--settings",
    '{"toolPermission":"proceed-in-sandbox"}',
    "--output-format",
    "stream-json",
]

TOOLS = {
    "run_command": "Bash",
    "read_file": "Read",
    "view_file": "Read",
    "edit_file": "Edit",
    "replace_file_content": "Edit",
    "multi_replace_file_content": "MultiEdit",
    "write_file": "Write",
    "write_to_file": "Write",
    "grep_search": "Grep",
    "find_by_name": "Glob",
    "invoke_subagent": "Agent",
    "ask_question": "AskUserQuestion",
    "search_web": "WebSearch",
}


def tool_call(call: dict) -> dict:
    name = call.get("name", "")
    args = dict(call.get("args") or call.get("parameters") or {})
    for key in ("Path", "AbsolutePath", "TargetFile"):
        if key in args:
            args["file_path"] = args[key]
            break
    if "CommandLine" in args:
        args["command"] = args["CommandLine"]
    if "TypeName" in args:
        args["subagent_type"] = args["TypeName"]
    return {"name": TOOLS.get(name, name), "input": args}


def completed_steps(events: list[dict]) -> Iterator[tuple[dict | None, str]]:
    """The CLI sends ACTIVE updates before a single DONE event for each tool."""
    fragments = {}
    for event in events:
        step = event.get("step_update") or {}
        if step.get("step_type") == "agent_response":
            index = step.get("step_index")
            fragments.setdefault(index, []).append(step.get("text_delta") or "")
            if step.get("state") == "DONE":
                text = "".join(fragments.pop(index))
                if text:
                    yield None, text
        elif step.get("state") == "DONE":
            children = (step.get("subagent_info") or {}).get("subagents")
            if children:
                for child in children:
                    yield {"name": "Agent", "input": {"subagent_type": child.get("type_name")}}, ""
            elif step.get("step_type") == "tool":
                info = step.get("tool_info") or {"name": step.get("tool_name")}
                yield tool_call(info), info.get("output") or info.get("error") or ""


def session_result(events: list[dict]) -> dict:
    for event in reversed(events):
        if event.get("event") == "result":
            return event["result"]
    return {"status": "ERROR", "error": "agy returned no result"}
