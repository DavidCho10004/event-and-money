// 미국 TV 만화풍 재료: 음영 없는 평평한 색 + 굵은 선, 튀어나온 눈과 눈꺼풀. 다음 편에서도 그대로 쓴다.
import * as T from 'three';import{RoundedBoxGeometry as RB}from'three/addons/geometries/RoundedBoxGeometry.js';
export const cl=(x,a=0,b=1)=>Math.max(a,Math.min(b,x)),io=x=>(x=cl(x),x*x*(3-2*x)),mix=(a,b,p)=>a+(b-a)*p,R=s=>{const x=Math.sin(s*127.1+31.7)*43758.5453;return x-Math.floor(x)};
const cache={};export const flat=k=>cache[k]??=new T.MeshBasicMaterial({color:k,side:T.DoubleSide});
export const ink=new T.ShaderMaterial({side:T.BackSide,uniforms:{px:{value:5}},vertexShader:'uniform float px;void main(){vec4 p=projectionMatrix*modelViewMatrix*vec4(position,1.);vec3 n=normalize(normalMatrix*normal);p.xy+=normalize(n.xy+1e-5)*px*2./vec2(1080.,1920.)*p.w;gl_Position=p;}',fragmentShader:'void main(){gl_FragColor=vec4(.1,.07,.07,1.);}'});
export function add(p,geo,mat,x=0,y=0,z=0,s=1,line=true){const m=new T.Mesh(geo,typeof mat==='string'?flat(mat):mat);m.position.set(x,y,z);Array.isArray(s)?m.scale.set(...s):m.scale.setScalar(s);p.add(m);if(line)m.add(new T.Mesh(geo,ink));return m}
export const G={ball:new T.SphereGeometry(1,32,24),cyl:new T.CylinderGeometry(1,1,1,24),half:new T.SphereGeometry(1,32,16,0,6.2832,0,1.5),cap:(r,l)=>new T.CapsuleGeometry(r,l,8,20),box:(w,h,d,r=.08)=>new RB(w,h,d,4,r),tor:(r,t,a=Math.PI)=>new T.TorusGeometry(r,t,10,28,a),
 lathe:P=>new T.LatheGeometry(new T.SplineCurve(P.map(([r,y])=>new T.Vector2(Math.max(r,.0001),y))).getPoints(48).map(v=>new T.Vector2(Math.max(v.x,.0001),v.y)),40)};
