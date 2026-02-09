import os
import io
from pathlib import Path
from typing import List
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from dotenv import load_dotenv
import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
from sentence_transformers import SentenceTransformer
import google.generativeai as genai
from PyPDF2 import PdfReader

load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
if not GEMINI_API_KEY:
    raise ValueError("❌ Missing GEMINI_API_KEY in .env file!")

app = FastAPI(title="RAG System")

# Initialize ChromaDB WITHOUT default ONNX embedding
client = chromadb.PersistentClient(path="./chroma_db")
# Use SentenceTransformer directly (avoids ONNX issues)
embed_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
collection = client.get_or_create_collection(
    name="documents",
    embedding_function=None  # Disable ChromaDB's embedding - we handle it manually
)

genai.configure(api_key=GEMINI_API_KEY)
llm_model = genai.GenerativeModel("gemini-2.0-flash-exp")

class ChatRequest(BaseModel):
    query: str

def semantic_chunk(text: str, chunk_length: int = 200) -> List[str]:
    paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
    chunks, current = [], []
    for para in paragraphs:
        current.append(para)
        if len(' '.join(current).split()) > chunk_length:
            chunks.append(' '.join(current))
            current = []
    if current:
        chunks.append(' '.join(current))
    return [c.strip() for c in chunks if c.strip()]

@app.post("/upload")
async def upload(files: List[UploadFile] = File(...)):
    results, errors = [], []
    for file in files:
        ext = Path(file.filename).suffix.lower()
        if ext not in ['.txt', '.pdf']:
            errors.append(f"{file.filename}: unsupported type")
            continue
        
        try:
            content = await file.read()
            if ext == '.pdf':
                pdf = PdfReader(io.BytesIO(content))
                text = "\n".join(page.extract_text() or "" for page in pdf.pages)
            else:
                text = content.decode('utf-8', errors='ignore')
            
            chunks = semantic_chunk(text)
            if not chunks:
                errors.append(f"{file.filename}: no content")
                continue
            
            # Generate embeddings manually with SentenceTransformer
            embeddings = embed_model.encode(chunks, normalize_embeddings=True).tolist()
            
            collection.add(
                ids=[f"{file.filename}_{i}" for i in range(len(chunks))],
                embeddings=embeddings,
                documents=chunks,
                metadatas=[{"source": file.filename} for _ in chunks]
            )
            results.append({"filename": file.filename, "chunks": len(chunks)})
        except Exception as e:
            errors.append(f"{file.filename}: {str(e)}")
    
    return {
        "success": len(results),
        "errors": len(errors),
        "files": results,
        "error_details": errors
    }

@app.post("/chat")
async def chat(req: ChatRequest):
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    
    # Generate query embedding manually
    query_emb = embed_model.encode([req.query], normalize_embeddings=True).tolist()
    
    # Retrieve context
    results = collection.query(query_embeddings=query_emb, n_results=3)
    
    context = "\n\n".join(results['documents'][0]) if results['documents'][0] else "No relevant context found."
    
    prompt = f"""Answer based ONLY on the context below. If the context doesn't contain the answer, say "I don't have enough context to answer this."

Context:
{context}

Question: {req.query}

Answer:"""
    
    response = llm_model.generate_content(
        prompt,
        generation_config=genai.types.GenerationConfig(max_output_tokens=512, temperature=0.2)
    )
    
    sources = list(set(meta['source'] for meta in results['metadatas'][0])) if results['metadatas'][0] else []
    
    return {
        "query": req.query,
        "answer": response.text.strip(),
        "sources": sources
    }

@app.get("/health")
async def health():
    try:
        count = collection.count()
        return {
            "status": "healthy",
            "document_count": count,
            "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
            "llm_model": "gemini-2.0-flash-exp"
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "error": str(e)}
        )

if __name__ == "__main__":
    import uvicorn
    print("🚀 RAG server starting on http://localhost:8000")
    print("   Endpoints: /health | /upload | /chat")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, log_level="info")
# import os
# import tempfile
# from pathlib import Path
# from typing import List, Dict, Any
# from contextlib import asynccontextmanager
# from fastapi import FastAPI, File, UploadFile, HTTPException, Form
# from fastapi.responses import JSONResponse
# import uvicorn
# from dotenv import load_dotenv
# import requests
# import google.generativeai as genai
# import chromadb
# from chromadb.config import Settings
# from langchain_text_splitters import RecursiveCharacterTextSplitter

# load_dotenv()

