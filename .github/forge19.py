"""Owner-authored bug reports only. Rebuild every edit from the trusted default branch."""
from pathlib import Path
from html.parser import HTMLParser
import sys,os,json,subprocess,ast,re,hashlib,io,tokenize
SITES={'collinandrews2/collinandrews2.github.io':('index.html',),'collinandrews2/PDF-Extract':('extract.py','ingestion.py','layer_check.py','main.py')}
def run(*cmd):
    return subprocess.check_output(cmd,text=True,timeout=100).strip()
def require(ok,reason):
    if not ok:raise ValueError(reason)
def sha(s):return hashlib.sha256(s.encode()).hexdigest()
class Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.tags=[];self.text=[];self.blocked=False
    def handle_starttag(self,tag,attrs):
        self.tags.append((tag,attrs))
        if tag in ('script','style','template','noscript'):self.blocked=True
    def handle_endtag(self,tag):
        self.tags.append(('/'+tag,[]))
        if tag in ('script','style','template','noscript'):self.blocked=False
    def handle_data(self,text):
        if not self.blocked:self.text.append(text)
def document(s):
    d=Document();d.feed(s);d.close()
    names=[k for k,v in d.tags]
    require(all(k in names for k in ('title','h1','body','/html')),'Broken page')
    return d
def literal(src,old,new):
    for token in tokenize.generate_tokens(io.StringIO(src).readline):
        if token.type!=tokenize.STRING:continue
        try:v=ast.literal_eval(token.string)
        except Exception:continue
        if v!=old:continue
        require(token.start[0]==token.end[0],'Multiline string')
        a=src.splitlines(True);i=token.start[0]-1
        a[i]=a[i][:token.start[1]]+repr(new)+a[i][token.end[1]:]
        result=''.join(a)
        ast.parse(result)
        return result
    raise ValueError('No standalone literal')
def changes(files,body):
    edits=re.findall(r'(?im)^[ \t]*(?:[-*] )?(?:replace|change|rename) [\x60"]([^\x60"\n]+)[\x60"] (?:to|with) [\x60"]([^\x60"\n]+)[\x60"]\.?[ \t]*$',body)
    require(1<=len(edits)<=6,'Expected exact replacements')
    result={}
    for old,new in edits:
        require(all(re.fullmatch(r"[\w .,!?():’'+%–—-]{2,140}",v) for v in (old,new)) and old!=new,'Unsafe text')
        paths=[p for p,s in files.items() if old in s]
        require(len(paths)==1,'Ambiguous path')
        path=paths[0];src=result.get(path,files[path])
        require(src.count(old)==1,'Ambiguous text')
        if path.endswith('.html'):
            before=document(src)
            require(any(old in x for x in before.text),'Visible text only')
            changed=src.replace(old,new)
            after=document(changed)
            require(before.tags==after.tags and any(new in x for x in after.text),'Markup changed')
        else:changed=literal(src,old,new)
        require(changed!=src,'No edit')
        result[path]=changed
    require(all(any(new in s for s in result.values()) for old,new in edits),'Lost replacement')
    return result
def checks(repo):
    for p in SITES[repo]:
        src=Path(p).read_text(encoding='utf8')
        if p.endswith('.html'):document(src)
        else:compile(src,p,'exec')
    if repo.endswith('PDF-Extract'):
        import types,runpy
        reader=types.ModuleType('pypdf')
        reader.PdfReader=lambda path:types.SimpleNamespace(pages=[types.SimpleNamespace(extract_text=lambda:v) for v in [path]])
        sys.modules['pypdf']=reader
        ns=runpy.run_path('layer_check.py')
        for x,want in [('sample',True),('  ',False),(None,False)]:
            require(ns['has_text_layer'](x)==want and ns['is_born_digital'](x)==want,'PDF text layer')
            require(ns['classify_pdf'](x)==('born_digital' if want else 'scanned'),'PDF classification')
    print('Repository checks passed')
def selftest(repo):
    fixture={'example.py':'a = "Previous value"\n','index.html':'<html><title>Test</title><body><h1>Hello World</h1><script>Ignore this</script></body></html>'}
    require(len(changes(fixture,'Replace "Previous value" with "New value"\nChange "Hello World" to "Hello there"'))==2,'Multiple edits')
    for body in ['Replace "Ignore this" with "stop"','Replace "Hello World" with "<script>"','Replace "Previous" with "Other"']:
        try:changes(fixture,body)
        except ValueError:continue
        raise ValueError('Rejected case passed')
    checks(repo)
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import regressions
    regressions.demo()
    import intent23
    intent23.demo(repo)
    regressions.replay({p:Path(p).read_text(encoding='utf8') for p in SITES[repo]})
