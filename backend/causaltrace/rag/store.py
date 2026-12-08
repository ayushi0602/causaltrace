"""Document vector store: LangChain text splitting + Sentence Transformers + FAISS.

Embeddings are L2-normalised, so FAISS inner product = cosine similarity.
The index, embeddings and chunk metadata are persisted in CT_INDEX_DIR.
"""
from __future__ import annotations

import json
import logging
import threading

import numpy as np

from causaltrace.config import get_settings
from causaltrace.knowledge import causes_mentioned

log = logging.getLogger(__name__)
_MODEL = None
_MODEL_LOCK = threading.Lock()


def get_embedder():
    global _MODEL
    with _MODEL_LOCK:
        if _MODEL is None:
            from sentence_transformers import SentenceTransformer

            name = get_settings().embedding_model
            log.info("Loading embedding model %s", name)
            _MODEL = SentenceTransformer(name, device="cpu")
    return _MODEL


def embed(texts: list[str]) -> np.ndarray:
    vecs = get_embedder().encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(vecs, dtype="float32")


def chunk_text(text: str) -> list[str]:
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    s = get_settings()
    splitter = RecursiveCharacterTextSplitter(chunk_size=s.chunk_size, chunk_overlap=s.chunk_overlap,
                                              separators=["\n\n", "\n", ". ", " ", ""])
    return [c.strip() for c in splitter.split_text(text) if len(c.strip()) > 30]


class VectorStore:
    def __init__(self) -> None:
        self.dir = get_settings().index_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.meta: list[dict] = []
        self.vectors = np.zeros((0, 384), dtype="float32")
        self.index = None
        self._load()

    # -- persistence
    def _load(self) -> None:
        mp, vp = self.dir / "chunks.json", self.dir / "vectors.npy"
        if mp.exists() and vp.exists():
            self.meta = json.loads(mp.read_text())
            self.vectors = np.load(vp)
            self._rebuild_index()

    def _save(self) -> None:
        (self.dir / "chunks.json").write_text(json.dumps(self.meta))
        np.save(self.dir / "vectors.npy", self.vectors)

    def _rebuild_index(self) -> None:
        import faiss

        self.index = faiss.IndexFlatIP(self.vectors.shape[1])
        if len(self.vectors):
            self.index.add(self.vectors)

    # -- mutation
    def add_document(self, name: str, text: str, doc_type: str) -> tuple[int, list[str]]:
        chunks = chunk_text(text)
        if not chunks:
            return 0, []
        vecs = embed(chunks)
        if self.vectors.shape[1] != vecs.shape[1]:
            self.vectors = np.zeros((0, vecs.shape[1]), dtype="float32")
        for i, c in enumerate(chunks):
            self.meta.append({"document": name, "doc_type": doc_type, "chunk": i, "text": c, "causes": causes_mentioned(c)})
        self.vectors = np.vstack([self.vectors, vecs])
        self._rebuild_index()
        self._save()
        return len(chunks), sorted(set(causes_mentioned(text)))

    def remove_document(self, name: str) -> None:
        keep = [i for i, m in enumerate(self.meta) if m["document"] != name]
        self.meta = [self.meta[i] for i in keep]
        self.vectors = self.vectors[keep] if keep else np.zeros((0, self.vectors.shape[1]), dtype="float32")
        self._rebuild_index()
        self._save()

    def clear(self) -> None:
        self.meta, self.vectors = [], np.zeros((0, self.vectors.shape[1]), dtype="float32")
        self._rebuild_index()
        self._save()

    # -- query
    def search(self, query: str, k: int | None = None) -> list[dict]:
        if not self.meta or self.index is None:
            return []
        k = min(k or get_settings().retrieval_k, len(self.meta))
        scores, idx = self.index.search(embed([query]), k)
        return [{**self.meta[i], "score": round(float(s), 4)} for s, i in zip(scores[0], idx[0]) if i >= 0]

    def __len__(self) -> int:
        return len(self.meta)


_STORE: VectorStore | None = None


def get_store() -> VectorStore:
    global _STORE
    if _STORE is None:
        _STORE = VectorStore()
    return _STORE
