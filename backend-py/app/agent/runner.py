import json
import re
import uuid
from dataclasses import dataclass, field

from app.agent.embeddings import embed_text
from app.agent.providers import LLMProvider, Message, build_provider_chain
from app.agent.tools import AGENT_TOOLS, execute_tool
from app.agent.vectorstore import upsert_incident
from app.db.postgres import execute
from app.routes.sse import broadcast

MAX_ITERATIONS = 8

SYSTEM_PROMPT = """You are an SRE (Site Reliability Engineer) AI agent for Stacklens.
You have been triggered because an anomaly was detected.
Your job is to investigate using the available tools, identify the root cause,
and write a concise post-mortem report.

Use tools to gather evidence. Consider checking find_similar_past_incidents early —
if this matches something seen before, its root cause is a strong lead worth
verifying against the current data rather than starting from zero.

When you have enough information, respond with a JSON object:
{
  "rootCause": "one paragraph explaining what went wrong and why",
  "postMortem": "markdown formatted post-mortem with sections: Summary, Timeline, Root Cause, Impact, Action Items"
}

Be specific: reference actual operation names, durations, and error counts from the data you gathered.
Do not speculate without data — use tools to verify your hypotheses."""


@dataclass
class AnomalyContext:
    service_id: str
    org_id: str | None
    type: str
    details: str
    sample_trace_ids: list[str] = field(default_factory=list)


async def run_agent(anomaly: AnomalyContext) -> None:
    chain = build_provider_chain()
    if not chain:
        print("[Agent] No providers configured (set GEMINI_API_KEY / OPENAI_API_KEY) — skipping")
        return

    for provider in chain:
        try:
            print(f"[Agent] Investigating {anomaly.type} on {anomaly.service_id} via {provider.name}")
            done = await _investigate(provider, anomaly)
            if done:
                return
        except Exception as err:  # noqa: BLE001
            print(f"[Agent] {provider.name} failed ({err}) — trying next provider")

    print("[Agent] All providers failed or gave no final answer")


async def _investigate(provider: LLMProvider, anomaly: AnomalyContext) -> bool:
    messages: list[Message] = [{
        "role": "user",
        "text": f"""Anomaly detected:
Service: {anomaly.service_id}
Type: {anomaly.type}
Details: {anomaly.details}
Sample trace IDs: {", ".join(anomaly.sample_trace_ids[:3])}

Please investigate and provide a root cause analysis.""",
    }]

    for _ in range(MAX_ITERATIONS):
        reply = await provider.chat(SYSTEM_PROMPT, messages, AGENT_TOOLS)

        if reply["type"] == "tool_call":
            name, args = reply["name"], reply["args"]
            print(f"[Agent] Tool call: {name}({json.dumps(args)})")
            try:
                result = await execute_tool(name, args)
            except Exception as err:  # noqa: BLE001
                result = {"error": str(err)}

            messages.append({"role": "assistant", "tool_call": reply})
            messages.append({"role": "tool", "id": reply["id"], "name": name, "result": result})
            continue

        await _save_incident(anomaly, reply["text"])
        return True

    print(f"[Agent] Reached max iterations ({MAX_ITERATIONS}) without final response")
    return False


async def _save_incident(anomaly: AnomalyContext, agent_response: str) -> None:
    root_cause = post_mortem = agent_response

    match = re.search(r"\{[\s\S]*\}", agent_response)
    if match:
        try:
            parsed = json.loads(match.group(0))
            root_cause = parsed.get("rootCause", agent_response)
            post_mortem = parsed.get("postMortem", agent_response)
        except json.JSONDecodeError:
            pass

    incident_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO incidents
             (id, service_id, type, detected_at, root_cause, post_mortem, related_trace_ids)
           VALUES ($1, $2, $3, NOW(), $4, $5, $6)""",
        incident_id, anomaly.service_id, anomaly.type,
        root_cause, post_mortem, anomaly.sample_trace_ids,
    )
    print(f"[Agent] Incident saved: {incident_id}")

    try:
        vector = await embed_text(f"{anomaly.type} on {anomaly.service_id}: {root_cause}")
        await upsert_incident(incident_id, vector, {
            "service_id": anomaly.service_id,
            "type": anomaly.type,
            "root_cause": root_cause,
        })
        await execute("UPDATE incidents SET embedding_id = $1 WHERE id = $1", incident_id)
    except Exception as err:  # noqa: BLE001
        print(f"[RAG] Failed to embed incident {incident_id}: {err}")

    if anomaly.org_id:
        broadcast(
            "incident",
            {
                "id": incident_id,
                "service_id": anomaly.service_id,
                "type": anomaly.type,
                "root_cause": root_cause,
            },
            org_id=anomaly.org_id,
        )
