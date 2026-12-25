"""골프공이 수박을 뚫는 순간. 실행: python melon.py 시각(초,충돌=0) 출력.png 샘플수 크기%  — 움직임은 전부 식으로 계산"""
import bpy,bmesh,sys,math,numpy as np
from mathutils import Vector,Matrix,Euler
import os;HERE=os.path.dirname(os.path.abspath(__file__));t=float(sys.argv[1]);out=sys.argv[2];spp=int(sys.argv[3]);pct=int(sys.argv[4]);r=np.random.default_rng(5)
bpy.ops.wm.read_factory_settings(use_empty=True);S=bpy.context.scene;C=bpy.context.collection
def mat(n):m=bpy.data.materials.new(n);m.use_nodes=True;return m,m.node_tree.nodes,m.node_tree.links,m.node_tree.nodes['Principled BSDF']
def obj(n,me,m):o=bpy.data.objects.new(n,me);C.objects.link(o);me.materials.append(m);return o
# ── 수박 재질: 원래 위치(orig)로 껍질·흰 부분·빨간 속을 나눈다 ──
RM=1.25
m,N,L,B=mat('melon');at=N.new('ShaderNodeAttribute');at.attribute_name='orig';ln=N.new('ShaderNodeVectorMath');ln.operation='LENGTH';L.new(at.outputs['Vector'],ln.inputs[0])
ns=N.new('ShaderNodeTexNoise');ns.inputs['Scale'].default_value=5;ns.inputs['Detail'].default_value=8;L.new(at.outputs['Vector'],ns.inputs['Vector'])
ad=N.new('ShaderNodeMath');ad.operation='MULTIPLY_ADD';L.new(ns.outputs['Factor' if 'Factor' in ns.outputs else 0],ad.inputs[0]);ad.inputs[1].default_value=.035;L.new(ln.outputs['Value'],ad.inputs[2])
cr=N.new('ShaderNodeValToRGB');e=cr.color_ramp.elements;dv=N.new('ShaderNodeMath');dv.operation='DIVIDE';dv.inputs[1].default_value=RM+.02;L.new(ad.outputs[0],dv.inputs[0]);L.new(dv.outputs[0],cr.inputs[0])
e[0].position=0;e[0].color=(.62,.02,.025,1);e[1].position=1;e[1].color=(.55,.7,.32,1)
for p,c in((.6,(.72,.03,.035,1)),(.86,(.75,.07,.06,1)),(.905,(.85,.42,.33,1)),(.93,(.82,.86,.68,1)),(.965,(.6,.75,.4,1))):x=e.new(p);x.color=c
# 겉껍질 줄무늬
sep=N.new('ShaderNodeSeparateXYZ');L.new(at.outputs['Vector'],sep.inputs[0]);an=N.new('ShaderNodeMath');an.operation='ARCTAN2';L.new(sep.outputs['Y'],an.inputs[0]);L.new(sep.outputs['Z'],an.inputs[1])
n2=N.new('ShaderNodeTexNoise');n2.inputs['Scale'].default_value=3.2;n2.inputs['Detail'].default_value=10;n2.inputs['Roughness'].default_value=.68;L.new(at.outputs['Vector'],n2.inputs['Vector'])
a2=N.new('ShaderNodeMath');a2.operation='MULTIPLY_ADD';L.new(n2.outputs[0],a2.inputs[0]);a2.inputs[1].default_value=9;ml=N.new('ShaderNodeMath');ml.operation='MULTIPLY';ml.inputs[1].default_value=11;L.new(an.outputs[0],ml.inputs[0]);L.new(ml.outputs[0],a2.inputs[2])
si=N.new('ShaderNodeMath');si.operation='SINE';L.new(a2.outputs[0],si.inputs[0]);sr=N.new('ShaderNodeValToRGB');q=sr.color_ramp.elements;q[0].position=.25;q[0].color=(.012,.055,.012,1);q[1].position=.7;q[1].color=(.13,.29,.055,1);L.new(si.outputs[0],sr.inputs[0])
gt=N.new('ShaderNodeMath');gt.operation='GREATER_THAN';gt.inputs[1].default_value=RM*.988;L.new(ln.outputs['Value'],gt.inputs[0]);mx=N.new('ShaderNodeMix');mx.data_type='RGBA';L.new(gt.outputs[0],mx.inputs['Factor']);L.new(cr.outputs[0],mx.inputs[6]);L.new(sr.outputs[0],mx.inputs[7]);L.new(mx.outputs[2],B.inputs['Base Color'])
B.inputs['Roughness'].default_value=.22;B.inputs['Subsurface Weight'].default_value=.25;B.inputs['Subsurface Radius'].default_value=(.12,.03,.02);B.inputs['Coat Weight'].default_value=.4;B.inputs['Coat Roughness'].default_value=.08
b3=N.new('ShaderNodeTexNoise');b3.inputs['Scale'].default_value=26;b3.inputs['Detail'].default_value=6;L.new(at.outputs['Vector'],b3.inputs['Vector']);bu=N.new('ShaderNodeBump');bu.inputs['Distance'].default_value=.05;iv=N.new('ShaderNodeMath');iv.operation='SUBTRACT';iv.inputs[0].default_value=.75;L.new(gt.outputs[0],iv.inputs[1]);iv.use_clamp=True;L.new(iv.outputs[0],bu.inputs['Strength']);L.new(b3.outputs[0],bu.inputs['Height']);L.new(bu.outputs[0],B.inputs['Normal'])
MEL=m
j,Nj,Lj,Bj=mat('juice');Bj.inputs['Base Color'].default_value=(.85,.03,.035,1);Bj.inputs['Roughness'].default_value=.04;Bj.inputs['Transmission Weight'].default_value=.55;Bj.inputs['IOR'].default_value=1.34
sd,_,_,Bs=mat('seed');Bs.inputs['Base Color'].default_value=(.012,.008,.006,1);Bs.inputs['Roughness'].default_value=.18
# ── 조각내기: 공이 지나는 길(x축) 가까이일수록 잘게 ──
P=[]
while len(P)<95:
    p=r.normal(size=3);p*=RM*r.random()**.45/np.linalg.norm(p)
    if r.random()<(1 if math.hypot(p[1],p[2])<.55 or abs(p[0])>.8 else .4):P.append(p)
