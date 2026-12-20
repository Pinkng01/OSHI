"""Optional local Streamlit UI; no tools and no unsafe HTML rendering."""
import streamlit as st
import config as c
from step4_retrieve import Retriever,threshold
from step5_generate import answer

st.set_page_config(page_title='OWASP RAG Assistant',page_icon='🛡️',layout='wide')
st.title('OWASP RAG Assistant')
st.caption('Локальна база знань • OWASP Cheat Sheet Series • CC BY-SA 4.0')

@st.cache_resource
def load_retriever(): return Retriever()
try: r=load_retriever()
except Exception as exc: st.error(str(exc));st.stop()
with st.sidebar:
    st.header('Налаштування')
    st.write('LLM:',c.LLM_MODEL);st.write('Embeddings:',c.EMBED_MODEL)
    st.write('Документів:',len(r.docs));st.write('Чанків:',r.collection.count())
    st.write('Поріг:',round(threshold(),3))
    doc=st.selectbox('Шпаргалка',['Усі']+sorted(r.docs))
    k=st.slider('Top K',1,6,c.TOP_K)
    if st.button('Очистити чат'): st.session_state.history=[];st.rerun()
if 'history' not in st.session_state: st.session_state.history=[]

def render(a):
    # Text only for untrusted model output. Links are built from source metadata.
    st.text(a['answer'])
    for s in a['sources']: st.markdown(f"- [{s['n']} · {s['title']}]({s['url']})")
    for w in a['warnings']: st.warning(w)
    with st.expander('Знайдені фрагменти'):
        for i,h in enumerate(a['hits'],1):
            st.caption(f"[{i}] {h['metadata']['doc']} | similarity {h['similarity']:.3f}")
            st.text(h['text'])
for q,a in st.session_state.history:
    with st.chat_message('user'): st.text(q)
    with st.chat_message('assistant'): render(a)
if q:=st.chat_input('Як захистити застосунок?'):
    with st.chat_message('user'): st.text(q)
    with st.chat_message('assistant'):
        try:
            with st.spinner('Семантичний пошук та генерація…'):
                hits=r.search(q,k, None if doc=='Усі' else doc);a=answer(q,r,hits)
            render(a);st.session_state.history.append((q,a))
        except Exception as exc: st.error(str(exc))
st.caption('Кожне запитання обробляється незалежно. Посилання перевіряються за номерами; зміст перевіряйте за джерелами.')
