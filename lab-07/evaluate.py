"""Calibration (5 in-domain + 3 out-of-domain) and reproducible example answers."""
import argparse
import csv
import json
from time import perf_counter
import config as c
from step4_retrieve import Retriever,best_similarity,threshold
from step5_generate import answer,NO_ANSWER

CALIBRATION_QUESTIONS=[
 ('Як безпечно зберігати паролі?',True,'password-storage'),
 ('How can prepared statements prevent SQL injection?',True,'sql-injection'),
 ('Які атрибути cookie захищають сесію?',True,'session-management'),
 ('How should output encoding prevent XSS?',True,'xss-prevention'),
 ('Що не слід записувати в журнали застосунку?',True,'logging'),
 ('Як зварити борщ?',False,''),
 ('What is the orbital period of Neptune?',False,''),
 ('Як вирощувати помідори на балконі?',False,''),
]
DEMO_QUESTIONS=[
 ('Як безпечно зберігати паролі?', 'password-storage'),
 ('@sql-injection How do parameterized queries protect an application?', 'sql-injection'),
 ('Як обмежити типи файлів під час завантаження?', 'file-upload'),
 ('Як захистити LLM від prompt injection?', 'llm-prompt-injection'),
 ('What is the capital of Iceland?', ''),
]


def choose_threshold(rows):
    pos=[r['similarity'] for r in rows if r['in_domain']]; neg=[r['similarity'] for r in rows if not r['in_domain']]
    if not pos or not neg: raise ValueError('Both classes required')
    if max(neg)<min(pos): return (max(neg)+min(pos))/2,True
    vals=sorted(set(pos+neg)); candidates=[-1.000001]+[(a+b)/2 for a,b in zip(vals,vals[1:])]+[vals[-1]+1e-6]
    def score(t):
        tpr=sum(x>=t for x in pos)/len(pos); tnr=sum(x<t for x in neg)/len(neg)
        return ((tpr+tnr)/2,tnr,tpr)
    return max(candidates,key=score),False


def write_csv(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def calibrate(r):
    rows=[]; retrieved=[]
    for q,label,doc in CALIBRATION_QUESTIONS:
        hits=r.search(q); best=best_similarity(hits)
        rows.append({'question':q,'in_domain':label,'similarity':best,'expected_doc':doc,'top_doc':hits[0]['metadata']['doc'] if hits else '', 'expected_in_top_k':any(h['metadata']['doc']==doc for h in hits) if doc else ''})
        for i,h in enumerate(hits,1): retrieved.append({'question':q,'rank':i,'doc':h['metadata']['doc'],'section':h['metadata']['section'],'similarity':h['similarity'],'url':h['metadata']['url']})
        print(f'{best:.3f} | {q}',flush=True)
    t,separated=choose_threshold(rows)
    for row in rows: row['accepted']=row['similarity']>=t;row['correct']=row['accepted']==row['in_domain']
    write_csv(c.OUTPUT/'calibration.csv',rows);write_csv(c.OUTPUT/'retrieval_results.csv',retrieved)
    c.CALIBRATION.write_text(json.dumps({'threshold':t,'separated':separated,'correct':sum(x['correct'] for x in rows),'total':len(rows)},indent=2),encoding='utf-8')
    print(f'Threshold: {t:.4f} | separation: {separated} | correct: {sum(x["correct"] for x in rows)}/{len(rows)}')
    if not separated: print('WARNING: score groups overlap; threshold is a compromise, not a security guarantee.')


def demo(r):
    results=[]
    path=c.OUTPUT/'answers.txt'
    with path.open('w',encoding='utf-8') as f:
        for q,doc in DEMO_QUESTIONS:
            start=perf_counter(); hits=r.search(q); a=answer(q,r,hits)
            row={'question':q,'expected_doc':doc,'best_similarity':best_similarity(hits),'threshold':threshold(),'refused':a['answer']==NO_ANSWER,'citations':len(a['sources']),'expected_in_top_k':any(h['metadata']['doc']==doc for h in hits) if doc else '', 'seconds':round(perf_counter()-start,2),'warnings':'; '.join(a['warnings'])}
            results.append(row)
            text=q+'\n'+a['answer']+'\n'+'\n'.join(f"[{s['n']}] {s['title']}: {s['url']}" for s in a['sources'])+'\nWarnings: '+row['warnings']+'\n'+'-'*50+'\n'
            f.write(text);f.flush();print(text,flush=True)
    write_csv(c.OUTPUT/'answer_metrics.csv',results)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--calibrate-only',action='store_true');p.add_argument('--demo-only',action='store_true');args=p.parse_args();r=Retriever()
    if not args.demo_only: calibrate(r)
    if not args.calibrate_only: demo(r)
