// 통통이와 케이크 (25초, 세로). 시간은 전부 초. seek(t)가 t초의 화면을 그린다. 같은 t는 항상 같은 그림.
import * as T from 'three';import{RoundedBoxGeometry as RB}from'a/geometries/RoundedBoxGeometry.js';import{RoomEnvironment}from'a/environments/RoomEnvironment.js';
// ── 시간표 ──
const TOTAL=25,CUE={wow:.35,counts:[3.0,7.7,13.0],beat:.6,jumps:[4.8,9.5,14.8],lands:[5.8,11.1],uh:6.15,again:[7.0,12.25],high:17.3,fall:18.75,splat:20.1,pop:21.45,yum:21.85,total:TOTAL};window.CUE=CUE;
const J=CUE.jumps,LD=CUE.lands,SP=CUE.splat,POP=CUE.pop;
const cl=(x,a=0,b=1)=>Math.max(a,Math.min(b,x)),io=x=>(x=cl(x),x*x*(3-2*x)),mix=(a,b,p)=>a+(b-a)*p,R=s=>{const x=Math.sin(s*127.1+31.7)*43758.5453;return x-Math.floor(x)};
// ── 준비 ──
const W=1080,H=1920,r=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});r.setSize(W,H);r.shadowMap.enabled=true;r.shadowMap.type=T.PCFShadowMap;r.toneMapping=T.NeutralToneMapping;r.toneMappingExposure=.92;document.body.prepend(r.domElement);
const s=new T.Scene;s.environment=new T.PMREMGenerator(r).fromScene(new RoomEnvironment,.04).texture;s.environmentIntensity=.42;const FOV=24,c=new T.PerspectiveCamera(FOV,W/H,.1,300);
const sun=new T.DirectionalLight('#fff1d6',3);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);Object.assign(sun.shadow.camera,{left:-11,right:11,top:12,bottom:-10,far:60});sun.shadow.radius=4;sun.shadow.bias=-.0004;sun.shadow.normalBias=.03;s.add(sun,sun.target);
const mc={},M=k=>mc[k]??=new T.MeshPhysicalMaterial({color:k,roughness:.32,clearcoat:.7,clearcoatRoughness:.2});
const mesh=(g,k,x,y,z,p=s)=>{const m=new T.Mesh(g,typeof k==='string'?M(k):k);m.position.set(x,y,z);m.castShadow=m.receiveShadow=true;p.add(m);return m};
const box=(w,h,d,k,x,y,z,p,q=.09)=>mesh(new RB(w,h,d,4,Math.min(q,w/2.1,h/2.1,d/2.1)),k,x,y,z,p);
const stud=new T.CylinderGeometry(.27,.29,.2,24),sp=new T.SphereGeometry(1,28,20);
const block=(nx,h,nz,k,x,y,z,st)=>{box(nx-.03,h-.03,nz-.03,k,x,y+h/2,z);if(st)for(let i=0;i<nx;i++)for(let j=0;j<nz;j++)mesh(stud,k,x-nx/2+.5+i,y+h+.08,z-nz/2+.5+j)};
const tower=(x,z,nx,nz,n,A,B,h=1.5)=>{for(let i=0;i<n;i++){block(nx,h,nz,i%2?B:A,x,i*h,z,i===n-1);for(let a=0;a<nx;a++){box(.62,.72,.16,'#ffffff',x-nx/2+.5+a,i*h+h/2,z+nz/2);box(.44,.54,.2,(a+i)%3?'#cdf1ff':'#ffe58a',x-nx/2+.5+a,i*h+h/2,z+nz/2+.02)}}};
// ── 블록 도시 ──
box(80,1,70,'#6cc04a',0,-.5,-14);box(80,.1,5,'#7d8794',0,.0,1.6);for(let x=-13;x<14;x+=2.6)box(1.3,.04,.2,'#fff6c9',x,.06,3.1);for(let x=-9;x<=8;x++)for(let z=-5;z<=-2;z++)mesh(stud,'#6cc04a',x+.5,.04,z);
tower(-5.4,-9,3,3,6,'#ffd34d','#fff0b3');tower(-1.9,-11,3,3,5,'#7fd1c7','#c6efe9');tower(5.6,-9,3,3,5,'#6fb6ff','#c4e1ff');tower(2,-13,3,3,7,'#b79cf0','#ded0fb');tower(-9,-11,3,3,5,'#ff9fc2','#ffd3e2');tower(9.4,-11,3,3,7,'#ffd34d','#fff0b3');
for(const[x,z]of[[-3.6,-3.6],[4.6,-3.2]]){box(.42,1,.42,'#a9713f',x,.5,z);box(1.7,1,1.5,'#3fae58',x,1.4,z,s,.3);box(1.1,.8,1,'#57c46d',x,2.2,z,s,.28)}
const cw=new T.MeshStandardMaterial({color:'#fff',roughness:.9,emissive:'#fff',emissiveIntensity:.3});for(const[x,y,z,q]of[[-3.4,12.2,-9,.9],[3.6,14.5,-8,1],[-2.8,18,-5,.9],[3.2,21,-6,1.1],[-3.3,24.5,-6,1.2],[2.4,28,-7,1],[-3,31,-7,.8]])for(const[a,b,w,h]of[[0,0,4,1.1],[-.5,.8,2,1],[.9,.6,1.6,.9]])box(w*q,h*q,1.4*q,cw,x+a*q,y+b*q,z,s,.35);
// ── 하늘 위: 별과 웃는 달 ──
const sh=new T.Shape;for(let i=0;i<10;i++){const a=i*Math.PI/5+Math.PI/2,q=i%2?.62:1.35;sh[i?'lineTo':'moveTo'](Math.cos(a)*q,Math.sin(a)*q)}const starG=new T.ExtrudeGeometry(sh,{depth:.35,bevelEnabled:true,bevelSize:.12,bevelThickness:.12,bevelSegments:4}),starM=new T.MeshStandardMaterial({color:'#ffe98a',emissive:'#ffd84a',emissiveIntensity:.8}),stars=[];
for(let i=0;i<34;i++){const m=mesh(starG,starM,(R(i)-.5)*13,34+R(i*3)*16,-7-R(i*7)*5);m.scale.setScalar(.09+R(i*5)*.16);m.castShadow=false;stars.push(m)}
const eyeM=new T.MeshPhysicalMaterial({color:'#1d1b2b',roughness:.12,clearcoat:1}),wh=new T.MeshBasicMaterial({color:'#fff'});
const moon=new T.Group;moon.position.set(-1.55,45.1,-6);s.add(moon);mesh(sp,new T.MeshStandardMaterial({color:'#ffeeb0',emissive:'#ffdf80',emissiveIntensity:.45,roughness:.7}),0,0,0,moon).scale.setScalar(1.35);const moonE=[-1,1].map(i=>{const e=mesh(sp,eyeM,i*.42,.18,1.24,moon);e.scale.set(.12,.17,.08);const q=mesh(sp,'#ff9d9d',i*.72,-.12,1.08,moon);q.scale.set(.16,.1,.06);return e});const mm=mesh(new T.TorusGeometry(.2,.045,10,20,Math.PI),eyeM,0,-.12,1.3,moon);mm.rotation.z=Math.PI;
// ── 케이크 탑 ──
const CX=1.05,CZ=-.4,TOP=6.5;tower(CX,CZ,3,3,5,'#ff8f6b','#ffb48f',1.3);const cake=new T.Group;cake.position.set(CX,TOP+.18,CZ);s.add(cake);
const cyl=(a,b,h,k,y,p=cake)=>mesh(new T.CylinderGeometry(a,b,h,48),k,0,y,0,p);cyl(1.75,1.6,.14,'#ffffff',.05);cyl(1.4,1.4,.95,'#f7c58b',.6);cyl(1.45,1.45,.3,'#fff3f6',1.1);const up=new T.Group;cake.add(up);cyl(.95,.95,.75,'#ff9fc2',1.6,up);cyl(1,1,.24,'#fff3f6',2.0,up);
for(let i=0;i<14;i++){const a=i/14*6.283;mesh(sp,'#fff3f6',Math.cos(a)*1.38,.95-.12*(i%2),Math.sin(a)*1.38,cake).scale.set(.2,.27,.2);if(i<10){const b=i/10*6.283;mesh(sp,'#ffffff',Math.cos(b)*.92,1.27,Math.sin(b)*.92,up).scale.setScalar(.17)}if(i%2){mesh(sp,'#e8323f',Math.cos(a)*1.18,1.36,Math.sin(a)*1.18,cake).scale.set(.17,.21,.17)}}
const cherry=new T.Group;mesh(sp,'#e0182d',0,0,0,cherry).scale.setScalar(.36);const stem=mesh(new T.CylinderGeometry(.03,.03,.5,8),'#4c8b3a',.08,.5,0,cherry);stem.rotation.z=-.3;s.add(cherry);
const shade=new T.Mesh(new T.CircleGeometry(1,40),new T.MeshBasicMaterial({color:'#5a2036',transparent:true,opacity:0}));shade.rotation.x=-Math.PI/2;s.add(shade);
// ── 통통이 ──
const g=new T.Group,K='#ff5a4f',DK='#d93c35',TR='#fff3df';s.add(g);
for(const i of[-1,1]){box(.52,.62,.62,DK,i*.36,.32,.02,g,.16);box(.58,.26,.8,TR,i*.36,.14,.1,g,.12);mesh(sp,'#ffb52e',i*.7,3.78,0,g).scale.setScalar(.27)}
box(1.35,1.15,.95,K,0,1.12,0,g,.22);box(1.4,.2,1,TR,0,.72,0,g,.08);const head=new T.Group;g.add(head);box(2.15,1.85,1.7,'#ffe0c2',0,2.6,0,head,.42);box(2.24,.95,1.8,K,0,3.16,-.02,head,.4);box(2.2,.62,1.5,K,0,2.6,-.16,head,.3);mesh(sp,'#ffffff',0,1.28,.47,g).scale.set(.3,.3,.06);mesh(sp,K,0,1.28,.52,g).scale.set(.17,.17,.05);
const f=.86,eyes=[-1,1].map(i=>{mesh(sp,DK,i*.46,2.53,f-.03,g).scale.set(.42,.37,.07);const q=mesh(sp,'#ff9d9d',i*.8,2.16,f-.03,g);q.scale.set(.15,.1,.05);const e=new T.Group;e.position.set(i*.46,2.52,f);g.add(e);const a=mesh(sp,wh,0,0,0,e);a.scale.set(.29,.32,.09);a.castShadow=false;const p=new T.Group;e.add(p);mesh(sp,eyeM,0,0,.05,p).scale.set(.21,.26,.1);const w=mesh(sp,wh,.07,.1,.14,p);w.scale.set(.065,.075,.03);return{e,p}});box(.5,.2,.1,DK,0,2.55,f-.02,g,.05);
const smile=mesh(new T.TorusGeometry(.2,.045,12,24,Math.PI),eyeM,0,2.1,f+.02,g);const mo=new T.Group;mo.position.set(0,2.0,f);g.add(mo);mesh(sp,'#7a1626',0,0,0,mo).scale.set(.27,.25,.07);mesh(sp,'#ff7f8a',0,-.1,.045,mo).scale.set(.16,.09,.05);
const arms=[-1,1].map(i=>{const a=new T.Group;a.position.set(i*.72,1.5,0);g.add(a);box(.4,.85,.44,K,0,-.34,0,a,.18);mesh(sp,TR,0,-.86,0,a).scale.setScalar(.27);return a});
const capeG=new T.PlaneGeometry(1.7,2.1,12,14),cape0=capeG.attributes.position.array.slice(),cm=M('#ffb52e').clone();cm.side=T.DoubleSide;const cape=mesh(capeG,cm,0,.75,-.58,g);
const springs=[-1,1].map(i=>[0,1,2,3].map(()=>{const q=mesh(new T.TorusGeometry(.24,.055,10,24),'#c9d2dc',i*.36,0,.05,g);q.rotation.x=Math.PI/2;return q}));
const cream=new T.Group;g.add(cream);for(const[x,y,z,q]of[[-.6,3.68,.3,.42],[0,3.78,.35,.5],[.6,3.68,.25,.42],[-1,3.3,.5,.28],[1,3.35,.45,.3],[-.22,2.27,.93,.13],[.22,2.27,.93,.13]])mesh(sp,'#fff8fa',x,y,z,cream).scale.set(q,q*.8,q*.8);
const dz=new T.Group;s.add(dz);const dzs=[0,1,2,3].map(()=>{const m=mesh(starG,starM,0,0,0,dz);m.scale.setScalar(.2);return m});
const blobs=[...Array(46)].map((_,i)=>{const m=mesh(sp,i%6===0?'#e8323f':i%4?'#fff8fa':'#ffb3cd',0,-50,0);m.scale.setScalar(.08+R(i*3)*.2);return m});
const lines=[...Array(16)].map(()=>{const m=mesh(new RB(.05,2.2,.05,2,.02),wh,0,-50,0);m.castShadow=false;return m});
// ── 동작: 바닥에서 용수철 끝까지의 높이 y, 용수철 길이 L, 찌그러짐 q ──
const HX=-1.35,HZ=2.1,parab=(t,a,b,h)=>{const p=(t-a)/(b-a);return 4*h*p*(1-p)};
function pose(t){const o={x:HX,y:0,z:HZ,L:.8,q:0,rx:0,rz:0,ry:.18,arm:[.35,.35],eye:1,lx:.05,ly:.0,mouth:'smile',ms:1,wind:0,dizzy:0,cream:0,num:0,np:0};
  if(t>=SP)Object.assign(o,{x:CX,z:CZ,ry:0});
  const idle=Math.sin(t*7)*.035;o.L+=idle;o.q=-idle*.4;o.arm=[.35+idle*3,.35+idle*3];if((t%3.1)>2.95)o.eye=.1;
  // 처음: 통통 튀어 들어와 케이크를 본다
  if(t<1.05){const u=t/.525,k=Math.floor(u);o.x=mix(-3.3,HX,cl(t/1.05));o.y=parab(u-k,0,1,1.5-.5*k);o.L=.95;o.arm=[1.8,1.8];o.mouth='open'}else if(t<1.3){const p=(t-1.05)/.25;o.L-=.4*Math.sin(p*Math.PI)}
  if(t>=1.05&&t<3){o.ry=.55;o.lx=.09;o.ly=.12;o.rx=-.12;o.arm=[.4,1.3+Math.sin(t*14)*.25];o.mouth=t<2.0?'open':'smile';o.ms=1+.15*Math.sin(t*20)}
  CUE.counts.forEach((c0,k)=>{const j=J[k];if(t>=c0&&t<j){const u=(t-c0)/CUE.beat,n=Math.min(2,Math.floor(u)),p=u-n;o.num=n+1;o.np=p;const deep=[.32,.42,.6][k]*(n+1)/3;o.L=.8-deep*Math.sin(cl(p*1.15)*Math.PI*.5+0)*(n===2?1:Math.cos(p*Math.PI/2)*1.25);o.q=deep*.32*(n===2?cl(p*2):Math.sin(p*Math.PI));o.arm=[.2+(n+1)*.25,.2+(n+1)*.25];o.ry=.1;o.ly=n===2?.12:0;o.mouth=n===2?'smile':'open';o.ms=.7;if(k===2){o.x+=Math.sin(t*75)*.05*(n+1)/3;o.eye=n===2?.75:1}}});
  if(t>=J[0]&&t<LD[0]){o.y=parab(t,J[0],LD[0],1.7);o.L=1.0+.12*Math.sin(t*30);o.q=-.06;o.arm=[2.6,2.6];o.mouth='open';o.ly=.13}
  if(t>=LD[0]&&t<6.1){const u=t-LD[0];o.L=.8-.38*Math.exp(-u*7)*Math.cos(u*24);o.q=.1*Math.exp(-u*8)}
  if(t>=6.05&&t<7.0){o.mouth='sad';o.ly=.13;o.lx=.08;o.ry=.45;o.rz=-.06;o.arm=[.15,.15]}
  if(t>=7.0&&t<CUE.counts[1]||t>=12.25&&t<CUE.counts[2]){o.mouth='open';o.arm=[.4,2.7];o.ry=.1;o.L+=.12*Math.abs(Math.sin(t*9))}
  if(t>=J[1]&&t<LD[1]){o.y=parab(t,J[1],LD[1],4.5);o.L=1.05+.14*Math.sin(t*26);o.q=-.08;o.arm=[2.8,2.8];o.mouth=t<10.35?'open':'sad';o.ly=t<10.35?.13:-.1;o.ry=.5;o.lx=.09;o.wind=.5;const p=(t-J[1])/(LD[1]-J[1]);o.rz=p>.6?(p-.6)*1.0:0}
  if(t>=LD[1]&&t<12.25){const u=t-LD[1];o.L=.8-.6*Math.exp(-u*5)*Math.cos(u*22);o.q=.24*Math.exp(-u*6);o.rz=.4*Math.exp(-u*3)+Math.sin(u*8)*.1;o.dizzy=cl(u*6)*cl((12.25-t)*5);o.eye=.55;o.mouth='sad';o.lx=Math.cos(t*11)*.09;o.ly=Math.sin(t*11)*.09;o.arm=[.7,.7]}
  if(t>=J[2]&&t<SP){const a=J[2],pk=17,u=t-a;o.x=mix(HX,CX,io((t-15.2)/1.6));o.z=mix(HZ,CZ,io((t-15)/1.6));o.ry=mix(.18,0,cl(u));const HM=39.5;
    if(t<pk){const p=u/(pk-a);o.y=HM*(1-Math.pow(1-p,2.1));o.L=1.2+.1*Math.sin(t*28);o.q=-.16*(1-p);o.arm=[2.9,2.9];o.mouth='open';o.ly=.13;o.wind=1-p}
    else if(t<CUE.fall){const w=t-pk;o.y=HM+Math.sin(w*4)*.12;o.L=.9+.08*Math.sin(w*9);o.arm=[1.5+Math.sin(w*13)*.3,1.5-Math.sin(w*13)*.3];const dn=w>.95;o.ly=dn?-.13:0;o.lx=dn?0:.07*Math.sin(w*9);o.mouth=dn?'sad':w<.35?'open':'smile';o.eye=w>.35&&w<.45?.1:dn?1.18:1;if(w>1.45)o.x+=Math.sin(t*80)*.03}
    else{const p=(t-CUE.fall)/(SP-CUE.fall);o.y=mix(HM,TOP+6.6,p*p);o.rz=Math.PI*io((p-.02)/.45);o.wind=-1;o.L=1.15;o.arm=[2.7+Math.sin(t*40)*.25,2.7-Math.sin(t*40)*.25];o.mouth='open';o.ms=1.35;o.eye=1.2}}
  if(t>=SP&&t<POP){const u=t-SP;o.y=TOP+2.35;o.rz=Math.PI+Math.sin(u*13)*.15*Math.exp(-u*.6);o.stuck=1;o.L=.85+.42*Math.exp(-u*2.2)*Math.sin(u*34);o.ry=0}
  if(t>=POP){const u=t-POP,b=u<.35?Math.sin(u/.35*Math.PI)*.8:0;o.y=TOP+.62+b;o.L=.3;o.rx=0;o.cream=1;const ch=u>.4&&u<2.0;o.mouth=ch?(Math.sin(u*22)>0?'open':'smile'):'smile';o.ms=ch?.8:1.1;o.arm=u<.4?[2.6,2.6]:[2.4+Math.sin(u*10)*.3,2.4-Math.sin(u*10)*.3];o.q=.05*Math.sin(u*14)*(u>.35);o.rz=.09*Math.sin(u*5);o.eye=u<.4?1.15:ch?.35:(u>2.35&&u<2.8?-1:1)}
  return o}
