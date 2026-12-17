import sys,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
 for n in (2,4,6):
    path=Path(tmp)/str(n)
    subprocess.run([sys.executable,str(root/'scripts/board_generator.py'),'--name','Demo','--out',str(path),'--prompt','ESP32-S3-WROOM-1-N16R8 USB','--layers',str(n),'--power-net','+3V3'],check=True,stdout=subprocess.DEVNULL)
    f=path/'run_on_local_jlceda.py'
    compile(f.read_text(encoding='utf8'),str(f),'exec')
    subprocess.run(['node',str(root/'tests/mock.cjs')],cwd=path,check=True)
    subprocess.run(['node',str(root/'tests/schematic.cjs')],cwd=path,check=True)
    assert 'C2913202' in ''.join(f.read_text(encoding='utf8') for f in (path/'step_args').glob('02*.json'))

sys.path.insert(0,str(root/'scripts'))
from drc_eco_engine import audit_stage
from tempfile import TemporaryDirectory
from copy import deepcopy
import json
expected={'A.1':'CLK','B.2':'CLK','C.1':'EN','D.1':'NC'}
data={'protel2Netlist':'(\nCLK\nA-1\nB-2\n)\n(\nEN\nC-1\n)',
      'pcbPadNetSnapshot':[{'designator':k[0],'pads':[{'padNumber':k[-1],'net':n}]} for k,n in expected.items() if n!='NC']}
with TemporaryDirectory() as tmp:
    audit_stage(expected,data,tmp,'final')
    for i,value,issue in [(0,'','missingConnections'),(1,'x','splitExpectedNets'),(2,'CLK','shortedNets'),(3,'CLK','unexpectedNcConnections'),(4,'CLK','unknownPins'),(5,'bad','multiNetPins')]:
        bad=deepcopy(data)
        rows=bad['pcbPadNetSnapshot']
        if i<3: rows[i]['pads'][0]['net']=value
        else: rows.append({'designator':{3:'D',4:'E',5:'A'}[i],'pads':[{'padNumber':'1','net':value}]})
        try: audit_stage(expected,bad,tmp,'final')
        except SystemExit:
            assert json.loads((Path(tmp)/'final_connectivity.json').read_text(encoding='utf8'))['pcb'][issue]
        else: raise AssertionError(issue)
print('connectivity OK')
