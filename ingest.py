# ingest.py
# ─────────────────────────────────────────────────────────────────────────────
# Tier 2 Document Ingestion and Chunking Pipeline.
# UPDATED: Implements Numpy Memory Caching, Batch Embeddings, Chunk Deduplication,
# Tag-Filtered Retrieval, and Centralized DB Connection Pooling.
# ─────────────────────────────────────────────────────────────────────────────

import os
import re
import json
import hashlib
import threading
from datetime import datetime
import numpy as np
from google import genai

# --- CENTRALIZED CONFIG & DB POOL ---
import config

# --- IN-MEMORY VECTOR CACHE ---
_vector_cache = {}  # Format: { id: (numpy_array, tags, source_file, content, session_id) }
_cache_initialized = False
_cache_lock = threading.Lock()

def init_memory_tables():
    """Ensures the semantic chunk storage table is ready with the updated schema."""
    lock = config.get_db_lock()
    with lock:
        try:
            conn = config.get_db_connection()
            cursor = conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            # UPDATED: Added chunk_hash for deduplication and session_id for episodic isolation
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS semantic_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    source_file TEXT,
                    chunk_index INTEGER,
                    content TEXT,
                    tags TEXT,
                    chunk_hash TEXT UNIQUE,
                    session_id TEXT,
                    embedding TEXT
                );
            """)
            conn.commit()
            print("📁 [DATABASE MATRIX]: 'semantic_memory' vector store verified and active.")
        except Exception as e:
            print(f"🚨 [DB INIT FAULT]: {e}")

def _load_vector_cache():
    """Loads all vectors into a Numpy array cache for high-speed retrieval."""
    global _vector_cache, _cache_initialized
    lock = config.get_db_lock()
    
    with lock:
        conn = config.get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, embedding, tags, source_file, content, session_id FROM semantic_memory WHERE embedding IS NOT NULL")
        rows = cursor.fetchall()
        
    with _cache_lock:
        _vector_cache.clear()
        for row_id, emb_str, tags, source_file, content, session_id in rows:
            try:
                emb_arr = np.array(json.loads(emb_str), dtype=np.float32)
                # Normalize vector on load for faster dot-product similarity later
                norm = np.linalg.norm(emb_arr)
                if norm > 0:
                    emb_arr = emb_arr / norm
                _vector_cache[row_id] = (emb_arr, tags, source_file, content, session_id)
            except Exception:
                pass
        _cache_initialized = True

def chunk_text(text: str, chunk_size: int = 800) -> list:
    """Intelligently splits text by paragraphs and sentences rather than arbitrary characters."""
    chunks = []
    paragraphs = re.split(r'\n\n+', text.strip())
    current_chunk = ""
    
    for p in paragraphs:
        if len(current_chunk) + len(p) < chunk_size:
            current_chunk += p + "\n\n"
        else:
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
            # If a single paragraph violates the ceiling, fall back to sentence boundaries
            if len(p) >= chunk_size:
                sentences = re.split(r'(?<=[.!?]) +', p)
                curr_s = ""
                for s in sentences:
                    if len(curr_s) + len(s) < chunk_size:
                        curr_s += s + " "
                    else:
                        if curr_s.strip(): chunks.append(curr_s.strip())
                        curr_s = s + " "
                if curr_s.strip(): chunks.append(curr_s.strip())
                current_chunk = ""
            else:
                current_chunk = p + "\n\n"
                
    if current_chunk.strip():
        chunks.append(current_chunk.strip())
    return chunks

def ingest_document(file_path: str, tags: str = "document") -> bool:
    """Parses, chunks, deduplicates, and batch-embeds a local reference document."""
    if not os.path.exists(file_path):
        print(f"🔴 [INGEST FAULT]: File not found at target sector: {file_path}")
        return False
        
    try:
        filename = os.path.basename(file_path)
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            raw_text = f.read()
            
        chunks = chunk_text(raw_text)
        if not chunks:
            return False
            
        print(f"⚡ [INGEST MATRIX]: Fragmented '{filename}' into {len(chunks)} conceptual zones.")
        
        # --- DEDUPLICATION ---
        chunk_data = []
        hashes_to_check = []
        for idx, chunk in enumerate(chunks):
            c_hash = hashlib.sha256(chunk.encode('utf-8')).hexdigest()
            chunk_data.append((idx, chunk, c_hash))
            hashes_to_check.append(c_hash)
            
        lock = config.get_db_lock()
        with lock:
            conn = config.get_db_connection()
            cursor = conn.cursor()
            placeholders = ','.join(['?'] * len(hashes_to_check))
            cursor.execute(f"SELECT chunk_hash FROM semantic_memory WHERE chunk_hash IN ({placeholders})", hashes_to_check)
            existing_hashes = {row[0] for row in cursor.fetchall()}
            
        new_chunks = [item for item in chunk_data if item[2] not in existing_hashes]
        
        if not new_chunks:
            print(f"🟢 [INGESTION SKIPPED]: All chunks from '{filename}' already exist in vector store.")
            return True
            
        # --- BATCH EMBEDDING ---
        client = config.get_genai_client()
        timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        batch_size = 50 
        
        for i in range(0, len(new_chunks), batch_size):
            batch = new_chunks[i:i+batch_size]
            texts = [item[1] for item in batch]
            
            response = client.models.embed_content(
                model=config.EMBEDDING_MODEL_NAME if hasattr(config, 'EMBEDDING_MODEL_NAME') else "text-embedding-004",
                contents=texts
            )
            
            with lock:
                conn = config.get_db_connection()
                cursor = conn.cursor()
                # Embeddings API returns a list when provided a list of contents
                for j, (idx, chunk_text, chunk_hash) in enumerate(batch):
                    emb_json = json.dumps(response.embeddings[j].values)
                    cursor.execute("""
                        INSERT INTO semantic_memory (timestamp, source_file, chunk_index, content, tags, chunk_hash, embedding)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (timestamp_str, filename, idx, chunk_text, tags, chunk_hash, emb_json))
                conn.commit()
                
        # Invalidate cache so it reloads on next retrieval
        global _cache_initialized
        with _cache_lock:
            _cache_initialized = False
            
        print(f"🟢 [INGESTION COMPLETE]: Embedded and stored {len(new_chunks)} new vectors for '{filename}'.")
        return True
    except Exception as e:
        print(f"🚨 [INGESTION CRITICAL PANIC]: Mapping structural failure: {e}")
        return False

