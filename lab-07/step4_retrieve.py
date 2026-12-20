"""Stage 4: semantic retrieval and relevance threshold."""
import argparse
import json
import os
import re
import config as c
from step3_index import embed,get_collection

MENTION=re.compile(r'(?<![\w.])@([a-z0-9][a-z0-9-]*)',re.I)


def parse_query(query,docs):
    chosen={m.lower() for m in MENTION.findall(query) if m.lower() in docs}
    text=MENTION.sub(lambda m:'' if m[1].lower() in docs else m[0],query)
    chosen.update(s for s,t in docs.items() if t.lower() in text.lower())
    return ' '.join(text.split()),sorted(chosen)


def threshold():
    if 'MIN_SIMILARITY' in os.environ: return float(os.environ['MIN_SIMILARITY'])
    if c.CALIBRATION.exists(): return float(json.loads(c.CALIBRATION.read_text(encoding='utf-8'))['threshold'])
    return c.MIN_SIMILARITY


class Retriever:
    def __init__(self):
        self.collection=get_collection()
        self.docs={m['doc']:m['title'] for m in self.collection.get(include=['metadatas'])['metadatas']}
        if not self.docs: raise RuntimeError('Empty index')

    def search(self,query,k=c.TOP_K,doc=None):
        text,chosen=parse_query(query,self.docs)
        if doc:
            if doc not in self.docs: raise ValueError('Unknown document: '+doc)
            chosen=[doc]
        if not text or k<1: raise ValueError('Enter a nonempty question and positive k')
        where={'doc':{'$in':chosen}} if chosen else None
        args={'where':where} if where else {}
        count=len(self.collection.get(include=[],**args)['ids']) if where else self.collection.count()
        if not count: return []
        res=self.collection.query(query_embeddings=embed([text]),n_results=min(k,count),include=['documents','metadatas','distances'],**args)
        return [{'id':i,'text':t,'metadata':m,'similarity':1-float(d)} for i,t,m,d in zip(res['ids'][0],res['documents'][0],res['metadatas'][0],res['distances'][0])]


def best_similarity(hits): return max((h['similarity'] for h in hits),default=-1.0)
def is_relevant(hits): return bool(hits) and best_similarity(hits)>=threshold()


def main():
    p=argparse.ArgumentParser();p.add_argument('query');p.add_argument('--doc');p.add_argument('-k',type=int,default=c.TOP_K);a=p.parse_args()
    hits=Retriever().search(a.query,a.k,a.doc)
    for h in hits: print(f"{h['metadata']['doc']:26} sim={h['similarity']:.3f} {h['metadata']['section']}")
    print(f'Best: {best_similarity(hits):.3f} | threshold: {threshold():.3f}')

if __name__=='__main__': main()
