"""Testable changes to the owner's application. Never execute issue text."""
import re,ast,types,sys,runpy
from pathlib import Path
from html.parser import HTMLParser
def need(value,msg):
    if not value:raise ValueError(msg)
def flags(body):
    low=body.lower()
    if re.search(r"\b(never|avoid|unless|instead|except|without|don't|do not|shouldn't)\b",low):return set()
    found=set()
    if 'ocr' in low and re.search('trim|strip|remove surrounding',low) and re.search('whitespace|spaces|line break',low):found.add('trim')
    if re.search('blank|empty',low) and re.search('ocr|page',low) and re.search(r'\b(skip|ignore|omit|exclude|discard)\b',low):found.add('blank')
    if 'pdf' in low and re.search('empty|no results|no tables',low) and re.search(r'\b(fail|reject|unsuccessful|failure|none)\b',low):found.add('empty')
    if re.search(r'\b(?:skip|ignore|omit|drop|discard)\b',low) and 'table' in low and 'header' in low and 'blank' in low and 'native' in low:found.add('tables')
    if 'csv' in low and 'header' in low and 'whitespace' in low and re.search(r'\b(reject|fail|skip|ignore)\b',low):found.add('csv')
    return found
def pdf(files,body):
    required=flags(body);need(required,'No reliable PDF reproduction')
    out={}
    def edit(path,original,replacement):
        src=out.get(path,files[path])
        need(src.count(original)==1,'Ambiguous edit')
        out[path]=src.replace(original,replacement)
        ast.parse(out[path])
    if 'csv' in required:
        read="data = pd.read_csv(file_path)"
        edit("extract.py",read,read+"\n        if data.empty or not any(pd.notna(value) and str(value).strip() for row in data.itertuples(index=False, name=None) for value in row):\n            return None")
    if 'tables' in required:
        edit('extract.py','if table:', 'if table and any(cell is not None and str(cell).strip() for row in table[1:] for cell in row):')
    if required & {'trim','blank'}:
        text='text = pytesseract.image_to_string(image)'
        revised=text+('.strip()' if 'trim' in required else '')
        if 'blank' in required:revised+='\n            if not text.strip():\n                continue'
        suffix='\n            ocr_results.append'
        edit('extract.py',text+suffix,revised+suffix)
    if 'blank' in required:
        s='return [pd.DataFrame(ocr_results)]'
        edit('extract.py',s+'\n',s+' if ocr_results else []\n')
    if 'empty' in required:
        for kind,var in [('digital','tables'),('scanned','ocr_data')]:
            s='return {"file": file_path.name, "type": "pdf_'+kind+'", "data": '+var+'}'
            edit('main.py',s+'\n',s+' if '+var+' else None\n')
    return out
class Links(HTMLParser):
    def __init__(self,src):
        super().__init__(convert_charrefs=False)
        self.links=[];self.ids=[];self.active=False
        self.feed(src);self.close()
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if 'id' in attrs:self.ids.append(attrs['id'])
        if tag=='a':
            self.links.append([attrs,self.get_starttag_text(),''])
            self.active=True
    def handle_data(self,text):
        if self.active:self.links[-1][2]+=text
    def handle_endtag(self,tag):
        if tag=='a':self.active=False
def skip_requested(body):
    return all(re.search(pattern,body,re.I) for pattern in (r'\b(?:add|provide|include)\b',r'\bskip (?:to (?:the )?main (?:content )?)?link\b',r'\bmain\b',r'\bkeyboard\b'))
def motion(body):
    return all(re.search(p,body,re.I) for p in ('reduced.motion','smooth scroll','animation','transition',r'\b(honor|respect|disable|stop|disabling)\b'))
