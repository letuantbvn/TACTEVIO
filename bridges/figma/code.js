figma.showUI(__html__,{width:320,height:240,themeColors:true});
function state(){const s=figma.currentPage.selection;const op=s.length&&s.every(n=>'opacity' in n&&n.opacity===s[0].opacity)?s[0].opacity*100:null;return {selection:s.length,zoom:figma.viewport.zoom*100,opacity:op,editor:figma.editorType};}
function selected(){return figma.currentPage.selection.filter(n=>!n.locked);}
figma.ui.onmessage=msg=>{if(!msg||typeof msg.id!=='string')return;let status='ok';try{
 if(msg.type==='state'){figma.ui.postMessage({id:msg.id,state:state(),status});return;}
 if(msg.type!=='action'||figma.editorType!=='figma')throw Error('Unsupported');
 const c=msg.command,p=c.params||{},s=selected(),v=p.value;
 if(c.op==='zoom_selection'){if(!s.length)throw Error();figma.viewport.scrollAndZoomIntoView(s);}
 else if(c.op==='zoom_fit'){const nodes=figma.currentPage.children;if(!nodes.length)throw Error();figma.viewport.scrollAndZoomIntoView(nodes);}
 else if(c.op==='zoom'){if(typeof v!=='number'||!Number.isFinite(v)||v<10||v>400)throw Error();figma.viewport.zoom=v/100;}
 else if(c.op==='opacity'){if(!s.length||typeof v!=='number'||!Number.isFinite(v)||v<0||v>100||!s.every(n=>'opacity' in n))throw Error();for(const n of s)n.opacity=v/100;figma.commitUndo();}
 else if(['align_left','align_right','align_top','align_bottom','align_center','align_middle'].includes(c.op)){
   if(s.length<2||!s.every(n=>n.parent===s[0].parent&&typeof n.x==='number'&&typeof n.y==='number'&&(!('layoutMode' in n.parent)||n.parent.layoutMode==='NONE')))throw Error();
   const left=Math.min(...s.map(n=>n.x)),right=Math.max(...s.map(n=>n.x+n.width)),top=Math.min(...s.map(n=>n.y)),bottom=Math.max(...s.map(n=>n.y+n.height));
   for(const n of s){if(c.op==='align_left')n.x=left;else if(c.op==='align_right')n.x=right-n.width;else if(c.op==='align_top')n.y=top;else if(c.op==='align_bottom')n.y=bottom-n.height;else if(c.op==='align_center')n.x=(left+right-n.width)/2;else n.y=(top+bottom-n.height)/2;}figma.commitUndo();
 }
 else if(c.op==='width'||c.op==='height'){
   if(!s.length||!Number.isFinite(v)||v<1||v>10000||!s.every(n=>typeof n.resize==='function'&&(!('layoutMode' in n.parent)||n.parent.layoutMode==='NONE')))throw Error();
   for(const n of s)n.resize(c.op==='width'?v:n.width,c.op==='height'?v:n.height);figma.commitUndo();
 }
 else throw Error();
 }catch{status='failed';}figma.ui.postMessage({id:msg.id,state:state(),status});};