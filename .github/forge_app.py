"""App token creates PRs only. Regular Actions credentials verify and merge."""
import json,os,subprocess,time

def open_verified(repo,branch,head,title,description,workflow,required,api,delay=time.sleep):
    token=os.environ.pop('FORGE_PR_TOKEN','')
    if not token:raise RuntimeError('Missing Forge installation token')
    env={'PATH':os.environ['PATH'],'HOME':os.environ['HOME'],'GH_TOKEN':token}
    payload=dict(title=title,head=branch,base='main',body=description)
    # A freshly pushed branch may be absent from the installation's view.
    for retry in range(3):
        response=subprocess.run(['gh','api','repos/'+repo+'/pulls','-X','POST','--input','-'],
            env=env,input=json.dumps(payload),text=True,timeout=60,capture_output=True)
        pr=json.loads(response.stdout)
        if response.returncode==0:break
        errors=[{k:str(e.get(k,''))[:200] for k in ('field','code','message')} for e in pr.get('errors',[]) if isinstance(e,dict)]
        print('App PR request failed',pr.get('status'),errors,flush=True)
        if retry==2 or '422' not in response.stderr:raise ValueError('PR creation refused')
        delay(6*(retry+1))
    if pr['head']['sha']!=head or pr['base']['ref']!='main' or pr['user']['type']!='Bot':raise ValueError('Unexpected App PR')
    print('APP22',pr['user']['login'],pr['number'],flush=True)
    for _ in range(55):
        delay(5)
        rows=api('actions/workflows/'+workflow+'/runs?event=pull_request&head_sha='+head)['workflow_runs']
        matches=[r for r in rows if r['head_sha']==head and r['head_branch']==branch and r['head_repository']['full_name']==repo]
        if not matches:continue
        run=max(matches,key=lambda x:x['id'])
        if run['status']!='completed':continue
        jobs=api('actions/runs/'+str(int(run['id']))+'/jobs')['jobs']
        passed={j['name'] for j in jobs if j['head_sha']==head and j['conclusion']=='success'}
        if run['conclusion']!='success' or not required.issubset(passed):raise ValueError('PR check failed')
        print('CHECKS22',head,run['id'],len(passed),flush=True)
        return pr['html_url']
    raise TimeoutError('Missing verification for App PR')