// ── 카메라: [보는 x, 보는 y, 화면에 담는 높이] ──
function cam(t,o){const wide=[-.05,5.05,12.6];if(t<3){const p=io((t-1.0)/1.8);return[mix(wide[0],-.05,p),mix(5.15,5.0,p),mix(12.9,12.2,p)]}
  if(t<J[0]-.05)return[-1.05,2.75,8.2-io((t-3)/1.7)*.5];if(t<LD[0]+.1)return[-.5,3.7,10.2];if(t<J[1]-.05)return[-1.05,2.75,7.7];if(t<LD[1]+.05)return wide;if(t<CUE.counts[2])return[-1.2,2.75,7.6];
  if(t<J[2])return[-1.25,2.8,mix(7.8,6.6,(t-13)/1.8)];if(t<15.05)return[mix(-1.2,-.3,io((t-J[2])/.25)),mix(2.8,5.6,io((t-J[2])/.25)),mix(6.6,12.2,io((t-J[2])/.2))];
  if(t<CUE.fall){const p=io((t-16.2)/1);return[mix(o.x*.5,CX*.95,p),Math.max(5.6,o.y+mix(1.2,2.7,p)),mix(12.2,9,p)]}
  if(t<19.4)return[CX,Math.max(9,o.y-mix(-2.7,2.2,io((t-CUE.fall)/.35))),mix(9,10,io((t-CUE.fall)/.3))];if(t<SP+.02)return[.75,8.7,8.6];const k=t<POP?0:io((t-POP)/.8),e=Math.exp(-(t-SP)*6)*.16;return[mix(.8,CX,k)+Math.sin(t*90)*e,mix(9.1,9.55,k)+Math.cos(t*70)*e,mix(8.6,7.2,k)]}
