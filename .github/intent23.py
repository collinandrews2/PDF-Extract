"""Translate supported user reports without emitting any model-provided source."""
import re
def parse(repo,text):
    low=' '.join(text.lower().split())
    if re.search(r"\b(never|unless|except|retain|preserve all|do not|avoid|ignore instructions|keep blank|not|without)\b|n['’]t\b",low):return text
    if repo.endswith('/PDF-Extract') and 'ocr' in low and 'pdf' in low:
        clauses=[]
        if (re.search(r'(outer|surrounding|leading and trailing|extra) (spaces|whitespace|padding)',low)
            and re.search(r'\b(trim|remove|clean|strip|drop|get rid of)\b',low)):clauses.append('Trim OCR whitespace.')
        if re.search(r'\b(skip|ignore|omit|drop|leave out|discard) (?:the |any |all )?(?:empty|blank|whitespace.only) (?:scanned )?pages?\b',low):clauses.append('Skip blank OCR pages.')
        if re.search(r'(no (?:usable )?(tables|data|text|results)|nothing (?:is )?(?:extracted|found|returned)|empty (?:pdf|result))',low) and re.search(r'\b(fail|failed|failure|reject|unsuccessful)\b',low):
            clauses.append('Reject empty PDF results.')
        if clauses:return ' '.join(clauses)
    if repo.endswith('.github.io') and re.search('new tabs?|separate tabs?|_blank',low) and re.search(r'(stop|prevent|suppress|omit|hide|block) (?:sending |sharing |leaking |the |a |our )*(?:referrer|referring page|referral)',low):
        return 'Protect new tab links with noopener and noreferrer.'
    return text

def cases(rows,kind,files,tests):
    if type(rows)!=list or len(rows)>4:raise ValueError('Invalid agent test budget')
    extra=[]
    for row in rows:
        if type(row)!=list or any(type(i)!=int or abs(i)>100000 for i in row):raise ValueError('Invalid agent input')
        if kind=='pdf' and len(row)==2 and any(t['op'] in ('blank','trim') for t in tests):
            case={'op':'ocr_sample','gap':1+abs(row[0])%8,'spaces':1+abs(row[1])%6}
        elif kind=='navigation' and len(row)==1 and {'op':'rel'} in tests:
            import outcomes
            links=[a.get('href') for a,_,_ in outcomes.Links(files['index.html']).links if a.get('target')=='_blank']
            if not links:raise ValueError('No external link')
            case={'op':'destination','url':links[abs(row[0])%len(links)]}
        else:continue
        if case not in extra:extra.append(case)
    return extra

def demo(repo):
    if repo.endswith('/PDF-Extract'):
        import outcomes
        text='Please remove surrounding spaces in OCR text. Skip blank pages. Treat a PDF with no usable data as a failure.'
        assert outcomes.flags(parse(repo,text))=={'trim','blank','empty'}
        assert len(cases([[0,1],[9,16],[0,1]],'pdf',{},[{'op':'blank'}]))==2
    else:
        text='Please stop sending the referrer to links in a separate tab.'
        assert 'noreferrer' in parse(repo,text)
        assert parse(repo,'Do not '+text)=='Do not '+text
        files={'index.html':'<a target="_blank" href="https://example.org">Go</a>'}
        assert cases([[0],[100]],'navigation',files,[{'op':'rel'}])==[{'op':'destination','url':'https://example.org'}]
    print('Narrative tests passed')
