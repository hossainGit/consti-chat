"""The chat model, talking to the Experiential Labs gateway, plus a 429 retry policy.

The gateway is OpenAI-compatible, so LangChain's ``ChatOpenAI`` works with
just a different ``base_url``. Two settings matter here:

* ``use_responses_api=False``: always use ``/chat/completions``, the endpoint
  the gateway is known to support.
* ``max_retries=0``: the OpenAI client would retry on its own. We switch that
  off so the only retry logic is :data:`retry_on_rate_limit` below, which
  you can read and tune in one place.
"""

import openai
from langchain_openai import ChatOpenAI
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import Settings


def get_chat_model(settings: Settings, *, streaming: bool = True) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.CHAT_MODEL,
        base_url=settings.EXPLABS_BASE_URL,
        api_key=settings.EXPLABS_API_KEY,
        streaming=streaming,
        temperature=settings.LLM_TEMPERATURE,
        max_tokens=settings.LLM_MAX_TOKENS,
        max_retries=0,
        use_responses_api=False,
        stream_usage=True,  # report token usage at the end of a stream
    )


# Free-tier gateways answer "429 Too Many Requests" when we go too fast.
# Wait 2 s, 4 s, 8 s, 16 s between attempts (5 attempts in total), then give up
# and let the error reach the caller, which turns it into a friendly message.
retry_on_rate_limit = retry(
    retry=retry_if_exception_type(openai.RateLimitError),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(5),
    reraise=True,
)
