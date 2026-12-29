from dataclasses import dataclass
from pathlib import Path

from google import genai
from google.genai import types
from qdrant_client import QdrantClient

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

# Import shared constants so ingest and retrieval never drift out of sync.
from rag.ingest import BACKEND_DIR, COLLECTION_NAME, EMBED_MODEL, QDRANT_PATH


@dataclass
class RetrievedChunk:
    """One retrieved passage with similarity score and citation metadata."""

    source: str
    chunk_index: int
    line_start: int
    line_end: int
    score: float
    text: str

    @property
    def citation(self) -> str:
        return f"{self.source}:{self.line_start}-{self.line_end}"


class DocRetriever:
    """Embeds a query and searches the local Qdrant collection for doc chunks."""

    def __init__(
        self,
        qdrant_path: Path = QDRANT_PATH,
        collection_name: str = COLLECTION_NAME,
        embed_model: str = EMBED_MODEL,
        ai_client: genai.Client | None = None,
    ) -> None:
        self.collection_name = collection_name
        self.embed_model = embed_model
        self._ai_client = ai_client or genai.Client()
        self._qdrant = QdrantClient(path=str(qdrant_path))

        if not self._qdrant.collection_exists(self.collection_name):
            self._qdrant.close()
            raise RuntimeError(
                f"Collection '{self.collection_name}' not found at {qdrant_path}. "
                "Run 'python -m rag.ingest' first."
            )

    def _embed_query(self, query: str) -> list[float]:
        # Pass [query] to match the batch call shape verified in ingest.py.
        response = self._ai_client.models.embed_content(
            model=self.embed_model,
            contents=[query],
            config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY"),
        )
        if not response.embeddings:
            raise RuntimeError("Embedding API returned no vector for query.")
        return list(response.embeddings[0].values)

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        min_score: float = 0.0,
    ) -> list[RetrievedChunk]:
        """Return up to top_k chunks scoring at or above min_score."""
        if not query.strip():
            return []

        query_vector = self._embed_query(query)
        points = self._qdrant.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            limit=top_k,
        ).points

        hits: list[RetrievedChunk] = []
        for point in points:
            score = float(point.score)
            if score < min_score:
                continue

            payload = point.payload or {}
            hits.append(
                RetrievedChunk(
                    source=str(payload.get("source", "unknown")),
                    chunk_index=int(payload.get("chunk_index", -1)),
                    line_start=int(payload.get("line_start", 0)),
                    line_end=int(payload.get("line_end", 0)),
                    score=score,
                    text=str(payload.get("text", "")),
                )
            )
        return hits

    def close(self) -> None:
        self._qdrant.close()


if __name__ == "__main__":
    if load_dotenv is not None:
        load_dotenv(BACKEND_DIR / ".env")

    # Mix of in-scope Python questions and out-of-scope questions to measure the score gap.
    test_queries = [
        ("in-scope", "Why does list.sort() return None when I assign it to a variable?"),
        ("in-scope", "How do I avoid a KeyError when looking up a missing dictionary key?"),
        ("in-scope", "What is the difference between try, except, and finally?"),
        ("in-scope", "How does a for loop with range work?"),
        ("out-of-scope", "Why is my React useEffect hook running twice?"),
        ("out-of-scope", "How do I make creamy tomato pasta from scratch?"),
        ("hard-negative", "How do I read a JSON file in Python?"),
        ("hard-negative", "How does async/await work with asyncio?"),
        ("hard-negative", "Why is pandas giving me a SettingWithCopyWarning?"),
        ("vague", "my code doesn't work, what am I doing wrong?"),
    ]

    retriever = DocRetriever()
    try:
        for expected, query in test_queries:
            print(f"\n[{expected}] {query}")
            hits = retriever.retrieve(query, top_k=3, min_score=0.0)
            for rank, hit in enumerate(hits, start=1):
                preview = " ".join(hit.text.split())[:100]
                print(f"  {rank}. score={hit.score:.4f} | {hit.citation} | {preview}...")
    finally:
        retriever.close()