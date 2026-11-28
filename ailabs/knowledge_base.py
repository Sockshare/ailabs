"""AiLabs Local RAG Knowledge Base (Powered by Local Ollama `nomic-embed-text` + Pure-Python Cosine Similarity).

Stores uploaded or workspace-indexed documents locally under `<app_data_dir>/knowledge_base/`,
chunks them with overlap, computes dense embeddings via Ollama `/api/embed` (falling back seamlessly
to deterministic pure-Python lexical TF vectorization when Ollama or an embedding model is offline),
and returns top-K cited excerpts for Prompting and standalone semantic search.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ailabs.brain import APP_DATA_DIR
from ailabs.providers import _ACTIVE_SETTINGS

KB_DIR = APP_DATA_DIR / "knowledge_base"
KB_INDEX_FILE = KB_DIR / "index.json"
DEFAULT_EMBED_MODEL = "nomic-embed-text:latest"
ALLOWED_TEXT_EXTS = {
    ".md", ".txt", ".py", ".js", ".ts", ".json", ".yaml", ".yml",
    ".html", ".css", ".sh", ".sql", ".go", ".rs", ".java", ".toml", ".cfg", ".ini", ".csv", ".xml",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_index() -> Dict[str, Any]:
    KB_DIR.mkdir(parents=True, exist_ok=True)
    if not KB_INDEX_FILE.is_file():
        return {"docs": [], "chunks": []}
    try:
        data = json.loads(KB_INDEX_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("docs", [])
            data.setdefault("chunks", [])
            return data
    except Exception:  # noqa: BLE001
        pass
    return {"docs": [], "chunks": []}


def _save_index(idx: Dict[str, Any]) -> None:
    KB_DIR.mkdir(parents=True, exist_ok=True)
    KB_INDEX_FILE.write_text(json.dumps(idx, ensure_ascii=False) + "\n", encoding="utf-8")


def _chunk_text(text: str, chunk_size: int = 750, overlap: int = 120) -> List[str]:
    clean = (text or "").replace("\r\n", "\n").strip()
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]
    chunks: List[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + chunk_size)
        if end < len(clean):
            nl = clean.rfind("\n", start + int(chunk_size * 0.55), end)
            if nl > start:
                end = nl
        piece = clean[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(clean):
            break
        start = max(end - overlap, start + 1)
    return chunks[:120]


def _embed_via_ollama(texts: List[str], model: str = DEFAULT_EMBED_MODEL) -> Optional[List[List[float]]]:
    """Call local Ollama `/api/embed` (batch) or fallback `/api/embeddings`."""
    if not texts:
        return []
    url = (_ACTIVE_SETTINGS.get("ollama_base_url") or "http://127.0.0.1:11434").rstrip("/")
    try:
        req = urllib.request.Request(
            f"{url}/api/embed",
            data=json.dumps({"model": model, "input": texts}).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "AiLabs/1.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        embs = body.get("embeddings")
        if isinstance(embs, list) and len(embs) == len(texts):
            return [[round(float(x), 5) for x in vec] for vec in embs]
    except Exception:  # noqa: BLE001
        return None
    return None


def _cosine(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    denom = math.sqrt(na) * math.sqrt(nb)
    return (dot / denom) if denom > 0.0 else 0.0


def _lexical_score(query: str, text: str) -> float:
    q_toks = set(re.findall(r"[a-z0-9_]{2,}", (query or "").lower()))
    if not q_toks:
        return 0.0
    t_toks = re.findall(r"[a-z0-9_]{2,}", (text or "").lower())
    if not t_toks:
        return 0.0
    t_set = set(t_toks)
    overlap = len(q_toks & t_set)
    if overlap == 0:
        return 0.0
    bonus = 0.25 if (query or "").strip().lower() in (text or "").lower() else 0.0
    return min(1.0, (overlap / len(q_toks)) * 0.75 + bonus)


def list_knowledge_docs() -> Dict[str, Any]:
    idx = _load_index()
    docs = idx.get("docs", [])
    chunks = idx.get("chunks", [])
    return {
        "docs": docs,
        "docs_count": len(docs),
        "chunks_count": len(chunks),
        "embed_model": DEFAULT_EMBED_MODEL,
        "storage_dir": str(KB_DIR),
    }


def add_knowledge_document(
    name: str,
    content: str,
    source_path: str = "",
    use_ollama_embeddings: bool = True,
) -> Dict[str, Any]:
    """Chunk, embed (via local Ollama `nomic-embed-text` or lexical fallback), and store a document."""
    clean_name = (name or "untitled.md").strip()
    chunks_txt = _chunk_text(content)
    if not chunks_txt:
        raise ValueError("Document content is empty.")

    embeddings: Optional[List[List[float]]] = None
    embed_mode = "lexical"
    if use_ollama_embeddings:
        embeddings = _embed_via_ollama(chunks_txt)
        if embeddings:
            embed_mode = f"ollama:{DEFAULT_EMBED_MODEL}"

    doc_id = str(uuid.uuid4())[:12]
    sha = hashlib.sha256(content.encode("utf-8", errors="ignore")).hexdigest()[:16]
    idx = _load_index()

    # Replace existing doc with same name & source_path cleanly
    idx["docs"] = [d for d in idx["docs"] if not (d.get("name") == clean_name and d.get("source_path") == source_path)]
    idx["chunks"] = [c for c in idx["chunks"] if not (c.get("doc_name") == clean_name and c.get("source_path") == source_path)]

    doc_meta = {
        "id": doc_id,
        "name": clean_name,
        "source_path": source_path,
        "size_bytes": len(content.encode("utf-8")),
        "chunks_count": len(chunks_txt),
        "embed_mode": embed_mode,
        "sha256": sha,
        "indexed_at": _now_iso(),
    }
    idx["docs"].insert(0, doc_meta)

    for i, ch_txt in enumerate(chunks_txt):
        entry: Dict[str, Any] = {
            "id": f"{doc_id}_{i}",
            "doc_id": doc_id,
            "doc_name": clean_name,
            "source_path": source_path,
            "chunk_index": i,
            "text": ch_txt,
        }
        if embeddings and i < len(embeddings):
            entry["embedding"] = embeddings[i]
        idx["chunks"].append(entry)

    _save_index(idx)
    return {"ok": True, "document": doc_meta, "stats": list_knowledge_docs()}


def add_knowledge_binary_document(
    filename: str,
    b64_data: str,
    use_ollama_embeddings: bool = True,
) -> Dict[str, Any]:
    """Parse a binary document (.pdf, .docx, .xlsx, .zip) or text upload and index into Local RAG."""
    from ailabs.doc_parser import extract_from_base64

    parsed = extract_from_base64(filename, b64_data)
    res = add_knowledge_document(
        name=parsed["filename"],
        content=parsed["text"],
        source_path=f"upload:{parsed['format']}:{parsed['parser']}",
        use_ollama_embeddings=use_ollama_embeddings,
    )
    res["parser"] = parsed["parser"]
    res["format"] = parsed["format"]
    res["chars"] = parsed["chars"]
    return res


def index_local_folder(folder_path: str, max_files: int = 25, use_ollama_embeddings: bool = True) -> Dict[str, Any]:
    """Index readable documentation, source code, and binary docs (.pdf, .docx, .xlsx) from a local folder."""
    from ailabs.doc_parser import BINARY_DOC_EXTS, extract_from_path

    target = Path(os.path.expanduser((folder_path or "").strip())).resolve()
    if not target.exists():
        raise FileNotFoundError(f"Path not found: {target}")

    supported_exts = ALLOWED_TEXT_EXTS | (BINARY_DOC_EXTS - {".zip"})
    files: List[Path] = []
    if target.is_file():
        files = [target]
    else:
        for p in sorted(target.rglob("*")):
            if len(files) >= max_files:
                break
            if not p.is_file():
                continue
            if any(part in p.parts for part in (".git", "__pycache__", "node_modules", ".ailabs_data")):
                continue
            ext = p.suffix.lower()
            if ext not in supported_exts:
                continue
            max_sz = 6_000_000 if ext in BINARY_DOC_EXTS else 150_000
            if p.stat().st_size > max_sz:
                continue
            files.append(p)

    indexed: List[Dict[str, Any]] = []
    for f in files:
        try:
            if f.suffix.lower() in BINARY_DOC_EXTS:
                txt = extract_from_path(f)["text"].strip()
            else:
                txt = f.read_text(encoding="utf-8", errors="ignore").strip()
        except Exception:
            continue
        if not txt:
            continue
        rel = str(f.relative_to(target)) if target.is_dir() else f.name
        res = add_knowledge_document(rel, txt, source_path=str(f), use_ollama_embeddings=use_ollama_embeddings)
        indexed.append(res["document"])

    return {"ok": True, "indexed_count": len(indexed), "indexed": indexed, "stats": list_knowledge_docs()}


def delete_knowledge_doc(doc_id: str) -> Dict[str, Any]:
    idx = _load_index()
    before = len(idx["docs"])
    idx["docs"] = [d for d in idx["docs"] if d.get("id") != doc_id]
    idx["chunks"] = [c for c in idx["chunks"] if c.get("doc_id") != doc_id]
    _save_index(idx)
    return {"deleted": len(idx["docs"]) < before, "stats": list_knowledge_docs()}


def search_knowledge_base(query: str, top_k: int = 4, use_ollama_embeddings: bool = True) -> Dict[str, Any]:
    """Hybrid semantic (Ollama `nomic-embed-text` cosine) + lexical retrieval across all indexed chunks."""
    idx = _load_index()
    chunks = idx.get("chunks", [])
    if not chunks or not (query or "").strip():
        return {"query": query, "results": [], "mode": "empty"}

    has_vecs = any("embedding" in c for c in chunks)
    q_vec: Optional[List[float]] = None
    mode = "lexical"
    if has_vecs and use_ollama_embeddings:
        q_embs = _embed_via_ollama([query])
        if q_embs and q_embs[0]:
            q_vec = q_embs[0]
            mode = f"hybrid:{DEFAULT_EMBED_MODEL}"

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for c in chunks:
        lex = _lexical_score(query, c.get("text", ""))
        vec_sim = _cosine(q_vec, c.get("embedding") or []) if (q_vec and c.get("embedding")) else 0.0
        score = (vec_sim * 0.72 + lex * 0.28) if q_vec else lex
        if score > 0.05:
            scored.append((score, c))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    results = [
        {
            "doc_id": c.get("doc_id"),
            "doc_name": c.get("doc_name"),
            "source_path": c.get("source_path") or "",
            "chunk_index": c.get("chunk_index", 0),
            "score": round(sc, 4),
            "text": c.get("text", ""),
        }
        for sc, c in scored[: max(1, min(10, int(top_k)))]
    ]
    return {"query": query, "mode": mode, "results": results}


def format_knowledge_context(search_res: Dict[str, Any]) -> str:
    rows = search_res.get("results") or []
    if not rows:
        return ""
    lines = ["<LOCAL_KNOWLEDGE_BASE_RESULTS>"]
    for i, r in enumerate(rows, 1):
        lines.append(f"[{i}] Document: {r['doc_name']} (chunk #{r['chunk_index']}, score={r['score']})")
        lines.append(r["text"])
        lines.append("")
    lines.append("</LOCAL_KNOWLEDGE_BASE_RESULTS>")
    return "\n".join(lines)
