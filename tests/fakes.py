"""정해진 응답을 차례로 돌려주는 가짜 모델."""

import json
from collections.abc import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field


class FakeLlm(BaseLlm):
    model: str = "fake"
    responses: list[str]
    requests: list[LlmRequest] = Field(default_factory=list)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self.requests.append(llm_request)
        text = self.responses[len(self.requests) - 1]
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=text)]),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=10,
                candidates_token_count=3,
                total_token_count=13,
            ),
        )


def sel(*tables: str) -> str:
    return json.dumps({"tables": list(tables)})


def ans(sql: str) -> str:
    return json.dumps({"sql": sql})


def system_text(request: LlmRequest) -> str:
    return str(request.config.system_instruction)
