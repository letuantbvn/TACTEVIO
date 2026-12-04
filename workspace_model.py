"""Backward-compatible workspace/page/folder tree model for TACTEVIO V3.2."""
import copy, uuid
import studio_model as M

ROOT_NS=uuid.UUID('7d39b36e-68d4-4f4f-b44c-fb68c2b96f22')
MAX_PAGES=60
MAX_DEPTH=8

def root_id(workspace):
    if workspace.get('id'):return str(workspace['id'])
    return uuid.uuid5(ROOT_NS,'workspace:'+str(workspace.get('name','Workspace'))).hex

def ensure(workspace):
    workspace.setdefault('id',root_id(workspace))
    workspace.setdefault('subpages',[])
    if not isinstance(workspace['subpages'],list):raise ValueError('Workspace subpages must be a list')
    for i,p in enumerate(workspace['subpages']):
        if not isinstance(p,dict):raise ValueError('Invalid page')
        p.setdefault('id',uuid.uuid5(ROOT_NS,f"workspace:{workspace['id']}:page:{i}:{p.get('name','Page')}").hex)
        p.setdefault('name',f'Page {i+1}')
        p.setdefault('parent_folder_id',None)
        p.setdefault('rows',workspace.get('rows',4))
        p.setdefault('cols',workspace.get('cols',3))
        p.setdefault('buttons',[])
    return workspace

def upgrade(workspaces):
    if not isinstance(workspaces,list):raise ValueError('Workspaces must be a list')
    for w in workspaces:ensure(w)
    return workspaces

def all_pages(workspace):
    ensure(workspace)
    return [workspace]+workspace['subpages']

def get_page(workspace,page_id=None):
    ensure(workspace)
    if page_id is None or str(page_id)==str(workspace['id']):return workspace
    return next((p for p in workspace['subpages'] if str(p['id'])==str(page_id)),None)

def page_id(workspace,page):
    ensure(workspace)
    return str(workspace['id'] if page is workspace else page['id'])

def page_index(workspace,page_id_value):
    return next((i for i,p in enumerate(all_pages(workspace)) if page_id(workspace,p)==str(page_id_value)),0)

def folder_owner(workspace,folder_id):
    for p in all_pages(workspace):
        b=next((b for b in p['buttons'] if b['id']==folder_id and b.get('kind')=='folder'),None)
        if b:return p,b
    return None,None

def parent_page(workspace,page):
    folder=page.get('parent_folder_id') if page is not workspace else None
    if not folder:return None
    owner,_=folder_owner(workspace,folder)
    return owner

def path(workspace,page):
    ensure(workspace)
    if page is workspace:return str(workspace['name'])
    parts=[str(page['name'])]
    if not page.get('parent_folder_id'):return str(workspace['name'])+' / '+parts[0]
    seen=set();current=page
    while current is not workspace:
        fid=current.get('parent_folder_id')
        if not fid or fid in seen:break
        seen.add(fid);owner,folder=folder_owner(workspace,fid)
        if owner is None:break
        if owner is workspace:parts.append(str(workspace['name']))
        else:
            parts.append(str(owner['name']))
            if not owner.get('parent_folder_id'):parts.append(str(workspace['name']));break
        current=owner
    return ' / '.join(reversed(parts))


def rename_workspace(workspaces,workspace,name):
    name=str(name).strip()
    if not 1<=len(name)<=48:raise ValueError('Workspace name must be 1?48 characters')
    old=workspace['name']
    if any(w is not workspace and w['name'].casefold()==name.casefold() for w in workspaces):raise ValueError('Workspace names must be unique')
    workspace['name']=name
    for other in workspaces:
        for p in all_pages(other):
            for b in p['buttons']:
                if b.get('kind')=='folder' and not b.get('target_page_id') and b.get('target')==old:b['target']=name
    return workspace

def rename_page(workspace,page,name):
    name=str(name).strip()
    if page is workspace:raise ValueError('Rename the Workspace to rename its home page')
    if not 1<=len(name)<=48:raise ValueError('Page name must be 1?48 characters')
    if any(p is not page and p.get('parent_folder_id')==page.get('parent_folder_id') and p['name'].casefold()==name.casefold() for p in workspace['subpages']):raise ValueError('Page names must be unique among siblings')
    page['name']=name
    owner,folder=folder_owner(workspace,page.get('parent_folder_id'))
    if folder is not None:folder['label']=name
    return page

