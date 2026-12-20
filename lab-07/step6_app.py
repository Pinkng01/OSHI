"""Optional interactive console."""
from step4_retrieve import Retriever
from step5_generate import answer,print_answer


def main():
    r=Retriever(); last=[]
    print('OWASP RAG Assistant | /docs /context /help /exit | @slug to filter')
    while True:
        try: q=input('\n> ').strip()
        except (EOFError,KeyboardInterrupt): break
        if q=='/exit': break
        if q=='/help': print('/docs /context /exit | @password-storage What is pepper?');continue
        if q=='/docs':
            for slug,title in sorted(r.docs.items()): print('@'+slug,title)
            continue
        if q=='/context':
            for i,h in enumerate(last,1): print(f'[{i}] {h["id"]}\n{h["text"]}\n')
            continue
        if not q: continue
        try:
            a=answer(q,r);last=a['hits'];print_answer(a)
        except Exception as exc: print('Error:',exc)

if __name__=='__main__': main()