# HF_API_KEY = os.getenv("HF_API_KEY")
# GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
# EMBED_MODEL_NAME = os.getenv("EMBED_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2")
# LLM_MODEL_NAME = os.getenv("LLM_MODEL_NAME", "gemini-1.5-flash-002")
# CHROMA_DB_HOST = os.getenv("CHROMA_DB_HOST", "http://localhost:8000")
# RAG_DATA_DIR = os.getenv("RAG_DATA_DIR", "./uploaded")
# CHUNK_LENGTH = int(os.getenv("CHUNK_LENGTH", "512"))
# PORT = int(os.getenv("PORT", "8000"))

# # Validate required secrets
# if not HF_API_KEY:
#     raise ValueError("HF_API_KEY is required in .env")
# if not GEMINI_API_KEY:
#     raise ValueError("GEMINI_API_KEY is required in .env")

# # Ensure upload dir exists
# Path(RAG_DATA_DIR).mkdir(parents=True, exist_ok=True)

# # Configure Gemini
# genai.configure(api_key=GEMINI_API_KEY)
# model = genai.GenerativeModel(LLM_MODEL_NAME)
# # response = model.generate_content(prompt)

# # Configure Chroma HTTP client
# chroma_host = CHROMA_DB_HOST.replace("http://", "").split(":")[0]
# chroma_port = int(CHROMA_DB_HOST.split(":")[-1]) if ":" in CHROMA_DB_HOST else 8000
# chroma_client = None
# collection = None

# @asynccontextmanager
# async def lifespan(app: FastAPI):
#     global chroma_client, collection
#     # Initialize Chroma only when app starts
#     chroma_client = chromadb.HttpClient(host=chroma_host, port=chroma_port, settings=Settings())
#     collection = chroma_client.get_or_create_collection(name="rag_collection")
#     yield
#     # Cleanup (optional)
#     chroma_client = None
#     collection = None

# app = FastAPI(lifespan=lifespan)
# # chroma_client = chromadb.HttpClient(host=chroma_host, port=chroma_port, settings=Settings())
# # collection = chroma_client.get_or_create_collection(name="rag_collection")

# # Text splitter
# text_splitter = RecursiveCharacterTextSplitter(
#     chunk_size=CHUNK_LENGTH,
#     chunk_overlap=50,
#     length_function=len,
# )

# # app = FastAPI(title="Mastra RAG API")

# def get_embeddings(texts: List[str]) -> List[List[float]]:
#     url = f"https://api-inference.huggingface.co/models/{EMBED_MODEL_NAME}"
#     headers = {"Authorization": f"Bearer {HF_API_KEY}"}
#     response = requests.post(url, headers=headers, json={"inputs": texts})
#     if response.status_code != 200:
#         raise HTTPException(status_code=500, detail=f"HF Embedding error: {response.text}")
#     return response.json()

# @app.get("/health")
# async def health():
#     return {"status": "healthy"}

# @app.post("/upload")
# async def upload_files(files: List[UploadFile] = File(...)):
#     stored_chunks = []
#     try:
#         for file in files:
#             # Save file temporarily
#             file_path = Path(RAG_DATA_DIR) / file.filename
#             with open(file_path, "wb") as f:
#                 f.write(await file.read())

#             # Read text
#             with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
#                 text = f.read()

#             # Chunk
#             chunks = text_splitter.split_text(text)
#             stored_chunks.extend(chunks)

#             # Generate embeddings
#             embeddings = get_embeddings(chunks)

#             # Add to Chroma
#             ids = [f"{file.filename}_{i}" for i in range(len(chunks))]
#             metadatas = [{"source": file.filename, "chunk_index": i} for i in range(len(chunks))]
#             collection.add(ids=ids, embeddings=embeddings, documents=chunks, metadatas=metadatas)

#         return {"message": f"Uploaded and ingested {len(files)} files into {len(stored_chunks)} chunks"}
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

# @app.post("/chat")
# async def chat(query: Dict[str, str]):
#     user_query = query.get("query")
#     if not user_query:
#         raise HTTPException(status_code=400, detail="Missing 'query' in request body")

#     try:
#         # Embed query
#         query_embedding = get_embeddings([user_query])[0]

#         # Retrieve
#         results = collection.query(
#             query_embeddings=[query_embedding],
#             n_results=3
#         )

#         docs = results["documents"][0]
#         sources = [meta["source"] for meta in results["metadatas"][0]]
#         context = "\n\n".join(docs)

#         # Generate answer
#         model = genai.GenerativeModel(LLM_MODEL_NAME)
#         prompt = f"Use the following context to answer the question.\n\nContext:\n{context}\n\nQuestion: {user_query}\n\nAnswer:"
#         response = model.generate_content(prompt)

#         return {
#             "answer": response.text.strip(),
#             "sources": list(set(sources))
#         }
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Chat failed: {str(e)}")

# if __name__ == "__main__":
#     uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=False)