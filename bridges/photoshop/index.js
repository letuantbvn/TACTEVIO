const {app,core}=require('photoshop'),{entrypoints}=require('uxp');
let session=null,epoch=0,timer=null;const $=id=>document.getElementById(id);
function stop(){epoch++;session=null;clearTimeout(timer);if($('status'))$('status').textContent='Disconnected';}
function state(){if(!app.documents.length)return {document_open:false,selection:0};const layers=app.activeDocument.activeLayers;return {document_open:true,selection:layers.length,opacity:layers.length&&layers.every(x=>x.opacity===layers[0].opacity)?layers[0].opacity:null};}
async function action(c,guard=()=>true){const p=c.params||{};if(!['opacity','show_layers','hide_layers','fill_opacity','lock_layers','unlock_layers'].includes(c.op))throw Error('Unsupported');
 if(['opacity','fill_opacity'].includes(c.op)&&(!Number.isFinite(p.value)||p.value<0||p.value>100))throw Error('Range');
 await core.executeAsModal(async()=>{if(!guard()||!app.documents.length)throw Error();const layers=app.activeDocument.activeLayers;if(!layers.length)throw Error();if(c.op==='fill_opacity'&&!layers.every(l=>'fillOpacity' in l))throw Error('Unsupported layer');
 if(['lock_layers','unlock_layers'].includes(c.op)&&!layers.every(l=>'allLocked' in l))throw Error('Unsupported lock');
 for(const layer of layers){if(c.op==='opacity')layer.opacity=p.value;else if(c.op==='fill_opacity')layer.fillOpacity=p.value;else if(c.op==='lock_layers'||c.op==='unlock_layers')layer.allLocked=c.op==='lock_layers';else layer.visible=c.op==='show_layers';}},{commandName:'TACTEVIO layer control'});
}
async function loop(s,g){if(session!==s||epoch!==g)return;try{
 const r=await fetch('http://127.0.0.1:18765/poll',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+s.secret},body:JSON.stringify({app:'photoshop',client:s.client,state:state(),ack:s.ack})});if(!r.ok)throw Error();const reply=await r.json();if(session!==s||epoch!==g)return;s.ack=null;$('status').textContent='Connected';
 if(reply.command){let status='failed';try{await action(reply.command,()=>session===s&&epoch===g);status='ok';}catch{}if(session===s)s.ack={id:reply.command.id,status};}
 }catch{if(session===s)$('status').textContent='Offline / check network permission';}if(session===s&&epoch===g)timer=setTimeout(()=>loop(s,g),700);}
function bind(){if(!$('connect'))return;$('connect').onclick=()=>{const secret=$('secret').value.trim();if(!/^[a-f0-9]{64}$/.test(secret)){$('status').textContent='Invalid code';return;}stop();$('secret').value='';const client=Array.from({length:32},()=>Math.floor(Math.random()*16).toString(16)).join('');const s={secret,client,ack:null};session=s;loop(s,epoch);};$('stop').onclick=stop;}
entrypoints.setup({panels:{streamdeskPanel:{show:bind,hide:stop,destroy:stop}}});bind();