def root_pages(workspace):
    return [workspace]+[p for p in ensure(workspace)['subpages'] if not p.get('parent_folder_id')]

def new_page(workspace,name,parent_folder_id=None):
    ensure(workspace)
    name=str(name).strip()
    if not 1<=len(name)<=48:raise ValueError('Page name must be 1–48 characters')
    if len(workspace['subpages'])>=MAX_PAGES:raise ValueError('Workspace page limit reached')
    if parent_folder_id:
        owner,folder=folder_owner(workspace,parent_folder_id)
        if owner is None:raise ValueError('Parent folder no longer exists')
        if folder.get('target_page_id'):raise ValueError('Folder already has a page')
        depth=0;current=owner;seen=set()
        while current is not workspace:
            fid=current.get('parent_folder_id')
            if not fid or fid in seen:break
            seen.add(fid);current,_=folder_owner(workspace,fid)
            if current is None:raise ValueError('Parent folder no longer exists')
            depth+=1
        if depth+1>MAX_DEPTH:raise ValueError('Maximum folder depth is 8')
    siblings=[p for p in workspace['subpages'] if p.get('parent_folder_id')==parent_folder_id]
    if parent_folder_id is None:siblings += [workspace]
    if any(p['name'].casefold()==name.casefold() for p in siblings):raise ValueError('A page with this name already exists here')
    p={'id':uuid.uuid4().hex,'name':name,'parent_folder_id':parent_folder_id,'rows':4,'cols':3,'buttons':[]}
    workspace['subpages'].append(p)
    if parent_folder_id:folder['target_page_id']=p['id']
    return p

def add_folder(workspace,parent_page_obj,name):
    ensure(workspace)
    if parent_page_obj not in all_pages(workspace):raise ValueError('Parent page is not in this workspace')
    b={'label':str(name).strip(),'icon':'folder-outline','color':'#F1A85D','steps':[],'kind':'folder'}
    b=M.add(parent_page_obj,b);folder_id=b['id']
    try:child=new_page(workspace,name,folder_id)
    except Exception:
        parent_page_obj['buttons'][:]=[x for x in parent_page_obj['buttons'] if x['id']!=folder_id]
        raise
    return b,child

def descendants(workspace,page):
    ensure(workspace);result=[];pending=[page]
    while pending:
        current=pending.pop()
        if current in result:continue
        result.append(current)
        folder_ids={b['id'] for b in current['buttons'] if b.get('kind')=='folder'}
        pending.extend(p for p in workspace['subpages'] if p.get('parent_folder_id') in folder_ids)
    return result

def delete_page(workspace,page_id_value):
    ensure(workspace)
    target=get_page(workspace,page_id_value)
    if target is None or target is workspace:raise ValueError('Select a child page to delete')
    owner=parent_page(workspace,target);fid=target.get('parent_folder_id')
    removed=descendants(workspace,target);removed_ids={page_id(workspace,p) for p in removed}
    if owner is not None:owner['buttons'][:]=[b for b in owner['buttons'] if b['id']!=fid]
    workspace['subpages'][:]=[p for p in workspace['subpages'] if page_id(workspace,p) not in removed_ids]
    return owner or workspace

