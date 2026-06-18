"""Smoke test for the configured LLM endpoint.

Skips automatically when OPENAI_API_KEY is not set, so the suite still runs
offline. Uses whatever endpoint/model the environment configures.
"""
import os

import pytest
from openai import OpenAI


@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")
def test_llm_endpoint_reachable():
    client = OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
    )
    response = client.responses.create(
        model=os.getenv("MODEL_NAME", "gpt-5-nano"),
        input="Reply with exactly: OK",
        max_output_tokens=512,
    )
    assert response.output_text is not None