def site(src,body):
    if motion(body):
        need(src.count('</style>')==1 and 'prefers-reduced-motion' not in src,'Ambiguous motion rule')
        block="""  @media (prefers-reduced-motion: reduce) {
      html { scroll-behavior: auto; }
      *, *::before, *::after { animation: none !important; transition: none !important; }
    }
  """
        return {'index.html':src.replace('</style>',block+'</style>')}
    if skip_requested(body):
        need(src.count('<body>')==src.count('<main class="container">')==src.count('</style>')==1 and 'skip-link' not in src and 'main-content' not in src,'Ambiguous document')
        style="""    .skip-link { position: fixed; top: 0; left: 1rem; z-index: 9999; padding: 1rem; background: white; color: #102040; transform: translateY(-150%); }
    .skip-link:focus { transform: translateY(0); outline: 3px solid #265cff; }
  """
        src=src.replace('</style>',style+'</style>').replace('<body>','<body>\n  <a class="skip-link" href="#main-content">Skip to main content</a>')
        return {'index.html':src.replace('<main class="container">','<main class="container" id="main-content" tabindex="-1">')}
    need(not re.search(r"\b(never|avoid|unless|instead|except|without|don't|do not|shouldn't)\b",body,re.I),'Ambiguous')
    page=Links(src);out=src
    rel=bool(re.search('new tab|_blank',body,re.I) and re.search('noopener|noreferrer',body,re.I))
    links=re.findall(r'(?i)(?:link|button)\s+["\x60]([^"\x60\n]{1,90})["\x60]\s+(?:should |must )?(?:point|go|link|scroll) to ["\x60]?(#[a-zA-Z][\w-]*)',body)
    for label,target in links:
        hits=[(a,t) for a,t,s in page.links if s.strip()==label]
        need(len(hits)==1 and page.ids.count(target[1:])==1,'Unresolved internal link')
        a,tag=hits[0];old=a.get('href','')
        need(old.startswith('#') and old!=target and out.count(tag)==1,'Unexpected link')
        out=out.replace(tag,tag.replace('href="'+old+'"','href="'+target+'"'))
    if rel:
        for a,tag,label in Links(out).links:
            if a.get('target')!='_blank':continue
            missing={'noopener','noreferrer'}-set(a.get('rel','').split())
            if not missing:continue
            new=tag[:-1]+' rel="noopener noreferrer">' if 'rel' not in a else tag.replace('rel="'+a['rel']+'"','rel="'+a['rel']+' '+' '.join(sorted(missing))+'"')
            out=out.replace(tag,new)
    need(out!=src,'No repair')
    final=Links(out)
    need([s for a,t,s in page.links]==[s for a,t,s in final.links] and final.ids==page.ids,'Page structure changed')
    for label,target in links:need(any(s.strip()==label and a.get('href')==target for a,t,s in final.links),'Target check')
    if rel:need(all({'noopener','noreferrer'}<=set(a.get('rel','').split()) for a,t,s in final.links if a.get('target')=='_blank'),'Missing rel')
    return {'index.html':out}
