const fs=require('fs'),assert=require('assert/strict');
const Fn=Object.getPrototypeOf(async()=>{}).constructor;
const route=new Fn('eda','__CLI__',fs.readFileSync('js_steps/03_route_real_geometry.js','utf8'));
const geo=(x,side,a,b)=>({pinId:'p',pinNumber:'1',x,y:0,side,bodyBBox:{minX:a,maxX:b,minY:-10,maxY:10}});
const pins={A:geo(0,'right',-20,0),B:geo(120,'left',120,140),C:{...geo(60,'top',50,70),y:10}};
let writes=[];
function save(x){writes.push(x);return {ok:true}}
const eda={
 dmt_Project:{getCurrentProjectInfo:()=>({uuid:'p',data:[{schematic:{page:[{}]}}]})},
 sch_SourcePrimitiveComponent:{get:({designator})=>({ok:true,value:{primitiveId:designator}}),addNetFlag:save},
 sch_SourcePin:{getGeometry:({primitiveId})=>({ok:true,value:[pins[primitiveId]]}),setNoConnect:save},
 sch_SourcePrimitiveWire:{add:save},sch_SourcePrimitiveAttribute:{addNetLabel:save},
 sch_SourceDocument:{waitForPersistReady:()=>({ok:true})},
 dmt_EditorControl:{openDocument(){},waitForDocumentReady(){}},
 sch_Document:{save(){},waitForAllDocsConsistent(){}},
 sch_ManufactureData:{getNetlistFile:()=>({text:()=>''})}
};
const map={'A.1':'CLK','B.1':'CLK','C.1':'NC'};
function run(m,compZoneMap={}){writes=[];return route(eda,{args:{designators:Object.keys(pins),pinNetMap:m,compZoneMap}})}
(async()=>{
 for(const bad of [{'A.1':''},{'Z.8':'x'}]){
  await assert.rejects(run({...map,...bad}),/Pin audit/); assert.equal(writes.length,0);
 }
 const result=await run(map);
 assert.equal(result.noConnectsMarked,1);
 const wires=writes.filter(w=>w.line);
 assert(wires.length>=5);
 for(const {line:[[x,y],[u,v]]} of wires){
   assert(x===u||y===v);
   assert(!(Math.min(x,u)<70&&Math.max(x,u)>50&&Math.min(y,v)<10&&Math.max(y,v)>-10));
 }
 assert.equal((await run(map,{A:'a',B:'b'})).netLabelsCreated,2);
 assert.equal((await run({...map,'A.1':'GND','B.1':'+3V3'})).netFlagsCreated,2);
 pins.C=geo(15,'left',15,18);
 await assert.rejects(run(map),/Unsafe stub/);assert.equal(writes.length,0);
 console.log('schematic mock OK');
})().catch(e=>{console.error(e);process.exitCode=1});
