"""Stage 1: download official OWASP Markdown, preserve originals, prepare copies."""
import argparse
import csv
import hashlib
import json
import re
from datetime import date
from html.parser import HTMLParser
from urllib.request import Request, urlopen
import config as c

REPO = 'https://github.com/OWASP/CheatSheetSeries'
RAW = 'https://raw.githubusercontent.com/OWASP/CheatSheetSeries'
SITE = 'https://cheatsheetseries.owasp.org/cheatsheets/'
DOCS = [
    ('Authentication','authentication','authentication'),
    ('Password_Storage','password-storage','authentication'),
    ('Session_Management','session-management','sessions'),
    ('SQL_Injection_Prevention','sql-injection','injection'),
    ('Cross_Site_Scripting_Prevention','xss-prevention','injection'),
    ('Input_Validation','input-validation','validation'),
    ('Logging','logging','monitoring'),
    ('LLM_Prompt_Injection_Prevention','llm-prompt-injection','ai'),
    ('File_Upload','file-upload','validation'),
]
FENCE = re.compile(r'^\s*(`{3,}|~{3,})')
HEADING = re.compile(r'^(#{1,6})\s+(.+?)\s*$')
INLINE = re.compile(r'(`+)(.+?)\1(?!`)|<(?:https?://|mailto:)[^>]+>')
LINK = re.compile(r'(!?)\[([^\]\n]*)\]\((?:[^()\n]|\([^()\n]*\))*\)')
HTML = re.compile(r'</?[A-Za-z][A-Za-z0-9-]*(?:\s+[^<>]*?)?\s*/?>|<!--.*?-->')
SKIP = {'references','related articles'}


def fetch(url):
    with urlopen(Request(url, headers={'User-Agent':'OSHI-lab07-educational'}), timeout=30) as response:
        return response.read()


def outside_code(line, transform):
    # Protect code before cleaning links; code inside link labels is preserved too.
    protected = []
    prefix = '\x00OWASP_CODE_'
    while prefix in line: prefix += '_'
    def save(m):
        protected.append(m.group())
        return prefix + str(len(protected)-1) + '\x00'
    result = transform(INLINE.sub(save, line))
    for i, value in enumerate(protected):
        result = result.replace(prefix + str(i) + '\x00', value)
    return result


def clean_markdown(text):
    counts = dict(links_removed=0, images_removed=0, html_removed=0, sections_removed=0)
    def clean(s):
        def link(m):
            if m[1]:
                counts['images_removed'] += 1
                return ('[Image description: '+m[2]+']') if m[2] else ''
            counts['links_removed'] += 1
            return m[2]
        s = LINK.sub(link, s)
        def tag(m):
            counts['html_removed'] += 1
            return ''
        return HTML.sub(tag,s)
    lines, fence, skip, h1 = [], None, None, 0
    for line in text.splitlines():
        marker = FENCE.match(line)
        if fence:
            if skip is None: lines.append(line)
            if line.strip().startswith(fence) and not line.strip().strip(fence[0]): fence = None
            continue
        if marker:
            fence = marker[1]
            if skip is None: lines.append(line)
            continue
        h = HEADING.match(line)
        if h:
            level, name = len(h[1]), h[2].strip().lower()
            if skip is not None and level <= skip: skip = None
            if skip is None and name in SKIP:
                skip = level
                counts['sections_removed'] += 1
            if skip is None and level == 1:
                h1 += 1
                if h1 > 1: line = '#' + line
        if skip is None:
            lines.append(outside_code(line, clean))
    if fence: raise ValueError('Unclosed code fence in source')
    if not h1: raise ValueError('No H1 heading in source')
    return '\n'.join(lines).strip()+'\n', counts


def headings(text):
    result, fence = [], None
    for line in text.splitlines():
        m = FENCE.match(line)
        if fence:
            if line.strip().startswith(fence) and not line.strip().strip(fence[0]): fence = None
        elif m: fence = m[1]
        else:
            h = HEADING.match(line)
            if h: result.append((len(h[1]), h[2]))
    return result


