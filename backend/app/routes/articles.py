"""GET /articles/{article_no}: the full text of one article (for the side sheet)."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text

router = APIRouter(tags=["articles"])

# upper() on both sides: "2a" finds "2A", and "preamble" finds "Preamble".
ARTICLE_SQL = text(
    """
    SELECT a.article_no, a.article_title, a.part, a.body, a.amendment_notes,
           d.title AS doc_title
    FROM articles a
    JOIN documents d ON d.id = a.document_id
    WHERE upper(a.article_no) = upper(:no)
    ORDER BY d.created_at
    LIMIT 1
    """
)


class Article(BaseModel):
    article_no: str
    article_title: str | None
    part: str | None
    body: str
    amendment_notes: list[str]
    doc_title: str


@router.get("/articles/{article_no}", response_model=Article)
async def get_article(article_no: str, request: Request) -> Article:
    async with request.app.state.read_engine.connect() as conn:
        row = (await conn.execute(ARTICLE_SQL, {"no": article_no.strip()})).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Article {article_no} not found.")
    return Article(**row)