def ingest_episodic_memory(summary_text: str, session_id: str = "default_session") -> bool:
    """Embeds an episodic summary directly into the vector matrix, isolated by session_id."""
    try:
        client = config.get_genai_client()
        timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        chunk_hash = hashlib.sha256((summary_text + session_id + timestamp_str).encode('utf-8')).hexdigest()
        
        response = client.models.embed_content(
            model=config.EMBEDDING_MODEL_NAME if hasattr(config, 'EMBEDDING_MODEL_NAME') else "text-embedding-004",
            contents=summary_text
        )
        embedding_json = json.dumps(response.embeddings[0].values)
        
        lock = config.get_db_lock()
        with lock:
            conn = config.get_db_connection()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO semantic_memory (timestamp, source_file, chunk_index, content, tags, chunk_hash, session_id, embedding)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (timestamp_str, "internal_episodic_engine", 0, summary_text, "episodic", chunk_hash, session_id, embedding_json))
            conn.commit()
            
        global _cache_initialized
        with _cache_lock:
            _cache_initialized = False
            
        print("💾 [MEMORY SAVED]: Episodic summary embedded and committed to long-term storage.")
        return True
    except Exception as e:
        print(f"⚠️ [MEMORY FAULT]: Failed to save episodic summary to vector DB: {e}")
        return False

def retrieve_relevant_context(query: str, top_k: int = 3, tag_filter: str = None, session_id: str = None) -> str:
    """High-speed vectorized retrieval using Numpy dot-products and explicit tag/session filtering."""
    if not _cache_initialized:
        _load_vector_cache()
        
    try:
        client = config.get_genai_client()
        response = client.models.embed_content(
            model=config.EMBEDDING_MODEL_NAME if hasattr(config, 'EMBEDDING_MODEL_NAME') else "text-embedding-004",
            contents=query
        )
        query_vector = np.array(response.embeddings[0].values, dtype=np.float32)
        norm = np.linalg.norm(query_vector)
        if norm > 0:
            query_vector = query_vector / norm
            
        matches = []
        
        with _cache_lock:
            for row_id, (emb_arr, tags, source_file, content, r_session_id) in _vector_cache.items():
                # Apply structural filters to prevent cross-contamination
                if tag_filter and tags != tag_filter:
                    continue
                if session_id and r_session_id and r_session_id != session_id:
                    continue
                    
                score = float(np.dot(query_vector, emb_arr))
                matches.append((score, source_file, content, tags))
                
        matches = sorted(matches, key=lambda x: x[0], reverse=True)[:top_k]
        
        context_snippets = []
        for score, source_file, content, tags in matches:
            if score > 0.35: 
                context_snippets.append(f"📁 [TAG: {tags.upper()} | Source: {source_file} | Relevance: {score:.2f}]:\n{content}")
            
        if not context_snippets:
             return "No highly relevant contextual matches found."
             
        return "\n\n---\n\n".join(context_snippets)
            
    except Exception as e:
        print(f"⚠️ [RETRIEVAL WARNING]: Semantic query execution fault: {e}")
        return "Long-term memory retrieval offline."

init_memory_tables()

if __name__ == "__main__":
    test_doc = "swarm_knowledge_base.txt"
    with open(test_doc, "w") as f:
        f.write("Thunder Swarm architecture guidelines. Project Gemini agents require structured outputs.\n\n"
                "The dead man switch runs locally on port 65432 to monitor core loop synchronization states.\n\n"
                "Always process system telemetry signals using OpenTelemetry collectors via gRPC connections.")
                
    print("Initiating full semantic ingestion test...\n")
    ingest_document(test_doc, tags="document")
    
    print("🔍 Testing Document Retrieval Query: 'What port does the safety switch use?'")
    matched_memory = retrieve_relevant_context("What port does the safety switch use?", tag_filter="document")
    print("\n[RETRIEVED CONTEXT MATRIX]:")
    print(matched_memory)