P=np.array(P);base=bmesh.new();bmesh.ops.create_icosphere(base,subdivisions=5,radius=RM)
SQ=Matrix.Diagonal((1.12,1,1,1));CZ=RM+.0
hit=max(t,0);k=1-math.exp(-hit*26);drops=[]
def seedm():
    b=bmesh.new();bmesh.ops.create_uvsphere(b,u_segments=16,v_segments=10,radius=1);me=bpy.data.meshes.new('s');bmesh.ops.scale(b,vec=(.05,.032,.016),verts=b.verts);b.to_mesh(me)
    for f in me.polygons:f.use_smooth=True
    me.materials.append(sd);return me
SEED=seedm()
if t<0:      # 맞기 전에는 금이 없는 통수박
    me=bpy.data.meshes.new('w');base.to_mesh(me);co=np.zeros(len(me.vertices)*3);me.vertices.foreach_get('co',co);A=me.attributes.new('orig','FLOAT_VECTOR','POINT');A.data.foreach_set('vector',co.astype('f4'));[setattr(f,'use_smooth',True) for f in me.polygons];ob=obj('w',me,MEL);ob.location=(0,0,CZ);ob.scale=(1.12,1,1)
for i,p in enumerate(P if t>=0 else []):
    b=base.copy();o=np.argsort(((P-p)**2).sum(1))[1:26]
    for a in o:
        n=P[a]-p;c=(P[a]+p)/2;g=b.verts[:]+b.edges[:]+b.faces[:]
        if not g:break
        cut=bmesh.ops.bisect_plane(b,geom=g,plane_co=c,plane_no=n,clear_outer=True)['geom_cut'];ed=[x for x in cut if isinstance(x,bmesh.types.BMEdge)]
        if ed:bmesh.ops.contextual_create(b,geom=ed)
    if len(b.faces)<4:continue
    me=bpy.data.meshes.new('f');bmesh.ops.triangulate(b,faces=[f for f in b.faces if len(f.verts)>3]);b.to_mesh(me);co=np.zeros(len(me.vertices)*3);me.vertices.foreach_get('co',co);co=co.reshape(-1,3)
    A=me.attributes.new('orig','FLOAT_VECTOR','POINT');A.data.foreach_set('vector',co.ravel().astype('f4'))
    R0=np.linalg.norm(co,axis=1)
    for f in me.polygons:f.use_smooth=all(R0[v]>RM*.995 for v in f.vertices)
    ce=co.mean(0);me.vertices.foreach_set('co',(co-ce).ravel());ob=obj('m',me,MEL)
    rad=np.array([ce[0]*.35,ce[1],ce[2]]);ds=math.hypot(ce[1],ce[2]);sp=5.2/(1+1.6*ds)*(1+.45*r.random());di=rad/(np.linalg.norm(rad)+.12);ex=max(0,ce[0])/RM;v=di*sp+np.array([1.6+4.6*ex*math.exp(-ds*1.6)-(1.9 if ce[0]<-.95 and ds<.5 else 0),0,1.1]);dl=.012*max(0,ce[0]+RM)/1.0;u=max(0,hit-dl)
    pos=ce*np.array([1.12,1,1])+v*u*(1-.18*u)+np.array([0,0,CZ-2.2*u*u]);pos[2]=max(pos[2],.12);w=r.normal(size=3)*4.2/(1+ds)
    ob.location=pos;ob.rotation_euler=Euler(tuple(w*u));ob.scale=(1.12,1,1)
    bv=ob.modifiers.new('b','BEVEL');bv.width=.012;bv.segments=2;bv.limit_method='ANGLE';bv.angle_limit=.6
    if np.linalg.norm(ce)<RM*.92:
        for f in me.polygons:
            if f.area>.03 and r.random()<.32 and .25<np.linalg.norm(np.array(f.center)+ce)<RM*.84:
                so=bpy.data.objects.new('sd',SEED);C.objects.link(so);so.parent=ob;so.location=f.center+f.normal*.006;so.rotation_mode='QUATERNION';so.rotation_quaternion=f.normal.to_track_quat('Z','Y')
