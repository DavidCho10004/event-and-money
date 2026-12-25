// 만화풍 재료: 셀 음영 + 검은 테두리, 그리고 사람 만들기. 다음 편에서도 그대로 쓴다.
import * as T from 'three';import{RoundedBoxGeometry as RB}from'three/addons/geometries/RoundedBoxGeometry.js';
export const cl=(x,a=0,b=1)=>Math.max(a,Math.min(b,x)),io=x=>(x=cl(x),x*x*(3-2*x)),mix=(a,b,p)=>a+(b-a)*p,R=s=>{const x=Math.sin(s*127.1+31.7)*43758.5453;return x-Math.floor(x)};
const ramp=new T.DataTexture(new Uint8Array([150,215,255]),3,1,T.RedFormat);ramp.minFilter=ramp.magFilter=T.NearestFilter;ramp.needsUpdate=true;
const cache={};export const toon=k=>cache[k]??=new T.MeshToonMaterial({color:k,gradientMap:ramp});export const flat=k=>cache['f'+k]??=new T.MeshBasicMaterial({color:k});
export const ink=new T.ShaderMaterial({side:T.BackSide,uniforms:{px:{value:5}},vertexShader:'uniform float px;void main(){vec4 p=projectionMatrix*modelViewMatrix*vec4(position,1.);vec3 n=normalize(normalMatrix*normal);p.xy+=normalize(n.xy+1e-5)*px*2./vec2(1080.,1920.)*p.w;gl_Position=p;}',fragmentShader:'void main(){gl_FragColor=vec4(.09,.07,.1,1.);}'});
// 물체 하나. line=false면 테두리 없음
export function add(p,geo,mat,x=0,y=0,z=0,s=1,line=true){const m=new T.Mesh(geo,typeof mat==='string'?toon(mat):mat);m.position.set(x,y,z);Array.isArray(s)?m.scale.set(...s):m.scale.setScalar(s);m.castShadow=m.receiveShadow=true;p.add(m);if(line)m.add(new T.Mesh(geo,ink));return m}
export const G={ball:new T.SphereGeometry(1,32,24),cyl:new T.CylinderGeometry(1,1,1,20),half:new T.SphereGeometry(1,32,16,0,6.2832,0,1.45),cap:(r,l)=>new T.CapsuleGeometry(r,l,8,20),box:(w,h,d,r=.08)=>new RB(w,h,d,4,r),tor:(r,t,a=Math.PI)=>new T.TorusGeometry(r,t,10,28,a)};
const UP=new T.Vector3(0,1,0),V=(x,y,z)=>new T.Vector3(x,y,z);
export const link=(m,a,b)=>{const d=b.clone().sub(a),l=d.length();m.position.copy(a).addScaledVector(d,.5);m.scale.y=l;m.quaternion.setFromUnitVectors(UP,d.divideScalar(l))};
/* 사람 만들기. o: skin,top,pants,shoe,hair(색),style('short'|'pony'|'none'),hat('cap'|'sun'|null),hatC,belly,glasses,mustache */
export function human(o){
  const g=new T.Group,up=new T.Group,head=new T.Group;g.add(up);head.position.y=2.42;up.add(head);
  for(const i of[-1,1]){add(g,G.cyl,o.pants,i*.27,.48,0,[.2,.75,.2]);add(g,G.ball,o.shoe,i*.29,.12,.1,[.24,.15,.36])}
  add(g,G.ball,o.pants,0,.86,0,[.52,.3,.42]);add(up,G.cap(.5,.42),o.top,0,1.3,0,[1,1,.82]);if(o.belly){add(up,G.ball,o.top,0,1.17,.16,[.62,.52,.52])}
  add(up,G.tor(.47,.06,6.2832),o.belt||'#333',0,.9,.02,[o.belly?1.13:1,o.belly?1.0:.8,1]).rotation.x=Math.PI/2;
  add(up,G.box(.34,.12,.1,.04),'#ffffff',0,1.78,.36,1);
  // 머리
  add(head,G.ball,o.skin,0,0,0,[.8,.76,.72]);for(const i of[-1,1])add(head,G.ball,o.skin,i*.79,-.04,0,[.15,.2,.12]);add(head,G.ball,o.nose||o.skin,0,-.1,.72,o.belly?[.17,.14,.14]:[.09,.08,.09]);
  if(o.style!=='none')add(head,G.half,o.hair,0,.03,-.06,[.86,.84,.78]).rotation.x=-.42;let pony=null;
  if(o.style==='pony'){pony=new T.Group;pony.position.set(.0,.1,-.72);head.add(pony);for(const i of[-1,1]){const h=add(pony,G.cap(.17,.6),o.hair,i*.72,-.42,.42);h.userData.i=i}}
  if(o.hat==='cap'){add(head,G.half,o.hatC,0,.27,-.02,[.86,.68,.8]);add(head,G.cyl,o.hatC,0,.43,.68,[.62,.07,.46]).rotation.x=.06;add(head,G.ball,'#ffffff',0,.72,.62,[.17,.13,.06],false)}
  if(o.hat==='sun'){add(head,G.half,o.hatC,0,.26,0,[.84,.68,.8]);add(head,G.cyl,o.hatC,0,.4,.0,[1.2,.07,1.05])}
  // 얼굴
  const eyes=[-1,1].map(i=>{const e=new T.Group;e.position.set(i*.28,.07,.655);e.rotation.y=i*.32;head.add(e);const w=add(e,G.ball,flat('#ffffff'),0,0,0,[.2,.24,.06]),p=add(e,G.ball,flat('#17131c'),0,0,.05,[.105,.13,.04],false),h=add(p,G.ball,flat('#ffffff'),.35,.4,.9,[.36,.34,.4],false);
    const c=add(e,G.tor(.16,.032),flat('#17131c'),0,-.03,.03,1,false);const st=new T.Group;e.add(st);const sh=new T.Shape;for(let k=0;k<10;k++){const a=k*Math.PI/5+Math.PI/2,q=k%2?.09:.21;sh[k?'lineTo':'moveTo'](Math.cos(a)*q,Math.sin(a)*q)}add(st,new T.ShapeGeometry(sh),flat('#ffd21f'),0,0,.13,1,false);return{e,w,p,c,st}});
  if(o.glasses)for(const i of[-1,1]){const q=add(head,G.tor(.27,.03,6.2832),flat('#17131c'),i*.29,.06,.74,1,false);q.rotation.y=i*.25}
  const brow=[-1,1].map(i=>{const b=add(head,G.cap(o.belly?.055:.035,.22),flat(o.brow||'#17131c'),i*.29,.36,.69,1,false);b.rotation.order='YXZ';b.rotation.y=i*.3;return b});
  if(o.lash)eyes.forEach(({e},k)=>{const l=add(e,G.cap(.022,.1),flat('#17131c'),(k?1:-1)*.2,.18,.04,1,false);l.rotation.z=(k?-1:1)*.9});
  if(o.mustache)for(const i of[-1,1]){const q=add(head,G.cap(.055,.16),flat('#2a2024'),i*.13,-.26,.7,1,false);q.rotation.z=i*1.25}
  const blush=[-1,1].map(i=>add(head,G.ball,flat('#ff9d8f'),i*.52,-.2,.53,[.12,.07,.05],false));blush.forEach((b,k)=>b.rotation.y=(k?1:-1)*.7);
  const mouth=new T.Group;mouth.position.set(0,-.38,.63);head.add(mouth);const mo=new T.Group;mouth.add(mo);add(mo,G.ball,flat('#6d1220'),0,0,0,[.2,.2,.07]);add(mo,G.ball,flat('#ff7a80'),0,-.09,.05,[.12,.07,.04],false);
  const sm=add(mouth,G.tor(.17,.032),flat('#17131c'),0,.06,.04,1,false);const ln=add(mouth,G.cap(.03,.24),flat('#17131c'),0,0,.05,1,false);ln.rotation.z=Math.PI/2;
  const beard=new T.Group;beard.position.set(0,-.42,.5);head.add(beard);const bm=[];if(!o.nobeard){for(const[x,r,l]of[[0,.3,1],[-.28,.22,.72],[.28,.22,.72]]){const b=add(beard,G.cap(r,.6),'#e9e6e0',x,0,x?-.06:0);bm.push([b,l])}}
  const sweat=new T.Group;sweat.position.set(.72,.35,.5);head.add(sweat);add(sweat,G.ball,'#7fd4ff',0,0,0,[.12,.16,.1]);add(sweat,new T.ConeGeometry(.1,.2,16),'#7fd4ff',0,.17,0);
  // 팔
  const arms=[-1,1].map(i=>({s:V(i*.52,1.62,0),u:add(g,G.cyl,o.top,0,0,0,[.17,1,.17]),l:add(g,G.cyl,o.skin,0,0,0,[.11,1,.11]),h:add(g,G.ball,o.glove&&i>0?'#ffffff':o.skin,0,0,0,.17)}));
  g.traverse(m=>m.receiveShadow=false);   // 모자 그림자로 얼굴이 어두워지지 않게
  return{g,up,head,pony,beard,sweat,o,
    face(f){const ey=f.eye??1,x=f.lx??0,y=f.ly??0;eyes.forEach(({w,p,c,st})=>{const shut=ey<.16;w.visible=p.visible=!shut;c.visible=shut;c.rotation.z=f.happy?0:Math.PI;c.position.y=f.happy?-.06:.06;w.scale.y=.24*Math.max(ey,.05);p.scale.set(.105*(f.pup??1),Math.min(.13*(f.pup??1),.22*ey),.04);p.position.set(x,y*Math.min(1,ey),.05);st.visible=!!f.star;if(f.star)p.visible=false;st.rotation.z=(f.star||0)*.3});
      brow.forEach((b,k)=>{b.rotation.z=Math.PI/2+(k?1:-1)*(f.brow??0);b.position.y=.36+(f.by??0)});const o=f.open??0;mo.visible=o>.05;mo.scale.set(f.wide??1,Math.max(.25,o),1);sm.visible=!mo.visible&&f.m!=='line';ln.visible=!mo.visible&&f.m==='line';sm.rotation.z=f.m==='sad'?0:Math.PI;sm.position.y=f.m==='sad'?-.1:.08;sm.scale.x=f.wide??1;
      const a=f.age??0;beard.visible=a>.02;bm.forEach(([b,l])=>{const L=a*l*1.55;b.scale.set(Math.min(1,.4+a),Math.max(.15,L/1.0),Math.min(1,.4+a));b.position.y=-L*.42});beard.rotation.set(.12,0,f.wind??0);
      if(pony)pony.children.forEach(h=>{const L=1+a*1.9;h.scale.y=L;h.position.y=-.42-(L-1)*.42;h.rotation.z=(f.wind??0)*.8});sweat.visible=!!f.sweat;sweat.position.y=.35-(f.sweat||0)*.35;blush.forEach(b=>b.visible=f.blush!==false)},
    hands(L,Rr,tw=0){[L,Rr].forEach((h,k)=>{const a=arms[k],s=a.s.clone().applyAxisAngle(UP,tw),d=h.clone().sub(s),e=s.clone().addScaledVector(d,.42);link(a.u,s,e);link(a.l,s.clone().addScaledVector(d,.4),h);a.h.position.copy(h)})}}}