def simulate(required,samples=()):
    modules={}
    for name in ['pytesseract','pdfplumber','pdf2image','pandas','layer_check','ingestion']:
        modules[name]=sys.modules[name]=types.ModuleType(name)
    modules['pytesseract'].image_to_string=lambda image:image
    modules['pdf2image'].convert_from_path=lambda path:images
    modules['pandas'].DataFrame=lambda rows:rows
    images=['  Line A\n','   ',' B ']
    extract=runpy.run_path('extract.py')
    sys.modules['extract']=types.ModuleType('extract')
    for k in ('extract_data','extract_pdf_tables','extract_scanned_pdf'):setattr(sys.modules['extract'],k,extract[k])
    modules['ingestion'].LocalDirectoryIngester=object
    modules['layer_check'].classify_pdf=lambda path:'scanned'
    app=runpy.run_path('main.py')
    scan=extract['extract_scanned_pdf']
    rows=scan('sample.pdf')[0]
    need(rows[0]['Page']==1 and rows[-1]['Page']==3,'Original page indices')
    if 'trim' in required:need([rows[0]['OCR_Text'],rows[-1]['OCR_Text']]==['Line A','B'],'Whitespace')
    if 'blank' in required:
        need([r['Page'] for r in rows]==[1,3],'Blank OCR page')
        images[:]=['\n',' ']
        need(scan('blank.pdf')==[],'Blank document')
    if 'csv' in required:
        pd=modules['pandas']
        pd.notna=lambda v:v is not None and v==v
        for count,padding in [(1,2)]+[(s['gap'],s['spaces']) for s in samples if s['op']=='csv_sample']:
            need(type(count)==type(padding)==int and 1<=count<=8 and 1<=padding<=6,'Invalid CSV sample')
            blank=[(' \t'*padding,None,float('nan'))]*count
            for cells,valid in [([],False),(blank,False),(blank+[(0,None,None)],True),([(' A ',1,2)],True)]:
                frame=types.SimpleNamespace(empty=not cells,itertuples=lambda index,name:iter(cells))
                pd.read_csv=lambda path:frame
                actual=app['process_document'](Path('data.CSV'))
                need((actual is not None and actual['data'][0] is frame) if valid else actual is None,'CSV validity or preservation')
    if 'empty' in required:
        process=app['process_document']
        for typ,fn in [('scanned','extract_scanned_pdf'),('born_digital','extract_pdf_tables')]:
            process.__globals__['classify_pdf']=lambda path:typ
            process.__globals__[fn]=lambda path:[]
            need(process(Path('sample.PDF')) is None,'Empty PDF must fail')
            process.__globals__[fn]=lambda path:['usable']
            need(process(Path('sample.PDF'))['data']==['usable'],'Lost valid PDF')
    if 'tables' in required:
        from contextlib import nullcontext
        modules['pandas'].DataFrame=lambda rows,columns=None:rows if columns is None else (columns,rows)
        header=['id','name']
        for k,pad in [(1,1)]+[(s['gap'],s['spaces']) for s in samples if s['op']=='table_sample']:
            need(type(k)==type(pad)==int and 1<=k<=8 and 1<=pad<=6,'Sample bounds')
            blanks=[[None,'  '*pad] for _ in range(k)]
            valid=[*blanks,[0,None]]
            tables=[[],[header],[header,*blanks],[header,*valid],[header,['x','y']]]
            page=types.SimpleNamespace(extract_tables=lambda:tables)
            modules['pdfplumber'].open=lambda path:nullcontext(types.SimpleNamespace(pages=[page]))
            need(extract['extract_pdf_tables']('native.pdf')==[(header,valid),(header,[['x','y']])],'Blank native table or data loss')
    for case in samples:
        if case['op'] in ('table_sample','csv_sample'):continue
        k,pad=case['gap'],case['spaces']
        need(type(k)==type(pad)==int and 1<=k<=8 and 1<=pad<=6,'Invalid sample')
        space='\t '*pad
        raw=space+'North  Bay'+space
        images[:]=[raw]+[space]*k+['Last']
        rows=scan('pages.pdf')[0]
        need(rows[0]['OCR_Text']==('North  Bay' if 'trim' in required else raw),'Outer padding or internal spaces')
        need([v['Page'] for v in rows]==([1,k+2] if 'blank' in required else list(range(1,k+3))),'Page provenance')
    print('Pipeline checks passed')

def demo(repo):
    if repo.endswith('PDF-Extract'):
        import tempfile,shutil,os,subprocess
        simulate(set())
        if 'for row in table[1:] for cell in row' in Path('extract.py').read_text():
            simulate({'tables','blank','trim'},[dict(op='ocr_sample',gap=3,spaces=2),dict(op='table_sample',gap=2,spaces=1)])
        paths=['extract.py','main.py']
        files={p:Path(p).read_text() for p in paths}
        if 'if not text.strip():' in files['extract.py'] or 'if tables else None' in files['main.py'] or 'image_to_string(image).strip()' in files['extract.py']:return
        msg='Trim OCR whitespace and skip blank pages. Reject empty PDF results.'
        args=[sys.executable,'-I','-B',str(Path(__file__).resolve()),'simulate',*sorted(flags(msg))]
        def run(root):return subprocess.run(args,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=12).returncode
        with tempfile.TemporaryDirectory() as root:
            for p,src in files.items():(Path(root)/p).write_text(src)
            need(run(root)!=0,'No failing behavior')
            fixes=pdf(files,msg)
            for p,src in fixes.items():(Path(root)/p).write_text(src)
            need(run(root)==0,'Repair failed')
            for p in fixes:
                (Path(root)/p).write_text(files[p])
                need(run(root)!=0,'Unnecessary file')
                (Path(root)/p).write_text(fixes[p])
            print('Both changes required')
    else:
        html='<a href="#old">Work</a><section id="new"></section><a target="_blank" href="#new">Go</a>'
        need('href="#new">Work' in site(html,'Link "Work" should point to #new')['index.html'],'Internal link')
        need('noopener noreferrer' in site(html,'Add noopener to new tab links')['index.html'],'New tab')
        for text in ['Link "Work" should point to #missing','Link "Work" should go to https://example.com']:
            try:site(html,text)
            except ValueError:continue
            raise ValueError('Unsafe or missing target')
        print('Navigation checks passed')
if __name__=='__main__':
    if sys.argv[1]=='simulate':simulate(set(sys.argv[2:]))
    else:demo(sys.argv[1])
