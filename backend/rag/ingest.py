from pathlib import Path
import sys
import time

from google import genai
from google.genai import errors, types
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

try:
    # Loads GEMINI_API_KEY from backend/.env if python-dotenv is installed.
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

from rag.chunker import Chunk, chunk_text

# Resolve paths relative to backend/ so scripts and FastAPI share the same DB.
BACKEND_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = BACKEND_DIR / "docs"
QDRANT_PATH = BACKEND_DIR / "qdrant_data"

COLLECTION_NAME = "python_docs"
EMBED_MODEL = "gemini-embedding-001"
CHUNK_SIZE = 120
OVERLAP = 30
BATCH_SIZE = 20
BATCH_SLEEP_SECONDS = 16  # 4 batches/min * 20 chunks = 80/min (under the 100/min cap).
RETRY_WAIT_SECONDS = 65
MAX_RETRIES = 3


def load_and_chunk_docs(docs_dir: Path) -> list[Chunk]:
    """Read all .md/.txt files in docs_dir and split them into overlapping chunks."""
    if not docs_dir.exists():
        raise FileNotFoundError(f"Docs folder not found: {docs_dir}")

    files = sorted(
        p for p in docs_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".md", ".txt"}
    )
    if not files:
        raise ValueError(f"No .md or .txt files found in {docs_dir}")

    all_chunks: list[Chunk] = []
    print(f"Found {len(files)} doc files in {docs_dir}:")
    for path in files:
        # Explicit UTF-8 avoids UnicodeDecodeError on Windows with doc typography.
        text = path.read_text(encoding="utf-8")
        file_chunks = chunk_text(
            text=text,
            source=path.name,
            chunk_size=CHUNK_SIZE,
            overlap=OVERLAP,
        )
        print(f"  - {path.name}: {len(file_chunks)} chunks")
        all_chunks.extend(file_chunks)

    if not all_chunks:
        raise ValueError("Docs were found, but no non-empty chunks were produced.")

    print(f"Total chunks: {len(all_chunks)}")
    return all_chunks


def embed_texts(client: genai.Client, texts: list[str]) -> list[list[float]]:
    """Embed document chunks in small batches, paced for free-tier rate limits."""
    vectors: list[list[float]] = []

    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]

        for attempt in range(MAX_RETRIES + 1):
            try:
                # Mark these as stored documents; we'll use RETRIEVAL_QUERY at search time.
                response = client.models.embed_content(
                    model=EMBED_MODEL,
                    contents=batch,
                    config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
                )
                break
            except errors.ClientError as e:
                is_rate_limit = getattr(e, "code", None) == 429 or "429" in str(e)
                if not is_rate_limit or attempt == MAX_RETRIES:
                    raise
                print(
                    f"Rate limit (429) hit — waiting {RETRY_WAIT_SECONDS}s "
                    f"(retry {attempt + 1}/{MAX_RETRIES})..."
                )
                time.sleep(RETRY_WAIT_SECONDS)

        if not response.embeddings or len(response.embeddings) != len(batch):
            got = 0 if not response.embeddings else len(response.embeddings)
            raise RuntimeError(f"Expected {len(batch)} embeddings, got {got}")

        for emb in response.embeddings:
            vectors.append(list(emb.values))

        done = min(i + BATCH_SIZE, len(texts))
        print(f"Embedded {done}/{len(texts)} chunks")
        if done < len(texts):
            time.sleep(BATCH_SLEEP_SECONDS)

    return vectors


def main() -> None:
    dry_run = "--dry-run" in sys.argv

    if load_dotenv is not None:
        load_dotenv(BACKEND_DIR / ".env")

    chunks = load_and_chunk_docs(DOCS_DIR)
    if dry_run:
        print("\nDry run complete (no API calls made, Qdrant unchanged).")
        return

    # Reads GEMINI_API_KEY from environment (or backend/.env).
    ai_client = genai.Client()
    vectors = embed_texts(ai_client, [c.text for c in chunks])

    vector_size = len(vectors[0])
    print(f"Embedding vector size: {vector_size}")

    qdrant = QdrantClient(path=str(QDRANT_PATH))
    try:
        if qdrant.collection_exists(COLLECTION_NAME):
            qdrant.delete_collection(COLLECTION_NAME)

        qdrant.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )

        points = [
            PointStruct(
                id=idx,
                vector=vec,
                payload={
                    "source": chunk.source,
                    "chunk_index": chunk.chunk_index,
                    "line_start": chunk.line_start,
                    "line_end": chunk.line_end,
                    "text": chunk.text,
                },
            )
            for idx, (chunk, vec) in enumerate(zip(chunks, vectors))
        ]

        qdrant.upsert(collection_name=COLLECTION_NAME, points=points)
        print(
            f"Stored {len(points)} chunks in collection "
            f"'{COLLECTION_NAME}' at {QDRANT_PATH}"
        )
    finally:
        qdrant.close()


if __name__ == "__main__":
    main()