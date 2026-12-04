"""Bounded workflow engine. Conditions are local foreground/process checks, no eval."""
import integrations as I
import psutil
MAX_STEPS=60
LEAF={'hotkey','app','url','delay','text','volume','wol','http','mqtt','obs','plugin','app_hotkey','obs_native'}
def validate(steps,depth=0):
    if depth>3 or not isinstance(steps,list) or len(steps)>12:raise ValueError('Workflow limit: 12 nodes per level, depth 3')
    total=0
    for s in steps:
        t=s['type']
        if t=='if':
            if s.get('condition') not in ('foreground','process_running') or not isinstance(s.get('process'),str) or not s['process']:raise ValueError('Invalid condition')
            total+=1+max(validate(s.get('then',[]),depth+1),validate(s.get('else',[]),depth+1))
        elif t=='loop':
            n=s.get('count')
            if type(n)!=int or not 1<=n<=5:raise ValueError('Loop 1–5 times')
            total+=1+n*validate(s.get('body',[]),depth+1)
        else:
            if t not in LEAF:raise ValueError('Unknown step')
            if I.PL.managed(s):
                if depth!=0 or len(steps)!=1:raise ValueError('Managed plugin must be standalone')
                I.PL.action_ref(s)
            if t in ('app_hotkey','obs_native'):I.IR.validate_step(s,I.VK)
            if t=='obs_native' and (depth!=0 or len(steps)!=1):raise ValueError('OBS native action must be a standalone tile')
            if t=='hotkey' and (not isinstance(s.get('keys'),list) or not 1<=len(s['keys'])<=5 or any(k not in I.VK for k in s['keys'])):raise ValueError('Invalid hotkey')
            if t=='delay' and not 0<=int(s['ms'])<=2000:raise ValueError('Delay 0–2000 ms')
            if t in ('url','http') and not s['url'].startswith(('http://','https://')):raise ValueError('HTTP(S) only')
            total+=1
    if total>MAX_STEPS:raise ValueError('Workflow execution budget exceeded')
    return total
def condition(s):
    name=s['process'].lower()
    if s['condition']=='foreground':return I.foreground()==name
    return any((p.info.get('name') or '').lower()==name for p in psutil.process_iter(['name']))
def execute(button,root):
    steps=button.get('steps',[]);validate(steps)
    def walk(nodes):
        for s in nodes:
            t=s['type']
            if t=='if':walk(s.get('then',[]) if condition(s) else s.get('else',[]))
            elif t=='loop':
                for _ in range(s['count']):walk(s.get('body',[]))
            else:I.run_steps({'steps':[s]},root)
    walk(steps)