const UP=new T.Vector3(0,1,0),V=(x,y,z)=>new T.Vector3(x,y,z);
export const link=(m,a,b)=>{const d=b.clone().sub(a),l=d.length();m.position.copy(a).addScaledVector(d,.5);m.scale.y=l;m.quaternion.setFromUnitVectors(UP,d.divideScalar(l))};
/* 사람 만들기. leg:다리 길이, body/face:[반지름,높이] 윤곽, eyeY/eyeR/eyeZ:눈, lid:평소 눈꺼풀(1=다 뜸), hat:'visor'|'cap'|'bucket', hair:'sides'|'short'|'curly' */
export function human(o){
  const g=new T.Group,up=new T.Group,head=new T.Group;g.add(up);up.position.y=o.leg;const D=o.dark;
  for(const i of[-1,1]){const x=i*(o.gap||.25);add(g,G.cyl,o.bone||o.skin,x,o.leg*.45,0,[o.thin?.055:.13,o.leg*.9,o.thin?.055:.13]);if(!o.long)add(g,G.cyl,'#ffffff',x,.22,0,[.145,.2,.145]);add(g,G.cyl,o.pants,x*1.02,o.leg*(o.long?.55:.8),0,[.23,o.leg*(o.long?.95:.52),.23]);add(g,G.ball,o.shoe,i*(o.gap||.25)*1.15,.1,.12,[.2,.13,.34])}
  const hip=o.body[0][0]||.4;add(up,G.lathe([[.001,-.16],[hip*.8,-.13],[hip,.02],[hip,.2]]),o.pants,0,0,0,[1,1,.82]);
  add(up,G.lathe(o.body),o.top,0,0,0,[1,1,.84]);const top=o.body.at(-1)[1];if(o.neck!==0)add(up,G.cyl,o.skin,0,top+.02,0,[.15,.3,.15]);
  for(const i of[-1,1]){const q=add(up,G.box(.26,.1,.08,.03),o.collar||'#ffffff',i*.13,top-.03,.2,1);q.rotation.z=i*.55}
  head.position.y=top+.04;up.add(head);add(head,G.lathe(o.face),o.skin,0,0,0,[1,1,.88]);const ey=o.eyeY,er=o.eyeR||.21,ez=o.eyeZ;
  for(const i of[-1,1])if(!o.skull)add(head,G.ball,o.skin,i*(o.earX||.5),ey-.16,-.02,[.1,.16,.08]);
  // 머리카락과 모자
  const hair=new T.Group;hair.position.y=ey;head.add(hair);
  if(o.hair==='sides')for(const i of[-1,1])for(const[y,z,r]of[[.06,-.1,.15],[-.07,-.18,.15],[.0,-.3,.17]])add(hair,G.ball,o.hairC,i*(o.earX-.03),y,z,r);
  if(o.hair==='short'){add(hair,G.half,o.hairC,0,.12,-.05,[.5,.5,.48]);for(let k=0;k<5;k++)add(hair,G.ball,o.hairC,(k-2)*.17,.42+.05*(k%2),.24,[.13,.13,.12])}
  if(o.hair==='curly')for(let k=0;k<26;k++){const a=k*2.4,y=1-1.5*(k+.5)/26,q=Math.sqrt(1-y*y);const z=Math.cos(a)*q;if(z>.3&&y<.62)continue;add(hair,G.ball,o.hairC,Math.sin(a)*q*.56,.02+y*.62,z*.45-.12,.23+R(k)*.06)}
  if(o.hat==='visor'){add(head,G.cyl,o.hatC,0,ey+.3,0,[o.hatR,.17,o.hatR*.88]);add(head,G.cyl,o.hatC,0,ey+.25,o.hatR*.72,[.52,.05,.42]).rotation.x=.1}
  if(o.hat==='cap'){add(head,G.half,o.hatC,0,ey+.24,-.02,[o.hatR,.42,o.hatR*.92]);add(head,G.cyl,o.hatC,0,ey+.27,o.hatR*.8,[.4,.05,.4]).rotation.x=.08}
  if(o.hat==='bucket'){add(head,G.cyl,o.hatC,0,ey+.45,0,[o.hatR*.92,.4,o.hatR*.86]);add(head,new T.CylinderGeometry(1,1.45,1,32),o.hatC,0,ey+.24,.02,[o.hatR*.96,.14,o.hatR*.9])}
  // 눈: 튀어나온 공 두 개 + 눈꺼풀
  const eyes=[-1,1].map(i=>{const e=new T.Group;e.position.set(i*er*.93,ey,ez);head.add(e);if(o.skull){add(e,G.ball,'#1a1212',0,0,0,[er,er*1.1,.07],false);return{e}}
    add(e,G.ball,'#ffffff',0,0,0,er);const p=new T.Group;e.add(p);const d=add(p,G.ball,'#1a1212',0,0,er*.96,[.055,.055,.025],false),l=add(e,G.half,D,0,0,0,er*1.06);if(o.lash)for(const k of[-1,0,1])add(l,G.cap(.05,.28),'#1a1212',k*.45+i*.3,.12,.98,1,false).rotation.set(1.1,0,-k*.4-i*.2);return{e,p,d,l}});
  if(o.glasses)for(const i of[-1,1])add(head,G.tor(er*1.2,.028,6.2832),'#1a1212',i*er*1.05,ey-.01,ez+.17,1,false);
  const brow=[-1,1].map(i=>{const b=add(head,G.cap(o.browR||.045,.2),o.browC||'#1a1212',i*er*1.05,0,ez+.12,1,false);b.visible=!o.skull;return b});
  if(o.skull)add(head,new T.ConeGeometry(.07,.13,3),'#1a1212',0,ey-.3,ez+.05,1,false);else add(head,G.ball,o.nose||o.skin,0,ey-er*1.05,ez+.17,o.noseS||[.1,.09,.16]);
  if(o.stache)for(const i of[-1,1]){const q=add(head,G.cap(.075,.2),o.stache,i*.14,ey-er*1.05-.19,ez+.14,1);q.rotation.z=i*1.2}
  // 입
  const mouth=new T.Group;mouth.position.set(0,o.mouthY,o.mouthZ);head.add(mouth);const mo=new T.Group;mouth.add(mo);add(mo,G.ball,'#5a1018',0,0,0,[.22,.2,.05]);add(mo,G.box(.3,.09,.06,.03),'#ffffff',0,.12,.03,1,false);add(mo,G.ball,'#e8646c',0,-.11,.03,[.13,.06,.03],false);
  const gs=new T.Shape;gs.moveTo(-.3,.09);gs.quadraticCurveTo(0,.02,.3,.09);gs.quadraticCurveTo(.2,-.2,0,-.2);gs.quadraticCurveTo(-.2,-.2,-.3,.09);const gr=new T.Group;mouth.add(gr);add(gr,new T.ShapeGeometry(gs,20),'#1a1212',0,-.005,.03,[1.16,1.28,1],false);add(gr,new T.ShapeGeometry(gs,20),'#ffffff',0,-.0,.045,1,false);for(const x of[-.14,0,.14])add(gr,G.box(.012,.22,.01,.004),'#1a1212',x,-.055,.05,1,false);add(gr,G.box(.44,.012,.01,.004),'#1a1212',0,-.055,.05,1,false);
  const sm=add(mouth,G.tor(.16,.024),'#1a1212',0,.06,.03,1,false),ln=add(mouth,G.cap(.022,.26),'#1a1212',0,0,.03,1,false);ln.rotation.z=Math.PI/2;
  let jaw=null;if(o.skull){jaw=new T.Group;head.add(jaw);jaw.position.set(0,o.mouthY,o.mouthZ-.28);add(jaw,G.box(.56,.24,.5,.1),o.skin,0,-.1,0);for(const x of[-.18,-.06,.06,.18])add(jaw,G.box(.012,.14,.01,.004),'#1a1212',x,-.03,.255,1,false);mouth.visible=false}
  // 자라는 수염
  const beard=new T.Group;beard.position.set(0,o.mouthY-.12,o.mouthZ-.12);head.add(beard);const bm=[];if(o.beard)for(const[x,r,l]of[[0,.27,1],[-.24,.2,.75],[.24,.2,.75]])bm.push([add(beard,G.cap(r,.6),o.beard,x,0,x?-.05:0),l]);
  const sweat=new T.Group;head.add(sweat);sweat.position.x=o.earX+.02;sweat.position.z=.35;add(sweat,G.ball,'#8fd6ff',0,0,0,[.09,.12,.07]);add(sweat,new T.ConeGeometry(.075,.16,16),'#8fd6ff',0,.13,0);
  const sh=o.sh||[.45,1.6],arms=[-1,1].map(i=>({s:V(i*sh[0],sh[1],0),u:add(g,G.cyl,o.top,0,0,0,[.17,1,.17]),l:add(g,G.cyl,o.bone||o.skin,0,0,0,[o.thin?.05:.095,1,o.thin?.05:.095]),h:add(g,G.ball,o.glove&&i>0?'#ffffff':o.skin,0,0,0,[.15,.16,.15])}));
  return{g,up,head,hair,beard,sweat,o,
    face(f){const a=f.age??0,v=f.eye??o.lid??.8;eyes.forEach(({p,l,d})=>{if(!p)return;p.rotation.set(-(f.ly??0),f.lx??0,0);d.scale.setScalar(.055*(f.pup??1));d.scale.z=.025;d.visible=v>.12;l.rotation.x=mix(1.5,-1.0,Math.min(1,v));l.scale.setScalar(er*(v>1.02?.9:1.06))});
      brow.forEach((b,k)=>{b.rotation.z=Math.PI/2+(k?1:-1)*(f.brow??0);b.position.y=ey+er*1.18+(f.by??0)+(v>1?.05:0)});const op=f.open??0,m=f.m||'line';mo.visible=op>.05;mo.scale.set(f.wide??1,Math.max(.3,op),1);const s=!mo.visible;gr.visible=s&&m==='grin';sm.visible=s&&(m==='smile'||m==='sad');ln.visible=s&&m==='line';sm.rotation.z=m==='sad'?0:Math.PI;sm.position.y=m==='sad'?-.1:.08;gr.scale.setScalar(f.wide??1);if(jaw)jaw.position.y=o.mouthY-op*.22;
      beard.visible=a>.02;bm.forEach(([b,l])=>{const L=a*l*1.7;b.scale.set(Math.min(1,.4+a),Math.max(.15,L),Math.min(1,.4+a));b.position.y=-L*.42});beard.rotation.set(.1,0,f.wind??0);if(o.hair==='curly')hair.scale.set(1+a*.62,1+a*.72,1+a*.3);hair.rotation.z=(f.wind??0)*.25;sweat.visible=!!f.sweat;sweat.position.y=ey+.25-(f.sweat||0)*.35},
    hands(L,Rr,tw=0){[L,Rr].forEach((h,k)=>{const a=arms[k],s=a.s.clone().applyAxisAngle(UP,tw),d=h.clone().sub(s);link(a.u,s,s.clone().addScaledVector(d,.4));link(a.l,s.clone().addScaledVector(d,.36),h);a.h.position.copy(h)})}}}
