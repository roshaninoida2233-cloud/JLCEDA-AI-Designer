const fs=require('fs'), assert=require('assert/strict');
const AsyncFunction=Object.getPrototypeOf(async()=>{}).constructor;
for(const file of fs.readdirSync('js_steps')) new AsyncFunction('eda','__CLI__',fs.readFileSync('js_steps/'+file,'utf8'));
const code=fs.readFileSync('js_steps/04_pcb_layout_route_3d.js','utf8');
const plan=JSON.parse(fs.readFileSync('step_args/04_pcb_plan.json')).pcbPlan;
const setup=new AsyncFunction('eda','__CLI__',code.split('await eda.pcb_Document.setCanvasOrigin')[0]+'return routingLayers.map(l=>l.id)');
const check=new AsyncFunction('eda',code.slice(code.indexOf('const drcDetail ='),code.indexOf('let ratlineCount'))+'return drcPassed');
async function run(nets,uuid='x'){
 let ids=[1,2];
 const eda={dmt_Project:{getCurrentProjectInfo:()=>({data:[{pcb:{uuid:'x'}}]})},dmt_EditorControl:{openDocument(){},waitForDocumentReady(){}},pcb_PrimitiveComponent:{getAll:()=>[]},pcb_Document:{importChanges:()=>true},pcb_Net:{getAllNetsName:()=>nets},pcb_Layer:{getStackup:()=>({layers:ids.map((layerId,zIndex)=>({layerId,zIndex,kind:'copper'})).reverse()}),setTheNumberOfCopperLayers(n){ids=[1,...[27,39,43,55].slice(0,n-2),2];return true}}};
 return setup(eda,{args:{newPcbUuid:uuid,pcbPlan:plan}});
}
(async()=>{
 assert.deepEqual(await run(['GND','+3V3']),plan.layers===6?[1,39,2]:[1,2]);
 await assert.rejects(run([]),/missing pour/);
 await assert.rejects(run(['GND','+3V3'],'bad'),/empty PCB/);
 for(const result of [[],[{}],null,true]) assert.equal(await check({pcb_Drc:{check:()=>result}}),result?.length===0);
 console.log(plan.layers,'layers OK');
})().catch(e=>{console.error(e);process.exitCode=1});
const place=new AsyncFunction('eda','plan',code.slice(code.indexOf('const allComps ='),code.indexOf('// 4. Ultra-Fast'))+'return placedReport');
(async()=>{
 const item=plan.placements[0];
 let rolled=0, x=item.x, missing=false;
 const c={getState_Designator:()=>item.designator,getState_PrimitiveId:()=>1,getState_X:()=>x,getState_Y:()=>item.y,getState_Rotation:()=>item.rotation,getState_Layer:()=>item.layer};
 const eda={pcb_Document:{beginCommandGroup:()=>({groupId:1}),commitCommandGroup(){},rollbackCommandGroup(){rolled++}},
 pcb_PrimitiveComponent:{getAll:()=>missing?[]:[c],get:()=>c,modify(){},getAllPinsByPrimitiveId:()=>[1]}};
 const runPlace=()=>place(eda,{placements:[item]});
 assert.equal((await runPlace()).length,1);
 x++; await assert.rejects(runPlace(),/readback/);
 missing=true; await assert.rejects(runPlace(),/Missing PCB/);
 assert.equal(rolled,2);
 console.log('placement mock OK');
})().catch(e=>{console.error(e);process.exitCode=1});
