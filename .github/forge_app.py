"""App token creates PRs only. Regular Actions credentials verify and merge."""
import json,os,subprocess,time

def open_verified(repo,branch,head,title,description,workflow,required,api,delay=time.sleep):
    token=os.environ.pop('FORGE_PR_TOKEN','')
    if not token:raise RuntimeError('Missing Forge installation token')
    env={'PATH':os.environ['PATH'],'HOME':os.environ['HOME'],'GH_TOKEN':token}
    payload=dict(title=title,head=branch,base='main',body=description)
    raw=subprocess.check_output(['gh','api','repos/'+repo+'/pulls','-X','POST','--input','-'],
        env=env,input=json.dumps(payload),text=True,timeout=60)
    pr=json.loads(raw)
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
