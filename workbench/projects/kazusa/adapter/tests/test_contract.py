"""Contract tests: OpenAI response shape + two-step tool loop (no network).

Recorded-fixture tests pinning the wire contract the adapter/router rely on:

- ``choices[0].message.content`` / ``tool_calls`` / ``usage`` passthrough.
- The two-step tool loop DeepSeek requires (Drive ``KAZUSA_PLAN.md`` §8):
  turn 1 returns ``tool_calls``; turn 2 sends the tool result back and gets
  a final answer. DeepSeek rejects turn 2 unless reasoning is disabled or
  replayed, so the request body must carry ``thinking: "disabled"``.

All offline: transports replay recorded fixtures, no network, no keys.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from adapter.config import AdapterConfig, Provider  # noqa: E402
from adapter.llm import ProviderAdapter  # noqa: E402
from adapter.router import Router, RouterConfig, ProviderSpec, ModelSpec  # noqa: E402

LOCAL = Provider(base_url="http://local:11434/v1", key="local-key", model="local-model")

# Recorded OpenAI-shaped fixtures (trimmed to the contract surface).
TOOL_CALL_FIXTURE = {
    "id": "chatcmpl-fixture-1",
    "object": "chat.completion",
    "model": "local-model",
    "choices": [{
        "index": 0,
        "finish_reason": "tool_calls",
        "message": {
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "call_fixture_1",
                "type": "function",
                "function": {"name": "get_weather", "arguments": '{"city": "Singapore"}'},
            }],
        },
    }],
    "usage": {"prompt_tokens": 42, "completion_tokens": 17, "total_tokens": 59},
}

FINAL_FIXTURE = {
    "id": "chatcmpl-fixture-2",
    "object": "chat.completion",
    "model": "local-model",
    "choices": [{
        "index": 0,
        "finish_reason": "stop",
        "message": {"role": "assistant", "content": "It is 31C and humid."},
    }],
    "usage": {"prompt_tokens": 88, "completion_tokens": 9, "total_tokens": 97},
}

TOOLS = [{
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get the current weather for a city.",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}},
    },
}]


class TestResponseShape(unittest.TestCase):
    def test_tool_calls_and_usage_pass_through(self):
        def transport(url, body, headers, timeout):
            return 200, {}, dict(TOOL_CALL_FIXTURE)

        adapter = ProviderAdapter(
            AdapterConfig(local=LOCAL), transport=transport, sleep=lambda _: None)
        result = adapter.complete(
            messages=[{"role": "user", "content": "weather in Singapore?"}],
            tools=TOOLS)
        msg = result["choices"][0]["message"]
        self.assertEqual(result["choices"][0]["finish_reason"], "tool_calls")
        self.assertEqual(msg["tool_calls"][0]["function"]["name"], "get_weather")
        self.assertEqual(msg["tool_calls"][0]["id"], "call_fixture_1")
        self.assertEqual(result["usage"]["total_tokens"], 59)

    def test_tools_sent_in_request_body(self):
        bodies = []

        def transport(url, body, headers, timeout):
            bodies.append(dict(body))
            return 200, {}, dict(TOOL_CALL_FIXTURE)

        adapter = ProviderAdapter(
            AdapterConfig(local=LOCAL), transport=transport, sleep=lambda _: None)
        adapter.complete(
            messages=[{"role": "user", "content": "weather?"}], tools=TOOLS)
        self.assertEqual(bodies[0]["tools"], TOOLS)


class TestTwoStepToolLoop(unittest.TestCase):
    def test_tool_result_round_trip_with_thinking_disabled(self):
        # DeepSeek rejects the 2nd tool turn unless reasoning is disabled
        # (or replayed). The loop must send thinking:"disabled" and accept
        # the tool-result message on turn 2.
        bodies = []
        fixtures = [TOOL_CALL_FIXTURE, FINAL_FIXTURE]

        def transport(url, body, headers, timeout):
            bodies.append(dict(body))
            return 200, {}, dict(fixtures[len(bodies) - 1])

        cfg = RouterConfig(
            providers=(ProviderSpec(name="p", base_url="http://x/v1", model="m"),),
            models=(ModelSpec("m"),),
        )
        router = Router(cfg, transport=transport, sleep=lambda _: None)

        turn1 = router.complete(
            messages=[{"role": "user", "content": "weather in Singapore?"}],
            thinking="disabled")
        tool_call = turn1["choices"][0]["message"]["tool_calls"][0]

        turn2 = router.complete(
            messages=[
                {"role": "user", "content": "weather in Singapore?"},
                {"role": "assistant", "content": None, "tool_calls": [tool_call]},
                {"role": "tool", "tool_call_id": tool_call["id"],
                 "content": '{"temp_c": 31, "humidity": 89}'},
            ],
            thinking="disabled")

        self.assertEqual(turn2["choices"][0]["message"]["content"], "It is 31C and humid.")
        # Both turns carried the DeepSeek-required flag.
        self.assertEqual(bodies[0].get("thinking"), "disabled")
        self.assertEqual(bodies[1].get("thinking"), "disabled")
        # Turn 2 actually sent the tool result back.
        roles = [m["role"] for m in bodies[1]["messages"]]
        self.assertEqual(roles, ["user", "assistant", "tool"])


if __name__ == "__main__":
    unittest.main()