# ── 즙과 작은 살점 ──
ico=[]
for z in range(5):
    b=bmesh.new();bmesh.ops.create_icosphere(b,subdivisions=3,radius=1)
    for vv in b.verts:vv.co*=1+.28*math.sin(vv.co.x*3+z*2)*math.cos(vv.co.y*2.6+z)+.12*math.sin(vv.co.z*6+z)
    me=bpy.data.meshes.new('d');b.to_mesh(me);me.materials.append(j if z<4 else MEL);[setattr(f,'use_smooth',True) for f in me.polygons];ico.append(me)
if hit>0:
    for i in range(1500):
        back=r.random()<.2;ph=r.random()*6.283;th=abs(r.normal())*(.42 if not back else .75);s0=(3+13*r.random()**1.8)*(1 if not back else .5);d=np.array([(-1 if back else 1)*math.cos(th),math.sin(th)*math.cos(ph),math.sin(th)*math.sin(ph)]);dl=(.0 if back else .02);u=hit-dl
        if u<=0:continue
        pos=np.array([(-1 if back else 1)*RM*1.0,0,CZ])+d*s0*u*(1-.5*min(1,u*1.5))+np.array([0,r.normal()*.12,r.normal()*.12-3.2*u*u])
        if pos[2]<.03:continue
        q=(.006+.045*r.random()**4.5);do=bpy.data.objects.new('d',ico[int(r.integers(0,5))]);C.objects.link(do);do.location=pos;st=1+min(2.4,s0*.16)*r.random();do.scale=(q*st,q,q);do.rotation_mode='QUATERNION';do.rotation_quaternion=Vector(d).to_track_quat('X','Z')
