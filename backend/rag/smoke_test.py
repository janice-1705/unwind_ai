from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

# Local disk-backed Qdrant (no Docker needed during development).
client = QdrantClient(path="qdrant_data")
COLLECTION_NAME = "unwind_smoke_test"

# Reset cleanly if you run this script more than once.
if client.collection_exists(COLLECTION_NAME):
    client.delete_collection(COLLECTION_NAME)

client.create_collection(
    collection_name=COLLECTION_NAME,
    vectors_config=VectorParams(size=3, distance=Distance.COSINE),
)

# Each point = id + embedding vector + payload metadata (used later for citations).
client.upsert(
    collection_name=COLLECTION_NAME,
    points=[
        PointStruct(
            id=1,
            vector=[1.0, 0.0, 0.0],
            payload={"source": "loops.md", "text": "Use range(n) for counted loops."},
        ),
        PointStruct(
            id=2,
            vector=[0.0, 1.0, 0.0],
            payload={"source": "lists.md", "text": "Use append() to add an item."},
        ),
    ],
)

# Newer qdrant-client versions use query_points() instead of the older search().
results = client.query_points(
    collection_name=COLLECTION_NAME,
    query=[0.9, 0.1, 0.0],
    limit=1,
).points

print("Top match score:", round(results[0].score, 4))
print("Top match payload:", results[0].payload)

# Explicitly release the local storage file lock.
client.close()