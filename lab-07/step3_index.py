"""Stage 3: local BGE-M3 vectors in persistent cosine ChromaDB."""
import argparse
import hashlib
import config as c
from step2_chunk import load_jsonl


def embed(texts, keep_alive=0):
    return list(c.ollama_client().embed(model=c.EMBED_MODEL,input=texts,truncate=False,keep_alive=keep_alive).embeddings)


def db_client():
    import chromadb
    from chromadb.config import Settings
    return chromadb.PersistentClient(path=str(c.CHROMA_DIR),settings=Settings(anonymized_telemetry=False))


def get_collection():
    col=db_client().get_collection(c.COLLECTION,embedding_function=None)
    if (col.metadata or {}).get('embed_model')!=c.EMBED_MODEL: raise RuntimeError('Embedding model changed; rebuild index.')
    if not (col.metadata or {}).get('ready'): raise RuntimeError('Incomplete index; run step3_index.py --reset')
    if not c.CHUNKS_PATH.exists() or col.metadata.get('chunks_sha256')!=hashlib.sha256(c.CHUNKS_PATH.read_bytes()).hexdigest():
        raise RuntimeError('Chunks changed; rebuild index.')
    return col


def build_index(chunks, reset=False,batch=16):
    if not chunks: raise ValueError('No chunks to index')
    db=db_client()
    names=[getattr(x,'name',x) for x in db.list_collections()]
    if c.COLLECTION in names:
        if not reset: raise RuntimeError('Index already exists. Use --reset to rebuild.')
        db.delete_collection(c.COLLECTION)
    c.CALIBRATION.unlink(missing_ok=True)
    meta={'embed_model':c.EMBED_MODEL,'chunks_sha256':hashlib.sha256(c.CHUNKS_PATH.read_bytes()).hexdigest(),'ready':False}
    col=db.create_collection(c.COLLECTION,embedding_function=None,configuration={'hnsw':{'space':'cosine'}},metadata=meta)
    try:
        for i in range(0,len(chunks),batch):
            part=chunks[i:i+batch]
            vectors=embed([x['text'] for x in part],keep_alive='2m')
            col.upsert(ids=[x['id'] for x in part],documents=[x['text'] for x in part],metadatas=[x['metadata'] for x in part],embeddings=vectors)
            print(f'Indexed {i+len(part)}/{len(chunks)}',flush=True)
        if col.count()!=len(chunks): raise RuntimeError('Index count mismatch')
        col.modify(metadata={**meta,'ready':True})
        return col.count()
    finally:
        # Explicit unload request after indexing. A failed unload must not hide a build error.
        try: embed(['test'],keep_alive=0)
        except Exception as exc: print('Embedding unload warning:',exc)


def main():
    p=argparse.ArgumentParser(); p.add_argument('--reset',action='store_true'); a=p.parse_args()
    print('Collection records:',build_index(load_jsonl(),a.reset))

if __name__=='__main__': main()
