"""Regression specifications are data. Only the checker implements behavior."""
from pathlib import Path
import sys, json, re, ast
sys.path.insert(0,str(Path(__file__).resolve().parent))
import outcomes
def require(v,msg):
    if not v:raise ValueError(msg)
def generate(body,files,edits,kind):
    tests=[]
    if kind=='literal':
        for old,new in re.findall(r'(?im)^[ \t]*(?:[-*] )?(?:replace|change|rename) [\x60"]([^\x60"\n]+)[\x60"] (?:to|with) [\x60"]([^\x60"\n]+)[\x60"]\.?[ \t]*$',body):
            p,=[p for p in edits if old in files[p]]
            tests.append(dict(op='text',path=p,old=old,new=new,count=files[p].count(new)+1))
    elif kind=='navigation' and outcomes.motion(body):
        tests=[dict(op='motion')]
    elif kind=='navigation' and outcomes.skip_requested(body):
        tests=[dict(op='skip')]
    elif kind=='navigation':
        for label,anchor in re.findall(r'(?i)(?:link|button)\s+["\x60]([^"\x60\n]{1,90})["\x60]\s+(?:should |must )?(?:point|go|link|scroll) to ["\x60]?(#[a-zA-Z][\w-]*)',body):
            tests.append(dict(op='anchor',label=label,target=anchor))
        if re.search('new tab|_blank',body,re.I) and re.search('noopener|noreferrer',body,re.I):tests.append(dict(op='rel'))
    else:
        tests=[dict(op=op) for op in sorted(outcomes.flags(body))]
    require(1<=len(tests)<=8,'Missing or excessive tests')
    return tests
def check(t,files):
    op=t['op']
    if op in ('motion','motion_sample'):
        src=files['index.html']
        before,marker,rest=src.partition('@media (prefers-reduced-motion: reduce)')
        block=rest.partition('</style>')[0]
        if not marker:return False
        if op=='motion_sample':
            return t['effect'] in ('animation','transition','scroll-behavior') and t['effect']+':' in before and t['effect']+':' in block
        return all(part in block for part in ('html { scroll-behavior: auto; }','animation: none !important;', 'transition: none !important;'))
    if op=='text':
        src=files[t['path']]
        return t['old'] not in src and src.count(t['new'])>=t['count']
    if op in ('skip','skip_order'):
        src=files['index.html']
        page=outcomes.Links(src)
        if not page.links or page.links[0][0].get('href')!='#main-content':return False
        if op=='skip_order':
            i=t['index']
            return 0<i<len(page.links) and page.links[i][0].get('href')==t['href']
        return (page.ids.count('main-content')==1 and page.links[0][2].strip()=='Skip to main content'
                and re.search(r'<body>\s*<a class="skip-link"',src) is not None
                and '<main class="container" id="main-content" tabindex="-1">' in src
                and '.skip-link:focus { transform: translateY(0)' in src)
    if op=='anchor':
        page=outcomes.Links(files['index.html'])
        return page.ids.count(t['target'][1:])==1 and [a.get('href') for a,_,label in page.links if label.strip()==t['label']]==[t['target']]
    if op=='destination':
        links=[a for a,_,_ in outcomes.Links(files['index.html']).links if a.get('href')==t['url'] and a.get('target')=='_blank']
        return bool(links) and all({'noopener','noreferrer'}<=set(a.get('rel','').split()) for a in links)
    if op=='rel':
        links=[a for a,_,_ in outcomes.Links(files['index.html']).links if a.get('target')=='_blank']
        return bool(links) and all({'noopener','noreferrer'}<=set(a.get('rel','').split()) for a in links)
    raise ValueError('Unknown assertion')
def replay(files):
    flags=set();count=0;samples=[]
    for p in sorted(Path('.github/forge-regressions').glob('*.json')):
        for test in json.loads(p.read_text(encoding='utf8')):
            count+=1
            if test['op'] in ('ocr_sample','table_sample','csv_sample'):samples.append(test)
            elif test['op'] in {'blank','trim','empty','tables','csv'}:
                require('extract.py' in files,'Unexpected pipeline test')
                flags.add(test['op'])
            else:require(check(test,files),'Regression in '+p.name)
    if samples and not flags:raise ValueError('Missing OCR expectations')
    if flags:outcomes.simulate(flags,samples)
    print('Replayed',count,'generated checks')
def demo():
    files={'index.html':'<a href="#old">Work</a><section id="new"></section>'}
    msg='Link "Work" should point to #new'
    edits=outcomes.site(files['index.html'],msg)
    tests=generate(msg,files,edits,'navigation')
    require(not check(tests[0],files) and check(tests[0],edits),'Navigation red/green')
    fields={'extract.py':'mode = "Previous"'}
    changed={'extract.py':'mode = "Current"'}
    tests=generate('Replace "Previous" with "Current"',fields,changed,'literal')
    require(not check(tests[0],fields) and check(tests[0],changed),'Text red/green')
    require(len(generate('Trim OCR whitespace, skip blank pages and reject empty PDF results.',{}, {},'pdf'))==3,'Expected three classes')
    print('Generated regression self-checks passed')
