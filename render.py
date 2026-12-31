import bpy, json, sys, math, base64, tempfile, pathlib
from mathutils import Vector, Matrix
args=sys.argv[sys.argv.index('--')+1:]
if len(args)<2: raise SystemExit('Usage: blender -b -t 8 -P render.py -- scene.json output.png [long_edge] [samples]')
s=json.loads(pathlib.Path(args[0]).read_text()); output=str(pathlib.Path(args[1]).resolve()); edge=int(args[2]) if len(args)>2 else 1920; samples=int(args[3]) if len(args)>3 else 64
assert s['format']=='booth-blender-1'
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene; scene.render.engine='CYCLES'; scene.cycles.samples=samples; scene.cycles.use_denoising=True
prefs=bpy.context.preferences.addons['cycles'].preferences
for backend in ('OPTIX','CUDA'):
    try:
        prefs.compute_device_type=backend; prefs.refresh_devices()
        devices=[d for d in prefs.devices if d.type==backend]
        if devices:
            for d in prefs.devices: d.use=d.type==backend
            scene.cycles.device='GPU'; break
    except Exception: continue
else: raise RuntimeError('No compatible GPU detected')
scene.render.resolution_x=round(s['width']*edge/max(s['width'],s['height']));scene.render.resolution_y=round(s['height']*edge/max(s['width'],s['height']));scene.render.resolution_percentage=100
lighting=s.get('lighting',{}); preset=lighting.get('preset','day'); exposure=max(-3,min(3,float(lighting.get('exposure',0))))
scene.view_settings.view_transform='AgX';scene.view_settings.look='None';scene.view_settings.exposure=exposure;scene.view_settings.gamma=1
scene.cycles.adaptive_threshold=.015
scene.cycles.denoising_input_passes='RGB_ALBEDO_NORMAL'
scene.render.filter_size=1.0
scale=.3048
with tempfile.TemporaryDirectory() as tmp:
    images={}
    for key,data in s['assets'].items():
        if isinstance(data,dict):
            p=pathlib.Path(args[0]).parent/(key+'.png')
        else:
            p=pathlib.Path(tmp)/(key+'.png');p.write_bytes(base64.b64decode(data.split(',',1)[1]))
        im=bpy.data.images.load(str(p));images[key]=im
    mats={}
    def linear(x): return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    def material(f):
        key=(f['color'],f['texture'],f['tiled'])
        if key in mats:return mats[key]
        m=bpy.data.materials.new(f['name']);m.use_nodes=True;n=m.node_tree.nodes;l=m.node_tree.links;bs=n.get('Principled BSDF');bs.inputs['Roughness'].default_value=.95;bs.inputs['Specular IOR Level'].default_value=.12
        h=f['color'].lstrip('#');bs.inputs['Base Color'].default_value=(*[linear(int(h[i:i+2],16)/255) for i in (0,2,4)],1)
        if f['texture']:
            tex=n.new('ShaderNodeTexImage');tex.image=images[f['texture']];tex.extension='REPEAT' if f['tiled'] else 'EXTEND';l.new(tex.outputs['Color'],bs.inputs['Base Color']);l.new(tex.outputs['Alpha'],bs.inputs['Alpha'])
        mats[key]=m;return m
    for f in s['faces']:
        if s.get('environment')!='hall' and min(v[2] for v in f['vertices'])<-.05: continue
        verts=[tuple(x*scale for x in v) for v in f['vertices']];mesh=bpy.data.meshes.new(f['name']);mesh.from_pydata(verts,[],[tuple(range(len(verts)))]);mesh.update();obj=bpy.data.objects.new(f['name'],mesh);scene.collection.objects.link(obj);mesh.materials.append(material(f));uv=mesh.uv_layers.new();
        for loop in mesh.loops:
            u,v=f['uv'][loop.vertex_index];uv.data[loop.index].uv=(u,1-v)
    cam=bpy.data.cameras.new('Browser camera');ob=bpy.data.objects.new('Browser camera',cam);scene.collection.objects.link(ob);scene.camera=ob;v=s['camera'];ob.location=Vector(v['eye'])*scale;ob.rotation_euler=Matrix((v['right'],v['up'],[-x for x in v['forward']])).transposed().to_euler();cam.sensor_fit='HORIZONTAL';cam.sensor_width=36;cam.lens=36*s['focal']/s['width'];cam.clip_end=2000;cam.dof.use_dof=False
    world=bpy.data.worlds.new('Diffuse neutral sky');scene.world=world;world.use_nodes=True
    bg=world.node_tree.nodes['Background']; bg.inputs[0].default_value=(.82,.85,.88,1);bg.inputs[1].default_value=max(0,min(2,float(lighting.get('ambient',.65))))
    key=max(0,min(2,float(lighting.get('key',.4))))
    angle=math.radians(float(lighting.get('angle',45)))
    temp=max(3000,min(7500,float(lighting.get('temperature',5500))))
    tint=(1,min(1,.85+.15*(temp-3000)/2500),min(1,.65+.35*(temp-3000)/2500)) if temp<5500 else (max(.8,1-(temp-5500)/10000),1,1)
    if preset=='hall':
        for x in (0,12,24):
            for y in (0,9,18):
                light=bpy.data.lights.new('Soft overhead','AREA');light.energy=500*key;light.shape='DISK';light.size=8;light.color=tint;obj=bpy.data.objects.new('Soft overhead',light);scene.collection.objects.link(obj);obj.location=(x,y,10)
    else:
        light=bpy.data.lights.new('Diffuse directional key','SUN');light.energy=1.2*key;light.angle=math.radians(35 if preset=='day' else 20);light.color=tint;obj=bpy.data.objects.new('Diffuse directional key',light);scene.collection.objects.link(obj);obj.rotation_euler=Vector((math.cos(angle),math.sin(angle),-1.5)).to_track_quat('-Z','Y').to_euler()
    if s.get('environment')!='hall':
        bpy.ops.mesh.primitive_plane_add(size=1800,location=(12,9,-.025))
        ground=bpy.context.object;ground.name='Seamless studio ground';mat=bpy.data.materials.new('Neutral matte ground');mat.use_nodes=True;bs=mat.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=(.36,.36,.36,1);bs.inputs['Roughness'].default_value=.95;ground.data.materials.append(mat)
    scene.render.image_settings.file_format='PNG';scene.render.filepath=output;bpy.ops.render.render(write_still=True)
