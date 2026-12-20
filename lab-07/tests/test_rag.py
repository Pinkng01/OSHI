"""Offline tests: no model downloads, no API calls."""
import json
import pytest
import config as c
from step1_prepare import clean_markdown,headings,WebHeadings
from step2_chunk import parse_document,chunk_document,pack,load_documents
from step4_retrieve import parse_query,best_similarity,Retriever
from step5_generate import answer,cited_numbers,NO_ANSWER,build_messages
from evaluate import choose_threshold
import step5_generate as generation
import step4_retrieve as retrieval

HEADER='---\ntitle: Demo Cheat Sheet\nslug: demo\nurl: https://example.org/demo\ntopic: test\n---\n\n'


def test_clean_prose_preserve_code():
    code='```html\n# not a heading\n<a href="x">example</a>\n[link](url)\n```'
    raw='# Demo\n\n## Intro\n[Link](https://example.org) and ` <tag> `\n'+code+'\n## References\nRemove me\n### Nested\nRemove too\n## Final\nKeep me'
    out,stats=clean_markdown(raw)
    assert code in out and '` <tag> `' in out
    assert '[Link]' not in out and 'Link and' in out
    assert 'Remove' not in out and 'Keep me' in out
    assert stats['links_removed']==1 and stats['sections_removed']==1
    assert len(headings(out))==3


def test_unclosed_fence():
    with pytest.raises(ValueError): clean_markdown('# Demo\n```\nmissing close')


def test_metadata():
    assert parse_document(HEADER+'# Demo')[0]['slug']=='demo'
    with pytest.raises(ValueError): parse_document('# No metadata')


def test_sections_chunk_size_and_fences():
    code='```python\n'+'    x = 1234567890\n'*100+'# not a heading\n```'
    chunks=chunk_document(HEADER+'# Demo\n## Examples\n'+code+'\n## References\nNo\n## Examples\n'+'word '*700,size=500,overlap=100)
    assert all(len(x['text'])<=500 for x in chunks)
    assert len({x['id'] for x in chunks})==len(chunks)
    assert any(x['metadata']['url'].endswith('#examples_1') for x in chunks)
    assert all(x['text'].count('```')==2 for x in chunks if x['metadata']['has_code'])
    assert all(x['metadata']['section']=='Examples' for x in chunks)
    assert any('    x = ' in x['text'] for x in chunks)


def test_overlap():
    assert pack(['a'*20,'b'*10,'c'*20],35,12,sep=' ')==['a'*20+' '+'b'*10,'b'*10+' '+'c'*20]


def test_duplicate_document(tmp_path):
    for name in ['a.md','b.md']: (tmp_path/name).write_text(HEADER+'# Demo\n## Topic\ntext',encoding='utf-8')
    with pytest.raises(ValueError,match='Duplicate slug'): load_documents(tmp_path)


def test_query_filter():
    docs={'demo':'Demo Cheat Sheet','other':'Other'}
    assert parse_query('@demo What is X?',docs)==('What is X?',['demo'])
    assert parse_query('What is in Demo Cheat Sheet?',docs)[1]==['demo']
    assert parse_query('@unknown What?',docs)[1]==[]


def test_citations():
    assert cited_numbers('A [1, 2]. `x[8]` ```\nx[9]\n``` [2]')==[1,2]


def test_calibration_separated():
    t,separated=choose_threshold([{'in_domain':True,'similarity':.6},{'in_domain':False,'similarity':.2}])
    assert separated and t==pytest.approx(.4)


def test_calibration_overlap():
    t,separated=choose_threshold([{'in_domain':True,'similarity':.3},{'in_domain':True,'similarity':.7},{'in_domain':False,'similarity':.4}])
    assert not separated and .4<t<.7


def hit(sim=.9):
    return {'id':'demo:one:0','similarity':sim,'text':'Use secure settings.','metadata':{'doc':'demo','title':'Demo','section':'One','url':'https://example.org/demo#one'}}


def test_low_similarity_no_llm(monkeypatch):
    monkeypatch.setattr(retrieval,'threshold',lambda:.35)
    monkeypatch.setattr(generation,'llm',lambda m:pytest.fail('LLM must not be called'))
    assert answer('irrelevant',None,[hit(.1)])['answer']==NO_ANSWER
    assert best_similarity([])==-1


