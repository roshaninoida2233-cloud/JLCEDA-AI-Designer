"""V5 stack planning and read-only EasyEDA Pro PCB inspection."""
import json, argparse
from pathlib import Path
from collections import Counter

def stack(n, power=None):
    power=(power or '').strip()
    if n not in (2,4,6) or (n>2 and (not power or power.upper()=='GND')):
        raise ValueError('Choose 2/4/6 layers and specify a non-ground --power-net for inner power')
    return {2:[None,None],4:[None,'GND',power,None],
            6:[None,'GND',None,power,'GND',None]}[n]

def analyze(path):
    records={}
    active=False
    count=0
    for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
        if not line.strip(): continue
        head,body=line.rstrip().removesuffix('|').split('||',1)
        h=json.loads(head)
        t=h['type']
        if t=='DOCHEAD':
            active=json.loads(body)['docType']=='PCB'
            count+=int(active)
        elif active and t in ('LAYER','LAYER_PHYS','POUR','LINE','VIA','COMPONENT'):
            k=(t,h['id'])
            if body: records[k]=json.loads(body)
            else: records.pop(k,None)
    if count!=1: raise ValueError('Expected one PCB document')
    def rows(t): return [r for (typ,_),r in records.items() if typ==t]
    z={json.loads(k)[1]:r['zIndex'] for (t,k),r in records.items() if t=='LAYER_PHYS'}
    ids=[r['layerId'] for r in rows('LAYER') if r.get('use') and r['layerType'] in ('TOP','BOTTOM','SIGNAL','PLANE')]
    if not ids: raise ValueError('No copper records')
    physical=all(i in z for i in ids) and len({z[i] for i in ids})==len(ids)
    if not physical: z={i:(-1 if i==1 else 100000 if i==2 else i) for i in ids}
    layers=[]
    for i in sorted(ids,key=z.get):
        layers.append(dict(id=i,pours=dict(Counter(r['netName'] for r in rows('POUR') if r['layerId']==i)),
                           lines=sum(r['layerId']==i for r in rows('LINE'))))
    return dict(order="physical" if physical else "logical_only",copper=layers,components=len(rows('COMPONENT')),vias=len(rows('VIA')),drc='NOT_RUN')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('pcb')
    print(json.dumps(analyze(p.parse_args().pcb),ensure_ascii=False,indent=2))