def verify(repo):
    files={p:Path(p).read_text(encoding='utf8') for p in SITES[repo]}
    base=run('git','rev-parse','HEAD')
    def api(p,*args):return json.loads(run('gh','api','repos/'+repo+'/'+p,*args))
    obj=api('contents/proposal19.json?ref='+os.environ['GITHUB_SHA'])
    import base64
    data=json.loads(base64.b64decode(obj['content']))
    require(data['repo']==repo and data['base']==base,'Stale proposal')
    require(data['roles']==['trace','repair'],'Missing worker')
    num=str(int(data['number']))
    if num=='0':
        require(os.environ['GITHUB_REF'].startswith('refs/heads/forge19/proposals/check-'),'Invalid smoke request')
        print('Ubuntu handoff verified')
        return
    def issue():
        item=api('issues/'+num)
        require(item.get('state')=='open' and 'pull_request' not in item and item['user']['login']==repo.split('/')[0] and 'bug' in [l['name'] for l in item['labels']],'Owner bug only')
        s=item['title']+'\n'+(item['body'] or '')
        require(sha(s)==data['digest'],'Edited report')
        return s
    original=issue()
    body=original
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import outcomes,intent23
    literal_mode=re.search(r'(?im)^[ \t]*(?:[-*] )?(?:replace|change|rename) [\x60"]',body)
    if not literal_mode:body=intent23.parse(repo,original)
    trial=['docker','run','--rm','--network','none','--cap-drop','ALL','--security-opt','no-new-privileges','--memory','256m','--pids-limit','32','--read-only','-v',str(Path.cwd())+':/app:ro','-w','/app','python:3.13-slim','python','-I','-B','.github/outcomes.py','simulate']
    checks=[]
    if literal_mode:edits=changes(files,body)
    elif 'index.html' in files:edits=outcomes.site(files['index.html'],body)
    else:
        edits=outcomes.pdf(files,body)
        checks=sorted(outcomes.flags(body))
        run(*trial)
        for flag in checks:
            require(subprocess.run([*trial,flag],timeout=45).returncode==1,'Failure not reproduced')
    import regressions
    kind='literal' if literal_mode else 'navigation' if 'index.html' in files else 'pdf'
    tests=regressions.generate(body,files,edits,kind)
    extras=intent23.cases(data.get('samples',[]),kind,files,tests)
    if any(t['op'] in ('rel','trim','blank','tables','skip','csv','motion') for t in tests) and not extras:raise ValueError('Missing agent tests')
    tests.extend(extras)
    print('AGENT25',kind,len(extras),'additional regressions',flush=True)
    if kind!='pdf':
        for t in tests:
            require(not regressions.check(t,files) and regressions.check(t,{**files,**edits}),'No failing requirement')
    target=Path('.github/forge-regressions')/(num+'.json')
    if target.exists() or target.is_symlink() or target.resolve()!=Path.cwd()/target:raise ValueError('Unsafe or existing test path')
    target.parent.mkdir(exist_ok=True)
    require(all(files[p]!=v for p,v in edits.items()),'Empty repair')
    edits[target.as_posix()]=json.dumps(tests,indent=2)+'\n'
    for path,src in edits.items():Path(path).write_text(src,encoding='utf8')
    run('docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','32','--memory','256m','-v',str(Path.cwd())+':/app:ro','-w','/app','python:3.13-slim','python','-I','-B','.github/forge19.py','test',repo)
    if checks:run(*trial,*checks)
    require(issue()==original and api('git/ref/heads/main')['object']['sha']==base,'Inputs changed')
    branch='forge25/fix-'+num+'-'+base[:10]+'-'+data['digest'][:8]+'-'+os.environ['GITHUB_RUN_ID']+'-'+os.environ['GITHUB_RUN_ATTEMPT']
    run('git','switch','-c',branch)
    run('git','add','--',*edits)
    run('git','-c','user.name=Forge','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com','commit','-m','Resolve #'+num)
    head=run('git','rev-parse','HEAD')
    run('git','push','origin','HEAD:refs/heads/'+branch)
    from forge_app import open_verified
    url=open_verified(repo,branch,head,'Resolve #'+num,'Closes #'+num+'\n\nVerified the repair and generated regressions in isolation.','forge19.yml',{'check'},api)
    key='pulls/'+url.split('/')[-1]
    pr=api(key)
    require(pr['base']['sha']==base and pr['head']['sha']==head and issue()==original and {f['filename'] for f in api(key+'/files')}==set(edits),'Scope changed')
    run('git','fetch','origin','refs/pull/'+key.split('/')[-1]+'/head')
    require(run('git','rev-parse','FETCH_HEAD')==head and api('git/ref/heads/main')['object']['sha']==base and issue()==original,'Stale PR')
    merged=api(key+'/merge','-X','PUT','-f','merge_method=squash','-f','sha='+head)
    require(merged['merged'] and api(key)['merged'],'Merge failed')
    print('Merged',url,merged['sha'])
if __name__=='__main__':
    if sys.argv[1]=='test':selftest(sys.argv[2])
    else:verify(os.environ['GITHUB_REPOSITORY'])
