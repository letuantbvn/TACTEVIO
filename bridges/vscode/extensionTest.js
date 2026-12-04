// Actual VS Code extension-host smoke test in an isolated profile.
const assert=require('node:assert/strict'),vscode=require('vscode');
async function run(){
 const plugin=require('./extension.js');
 const doc=await vscode.workspace.openTextDocument({language:'javascript',content:'const fixture = 1;\n'});
 const editor=await vscode.window.showTextDocument(doc);
 editor.selection=new vscode.Selection(0,0,0,0);
 assert.equal(plugin.state().language,'javascript');
 await plugin.dispatch({op:'comment',params:{}},false);
 assert.ok(doc.getText().startsWith('//'));
 await plugin.dispatch({op:'comment',params:{}},false);
 assert.ok(doc.getText().startsWith('const'));
 await assert.rejects(()=>plugin.dispatch({op:'not_allowed',params:{}},false));
 await assert.rejects(()=>plugin.dispatch({op:'comment',params:{script:'invalid'}},false));
 await vscode.commands.executeCommand('workbench.action.revertAndCloseActiveEditor');
 console.log('STREAMDESK_VSCODE_HOST_PASS: comment toggle, state, allowlist, parameter denial');
}
module.exports={run};