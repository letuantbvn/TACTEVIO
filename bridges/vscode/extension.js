const vscode=require('vscode'),http=require('node:http'),crypto=require('node:crypto');
let session=null,timer=null,bar=null,epoch=0;
const ACTIONS={format:'editor.action.formatDocument',comment:'editor.action.commentLine',terminal:'workbench.action.terminal.toggleTerminal',palette:'workbench.action.showCommands',save:'workbench.action.files.save',debug_continue:'workbench.action.debug.continue',debug_stop:'workbench.action.debug.stop',debug_step_over:'workbench.action.debug.stepOver',debug_step_into:'workbench.action.debug.stepInto',debug_step_out:'workbench.action.debug.stepOut',find:'actions.find',explorer:'workbench.view.explorer',problems:'workbench.actions.view.problems'};
function stop(){epoch++;session=null;if(timer)clearTimeout(timer);timer=null;if(bar)bar.text='$(debug-disconnect) TACTEVIO: off';}
function post(s,data){return new Promise((resolve,reject)=>{
 const body=JSON.stringify(data),req=http.request({hostname:'127.0.0.1',port:18765,path:'/poll',method:'POST',headers:{Authorization:'Bearer '+s.secret,'Content-Type':'application/json','Content-Length':Buffer.byteLength(body)},timeout:1500},r=>{
  let b='';r.on('data',c=>{b+=c;if(b.length>8192)r.destroy();});r.on('end',()=>{try{if(r.statusCode!==200)throw Error('Bridge rejected');resolve(JSON.parse(b));}catch(e){reject(e);}});r.on('error',reject);
 });req.on('timeout',()=>req.destroy(Error('timeout')));req.on('error',reject);req.end(body);
});}
function state(){const doc=vscode.window.activeTextEditor?.document;const d=doc?vscode.languages.getDiagnostics(doc.uri):[];return {language:doc?.languageId||'none',errors:d.filter(x=>x.severity===vscode.DiagnosticSeverity.Error).length,warnings:d.filter(x=>x.severity===vscode.DiagnosticSeverity.Warning).length,debug:!!vscode.debug.activeDebugSession,focused:vscode.window.state.focused,trusted:vscode.workspace.isTrusted};}
async function dispatch(c,requireFocus=true){if(!vscode.workspace.isTrusted||(requireFocus&&!vscode.window.state.focused)||!Object.hasOwn(ACTIONS,c.op)||Object.keys(c.params||{}).length)throw Error('Unavailable');await vscode.commands.executeCommand(ACTIONS[c.op]);}
async function poll(s,g){if(session!==s||g!==epoch)return;try{
 const reply=await post(s,{app:'vscode',client:s.client,state:state(),ack:s.ack});if(session!==s||g!==epoch)return;s.ack=null;bar.text='$(plug) TACTEVIO';
 const c=reply.command;if(c&&typeof c.id==='string'){let status='failed';try{await dispatch(c);status='ok';}catch{}if(session===s)s.ack={id:c.id,status};}
 }catch{if(session===s)bar.text='$(warning) TACTEVIO: offline';}
 if(session===s&&g===epoch)timer=setTimeout(()=>poll(s,g),600);
}
function activate(context){bar=vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right,10);bar.command='streamdesk.disconnect';bar.show();stop();
 context.subscriptions.push(bar,vscode.commands.registerCommand('streamdesk.connect',async()=>{if(!vscode.workspace.isTrusted){vscode.window.showWarningMessage('TACTEVIO requires a trusted workspace.');return;}const secret=await vscode.window.showInputBox({title:'TACTEVIO local bridge code',password:true,ignoreFocusOut:true,validateInput:x=>/^[a-f0-9]{64}$/.test(x)?undefined:'Enter 64 hex characters from PC Integration Center'});if(!secret)return;stop();const s={secret,client:crypto.randomBytes(16).toString('hex'),ack:null};session=s;poll(s,epoch);}),vscode.commands.registerCommand('streamdesk.disconnect',stop));}
function deactivate(){stop();}
module.exports={activate,deactivate,dispatch,state};