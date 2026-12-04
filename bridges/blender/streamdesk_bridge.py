bl_info={'name':'TACTEVIO Local Bridge','author':'TACTEVIO Local','version':(0,2,0),'blender':(3,6,0),'location':'View3D > Sidebar > TACTEVIO','category':'Interface'}
import bpy, json, urllib.request, uuid, re
session=None
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def state():
    c=bpy.context;s=c.scene
    return {'selection':len(c.selected_objects or []),'frame':s.frame_current,'start':s.frame_start,'end':s.frame_end,'mode':str(c.mode),'playing':bool(c.screen and c.screen.is_animation_playing)}
def invoke(c):
    op=c.get('op');p=c.get('params',{});s=bpy.context.scene
    if op in ('frame_next','frame_prev'):s.frame_set(max(s.frame_start,min(s.frame_end,s.frame_current+(1 if op=='frame_next' else -1))))
    elif op=='frame':
        v=p.get('value')
        if type(v)!=int or not s.frame_start<=v<=s.frame_end:raise ValueError('Frame outside scene')
        s.frame_set(v)
    elif op in ('frame_first','frame_last'):s.frame_set(s.frame_start if op=='frame_first' else s.frame_end)
    elif op in ('select_all','deselect_all'):
        if not bpy.ops.object.select_all.poll():raise RuntimeError('Object mode required')
        bpy.ops.object.select_all(action='SELECT' if op=='select_all' else 'DESELECT')
    elif op=='toggle_edit_mode':
        if not bpy.ops.object.mode_set.poll() or not bpy.context.object or bpy.context.object.type!='MESH':raise RuntimeError('Mesh required')
        if bpy.context.mode not in ('OBJECT','EDIT_MESH'):raise RuntimeError('Unsupported mode')
        bpy.ops.object.mode_set(mode='EDIT' if bpy.context.mode=='OBJECT' else 'OBJECT')
    elif op=='play_pause':
        if not bpy.ops.screen.animation_play.poll():raise RuntimeError('No playback context')
        bpy.ops.screen.animation_play()
    else:raise ValueError('Unsupported')
def poll():
    global session
    s=session
    if not s:return None
    try:
        body=json.dumps({'app':'blender','client':s['client'],'state':state(),'ack':s.get('ack')}).encode()
        req=urllib.request.Request('http://127.0.0.1:18765/poll',body,{'Content-Type':'application/json','Authorization':'Bearer '+s['secret']})
        with opener.open(req,timeout=.25) as r:reply=json.loads(r.read(8192))
        s['ack']=None;s['status']='Connected'
        if reply.get('command'):
            c=reply['command'];status='failed'
            try:invoke(c);status='ok'
            except Exception:pass
            s['ack']={'id':c['id'],'status':status}
    except Exception:s['status']='Offline'
    return 1.0
def disconnect():
    global session
    session=None
    if bpy.app.timers.is_registered(poll):bpy.app.timers.unregister(poll)
class STREAMDESK_OT_connect(bpy.types.Operator):
    bl_idname='streamdesk.connect';bl_label='Connect Local Bridge'
    def execute(self,context):
        global session
        secret=context.window_manager.streamdesk_secret.strip()
        if not re.fullmatch('[a-f0-9]{64}',secret):self.report({'ERROR'},'Enter local bridge code');return {'CANCELLED'}
        disconnect();context.window_manager.streamdesk_secret='';session={'client':uuid.uuid4().hex,'secret':secret,'status':'Connecting','ack':None};bpy.app.timers.register(poll,first_interval=.1,persistent=False);return {'FINISHED'}
class STREAMDESK_OT_disconnect(bpy.types.Operator):
    bl_idname='streamdesk.disconnect';bl_label='Disconnect'
    def execute(self,context):disconnect();return {'FINISHED'}
class STREAMDESK_PT_panel(bpy.types.Panel):
    bl_label='TACTEVIO';bl_idname='STREAMDESK_PT_panel';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='TACTEVIO'
    def draw(self,context):
        l=self.layout;l.label(text=session.get('status','Disconnected') if session else 'Disconnected')
        l.prop(context.window_manager,'streamdesk_secret',text='Bridge code');l.operator('streamdesk.connect');l.operator('streamdesk.disconnect')
classes=(STREAMDESK_OT_connect,STREAMDESK_OT_disconnect,STREAMDESK_PT_panel)
def register():
    for cls in classes:bpy.utils.register_class(cls)
    bpy.types.WindowManager.streamdesk_secret=bpy.props.StringProperty(subtype='PASSWORD',options={'SKIP_SAVE'})
def unregister():
    disconnect();del bpy.types.WindowManager.streamdesk_secret
    for cls in reversed(classes):bpy.utils.unregister_class(cls)
if __name__=='__main__':register()
