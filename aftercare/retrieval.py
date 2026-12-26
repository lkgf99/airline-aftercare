"""Optional dense + sparse rank fusion for an expanded, authorized policy corpus.

The default five-clause simulator uses sparse search. Dense retrieval is explicit
opt-in, requires a configured provider, and never changes executable eligibility.
"""
import math
import os

import httpx


def cosine(a, b):
    if len(a) != len(b) or not a:
        raise ValueError("Embedding dimensions mismatch")
    if not all(math.isfinite(x) for x in [*a, *b]):
        raise ValueError("Non-finite embedding")
    denom = math.sqrt(sum(x * x for x in a) * sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / denom if denom else 0.0


class CompatibleEmbeddings:
    def embed(self, texts):
        if os.getenv("AFTERCARE_EMBEDDING_ENABLED") != "1":
            raise ValueError("Embedding provider is not explicitly enabled")
        url, model = os.getenv("AFTERCARE_EMBEDDING_URL"), os.getenv("AFTERCARE_EMBEDDING_MODEL")
        if not url or not model:
            raise ValueError("Missing embedding URL/model")
        with httpx.Client(timeout=20, follow_redirects=False) as client:
            response = client.post(url, headers={"Authorization": f"Bearer {os.getenv('AFTERCARE_EMBEDDING_KEY', '')}"},
                                   json={"model": model, "input": texts})
            response.raise_for_status()
            rows = sorted(response.json()["data"], key=lambda x: x["index"])
        if len(rows) != len(texts):
            raise ValueError("Embedding response count mismatch")
        return [row["embedding"] for row in rows]


def hybrid_rank(query, sparse_docs, embedder, limit=5):
    if not sparse_docs:
        return []
    vectors = embedder.embed([query] + [d["title"] + "\n" + d["text"] for d in sparse_docs])
    if len(vectors) != len(sparse_docs) + 1:
        raise ValueError("Embedding count mismatch")
    similarities = [cosine(vectors[0], v) for v in vectors[1:]]
    dense_order = sorted(range(len(sparse_docs)), key=lambda i: -similarities[i])
    scores = {i: 1 / (60 + i + 1) for i in range(len(sparse_docs))}
    for rank, i in enumerate(dense_order, 1):
        scores[i] += 1 / (60 + rank)
    ranked = sorted(scores, key=lambda i: (-scores[i], -similarities[i]))[:limit]
    return [{**sparse_docs[i], "retrieval": "bm25_dense_rrf", "rrf": scores[i],
             "dense_similarity": similarities[i]} for i in ranked]