class WebHeadings(HTMLParser):
    def __init__(self):
        super().__init__(); self.article = False; self.current = None; self.items = []; self.ignore = False
    def handle_starttag(self, tag, attrs):
        if tag == 'article': self.article = True
        if self.article and re.fullmatch('h[1-6]', tag): self.current = (int(tag[1]), [])
        if self.current and tag == 'a' and 'headerlink' in dict(attrs).get('class',''): self.ignore = True
    def handle_endtag(self, tag):
        if tag == 'a': self.ignore = False
        if self.current and tag == 'h'+str(self.current[0]):
            self.items.append((self.current[0], ''.join(self.current[1]).strip(' ¶\n'))); self.current = None
        if tag == 'article': self.article = False
    def handle_data(self, data):
        if self.current and not self.ignore: self.current[1].append(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--offline', action='store_true', help='prepare previously downloaded raw files')
    parser.add_argument('--revision', help='specific Git commit SHA; defaults to current master SHA')
    parser.add_argument('--skip-site-check', action='store_true')
    args = parser.parse_args()
    manifest_path = c.DATA_DIR/'source_manifest.json'
    old = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {}
    if args.offline:
        revision = old.get('revision','master')
    else:
        revision = args.revision or json.loads(fetch('https://api.github.com/repos/OWASP/CheatSheetSeries/commits/master'))['sha']
        if not re.fullmatch('[0-9a-fA-F]{40}',revision): raise ValueError('Expected 40 character commit SHA')
        downloaded = {name:fetch(f'{RAW}/{revision}/cheatsheets/{name}_Cheat_Sheet.md') for name,_,_ in DOCS}
        license_bytes = fetch(f'{RAW}/{revision}/LICENSE.md')
        for name, data in downloaded.items(): (c.RAW_DIR/f'{name}_Cheat_Sheet.md').write_bytes(data)
        (c.DATA_DIR/'OWASP_LICENSE.md').write_bytes(license_bytes)
    report, manifest = [], {'revision':revision,'documents':[]}
    for name,slug,topic in DOCS:
        filename = f'{name}_Cheat_Sheet.md'; raw = (c.RAW_DIR/filename).read_bytes()
        text = raw.decode('utf-8-sig'); cleaned, counts = clean_markdown(text)
        title = next(n for l,n in headings(cleaned) if l==1)
        url = SITE+filename.replace('.md','.html')
        source = f'{REPO}/blob/{revision}/cheatsheets/{filename}'
        accessed = old.get('accessed',str(date.today())) if args.offline else str(date.today())
        meta = {'title':title,'slug':slug,'url':url,'source':source,'topic':topic,'accessed':accessed,'license':'CC BY-SA 4.0','attribution':'OWASP Cheat Sheet Series contributors','changes':'Metadata added; prose links, images/HTML and reference sections cleaned; code retained.'}
        header = '---\n' + ''.join(f'{k}: {v}\n' for k,v in meta.items())+'---\n\n'
        (c.DOCS_DIR/f'{slug}.md').write_text(header+cleaned,encoding='utf-8')
        row = {'document':slug,'H2':sum(l==2 for l,_ in headings(cleaned)),**counts,'site_check':'not checked','raw_only_headings':'','site_only_headings':''}
        if not args.offline and not args.skip_site_check:
            try:
                p = WebHeadings(); p.feed(fetch(url).decode('utf-8'))
                if not p.items: raise ValueError('No article headings found')
                normalize = lambda h: (h[0], re.sub(r'[`*\\]','',LINK.sub(r'\2',h[1])).strip().casefold())
                a,b = set(map(normalize,headings(text))),set(map(normalize,p.items))
                row.update(site_check='match' if a==b else 'differences',raw_only_headings='; '.join(n for _,n in sorted(a-b)),site_only_headings='; '.join(n for _,n in sorted(b-a)))
            except Exception as exc: row['site_check'] = f'not verified: {exc}'
        report.append(row); manifest['documents'].append({'slug':slug,'source':source,'sha256':hashlib.sha256(raw).hexdigest()})
        print(slug, 'H2:', row['H2'], '|',row['site_check'], flush=True)
    manifest['accessed'] = accessed
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    with (c.OUTPUT/'documents_summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(report[0]));w.writeheader();w.writerows(report)
    print('Prepared',len(report),'documents. Review cleaning and heading differences in output/documents_summary.csv.')

if __name__=='__main__': main()
