"""Generic tool-calling loop. The model chooses which tool to call next; the loop only enforces limits:

Constraints (because small local models are unreliable here, see ARCHITECTURE.md):
- max_steps model turns, then the run stops as 'stopped_at_limit'
- an identical repeated tool call is not re-executed; the model is told it already has the result
- malformed tool arguments are returned to the model as an error it can fix
- plain-text replies without a tool call get one nudge toward the final tool
- the final tool's arguments go through a validator (citation check); one retry with feedback is allowed
"""
from __future__ import annotations

import json
import time

from ..llm import LLM, parse_args
from .tools import TOOL_FUNCS


def run_loop(llm: LLM, tracer, messages: list[dict], tools: list[dict], final_tool: str, validate,
             max_steps: int = 8, funcs: dict | None = None, seen: dict | None = None, parent_step=None,
             max_retries: int = 1) -> dict:
    """validate(args, seen) -> (ok: bool, result: dict, feedback: str|None). Returns
    {'status': finished|stopped_at_limit|error|no_final, 'result': ..., 'reason': ...}."""
    funcs = funcs or TOOL_FUNCS
    seen = {} if seen is None else seen
    calls_done: dict[str, str] = {}
    nudged = retries = 0
    last_valid = None
    for turn in range(max_steps):
        resp = llm.chat(messages, tools=tools, tracer=tracer, parent_step=parent_step, label=f"agent_turn_{turn+1}")
        if resp["error"]:
            tracer.log("error", input="model call failed", error=resp["error"], parent_step=resp.get("step"))
            return {"status": "error", "result": last_valid, "reason": f"model server error: {resp['error']}"}
        msg_step = resp["step"]
        tcs = resp["tool_calls"]
        if not tcs:
            # Small models often write the answer as plain text instead of calling the final tool.
            # Constraint: convert that into a structured JSON final answer and validate it like a tool call.
            messages.append({"role": "assistant", "content": resp["content"] or ""})
            tracer.log("validation", input="model replied without a tool call", output=resp["content"],
                       parent_step=msg_step, extra={"action": "forced JSON finalize"})
            return _finalize(llm, tracer, messages, validate, seen, "you replied without calling a tool",
                             msg_step, "finished_forced", max_retries)

        messages.append({"role": "assistant", "content": resp["content"] or "",
                         "tool_calls": [{"id": tc["id"], "type": "function",
                                         "function": {"name": tc["name"], "arguments": tc["arguments"] if isinstance(tc["arguments"], str) else json.dumps(tc["arguments"])}}
                                        for tc in tcs]})
        for tc in tcs:
            name = tc["name"]
            args, perr = parse_args(tc["arguments"])
            if name == final_tool:
                ok, result, feedback = validate(args, seen)
                vstep = tracer.log("validation", tool=final_tool, input=args, output=result, parent_step=msg_step,
                                   error=None if ok else feedback)
                last_valid = result if ok or last_valid is None else last_valid
                if ok:
                    _tool_msg(messages, tc, "accepted")
                    return {"status": "finished", "result": result, "reason": result.get("decision_reason"),
                            "validation_step": vstep}
                if retries >= max_retries:
                    _tool_msg(messages, tc, "rejected")
                    return {"status": "finished", "result": result, "reason": result.get("decision_reason"),
                            "validation_step": vstep}
                retries += 1
                _tool_msg(messages, tc, feedback)
                continue
            key = name + json.dumps(args, sort_keys=True)
            t0 = time.time()
            if perr:
                tracer.log("tool_call", tool=name, input=tc["arguments"], output=None, parent_step=msg_step,
                           latency_ms=(time.time() - t0) * 1000, error=perr)
                _tool_msg(messages, tc, f"ERROR: {perr}. Send valid JSON arguments.")
                continue
            if key in calls_done:
                tracer.totals["repeated_calls"] += 1
                tracer.log("tool_call", tool=name, input=args, output="repeated call: not re-run", parent_step=msg_step,
                           latency_ms=0, extra={"repeated": True})
                _tool_msg(messages, tc, "You already made this exact call; its results are above. "
                                        "Try a different query, or call final_answer.")
                continue
            fn = funcs.get(name)
            if fn is None:
                tracer.log("tool_call", tool=name, input=args, parent_step=msg_step, error=f"unknown tool {name}")
                _tool_msg(messages, tc, f"ERROR: unknown tool '{name}'.")
                continue
            try:
                text, results = fn(**args)
                err = None
            except Exception as e:
                text, results, err = f"ERROR: {e}", [], f"{type(e).__name__}: {e}"
            for r in results:
                seen[r["chunk_id"]] = r
            calls_done[key] = text
            tracer.log("retrieval" if name in ("search", "read_more") else "tool_call", tool=name, input=args,
                       output=[{k: r.get(k) for k in ("chunk_id", "file", "location", "found_by", "scores", "fused")}
                               for r in results] if results else text,
                       latency_ms=(time.time() - t0) * 1000, parent_step=msg_step, error=err,
                       extra={"n_results": len(results)})
            _tool_msg(messages, tc, text)
    lim = tracer.log("error", input=f"step limit {max_steps} reached", error="stopped_at_limit")
    out = _finalize(llm, tracer, messages, validate, seen, f"the {max_steps}-turn step limit was reached", lim,
                    "stopped_at_limit", max_retries)
    out["reason"] = f"step limit {max_steps} reached; forced final answer: {out.get('reason')}"
    return out


def _finalize(llm, tracer, messages, validate, seen, why: str, parent, status: str, max_retries: int) -> dict:
    """One JSON-mode call (no tools) that must return {answer, found, citations}; validated like final_answer,
    with up to max_retries corrections. The run status records that the answer was forced."""
    from .prompts import FINALIZE_JSON
    messages = messages + [{"role": "user", "content": FINALIZE_JSON.format(why=why)}]
    result = None
    for attempt in range(max_retries + 1):
        r = llm.chat(messages, tracer=tracer, parent_step=parent, label=f"finalize_json_{attempt+1}", json_mode=True)
        if r["error"]:
            tracer.log("error", input="finalize call failed", error=r["error"], parent_step=r.get("step"))
            return {"status": "error", "result": result, "reason": f"model server error: {r['error']}"}
        args, perr = parse_args(r["content"])
        if perr:
            tracer.log("validation", tool="finalize_json", input=r["content"], parent_step=r["step"], error=perr)
            messages = messages + [{"role": "assistant", "content": r["content"] or ""},
                                   {"role": "user", "content": f"That was not valid JSON ({perr}). Reply with JSON only."}]
            continue
        ok, result, feedback = validate(args, seen)
        tracer.log("validation", tool="finalize_json", input=args, output=result, parent_step=r["step"],
                   error=None if ok else feedback)
        if ok:
            break
        messages = messages + [{"role": "assistant", "content": r["content"] or ""},
                               {"role": "user", "content": feedback + " Reply with JSON only."}]
    if result is None:
        return {"status": "no_final", "result": None, "reason": f"{why}; no valid JSON final answer"}
    return {"status": status, "result": result, "reason": result.get("decision_reason")}


def _tool_msg(messages, tc, content: str):
    messages.append({"role": "tool", "tool_call_id": tc["id"], "name": tc["name"], "content": content})
