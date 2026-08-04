"""
rag_pipeline.py
----------------
RAG pipeline แบบ offline ทั้งหมด:
  1. DocumentLoader   - โหลดเอกสาร pdf / docx / txt จาก data/raw_documents/
  2. TextChunker       - ตัดข้อความเป็น chunk พร้อม overlap
  3. EmbeddingEngine   - แปลง chunk เป็น vector ด้วย embedding model (.gguf ผ่าน llama-cpp-python)
  4. VectorStore       - เก็บ/ค้น vector ด้วย ChromaDB (persist ลง disk ที่ data/vector_db/)
  5. RAGPipeline       - ประกอบทุกอย่างเป็น index_documents() และ retrieve()

Incremental indexing: เก็บ hash ของแต่ละไฟล์ไว้ใน index_manifest.json
เพื่อข้ามไฟล์ที่ไม่เปลี่ยนแปลง ไม่ต้อง re-embed ทุกครั้งที่รัน (ประหยัดเวลามากตอนมีเอกสารเยอะ)
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Any, Optional

import config

logger = config.logger

INDEX_MANIFEST_PATH = config.VECTOR_DB_DIR / "index_manifest.json"


class RAGPipelineError(Exception):
    """Error ที่เกี่ยวกับ RAG pipeline (โหลดเอกสาร, embed, หรือ vector store)"""
    pass


# ============================================================
# 1) Document Loader
# ============================================================
class DocumentLoader:
    """โหลดเอกสารจากไฟล์ pdf / docx / txt/md ให้เป็น plain text"""

    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}

    @staticmethod
    def load_pdf(path: Path) -> str:
        try:
            from pypdf import PdfReader
        except ImportError as e:
            raise RAGPipelineError("ไม่พบ package pypdf — ติดตั้งด้วย pip install pypdf") from e

        try:
            reader = PdfReader(str(path))
            texts = [page.extract_text() or "" for page in reader.pages]
            return "\n".join(texts)
        except Exception as e:
            raise RAGPipelineError(f"อ่านไฟล์ PDF ไม่สำเร็จ ({path.name}): {e}") from e

    @staticmethod
    def load_docx(path: Path) -> str:
        try:
            import docx
        except ImportError as e:
            raise RAGPipelineError("ไม่พบ package python-docx — ติดตั้งด้วย pip install python-docx") from e

        try:
            doc = docx.Document(str(path))
            paragraphs = [p.text for p in doc.paragraphs]
            # รวม text ในตารางด้วย (มักถูกลืม)
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if cell.text.strip():
                            paragraphs.append(cell.text)
            return "\n".join(paragraphs)
        except Exception as e:
            raise RAGPipelineError(f"อ่านไฟล์ DOCX ไม่สำเร็จ ({path.name}): {e}") from e

    @staticmethod
    def load_txt(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            raise RAGPipelineError(f"อ่านไฟล์ text ไม่สำเร็จ ({path.name}): {e}") from e

    @classmethod
    def load_file(cls, path: Path) -> str:
        ext = path.suffix.lower()
        if ext == ".pdf":
            return cls.load_pdf(path)
        elif ext == ".docx":
            return cls.load_docx(path)
        elif ext in (".txt", ".md"):
            return cls.load_txt(path)
        else:
            raise RAGPipelineError(f"ไม่รองรับไฟล์นามสกุล {ext} ({path.name})")

    @classmethod
    def load_all(cls, source_dir: Path) -> Dict[str, str]:
        """โหลดทุกไฟล์ที่รองรับในโฟลเดอร์ คืนค่าเป็น {filename: text}"""
        results: Dict[str, str] = {}
        if not source_dir.exists():
            logger.warning(f"ไม่พบโฟลเดอร์เอกสาร: {source_dir}")
            return results

        for path in sorted(source_dir.rglob("*")):
            if path.is_file() and path.suffix.lower() in cls.SUPPORTED_EXTENSIONS:
                try:
                    text = cls.load_file(path)
                    if text.strip():
                        results[path.name] = text
                    else:
                        logger.warning(f"ไฟล์ว่างหรืออ่านข้อความไม่ได้: {path.name}")
                except RAGPipelineError as e:
                    logger.error(str(e))
        return results


# ============================================================
# 2) Text Chunker
# ============================================================
class TextChunker:
    """ตัดข้อความยาวเป็น chunk เล็กๆ พร้อม overlap (นับหน่วยเป็นคำ/token โดยประมาณ)"""

    @staticmethod
    def clean_text(text: str) -> str:
        text = re.sub(r"\r\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        return text.strip()

    @staticmethod
    def chunk_text(
        text: str,
        chunk_size: Optional[int] = None,
        overlap: Optional[int] = None,
    ) -> List[str]:
        """
        แบ่งข้อความเป็น chunk ตามจำนวนคำ (word-based) พร้อม overlap
        เหมาะกับข้อความทั่วไป ถ้าต้องการความแม่นยำระดับ token ควรใช้ tokenizer ของโมเดลจริง
        """
        chunk_size = chunk_size or config.RAG_CHUNK_SIZE
        overlap = overlap or config.RAG_CHUNK_OVERLAP

        if overlap >= chunk_size:
            raise RAGPipelineError(
                f"RAG_CHUNK_OVERLAP ({overlap}) ต้องน้อยกว่า RAG_CHUNK_SIZE ({chunk_size})"
            )

        text = TextChunker.clean_text(text)
        words = text.split()

        if len(words) <= chunk_size:
            return [text] if text else []

        chunks: List[str] = []
        step = chunk_size - overlap
        start = 0
        while start < len(words):
            end = start + chunk_size
            chunk_words = words[start:end]
            chunks.append(" ".join(chunk_words))
            if end >= len(words):
                break
            start += step

        return chunks


# ============================================================
# 3) Embedding Engine
# ============================================================
class EmbeddingEngine:
    """
    Singleton wrapper รอบ embedding model (.gguf ผ่าน llama-cpp-python, embedding=True)
    แยก instance จาก LLM engine หลัก เพราะโหลดคนละโมเดล
    """

    _instance: Optional["EmbeddingEngine"] = None
    _instance_lock = threading.Lock()

    def __init__(self) -> None:
        self._model = None
        self._model_lock = threading.Lock()
        self._loaded = False

    def load(self) -> None:
        if self._loaded:
            return

        with self._model_lock:
            if self._loaded:
                return

            if config.EMBEDDING_MODEL_PATH is None or not config.EMBEDDING_MODEL_PATH.exists():
                raise RAGPipelineError(
                    f"ไม่พบไฟล์ embedding model ที่ {config.EMBEDDING_MODEL_PATH}\n"
                    f"เช็คว่าวางไฟล์ .gguf ไว้ที่ backend/models/embeddings/ และตั้งชื่อใน "
                    f"EMBEDDING_MODEL_FILENAME ใน .env ให้ตรงแล้ว"
                )

            try:
                from llama_cpp import Llama
            except ImportError as e:
                raise RAGPipelineError(
                    "ไม่พบ package llama-cpp-python (ดู get_prebuilt_wheel.md สำหรับวิธีติดตั้ง offline)"
                ) from e

            logger.info(f"Loading embedding model: {config.EMBEDDING_MODEL_PATH} ...")
            t0 = time.time()
            try:
                self._model = Llama(
                    model_path=str(config.EMBEDDING_MODEL_PATH),
                    embedding=True,
                    n_threads=config.LLM_N_THREADS,
                    verbose=False,
                )
            except Exception as e:
                raise RAGPipelineError(f"โหลด embedding model ไม่สำเร็จ: {e}") from e

            self._loaded = True
            logger.info(f"Embedding model loaded in {time.time() - t0:.1f}s")

    def embed(self, texts: List[str]) -> List[List[float]]:
        """แปลง list ของข้อความเป็น list ของ embedding vector"""
        if not self._loaded:
            self.load()

        if not texts:
            return []

        try:
            result = self._model.create_embedding(texts)
            # llama-cpp-python คืนค่ารูปแบบ {"data": [{"embedding": [...]}, ...]}
            return [item["embedding"] for item in result["data"]]
        except Exception as e:
            raise RAGPipelineError(f"สร้าง embedding ไม่สำเร็จ: {e}") from e


def get_embedding_engine() -> EmbeddingEngine:
    if EmbeddingEngine._instance is None:
        with EmbeddingEngine._instance_lock:
            if EmbeddingEngine._instance is None:
                EmbeddingEngine._instance = EmbeddingEngine()
    return EmbeddingEngine._instance


# ============================================================
# 4) Vector Store (ChromaDB)
# ============================================================
class VectorStore:
    """wrapper รอบ ChromaDB persistent collection"""

    def __init__(self) -> None:
        self._client = None
        self._collection = None

    def _ensure_client(self) -> None:
        if self._client is not None:
            return
        try:
            import chromadb
        except ImportError as e:
            raise RAGPipelineError("ไม่พบ package chromadb — pip install chromadb") from e

        config.VECTOR_DB_DIR.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(config.VECTOR_DB_DIR))
        self._collection = self._client.get_or_create_collection(
            name=config.CHROMA_COLLECTION_NAME
        )

    def add(
        self,
        ids: List[str],
        texts: List[str],
        embeddings: List[List[float]],
        metadatas: List[Dict[str, Any]],
    ) -> None:
        self._ensure_client()
        if not ids:
            return
        # Chroma upsert เพื่อรองรับกรณี re-index ไฟล์เดิม (id ซ้ำจะถูกอัปเดตแทนที่จะ error)
        self._collection.upsert(
            ids=ids, documents=texts, embeddings=embeddings, metadatas=metadatas
        )

    def delete_by_source(self, source_filename: str) -> None:
        """ลบ chunk ทั้งหมดของไฟล์นี้ (ใช้ตอน re-index ไฟล์ที่เปลี่ยนแปลง)"""
        self._ensure_client()
        self._collection.delete(where={"source": source_filename})

    def query(self, embedding: List[float], top_k: int) -> Dict[str, Any]:
        self._ensure_client()
        return self._collection.query(query_embeddings=[embedding], n_results=top_k)

    def count(self) -> int:
        self._ensure_client()
        return self._collection.count()


# ============================================================
# 5) RAG Pipeline (high-level orchestration)
# ============================================================
@dataclass
class RetrievedChunk:
    text: str
    source: str
    score: float
    metadata: Dict[str, Any] = field(default_factory=dict)


class RAGPipeline:
    def __init__(self) -> None:
        self.embedder = get_embedding_engine()
        self.store = VectorStore()

    # --------------------------------------------------------
    # Indexing
    # --------------------------------------------------------
    @staticmethod
    def _file_hash(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    @staticmethod
    def _load_manifest() -> Dict[str, str]:
        if INDEX_MANIFEST_PATH.exists():
            try:
                return json.loads(INDEX_MANIFEST_PATH.read_text(encoding="utf-8"))
            except Exception:
                logger.warning("index_manifest.json เสีย — เริ่ม manifest ใหม่")
        return {}

    @staticmethod
    def _save_manifest(manifest: Dict[str, str]) -> None:
        config.VECTOR_DB_DIR.mkdir(parents=True, exist_ok=True)
        INDEX_MANIFEST_PATH.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def index_documents(
        self,
        source_dir: Optional[Path] = None,
        force_reindex: bool = False,
    ) -> Dict[str, int]:
        """
        โหลดเอกสารทั้งหมดจาก source_dir -> chunk -> embed -> เก็บลง vector store
        ข้ามไฟล์ที่ไม่เปลี่ยนแปลง (เช็คจาก hash) เว้นแต่ force_reindex=True
        คืนค่าสถิติ: {"indexed": n, "skipped": n, "chunks": n}
        """
        source_dir = source_dir or config.RAW_DOCUMENTS_DIR
        manifest = {} if force_reindex else self._load_manifest()

        documents = DocumentLoader.load_all(source_dir)
        if not documents:
            logger.warning(f"ไม่พบเอกสารให้ index ใน {source_dir}")
            return {"indexed": 0, "skipped": 0, "chunks": 0}

        stats = {"indexed": 0, "skipped": 0, "chunks": 0}
        new_manifest = dict(manifest)

        for filename, text in documents.items():
            file_hash = self._file_hash(text)

            if not force_reindex and manifest.get(filename) == file_hash:
                logger.info(f"ข้ามไฟล์ (ไม่เปลี่ยนแปลง): {filename}")
                stats["skipped"] += 1
                continue

            logger.info(f"กำลัง index: {filename}")
            chunks = TextChunker.chunk_text(text)
            if not chunks:
                logger.warning(f"ไม่มีเนื้อหาให้ chunk: {filename}")
                continue

            # เก็บสำเนา processed text ไว้ตรวจสอบย้อนหลังได้ (audit trail)
            processed_path = config.PROCESSED_DIR / f"{Path(filename).stem}.txt"
            config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
            processed_path.write_text(text, encoding="utf-8")

            # ลบ chunk เดิมของไฟล์นี้ก่อน (กรณี re-index ไฟล์ที่เปลี่ยนแปลง จำนวน chunk อาจไม่เท่าเดิม)
            try:
                self.store.delete_by_source(filename)
            except Exception:
                pass  # ไฟล์ใหม่ที่ยังไม่เคย index มาก่อนจะไม่มีอะไรให้ลบ ข้ามได้

            embeddings = self.embedder.embed(chunks)
            ids = [f"{filename}::chunk_{i}" for i in range(len(chunks))]
            metadatas = [
                {"source": filename, "chunk_index": i, "total_chunks": len(chunks)}
                for i in range(len(chunks))
            ]

            self.store.add(ids=ids, texts=chunks, embeddings=embeddings, metadatas=metadatas)

            new_manifest[filename] = file_hash
            stats["indexed"] += 1
            stats["chunks"] += len(chunks)

        self._save_manifest(new_manifest)
        logger.info(
            f"Index เสร็จสิ้น: indexed={stats['indexed']}, "
            f"skipped={stats['skipped']}, total_chunks={stats['chunks']}"
        )
        return stats

    # --------------------------------------------------------
    # Retrieval
    # --------------------------------------------------------
    def retrieve(self, query: str, top_k: Optional[int] = None) -> List[RetrievedChunk]:
        """ค้นหา chunk ที่เกี่ยวข้องกับ query มากที่สุด"""
        top_k = top_k or config.RAG_TOP_K

        if self.store.count() == 0:
            logger.warning("Vector store ว่างเปล่า — ยังไม่ได้ index เอกสารใดๆ")
            return []

        query_embedding = self.embedder.embed([query])[0]
        results = self.store.query(query_embedding, top_k=top_k)

        retrieved: List[RetrievedChunk] = []
        docs = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        for text, meta, distance in zip(docs, metadatas, distances):
            # ChromaDB คืนค่าเป็นระยะห่าง (ยิ่งน้อยยิ่งใกล้) แปลงเป็น similarity score (ยิ่งมากยิ่งดี)
            score = 1.0 / (1.0 + distance)
            retrieved.append(
                RetrievedChunk(text=text, source=meta.get("source", "unknown"), score=score, metadata=meta)
            )

        return retrieved

    def build_context(self, query: str, top_k: Optional[int] = None) -> str:
        """
        สร้าง context string จาก retrieved chunks พร้อมระบุแหล่งที่มา
        เอาไปต่อกับ prompt ของ LLM ได้เลย
        """
        chunks = self.retrieve(query, top_k=top_k)
        if not chunks:
            return ""

        parts = []
        for i, c in enumerate(chunks, 1):
            parts.append(f"[อ้างอิง {i} - {c.source}]\n{c.text}")
        return "\n\n".join(parts)


# ============================================================
# Self-test — รันไฟล์นี้ตรงๆ เพื่อทดสอบทั้ง pipeline
# ใช้คำสั่ง: python rag_pipeline.py
# ============================================================
if __name__ == "__main__":
    import sys

    print("=" * 60)
    print("RAG Pipeline - Self Test")
    print("=" * 60)

    try:
        pipeline = RAGPipeline()

        print(f"\nกำลัง index เอกสารจาก: {config.RAW_DOCUMENTS_DIR}")
        stats = pipeline.index_documents()
        print(f"ผลลัพธ์: {stats}")

        if stats["indexed"] == 0 and stats["skipped"] == 0:
            print("\n⚠ ไม่มีเอกสารใน raw_documents/ — ใส่ไฟล์ .pdf/.docx/.txt ก่อนทดสอบ retrieve")
            sys.exit(0)

        test_query = "สรุปเนื้อหาสำคัญ"
        print(f"\nQuery ทดสอบ: {test_query}")
        results = pipeline.retrieve(test_query)
        for i, r in enumerate(results, 1):
            print(f"\n[{i}] source={r.source} score={r.score:.3f}")
            print(f"    {r.text[:150]}...")

        print("\n✓ Self-test ผ่าน")

    except RAGPipelineError as e:
        print(f"\n✗ RAG Pipeline Error:\n{e}")
        sys.exit(1)