def duplicate_page(workspace,page):
    ensure(workspace)
    subtree=descendants(workspace,page)
    page_map={page_id(workspace,p):uuid.uuid4().hex for p in subtree}
    button_map={b['id']:uuid.uuid4().hex for p in subtree for b in p['buttons']}
    clones=[]
    for original in subtree:
        clone=copy.deepcopy(original)
        clone['id']=page_map[page_id(workspace,original)]
        clone['name']='Copy of '+str(original['name']) if original is page else str(original['name'])
        if original is workspace:
            for key in ('app','pack_app','pack_version','subpages'):clone.pop(key,None)
        clone['buttons']=[dict(b,id=button_map[b['id']]) for b in original['buttons']]
        for b in clone['buttons']:
            if b.get('target_page_id') in page_map:b['target_page_id']=page_map[b['target_page_id']]
        if original is page:
            clone['parent_folder_id']=None
        elif original.get('parent_folder_id') in button_map:
            clone['parent_folder_id']=button_map[original['parent_folder_id']]
        clones.append(clone)
    if len(workspace['subpages'])+len(clones)>MAX_PAGES:raise ValueError('Workspace page limit reached')
    if page is workspace:
        clone=clones[0];clone['parent_folder_id']=None
        base=clone['name'];suffix=2
        while any(p['name'].casefold()==clone['name'].casefold() for p in root_pages(workspace)):
            clone['name']=base+' '+str(suffix);suffix+=1
        workspace['subpages'].extend(clones)
    else:
        if page.get('parent_folder_id'):
            owner=parent_page(workspace,page)
            if owner is None:raise ValueError('Parent page no longer exists')
            source_folder=next(b for b in owner['buttons'] if b['id']==page['parent_folder_id'])
            folder_id=uuid.uuid4().hex
            new_folder=copy.deepcopy(source_folder);new_folder.update(id=folder_id,label='Copy of '+source_folder['label'],target_page_id=clones[0]['id'])
            new_folder=M.add(owner,new_folder);folder_id=new_folder['id']
            clones[0]['parent_folder_id']=folder_id
        else:
            clones[0]['parent_folder_id']=None
            base=clones[0]['name'];suffix=2
            while any(p['name'].casefold()==clones[0]['name'].casefold() for p in root_pages(workspace)):
                clones[0]['name']=base+' '+str(suffix);suffix+=1
        workspace['subpages'].extend(clones)
    return clones[0]

def validate(workspace,global_page_ids=None,global_button_ids=None):
    ensure(workspace)
    if not isinstance(workspace['id'],str) or not workspace['id'] or len(workspace['id'])>64:raise ValueError('Invalid workspace ID')
    if len(workspace['subpages'])>MAX_PAGES:raise ValueError('Workspace page limit reached')
    page_ids=set();button_ids=set();owner_by_folder={}
    for p in all_pages(workspace):
        pid=page_id(workspace,p)
        if pid in page_ids or (global_page_ids is not None and pid in global_page_ids):raise ValueError('Duplicate page ID')
        page_ids.add(pid)
        if not isinstance(p.get('name'),str) or not 1<=len(p['name'].strip())<=48:raise ValueError('Page names must be 1–48 characters')
        if not 1<=int(p.get('rows',4))<=10 or not 1<=int(p.get('cols',3))<=8:raise ValueError('Invalid page grid')
        if not isinstance(p.get('buttons'),list) or len(p['buttons'])>80:raise ValueError('Invalid page widgets')
        M.slots(p)
        for b in p['buttons']:
            bid=b.get('id')
            if not isinstance(bid,str) or not bid or bid in button_ids or (global_button_ids is not None and bid in global_button_ids):raise ValueError('Duplicate or invalid widget ID')
            button_ids.add(bid)
            if b.get('kind')=='folder':
                owner_by_folder[bid]=(p,b)
    names={}
    for p in all_pages(workspace)[1:]:
        fid=p.get('parent_folder_id')
        if fid:
            owner,folder=owner_by_folder.get(fid,(None,None))
            if owner is None or folder.get('target_page_id')!=p['id']:raise ValueError('Folder page has no matching parent folder')
        elif p.get('parent_folder_id') not in (None,''):
            raise ValueError('Invalid parent folder')
        key=str(fid or 'root')
        name=p['name'].casefold()
        if name in names.setdefault(key,set()):raise ValueError('Page names must be unique among siblings')
        names[key].add(name)
    for p in all_pages(workspace):
        for b in p['buttons']:
            target=b.get('target_page_id')
            if b.get('kind')=='folder' and target:
                child=get_page(workspace,target)
                if child is None or child.get('parent_folder_id')!=b['id']:raise ValueError('Folder target does not match child page')
            elif target:raise ValueError('Only folder widgets can target a page')
    for p in all_pages(workspace)[1:]:
        depth=1;current=p;seen=set()
        while current is not workspace:
            fid=current.get('parent_folder_id')
            if not fid or fid in seen:break
            seen.add(fid);owner,_=owner_by_folder[fid]
            if owner is workspace:break
            current=owner;depth+=1
            if depth>MAX_DEPTH:raise ValueError('Maximum folder depth is 8')
        if depth>MAX_DEPTH:raise ValueError('Maximum folder depth is 8')
    if global_page_ids is not None:global_page_ids.update(page_ids)
    if global_button_ids is not None:global_button_ids.update(button_ids)
    return workspace