# ── 골프공 ──
b=bmesh.new();bmesh.ops.create_icosphere(b,subdivisions=7,radius=1);nd=332;ii=np.arange(nd)+.5;z=1-2*ii/nd;a=ii*2.399963;dd=np.stack([np.sqrt(1-z*z)*np.cos(a),np.sqrt(1-z*z)*np.sin(a),z],1)
me=bpy.data.meshes.new('ball');b.to_mesh(me);co=np.zeros(len(me.vertices)*3);me.vertices.foreach_get('co',co);co=co.reshape(-1,3);from scipy.spatial import cKDTree
D,_=cKDTree(dd).query(co);w=.088;co*=(1-.034*np.clip(1-(D/w)**2,0,1)**.8)[:,None];me.vertices.foreach_set('co',co.ravel());[setattr(f,'use_smooth',True) for f in me.polygons]
bm,_,_,Bb=mat('ball');Bb.inputs['Base Color'].default_value=(.86,.86,.84,1);Bb.inputs['Roughness'].default_value=.16;Bb.inputs['Coat Weight'].default_value=.8;Bb.inputs['Subsurface Weight'].default_value=.08
ball=obj('ball',me,bm);BR=.225;x=-RM+t*(30 if t<0 else 13.5);ball.location=(x,-.0,CZ);ball.scale=(BR*.97,BR*1.015,BR*1.015);ball.rotation_euler=(.4,t*9,.3)
# ── 나무 탁자 ──
bpy.ops.mesh.primitive_cube_add(size=1);tb=bpy.context.object;tb.scale=(9,4.2,.3);tb.location=(0,.35,-.15);tm,Nt,Lt,Bt=mat('wood');tc=Nt.new('ShaderNodeTexCoord');mp=Nt.new('ShaderNodeMapping');mp.inputs['Scale'].default_value=(.36,.36,.36);Lt.new(tc.outputs['Object'],mp.inputs[0]);mp.inputs['Scale'].default_value=(9*.22,4.2*.22,.3)
for n,s,cs in(('diff','Base Color','sRGB'),('rough','Roughness','Non-Color')):
    im=Nt.new('ShaderNodeTexImage');im.image=bpy.data.images.load(f'{HERE}/tex/wood_{n}.jpg');im.image.colorspace_settings.name=cs;im.projection='BOX';im.projection_blend=.1;Lt.new(mp.outputs[0],im.inputs[0]);Lt.new(im.outputs[0],Bt.inputs[s])
tb.data.materials.append(tm);bv=tb.modifiers.new('b','BEVEL');bv.width=.02
# ── 하늘·카메라 ──
W=bpy.data.worlds.new('w');S.world=W;W.use_nodes=True;wn=W.node_tree;en=wn.nodes.new('ShaderNodeTexEnvironment');en.image=bpy.data.images.load(f'{HERE}/tex/golf.hdr');mp=wn.nodes.new('ShaderNodeMapping');mp.inputs['Rotation'].default_value=(0,0,math.radians(float(sys.argv[5]) if len(sys.argv)>5 else 0));tc=wn.nodes.new('ShaderNodeTexCoord');wn.links.new(tc.outputs['Generated'],mp.inputs[0]);wn.links.new(mp.outputs[0],en.inputs[0]);wn.links.new(en.outputs[0],wn.nodes['Background'].inputs[0])
cam=bpy.data.cameras.new('c');co=bpy.data.objects.new('c',cam);C.objects.link(co);S.camera=co;co.location=(.95,-16,2.5);tg=Vector((.95,0,1.95));co.rotation_euler=(tg-co.location).to_track_quat('-Z','Y').to_euler();cam.lens=62;cam.sensor_fit='VERTICAL';cam.sensor_height=36;cam.dof.use_dof=True;cam.dof.focus_distance=15.7;cam.dof.aperture_fstop=.09
S.render.engine='CYCLES';S.cycles.samples=spp;S.cycles.use_denoising=True;S.cycles.max_bounces=6;S.cycles.device='CPU';S.render.resolution_x=1080;S.render.resolution_y=1920;S.render.resolution_percentage=pct;S.view_settings.view_transform='AgX';S.view_settings.look='AgX - Medium High Contrast';S.view_settings.exposure=.2;S.render.filepath=out;S.render.image_settings.file_format='PNG'
import time;q=time.time();bpy.ops.render.render(write_still=True);print('render',round(time.time()-q,1),'s')
