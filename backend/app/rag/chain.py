"""The RAG chain: condense (follow-ups only) -> retrieve -> prompt -> model.

LangChain pieces used here:

* ``ChatPromptTemplate`` fills the ``{placeholders}`` of a prompt.
* The ``|`` operator (LCEL) joins steps into one runnable:
  ``prompt | model | StrOutputParser()`` takes a dict and returns a string.
* ``StrOutputParser`` turns the model's message object into plain text.
"""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal

from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI
from langchain_postgres import PGVectorStore
from pydantic import BaseModel, Field

from app.config import Settings
from app.llm import retry_on_rate_limit
from app.rag.prompts import (
    ANSWER_PROMPT,
    CONDENSE_PROMPT,
    NO_DOCUMENTS_ANSWER,
    format_context,
    format_history,
)
from app.rag.retrieval import RetrievedChunk, retrieve, to_sources


class ChatTurn(BaseModel):
    """One earlier message of the conversation, as the frontend sends it."""

    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


@dataclass
class RagResult:
    answer: str
    standalone_question: str  # what was searched for (the question itself, if no history)
    chunks: list[RetrievedChunk]

    @property
    def sources(self) -> list[dict]:
        return to_sources(self.chunks)


class RagChain:
    def __init__(self, *, store: PGVectorStore, settings: Settings, llm: ChatOpenAI):
        self.store = store
        self.settings = settings
        self.answer_chain: Runnable = ANSWER_PROMPT | llm | StrOutputParser()
        self.condense_chain: Runnable = CONDENSE_PROMPT | llm | StrOutputParser()

    async def standalone_question(self, question: str, history: Sequence[ChatTurn]) -> str:
        """A follow-up like "and what about the President?" becomes a full question.

        Skipped when there is no history: the question already stands alone,
        and we save one model call.
        """
        if not history:
            return question
        inputs = {"history": format_history(history), "question": question}
        rewritten = await self._invoke(self.condense_chain, inputs)
        return rewritten.strip() or question

    async def prepare(
        self,
        question: str,
        history: Sequence[ChatTurn] = (),
        document_ids: Sequence[str] = (),
    ) -> tuple[str, list[RetrievedChunk]]:
        """Everything before the answer: the standalone question and its chunks.

        ``document_ids`` limits the search to those documents (empty: all of them).
        """
        standalone = await self.standalone_question(question, history)
        chunks = await retrieve(self.store, self.settings, standalone, document_ids=document_ids)
        return standalone, chunks

    def answer_inputs(self, standalone: str, chunks: list[RetrievedChunk]) -> dict:
        return {"context": format_context(chunks), "question": standalone}

    async def answer(self, question: str, history: Sequence[ChatTurn] = ()) -> RagResult:
        """Answer in one go (no streaming)."""
        standalone, chunks = await self.prepare(question, history)
        if not chunks:
            return RagResult(NO_DOCUMENTS_ANSWER, standalone, [])
        text = await self._invoke(self.answer_chain, self.answer_inputs(standalone, chunks))
        return RagResult(text.strip(), standalone, chunks)

    async def stream_answer(
        self, standalone: str, chunks: list[RetrievedChunk]
    ) -> AsyncIterator[str]:
        """Yield the answer piece by piece, as the model writes it."""
        stream, first = await self._start_stream(self.answer_inputs(standalone, chunks))
        if first is None:
            return
        yield first
        async for piece in stream:
            yield piece

    @retry_on_rate_limit  # on 429: wait 2, 4, 8, 16 s and try again
    async def _invoke(self, chain: Runnable, inputs: dict) -> str:
        return await chain.ainvoke(inputs)

    @retry_on_rate_limit
    async def _start_stream(self, inputs: dict) -> tuple[AsyncIterator[str], str | None]:
        """Open the model stream and wait for its first piece.

        The request is sent when we ask for the first piece, so a 429 shows
        up here, and the decorator can retry it. Once text has reached the
        user we must not retry: the answer would start over mid-sentence.
        """
        stream = aiter(self.answer_chain.astream(inputs))
        try:
            return stream, await anext(stream)
        except StopAsyncIteration:  # the model returned nothing at all
            return stream, None
