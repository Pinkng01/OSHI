"""Stage 2: heading-aware Markdown chunks with bounded overlap."""
import json
import re
import unicodedata
from collections import Counter
import config as c
from step1_prepare import FENCE, HEADING, SKIP, LINK


def parse_document(text):
    match = re.match(r'\A---\s*\n(.*?)\n---\s*\n', text.lstrip('\ufeff'), re.S)
    if not match: raise ValueError('Missing metadata block')
    meta = dict((k.strip(),v.strip().strip('"')) for k,_,v in (line.partition(':') for line in match[1].splitlines()) if k and v)
    if not all(meta.get(k) for k in ('title','slug','url')): raise ValueError('Missing title, slug or url')
    return meta, text.lstrip('\ufeff')[match.end():]


def slugify(name):
    name = LINK.sub(r'\2',name)
    name = unicodedata.normalize('NFKD',name).encode('ascii','ignore').decode()
    return re.sub(r'[-\s]+','-',re.sub(r'[^\w\s-]','',name).lower().strip())


def closes(line,fence):
    return bool(fence and line.strip().startswith(fence) and not line.strip().strip(fence[0]))


def split_sections(body):
    sections = [{'path':'Overview','anchor':'','lines':[], 'skip':False}]
    stack, seen, fence = [], Counter(), None
    for line in body.splitlines():
        marker = FENCE.match(line)
        if fence:
            sections[-1]['lines'].append(line)
            if closes(line,fence): fence=None
        elif marker:
            fence=marker[1]; sections[-1]['lines'].append(line)
        elif (h:=HEADING.match(line)):
            level,name=len(h[1]),h[2].strip()
            if level==1: continue
            anchor=slugify(name); seen[anchor]+=1
            if seen[anchor]>1: anchor+=f'_{seen[anchor]-1}'
            stack=[s for s in stack if s[0]<level]+[(level,name)]
            sections.append({'path':' > '.join(n for _,n in stack),'anchor':anchor,'lines':[],'skip':any(n.lower() in SKIP for _,n in stack)})
        else: sections[-1]['lines'].append(line)
    if fence: raise ValueError('Unclosed code fence')
    return sections


def split_blocks(text):
    blocks, lines, fence=[],[],None
    def flush():
        if lines: blocks.append('\n'.join(lines)); lines.clear()
    for line in text.splitlines():
        m=FENCE.match(line)
        if fence:
            lines.append(line)
            if closes(line,fence): fence=None; flush()
        elif m: flush(); fence=m[1]; lines.append(line)
        elif line.strip(): lines.append(line)
        else: flush()
    flush(); return blocks


def pack(units, limit, overlap=0, sep='\n\n'):
    chunks, current=[],[]
    size=lambda parts:len(sep.join(parts))
    for unit in units:
        if len(unit)>limit: raise ValueError('Oversized unit')
        if current and size(current+[unit])>limit:
            chunks.append(sep.join(current)); tail=[]
            for prev in reversed(current):
                if size([prev]+tail)>overlap: break
                tail.insert(0,prev)
            current=tail if size(tail+[unit])<=limit else []
        current.append(unit)
    if current: chunks.append(sep.join(current))
    return chunks


def cut(text,limit):
    if limit<=0: raise ValueError('Chunk budget too small')
    out=[]
    while len(text)>limit:
        pos=text.rfind(' ',0,limit+1)
        pos=pos if pos>0 else limit
        out.append(text[:pos]); text=text[pos:].lstrip()
    return out+([text] if text else [])


def fit(block,limit):
    if len(block)<=limit: return [block]
    lines=block.split('\n'); marker=FENCE.match(lines[0])
    if marker:
        opening, closing=lines[0],marker[1]
        room=limit-len(opening)-len(closing)-2
        if room<=0: raise ValueError('Code fence exceeds chunk budget')
        # Keep normal code lines intact; split exceptional oversized lines only.
        units=[line[i:i+room] for line in lines[1:-1] for i in range(0,max(len(line),1),room)]
        return [opening+'\n'+part+'\n'+closing for part in pack(units,room,sep='\n')]
    return pack([part for line in lines for part in cut(line,limit)],limit,sep='\n')


def chunk_document(text, size=c.CHUNK_SIZE, overlap=c.CHUNK_OVERLAP):
    meta,body=parse_document(text); chunks=[]
    for s in split_sections(body):
        if s['skip']: continue
        header=f"{meta['title']} | Section: {s['path']}\n"
        # Path metadata remains complete, even if a very long heading needs a short text header.
        header=header[:size//3].rstrip()+'\n' if len(header)>size//3 else header
        limit=size-len(header)
        units=[p for block in split_blocks('\n'.join(s['lines'])) for p in fit(block,limit)]
        for i,part in enumerate(pack(units,limit,overlap)):
            anchor=s['anchor']
            chunks.append({'id':f"{meta['slug']}:{anchor or 'overview'}:{i}", 'text':header+part,'metadata':{'doc':meta['slug'],'title':meta['title'],'section':s['path'],'topic':meta.get('topic',''),'has_code':bool(re.search(r'(?m)^\s*(?:```|~~~)',part)),'url':meta['url']+('#'+anchor if anchor else '')}})
    return chunks


def load_documents(folder=c.DOCS_DIR):
    chunks=[]; slugs=set()
    for path in sorted(folder.glob('*.md')):
        part=chunk_document(path.read_text(encoding='utf-8'))
        if not part: raise ValueError(f'Empty document: {path.name}')
        slug=part[0]['metadata']['doc']
        if slug in slugs: raise ValueError(f'Duplicate slug: {slug}')
        slugs.add(slug); chunks.extend(part)
    if not chunks: raise ValueError('No documents. Run step1_prepare.py first.')
    if len({x['id'] for x in chunks})!=len(chunks): raise ValueError('Duplicate chunk IDs')
    return chunks


def load_jsonl(path=c.CHUNKS_PATH):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def main():
    chunks=load_documents()
    c.CHUNKS_PATH.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in chunks),encoding='utf-8')
    lengths=[len(x['text']) for x in chunks]
    print(f'Chunks: {len(chunks)} | min/avg/max: {min(lengths)}/{sum(lengths)//len(lengths)}/{max(lengths)}')
    for doc,n in sorted(Counter(x['metadata']['doc'] for x in chunks).items()): print(doc,n)
    print('Chunks with code:',sum(x['metadata']['has_code'] for x in chunks))

if __name__=='__main__': main()
