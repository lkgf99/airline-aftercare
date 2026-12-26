import pytest

from aftercare.retrieval import CompatibleEmbeddings, cosine, hybrid_rank


def test_dense_sparse_rank_fusion_preserves_evidence():
    class Fake:
        def embed(self, texts):
            return [[1, 0], [0, 1], [1, 0]]

    docs = [{"id": "A", "title": "a", "text": "a", "source": "a@v1"},
            {"id": "B", "title": "b", "text": "b", "source": "b@v1"}]
    ranked = hybrid_rank("query", docs, Fake())
    assert ranked[0]["id"] == "B"
    assert ranked[0]["source"] == "b@v1"
    assert ranked[0]["retrieval"] == "bm25_dense_rrf"


def test_embedding_no_implicit_network(monkeypatch):
    monkeypatch.delenv("AFTERCARE_EMBEDDING_ENABLED", raising=False)
    with pytest.raises(ValueError, match="explicitly"):
        CompatibleEmbeddings().embed(["text"])


@pytest.mark.parametrize("a,b", [([1], [1, 2]), ([float('nan')], [1])])
def test_invalid_embeddings_rejected(a, b):
    with pytest.raises(ValueError):
        cosine(a, b)