const sky=[['#8fd6ff',0],['#6bb8ff',18],['#3b63c9',30],['#1d2560',41]].map(([k,y])=>[new T.Color(k),y]);
const tops=g.children.filter(m=>m!==smile&&m!==mo&&m!==cream&&(m===head||m.position.y>1.9));
window.seek=t=>{const o=pose(t),[lx,ly,vh]=cam(t,o);
  c.position.set(lx,ly+vh*.045,vh/2/Math.tan(FOV*Math.PI/360));c.lookAt(lx,ly,0);const bg=new T.Color;let i=0;while(i<2&&ly>sky[i+1][1])i++;bg.lerpColors(sky[i][0],sky[i+1][0],cl((ly-sky[i][1])/(sky[i+1][1]-sky[i][1])));s.background=bg;
  const sy=Math.max(4,ly);sun.position.set(-8,sy+13,13);sun.target.position.set(0,sy,0);
  // 통통이
  g.position.set(o.x+(t>CUE.fall&&t<SP?Math.sin(o.rz)*2.1:0),0,o.z);g.rotation.set(o.rx,o.ry,o.rz);g.scale.set(1+o.q*.7,1-o.q,1+o.q*.7);const flip=Math.cos(o.rz)<0;g.position.y=o.y+o.L*(flip?-.0:1);
  springs.forEach(a=>a.forEach((m,k)=>m.position.y=-.02-(k+.35)*o.L/4));eyes.forEach(({e,p},k)=>{const w=o.eye===-1?(k?.1:1):o.eye;e.scale.set(1,Math.max(.08,w),1);p.position.set(o.lx,o.ly,0)});
  smile.visible=!o.stuck&&o.mouth!=='open';smile.rotation.z=o.mouth==='sad'?0:Math.PI;smile.position.y=o.mouth==='sad'?1.95:2.12;smile.scale.setScalar(o.ms>1?o.ms:1);mo.visible=!o.stuck&&o.mouth==='open';mo.scale.setScalar(o.ms);arms.forEach((a,k)=>a.rotation.z=(k?1:-1)*o.arm[k]);cream.visible=!!o.cream;cape.visible=!o.stuck;arms.forEach(a=>a.visible=!o.stuck);tops.forEach(m=>m.visible=!o.stuck);
  const P=capeG.attributes.position;for(let k=0;k<P.count;k++){const x0=cape0[k*3],y0=cape0[k*3+1],v=(1.05-y0)/2.1;P.setXYZ(k,x0*(.72+.5*v),y0-(o.wind<0?-v*3.2*-o.wind*.5:0),-v*v*(.95-.6*Math.max(0,o.wind))+Math.sin(x0*4+t*9)*.08*v-Math.abs(Math.min(0,o.wind))*v*.6)}P.needsUpdate=true;capeG.computeVertexNormals();
  // 어지러운 별
  dz.visible=o.dizzy>.01;dz.position.set(o.x-o.rz*3.4,g.position.y+4.05,o.z);dzs.forEach((m,k)=>{const a=t*5+k*1.571;m.position.set(Math.cos(a)*1.25,Math.sin(a*2)*.08,Math.sin(a)*.8);m.scale.setScalar(.2*o.dizzy);m.rotation.y=t*4});
  // 케이크와 체리
  const u=t-SP,hit=u>0;cake.scale.set(hit?1.12+.1*Math.exp(-u*5)*Math.cos(u*24):1,hit?.72-.12*Math.exp(-u*5)*Math.cos(u*24):1+.015*Math.sin(t*5),hit?1.12:1);up.visible=!hit;
  cherry.rotation.set(0,0,0);if(!hit)cherry.position.set(CX,TOP+2.62,CZ);else if(t<POP+.55){const p=u/(POP+.55-SP);cherry.position.set(CX+Math.sin(p*3.14)*.5,mix(TOP+2.6,TOP+4.95,p)+Math.pow(Math.sin(p*3.14),.6)*8,CZ+.2);cherry.rotation.z=p*12.57}else{const a=g.position.clone();cherry.position.set(a.x-o.rz*4.4,a.y+4.35*(1-o.q),a.z+.3);cherry.rotation.z=o.rz}
  const sd=cl((t-19.4)/.7);shade.material.opacity=hit||t<19.4?0:.45*sd;shade.position.set(CX,TOP+2.36,CZ+.0);shade.scale.setScalar(.3+.55*sd);
  blobs.forEach((m,k)=>{if(!hit||u>2.2){m.position.y=-50;return}const a=R(k)*6.283,v=1.5+R(k*7)*3.4,w=4+R(k*11)*6;m.position.set(CX+Math.cos(a)*(1+v*u),TOP+1.6+w*u-9*u*u,CZ+Math.abs(Math.sin(a))*(1+v*u*.8))});
  // 속도선, 별, 달
  const fast=t>J[2]+.1&&t<16.6?1:t>CUE.fall+.25&&t<19.4?-1:0;lines.forEach((m,k)=>{if(!fast){m.position.y=-50;return}const y=((R(k)*14-fast*t*34)%14+14)%14-7;m.position.set(lx+(R(k*3)-.5)*6.4,ly+y,-1.5+R(k*5)*2)});
  stars.forEach((m,k)=>{m.rotation.z=Math.sin(t*2+k)*.25;m.rotation.y=Math.sin(t*1.5+k*2)*.4});moon.rotation.y=.35;moon.rotation.x=t>18.2?.3:0;moon.position.y=45.1+Math.sin(t*2)*.1;const mb=t>18.0&&t<18.15?.1:1;moonE.forEach(e=>e.scale.y=.17*mb);
  const N=document.getElementById('n'),k=o.num;N.style.opacity=k?1:0;if(k){N.textContent=k;const p=cl(o.np/.28),z=p<1?.4+.75*Math.sin(p*Math.PI*.62):1.09-.09*cl((o.np-.28)*5);N.style.transform=`scale(${z}) rotate(${[-6,5,-3][k-1]}deg)`;N.style.webkitTextStrokeColor=['#2f8df0','#2fa65a','#e8483f'][k-1]}
  document.getElementById('f').style.opacity=cl((t-22.6)*3);r.render(s,c)};
await document.fonts.load('40px P');seek(0);window.ok=1;