@pytest.mark.parametrize('text',['','unsupported','Incorrect [7]','Bad [0]','Valid [1], invalid [9]'])
def test_invalid_output(monkeypatch,text):
    monkeypatch.setattr(retrieval,'threshold',lambda:.35)
    monkeypatch.setattr(generation,'llm',lambda _:text)
    a=answer('question',None,[hit()])
    assert a['answer']==NO_ANSWER and a['warnings'] and not a['sources']


def test_grounded_answer(monkeypatch):
    monkeypatch.setattr(retrieval,'threshold',lambda:.35)
    monkeypatch.setattr(generation,'llm',lambda m:'Use secure settings [1].')
    a=answer('question',None,[hit()]); assert a['sources'][0]['url'].endswith('#one')
    assert json.loads(build_messages('question',[hit()])[1]['content'])['sources'][0]['n']==1


def test_site_parser():
    p=WebHeadings();p.feed('<h2>Nav</h2><article><h2>Title <a class="headerlink">¶</a></h2></article>')
    assert p.items==[(2,'Title')]


def test_chroma_integration(tmp_path,monkeypatch):
    """Real Chroma if installed; deterministic fake vectors, no Ollama needed."""
    pytest.importorskip('chromadb')
    import step3_index as index
    monkeypatch.setattr(c,'CHROMA_DIR',tmp_path/'chroma')
    monkeypatch.setattr(c,'CHUNKS_PATH',tmp_path/'chunks.jsonl')
    monkeypatch.setattr(c,'CALIBRATION',tmp_path/'calibration.json')
    chunks=[{'id':'a','text':'alpha','metadata':hit()['metadata']},{'id':'b','text':'beta','metadata':{**hit()['metadata'],'doc':'other'}}]
    c.CHUNKS_PATH.write_text(''.join(json.dumps(x)+'\n' for x in chunks),encoding='utf-8')
    def fake(texts,keep_alive=0):return [[1.,0.] if t=='alpha' else [0.,1.] for t in texts]
    monkeypatch.setattr(index,'embed',fake);monkeypatch.setattr(retrieval,'embed',fake)
    assert index.build_index(chunks,reset=True)==2
    r=Retriever(); assert r.search('alpha')[0]['id']=='a'
    assert len(r.search('alpha',doc='demo'))==1


def test_inline_code_inside_link():
    cleaned,stats=clean_markdown('# Demo\nSee [`example`](https://example.org) and `x[y](z)`.')
    assert 'See `example` and `x[y](z)`.' in cleaned
    assert stats['links_removed']==1


def test_prepare_offline_end_to_end(tmp_path,monkeypatch):
    import sys
    import step1_prepare as prep
    raw=tmp_path/'raw';docs=tmp_path/'docs';out=tmp_path/'output'
    for d in (raw,docs,out):d.mkdir()
    for key,val in [('DATA_DIR',tmp_path),('RAW_DIR',raw),('DOCS_DIR',docs),('OUTPUT',out)]: monkeypatch.setattr(c,key,val)
    for name,slug,topic in prep.DOCS:
        (raw/f'{name}_Cheat_Sheet.md').write_text(f'# {name}\n## Test\nSample [link](https://example.org).',encoding='utf-8')
    monkeypatch.setattr(sys,'argv',['step1_prepare.py','--offline'])
    prep.main()
    assert len(list(docs.glob('*.md')))==9
    assert len(load_documents(docs))==9
    manifest=json.loads((tmp_path/'source_manifest.json').read_text(encoding='utf-8'))
    assert len(manifest['documents'])==9 and len(manifest['documents'][0]['sha256'])==64
    assert (out/'documents_summary.csv').exists()


def test_evaluate_exports(tmp_path,monkeypatch):
    import evaluate as ev
    monkeypatch.setattr(c,'OUTPUT',tmp_path)
    monkeypatch.setattr(c,'CALIBRATION',tmp_path/'calibration.json')
    known={q:doc for q,label,doc in ev.CALIBRATION_QUESTIONS if label}
    known.update({q:doc for q,doc in ev.DEMO_QUESTIONS if doc})
    class FakeRetriever:
        def search(self,q):
            h=hit(.8 if q in known else .2)
            h['metadata']['doc']=known.get(q,'other')
            return [h]
    monkeypatch.setattr(generation,'llm',lambda m:'Test answer [1].')
    monkeypatch.delenv('MIN_SIMILARITY',raising=False)
    r=FakeRetriever();ev.calibrate(r);ev.demo(r)
    assert json.loads(c.CALIBRATION.read_text())['correct']==8
    assert len(list(tmp_path.iterdir()))==5
    assert NO_ANSWER in (tmp_path/'answers.txt').read_text(encoding='utf-8')
