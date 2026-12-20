"""Stage 0: verify imports, models, local API and persistent DB."""
import tempfile
import config as c


def main():
    import chromadb
    import streamlit
    from chromadb.config import Settings
    client = c.ollama_client()
    names = {m.model for m in client.list().models}
    print('Available models:', ', '.join(sorted(names)))
    missing = [m for m in (c.LLM_MODEL, c.EMBED_MODEL) if m not in names and m+':latest' not in names]
    if missing:
        raise RuntimeError('Missing models: ' + ', '.join(missing))
    vec = client.embed(model=c.EMBED_MODEL, input=['test'], keep_alive=0, truncate=False).embeddings[0]
    print(f'[OK] Embedding dimension: {len(vec)}')
    reply = client.chat(model=c.LLM_MODEL, messages=[{'role':'user','content':'Reply with the single word Ready.'}], options={'num_ctx':4096,'num_predict':64}, keep_alive=0)
    if not reply.message.content.strip():
        raise RuntimeError('Empty LLM answer')
    print('[OK] LLM:', reply.message.content)
    db = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
    col = db.create_collection('environment_check', embedding_function=None, configuration={'hnsw':{'space':'cosine'}})
    col.add(ids=['test'], embeddings=[vec])
    assert col.count() == 1
    print('[OK] ChromaDB', chromadb.__version__, '| Streamlit', streamlit.__version__)


if __name__ == '__main__':
    main()
