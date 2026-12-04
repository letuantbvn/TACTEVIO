"""Bounded source/preview/filter metadata for OBS 5; no capture or settings access."""
import math,time
def name(v):return isinstance(v,str) and 1<=len(v)<=200
def validate_detail(op,p):
    required={'preview_scene':{'name'},'source_enabled':{'scene','item_id','source','enabled'},'filter_enabled':{'scene','source','filter','enabled'}}
    if op not in required or not isinstance(p,dict) or set(p)!=required[op]:raise ValueError('Invalid OBS detail action')
    if any(not name(p[k]) for k in set(p)-{'enabled','item_id'}):raise ValueError('Invalid OBS name')
    if 'enabled' in p and type(p['enabled'])!=bool:raise ValueError('Invalid enabled flag')
    if 'item_id' in p and (type(p['item_id'])!=int or not 0<=p['item_id']<=2**31-1):raise ValueError('Invalid source ID')
def rows(items):
    if not isinstance(items,list):return []
    out=[]
    for x in items[:40]:
        if not isinstance(x,dict) or not name(x.get('sourceName')) or type(x.get('sceneItemId'))!=int or type(x.get('sceneItemEnabled'))!=bool:continue
        out.append({'source':x['sourceName'],'item_id':x['sceneItemId'],'enabled':x['sceneItemEnabled'],'group':bool(x.get('isGroup',False))})
    return out
def filters(items):
    if not isinstance(items,list):return []
    return [{'filter':x['filterName'],'enabled':x['filterEnabled']} for x in items[:12] if isinstance(x,dict) and name(x.get('filterName')) and type(x.get('filterEnabled'))==bool]
def scene_rows(c,scene):
    if not name(scene):return []
    return rows(c.get_scene_item_list(scene).scene_items)
def read(c,state,deadline=1.2):
    result={'detail_status':'unavailable','preview_scene':'','sources':[],'filters':[]}
    start=time.monotonic();scene=state.get('scene')
    if state.get('studio'):
        try:
            p=c.get_current_preview_scene().current_preview_scene_name
            if name(p):result['preview_scene']=p
        except Exception:pass
    if not name(scene):return result
    try:
        source_rows=scene_rows(c,scene);result['sources']=source_rows;result['detail_status']='ready'
    except Exception:return result
    # Limit queries and never enumerate filter settings or nested groups.
    names=list(dict.fromkeys(x['source'] for x in source_rows))[:6]
    for n in names:
        if time.monotonic()-start>=deadline:result['detail_status']='partial';break
        try:
            for f in filters(c.get_source_filter_list(n).filters):result['filters'].append(dict(f,source=n))
        except Exception:result['detail_status']='partial'
    if len(set(x['source'] for x in source_rows))>6:result['detail_status']='partial'
    return result
def execute(c,op,p,state,check=lambda:True):
    validate_detail(op,p)
    if op=='preview_scene':
        if not state.get('studio') or p['name'] not in state.get('scenes',[]):raise ValueError('Preview unavailable')
        if not check():raise RuntimeError('Authorization expired')
        c.set_current_preview_scene(p['name']);return
    # Avoid stale scene item ID: require current program, fresh source name and membership.
    current=c.get_current_program_scene().current_program_scene_name
    if current!=p['scene']:raise ValueError('Program scene changed')
    entries=scene_rows(c,current)
    if op=='source_enabled':
        if not any(x['item_id']==p['item_id'] and x['source']==p['source'] for x in entries):raise ValueError('Source not found')
        if not check():raise RuntimeError('Authorization expired')
        c.set_scene_item_enabled(current,p['item_id'],p['enabled'])
    else:
        if not any(x['source']==p['source'] for x in entries):raise ValueError('Source not found')
        if not any(x['filter']==p['filter'] for x in filters(c.get_source_filter_list(p['source']).filters)):raise ValueError('Filter not found')
        if not check():raise RuntimeError('Authorization expired')
        c.set_source_filter_enabled(p['source'],p['filter'],p['enabled'])
