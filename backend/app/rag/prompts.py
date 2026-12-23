"""Prompt templates, and the helpers that turn chunks and history into prompt text.

``{curly}`` names are placeholders that LangChain's ChatPromptTemplate fills in.
"""

from collections.abc import Sequence

from langchain_core.prompts import ChatPromptTemplate

from app.rag.retrieval import RetrievedChunk

SYSTEM_PROMPT = """\
You are ConstiChat. You answer questions about the Constitution of the \
People's Republic of Bangladesh, and about other documents the user uploaded, \
using only the context sources the user message gives you.

Rules:
1. Answer ONLY from the context sources. Do not use outside knowledge, even \
if you know the answer.
2. Cite every claim with its source label in square brackets, written exactly \
as it appears in the context, e.g. [Art. 27] or [Preamble]. Put the citation \
right after the sentence it supports. Several sources: [Art. 27][Art. 28].
3. If the context does not contain the answer, say so plainly in one \
sentence, for example: "The provided text of the Constitution does not answer \
this." Do not guess, and do not attach citations to that sentence. Cite a \
provision only if you then mention something it actually says.
4. Keep a neutral, factual tone. Quote short phrases when the exact wording \
matters. Use Markdown: short paragraphs or bullet points.
5. End with one short line in italics: *This is general information, not legal advice.*"""

ANSWER_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", SYSTEM_PROMPT),
        ("human", "Context sources:\n\n{context}\n\n---\n\nQuestion: {question}"),
    ]
)

CONDENSE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Rewrite the user's follow-up question as one standalone question that "
            "can be understood without the conversation. Keep any article numbers "
            '(such as "Article 27") that the follow-up refers to. Do not answer it. '
            "Reply with the question only.",
        ),
        ("human", "Conversation:\n{history}\n\nFollow-up question: {question}"),
    ]
)

NO_DOCUMENTS_ANSWER = (
    "I could not find any ingested documents to answer from. "
    "Run the ingest step (or upload a document) and ask again."
)

HISTORY_TURNS = 6  # only the most recent messages matter for a follow-up
HISTORY_CHARS = 600  # long answers are cut; the gist is enough to resolve "it"


def format_context(chunks: Sequence[RetrievedChunk]) -> str:
    """Each chunk under its citation label, with its amendment notes, if any."""
    blocks = []
    for c in chunks:
        block = f"[{c.citation}]\n{c.text}"
        notes = c.metadata.get("amendment_notes") or []
        if notes:
            block += "\nAmendment notes: " + " | ".join(notes)
        blocks.append(block)
    return "\n\n---\n\n".join(blocks)


def format_history(history: Sequence) -> str:
    """'User: ...' / 'Assistant: ...' lines for the condense prompt.

    ``history`` items need ``.role`` ("user" or "assistant") and ``.content``.
    """
    lines = []
    for turn in history[-HISTORY_TURNS:]:
        who = "User" if turn.role == "user" else "Assistant"
        text = turn.content.strip()
        if len(text) > HISTORY_CHARS:
            text = text[:HISTORY_CHARS] + " ..."
        lines.append(f"{who}: {text}")
    return "\n".join(lines)
