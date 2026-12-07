// Execute the real page script against a small DOM/canvas test double.
// This verifies controls, requests and finite drawing calls, not browser layout.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=__dirname,out=path.join(root,'out');
const html=fs.readFileSync(path.join(root,'index.html'),'utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const definitions=script.slice(0,script.lastIndexOf('if (window.EMBEDDED_CLIP)'));
const elements=new Map();let drawCalls=0,requests=[];
const classes={add(){},remove(){},toggle(){}};
function element(id='') {
  return {id,value:'',checked:id==='follow',hidden:false,disabled:false,style:{},dataset:{},children:[],classList:classes,
    appendChild(e){this.children.push(e);},set innerHTML(v){this._html=v;this.children=[];},get innerHTML(){return this._html;},
    getBoundingClientRect(){return {width:600,height:700};},setPointerCapture(){},
    getContext(){return new Proxy({},{get:(_,key)=>['lineWidth','strokeStyle','fillStyle','lineCap','lineJoin'].includes(key)?0:(...args)=>{
      for(const a of args)if(typeof a==='number')assert(Number.isFinite(a),`${key}: nonfinite draw argument`);drawCalls++;
    },set:(_,key,v)=>{if(typeof v==='number')assert(Number.isFinite(v),key);return true;}});}};
}
const doc={getElementById(id){if(!elements.has(id))elements.set(id,element(id));return elements.get(id);},
  createElement(){return element();},querySelectorAll(q){return q==='.row.clip'?doc.getElementById('clips').children:[];},querySelector(){return null;}};
const clipRows=fs.readdirSync(out).filter(n=>fs.existsSync(path.join(out,n,'preview.json'))).map(name=>{
  const info=JSON.parse(fs.readFileSync(path.join(out,name,'source-info.json')));
  return {name,kind:info.kind,frames:info.frames,fps:info.fps,options:info.options,source_clip:info.source_clip||name};
});
const sandbox={window:{devicePixelRatio:1},document:doc,performance:{now:()=>0},location:{hash:''},
  URLSearchParams,requestAnimationFrame(){},setTimeout(){},clearTimeout(){},alert(s){throw Error(s);},
  fetch:async(url,init)=>{
    requests.push({url,init});let data;
    if(url==='/clips')data=clipRows;
    else if(url==='/jobs')data=[];
    else if(url==='/variant')data={id:'test',name:'test-variant'};
    else if(url.startsWith('/preview/'))data=JSON.parse(fs.readFileSync(path.join(out,decodeURIComponent(url.slice(9)),'preview.json'),'utf8'));
    else throw Error('Unexpected request '+url);
    return {ok:true,json:async()=>data};
  }};
vm.createContext(sandbox);
vm.runInContext(definitions+'\nglobalThis.api={loadClips,openClip,openComparison,tick,setView,state:()=>({clip,comparison,frame})};',sandbox);
(async()=>{
  const api=sandbox.api;await api.loadClips();
  await api.openClip('Ymca_Dance_hand_back');
  assert.equal(api.state().clip.options.hands,'both');assert(api.state().comparison);
  assert.equal(doc.getElementById('compareView').hidden,false);
  assert.equal(api.state().comparison.source_clip||api.state().comparison.name,'Ymca_Dance');
  api.tick(0);api.setView('side');api.tick(16);
  doc.getElementById('hands').value='left';doc.getElementById('back').value='off';doc.getElementById('versionName').value='YMCA left';
  await doc.getElementById('saveVersion').onclick();
  const body=JSON.parse(requests.find(r=>r.url==='/variant').init.body);
  assert.equal(body.source,'Ymca_Dance_hand_back');assert.equal(body.name,'YMCA left');assert.equal(body.options.hands,'left');assert.equal(body.options.back,'off');
  // Old previews lack all optional metadata, and still use the legacy renderer.
  await api.openClip('Ymca_Dance');assert.equal(doc.getElementById('hands').value,'off');api.tick(32);
  const page=fs.readFileSync(path.join(out,'Ymca_Dance_hand_back','index.html'),'utf8');assert(page.includes('window.EMBEDDED_CLIP='));
  const standaloneScript=page.match(/<script>([\s\S]*?)<\/script>/)[1];
  const independent={...sandbox,window:{devicePixelRatio:1},fetch(){throw Error('Standalone made a network request');}};
  vm.createContext(independent);vm.runInContext(standaloneScript,independent);
  assert.equal(doc.getElementById('side').style.display,'none');
  const result={status:'IMPORT_PAGE_SCRIPT_OK',draw_calls:drawCalls,new_and_legacy_previews:true,synchronized_same_source_comparison:true,save_payload:body,standalone_without_network:true,limit:'DOM/canvas test doubles; live browser layout/playback inspection blocked by CUA approval'};
  fs.writeFileSync(path.join(out,'_review-ymca','page-checks.json'),JSON.stringify(result,null,2));console.log(result.status,drawCalls,'draw calls');
})().catch(e=>{console.error(e);process.exitCode=1;});
