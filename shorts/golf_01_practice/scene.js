// 오늘의 진상 1편: 연습 스윙만 열두 번 (25초, 세로). seek(t)가 t초의 화면을 그린다. 같은 t는 항상 같은 그림.
import * as T from 'three';import{cl,io,mix,R,toon,flat,ink,add,G,link,human}from'./chars.js';
const TOTAL=25,V=(x,y,z)=>new T.Vector3(x,y,z),voice=await(await fetch('voice.json')).json();
// ── 시간표 ── 스윙 [시작, 길이]. 13번째가 '진짜', 그 뒤는 또 연습
const SW=[[2.75,1.25],[4.75,1.0],[5.85,.75],[6.65,.75]];for(let i=0;i<7;i++)SW.push([7.5+i*.83,.8]);SW.push([13.4,1.15]);const REAL=SW.length;SW.push([18.0,1.25],[23.85,1.1]);
const SAY=[['one',.15,'boss','자, 연습 스윙!\n딱 한 번만!','Just ONE practice swing!'],['more',4.0,'boss','한 번만 더!','One more!'],['again1',6.55,'gal','또요?','Again?!'],['got',14.75,'boss','좋아,\n감 잡았어!','Now I got it!'],['prac',21.5,'boss','방금 건…\n연습이야!','That was… practice!'],['what1',23.0,'gal','네에?!','WHAT?!'],['what2',23.02,'guy']];
const CUT={close:5.75,lapse:7.45,got:14.6,ready:16.35,ball:19.55,prac:21.35,end:23.0},FALL=23.35,BFLY=20.15,DROP=20.75;
window.CUE={total:TOTAL,SW,REAL,SAY:SAY.map(a=>a.slice(0,2)),CUT,FALL,BFLY,DROP};
const talk=(k,t)=>{const s=SAY.find(a=>a[0]===k);return voice[k].seg.some(([a,b])=>t-s[1]>=a&&t-s[1]<b)?.45+.45*Math.abs(Math.sin(t*17)):0};
// ── 준비 ──
const W=1080,H=1920,r=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});r.setSize(W,H);r.shadowMap.enabled=true;r.shadowMap.type=T.PCFShadowMap;document.body.prepend(r.domElement);
const s=new T.Scene,FOV=24,c=new T.PerspectiveCamera(FOV,W/H,.5,200),hemi=new T.HemisphereLight('#ffffff','#cfe8c0',1.5),sun=new T.DirectionalLight('#ffffff',2.2);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);Object.assign(sun.shadow.camera,{left:-7,right:7,top:8,bottom:-6,far:50});sun.shadow.normalBias=.04;sun.position.set(-6,14,10);s.add(hemi,sun,sun.target);
const sky=new T.Mesh(new T.PlaneGeometry(2,2),new T.ShaderMaterial({depthTest:false,depthWrite:false,uniforms:{a:{value:new T.Color},b:{value:new T.Color},burst:{value:0},t:{value:0}},vertexShader:'varying vec2 u;void main(){u=position.xy;gl_Position=vec4(position.xy,1.,1.);}',
 fragmentShader:'varying vec2 u;uniform vec3 a,b;uniform float burst,t;void main(){vec3 k=mix(b,a,smoothstep(-.35,.9,u.y));if(burst>.5){vec2 q=vec2(u.x*.5625,u.y-.05);float g=atan(q.y,q.x)*18./6.28318+t*.5;k=mix(a,b,step(.5,fract(g)));k=mix(k,vec3(1.),.75*smoothstep(.55,.0,length(q)));}gl_FragColor=vec4(k,1.);\n#include <colorspace_fragment>\n}'}));sky.frustumCulled=false;sky.renderOrder=-9;s.add(sky);
// ── 골프장 ──
const env=new T.Group;s.add(env);const grass=['#7ed957','#6bc94a','#93e36b'].map(k=>new T.MeshToonMaterial({color:k,gradientMap:toon('#ffffff').gradientMap})),g0=grass.map(m=>m.color.clone());
add(env,new T.PlaneGeometry(120,60),grass[0],0,0,-10,1,false).rotation.x=-Math.PI/2;add(env,G.ball,grass[2],0,-1,-4.4,[6.4,2.9,2.9]);for(const[x,y,z,a,b]of[[-9,-1,-17,9,5],[8,-1,-20,11,6.4],[0,-1,-26,14,7]])add(env,G.ball,grass[1],x,y,z,[a,b,4]);
add(env,G.box(5.2,.1,4.6,.04),grass[2],0,.0,.4);for(const x of[-2.2,2.2])add(env,G.ball,'#ff5252',x,.16,2.1,.15);
const tree=(x,y,z,q)=>{add(env,G.cyl,'#8a5a34',x,y+.6*q,z,[.18*q,1.3*q,.18*q]);for(const[a,b,k]of[[0,1.9,.95],[-.5,1.5,.65],[.55,1.55,.62]])add(env,G.ball,a?'#3fa34d':'#4dbb5b',x+a*q,y+b*q,z,k*q)};tree(-4.1,.2,-6.5,1.7);tree(4.3,.2,-6.8,1.9);tree(-5.6,1.5,-14,2);tree(6.4,2,-15,2);tree(1.6,4.5,-24,1.7);tree(-2.6,4.4,-24,1.5);
const clouds=[[-4,11.4,-24,1.3],[4.6,13,-26,1.6],[1,16,-28,1.2]].map(([x,y,z,q])=>{const g=new T.Group;g.position.set(x,y,z);env.add(g);for(const[a,b,k]of[[0,0,1],[-1,-.2,.75],[1.05,-.15,.8],[.4,.45,.75]])add(g,G.ball,flat('#ffffff'),a*q,b*q,0,k*q,false);return g});
const sunB=add(env,G.ball,flat('#ffd93b'),0,0,-34,1.7),moonB=add(env,G.ball,flat('#fff3c4'),0,0,-34,1.5);const stars=[...Array(40)].map((_,i)=>add(env,G.ball,flat('#fffbe0'),(R(i)-.5)*22,8+R(i*3)*13,-38,.05+R(i*5)*.07,false));
const snow=[...Array(110)].map((_,i)=>add(env,G.ball,flat('#ffffff'),0,-9,0,.05+R(i*7)*.06,false));for(const o of[...snow,...stars])o.castShadow=false;
const BX=.7,BZ=1.56,ball=new T.Group;s.add(ball);add(ball,G.ball,'#ffffff',0,0,0,.15);for(let i=0;i<34;i++){const y=1-2*(i+.5)/34,q=Math.sqrt(1-y*y),a=i*2.39996;add(ball,G.ball,flat('#d4dbe3'),q*Math.cos(a)*.147,y*.147,q*Math.sin(a)*.147,.018,false)}const tee=add(s,G.cyl,'#ff9f43',BX,.13,BZ,[.03,.24,.03]);add(s,G.cyl,'#ff9f43',BX,.26,BZ,[.08,.03,.08]);
const tuft=[...Array(26)].map((_,i)=>{const g=new T.Group,a=R(i)*6.283,d=.55+R(i*3)*1.6;g.position.set(BX+Math.cos(a)*d,.05,BZ+Math.sin(a)*d*.7);s.add(g);for(const k of[-1,0,1])add(g,new T.ConeGeometry(.025,.17,8),'#4fae3a',k*.04,.07,0,1,false).rotation.z=-k*.35;return g});
const bf=new T.Group;s.add(bf);add(bf,G.cap(.018,.1),flat('#2a2024'),0,0,0,1,false).rotation.x=1.2;const wings=[-1,1].map(i=>{const w=new T.Group;bf.add(w);add(w,G.ball,flat('#ff8ad1'),i*.09,.03,-.03,[.09,.11,.01]);add(w,G.ball,flat('#ffd0ee'),i*.07,-.07,-.01,[.06,.06,.01]);return w});
// ── 사람들 ──
const boss=human({skin:'#f2b48a',nose:'#eb9a72',top:'#ff4f8b',pants:'#fffaf0',shoe:'#ffffff',belt:'#ffd21f',hair:'#2a2024',style:'short',hat:'cap',hatC:'#7a3df0',belly:1,mustache:1,brow:'#2a2024',nobeard:1,glove:1});s.add(boss.g);
const guy=human({skin:'#ffd2ad',top:'#2f6fed',pants:'#39424e',shoe:'#ffffff',hair:'#3a2a20',style:'short',glasses:1}),gal=human({skin:'#ffdcc0',top:'#ffffff',pants:'#ff8f5a',shoe:'#ffffff',belt:'#ffffff',hair:'#6b3d22',style:'pony',hat:'cap',hatC:'#ffffff',nobeard:1,lash:1}),cad=human({skin:'#ffd2ad',top:'#ffc928',pants:'#2f8f5b',shoe:'#ffffff',hair:'#1f1a1e',style:'short',hat:'sun',hatC:'#fff0c2'});
const crew=[[guy,-1.62],[gal,0],[cad,1.62]];crew.forEach(([p,x])=>{p.g.position.set(x,1.84-Math.abs(x)*.03,-4);s.add(p.g)});
const sprout=new T.Group;sprout.position.y=.9;cad.head.add(sprout);add(sprout,G.cyl,'#3fa34d',0,.35,0,[.045,.7,.045]);for(const i of[-1,1])add(sprout,G.ball,'#5fd068',i*.24,.45,0,[.24,.1,.12]).rotation.z=i*.4;const fl=new T.Group;fl.position.y=.8;sprout.add(fl);for(let i=0;i<6;i++)add(fl,G.ball,'#ff7ab8',Math.cos(i*1.047)*.19,Math.sin(i*1.047)*.19,0,[.13,.13,.06]);add(fl,G.ball,'#ffd93b',0,0,.05,[.12,.12,.08]);
const bird=new T.Group;bird.position.set(0,.98,0);gal.head.add(bird);add(bird,G.tor(.36,.13,6.2832),'#a9713f').rotation.x=Math.PI/2;add(bird,G.ball,'#52c4ff',0,.24,0,[.25,.23,.25]);for(const i of[-1,1])add(bird,G.ball,flat('#17131c'),i*.1,.3,.22,.035,false);add(bird,new T.ConeGeometry(.06,.14,12),'#ff9f43',0,.23,.3,1).rotation.x=1.57;
// 채
const club=new T.Group;boss.g.add(club);add(club,G.cyl,'#2a2024',0,.05,0,[.055,.42,.055]);add(club,G.cyl,'#dfe6ee',0,-.72,0,[.03,1.2,.03]);add(club,G.ball,'#3d3a52',.06,-1.34,.05,[.27,.15,.2]);
const NT=48,trG=new T.BufferGeometry;trG.setAttribute('position',new T.BufferAttribute(new Float32Array(NT*6),3));{const ix=[];for(let i=0;i<NT-1;i++)ix.push(i*2,i*2+1,i*2+2,i*2+1,i*2+3,i*2+2);trG.setIndex(ix)}const trail=new T.Mesh(trG,new T.MeshBasicMaterial({color:'#ffffff',transparent:true,opacity:.62,side:T.DoubleSide,depthWrite:false}));trail.frustumCulled=false;s.add(trail);
// ── 동작 ──
const D1=V(0,-1,.9).normalize(),D2=V(0,-.75,.66).normalize(),X=V(1,0,0);
function angle(p){return p<.5?-2.5*io(p/.5):p<.58?-2.5-.08*Math.sin((p-.5)/.08*3.14):p<.72?mix(-2.5,2.55,Math.pow((p-.58)/.14,1.35)):p<.88?2.55:2.55*(1-io((p-.88)/.12))}
function swing(t){const i=SW.findIndex(([a,d])=>t>=a&&t<a+d);if(i<0)return{i:-1,th:Math.sin(t*5)*.05,p:0};const p=(t-SW[i][0])/SW[i][1];return{i,p,th:angle(p)}}
function grip(t){const q=t>=CUT.ball&&t<CUT.prac?{i:-1,p:0,th:2.55}:swing(t),th=q.th,rad=.8*(1+.6*Math.min(1,Math.abs(th)/2)),al=th*(th<0?1.55:1.45),h=V(0,1.75,.25).addScaledVector(D1,Math.cos(th)*rad).addScaledVector(X,Math.sin(th)*rad);h.y+=q.i===REAL&&q.p>.5&&q.p<.8?.3:0;const d=D2.clone().multiplyScalar(Math.cos(al)).addScaledVector(X,Math.sin(al));return{...q,h,d}}
const bossAt=t=>{const z=t>CUT.prac?-.55:mix(-.55,0,io((t-16.4)/.5));let ry=.42;if(t>18.72&&t<CUT.ball)ry+=Math.PI*4*(1-Math.pow(1-cl((t-18.78)/.62),2.2));return{z,ry}};
const tip=t=>{const a=grip(t),b=bossAt(t),f=k=>a.h.clone().addScaledVector(a.d,k).applyAxisAngle(V(0,1,0),b.ry).add(V(0,0,b.z));return[f(1.36),f(.8)]};
// ── 하늘: 시각(시)에 따라 색이 바뀐다 ──
const hour=t=>t<CUT.lapse+.2?12:12+72*cl((t-CUT.lapse-.2)/5.5),K=[[0,'#141c52','#34489c'],[5,'#3a4a9c','#ffb48a'],[7,'#5fb4ff','#ffe3b0'],[12,'#39a9ff','#c4f0ff'],[16.5,'#4d9df5','#ffe0a0'],[18.5,'#7a4fc4','#ff8a4d'],[20.5,'#232a70','#6b4a9c'],[24,'#141c52','#34489c']].map(([h,a,b])=>[h,new T.Color(a),new T.Color(b)]);
// ── 카메라 [보는 x, y, 화면 높이, 올려보는 정도] ──
function cam(t){if(t<CUT.close){const p=io((t-2.7)/1.2);return[0,3.05,mix(9.1,9.5,p),.12]}if(t<CUT.lapse)return[0,4.5,mix(5.7,5.3,(t-CUT.close)/1.7),.1,-4];if(t<CUT.got)return[0,3.05,mix(9.5,9.2,io((t-7.5)/7)),.12];if(t<CUT.ready)return[0,2.75,mix(4.9,4.4,io((t-CUT.got)/.5)),.02];
  if(t<18.72)return[0,3.0,mix(9.5,8.1,io((t-16.5)/1.9)),.12];if(t<CUT.ball){const e=Math.exp(-(t-18.78)*5)*.12;return[Math.sin(t*95)*e,3.05+Math.cos(t*80)*e,9.3,.12]}if(t<CUT.prac)return[BX,.52,mix(2.7,2.3,(t-CUT.ball)/1.8),.12,BZ];if(t<CUT.end)return[0,2.7,mix(5.0,4.7,io((t-CUT.prac)/1.4)),.02];const e=t>FALL+.2?Math.exp(-(t-FALL-.2)*7)*.12:0;return[0,3.05+Math.cos(t*80)*e,9.4,.12]}
// ── 글자·말풍선 ──
const cv=document.querySelector('#o'),x2=cv.getContext('2d');const KR='Jua',TT='"Black Han Sans"';
function txt(a,x,y,z,f,fill,st,lw,rot=0,sc=1){x2.save();x2.translate(x,y);x2.rotate(rot);x2.scale(sc,sc);x2.font=`${z}px ${f}`;x2.textAlign='center';x2.textBaseline='middle';x2.lineJoin='round';if(st){x2.strokeStyle=st;x2.lineWidth=lw;x2.strokeText(a,0,0)}x2.fillStyle=fill;x2.fillText(a,0,0);x2.restore()}
const pop=u=>u<=0?0:u<.16?mix(.3,1.12,u/.16):u<.26?mix(1.12,1,(u-.16)/.1):1,scr=v=>{const p=v.clone().project(c);return[(p.x+1)*W/2,(1-p.y)*H/2]};
function bubble(say,en,x,y,to,k,z=92){const L=say.split('\n');x2.font=`${z}px ${KR}`;const w=Math.max(...L.map(l=>x2.measureText(l).width),en.length*(z>70?17:14.5))/2+z*(z>70?.72:1.0),h=(L.length*z*1.08+62)/2+z*.45;x2.save();x2.translate(x,y);x2.scale(k,k);const tx=to[0]-x,ty=to[1]-y,a=Math.atan2(ty,tx),d=Math.min(Math.hypot(tx,ty),h+120);
  const path=()=>{x2.beginPath();x2.ellipse(0,0,w,h,0,0,7);x2.closePath();const px=Math.cos(a)*w*.72,py=Math.sin(a)*h*.72;x2.moveTo(px-Math.sin(a)*42,py+Math.cos(a)*42);x2.lineTo(Math.cos(a)*d,Math.sin(a)*d);x2.lineTo(px+Math.sin(a)*42,py-Math.cos(a)*42)};
  x2.lineJoin='round';x2.strokeStyle='#17121a';x2.lineWidth=18;path();x2.stroke();x2.fillStyle='#fff';x2.beginPath();x2.ellipse(0,0,w,h,0,0,7);x2.fill();x2.beginPath();const px=Math.cos(a)*w*.72,py=Math.sin(a)*h*.72;x2.moveTo(px-Math.sin(a)*42,py+Math.cos(a)*42);x2.lineTo(Math.cos(a)*d,Math.sin(a)*d);x2.lineTo(px+Math.sin(a)*42,py-Math.cos(a)*42);x2.fill();L.forEach((l,i)=>txt(l,0,(i-(L.length-1)/2)*z*1.08-26,z,KR,'#17121a'));txt(en,0,(L.length-1)/2*z*1.08+z*.62,z>70?36:31,KR,'#7a6f80');x2.restore()}
const nSw=t=>{let n=0;SW.forEach(([a,d],i)=>{if(t>=a+d*.58)n=i+1});return n};
// ── 한 장 그리기 ──
window.seek=t=>{const[lx,ly,vh,el,lz=0]=cam(t),dist=vh/2/Math.tan(FOV*Math.PI/360),close=t>=CUT.got&&t<CUT.ready||t>=CUT.prac&&t<CUT.end,ballCut=t>=CUT.ball&&t<CUT.prac;
  c.position.set(lx,ly+dist*el,lz+dist);c.lookAt(lx,ly,lz);c.updateMatrixWorld();ink.uniforms.px.value=cl(46/vh,4.5,9);
  // 하늘과 빛
  const h=hour(t),hh=h%24;let k=0;while(k<K.length-2&&hh>=K[k+1][0])k++;const q=cl((hh-K[k][0])/(K[k+1][0]-K[k][0])),U=sky.material.uniforms;U.a.value.lerpColors(K[k][1],K[k+1][1],q);U.b.value.lerpColors(K[k][2],K[k+1][2],q);U.t.value=t;U.burst.value=close?1:0;
  if(close){U.a.value.set(t<17?'#ffc21f':'#6b7fa8');U.b.value.set(t<17?'#ff8a1f':'#52648c')}env.visible=!close;const day=cl(.5-Math.cos(hh/24*6.2832)*.9+.12);hemi.intensity=mix(1.45,1.5,day);sun.intensity=mix(.7,2.2,day);sun.color.set('#b4c2ff').lerp(new T.Color('#ffffff'),day);
  const sa=(hh-12)/12*Math.PI;sunB.position.set(Math.sin(sa)*7.5+2.6*Math.cos(sa),4+Math.cos(sa)*11.4,-34);moonB.position.set(-Math.sin(sa)*7.5-2.4,4-Math.cos(sa)*11.4,-34);stars.forEach(m=>m.visible=day<.3);clouds.forEach((g,i)=>g.position.x=[-4,4.6,1][i]+((h-12)*.35+t*.12+i*3)%14-3*i%7);
  const sn=io((t-9.6)/.5)*io((11.6-t)/.6);grass.forEach((m,i)=>m.color.copy(g0[i]).lerp(new T.Color('#ffffff'),sn*.92));snow.forEach((m,i)=>{m.visible=sn>.05&&R(i*13)<sn;m.position.set((R(i)-.5)*9+Math.sin(t*2+i)*.3,((R(i*3)*11-t*(3+R(i*9)*2))%11+11)%11-1,-3+R(i*5)*7)});
  // 부장님
  const a=grip(t),b=bossAt(t),tw=a.th*.22;boss.g.visible=true;boss.g.position.set(0,0,b.z);boss.g.rotation.y=close?0:b.ry;boss.up.rotation.set(.1,tw,Math.sin(a.th)*-.04);boss.head.rotation.set(.12,-tw*.7-.3,0);
  let f={eye:1,ly:-.05,brow:.12,m:'smile',wide:1.15};
  if(t<2.7)f={eye:1,ly:.02,open:talk('one',t),m:'smile',wide:1.3,brow:-.25,by:.04+.04*Math.sin(t*12)};else if(t>=3.95&&t<4.8)f={eye:t<4.1?.1:1,happy:1,open:talk('more',t),wide:1.3,brow:-.25,by:.05};
  else if(a.i>=0&&a.i!==REAL){f=a.p<.5?{eye:.75,ly:-.08,brow:.45,m:'line'}:a.p<.72?{eye:.1,open:.7,brow:.5,wide:1.3}:{eye:.1,happy:1,m:'smile',wide:1.5,brow:-.2,by:.05}}
  if(close&&t<17){f={star:t*8,open:talk('got',t),m:'smile',wide:1.5,brow:-.3,by:.08};boss.head.rotation.set(-.02,Math.sin(t*9)*.05,Math.sin(t*6)*.06)}
  if(t>=CUT.ready&&t<18)f={eye:.6,ly:-.1,brow:.5,m:'line'};if(a.i===REAL)f=a.p<.58?{eye:.7,ly:-.1,brow:.6,m:'line'}:t<CUT.ball?{eye:1.15,pup:.7,open:1.2,wide:1.4,brow:.4}:f;
  if(t>=CUT.prac&&t<CUT.end){const u=t-CUT.prac;f={eye:u<.12?.1:1,lx:u<.75?Math.sin(u*9)*.1:0,ly:.02,open:talk('prac',t),m:'smile',wide:1.6,brow:-.35,by:.08,sweat:.05+cl(u/1.5)};boss.head.rotation.set(0,u<.75?Math.sin(u*9)*.25:.0,.06*Math.sin(t*7))}
  if(t>=CUT.end&&a.i<0)f={eye:.1,happy:1,m:'smile',wide:1.6,brow:-.3,by:.06};boss.face(f);
  let hL=a.h.clone(),hR=a.h.clone().addScaledVector(a.d,-.16);club.visible=true;if(close){const w=t<17;hL=V(-.78,w?2.0:1.5,.62);hR=w?V(.95,2.35+Math.sin(t*16)*.07,.55):V(.72,2.9,-.1);club.position.copy(hL);club.quaternion.setFromUnitVectors(V(0,-1,0),V(-.25,1,-.12).normalize());boss.hands(hL,hR,0)}else{club.position.copy(a.h);club.quaternion.setFromUnitVectors(V(0,-1,0),a.d);boss.hands(hR,hL,tw)}
  // 채 자국
  const fast=a.i>=0&&a.p>.58&&a.p<.86&&!close;trail.visible=fast&&!ballCut;if(fast){const d=SW[a.i][1],t0=SW[a.i][0]+.58*d,span=a.i===REAL?.15:.13;for(let i=0;i<NT;i++){const tt=Math.max(t0,t-span*i/(NT-1)),[p1,p2]=tip(tt),w=i/(NT-1),m=p2.lerp(p1,w);trG.attributes.position.setXYZ(i*2,p1.x,p1.y,p1.z);trG.attributes.position.setXYZ(i*2+1,m.x,m.y,m.z)}trG.attributes.position.needsUpdate=true;trail.material.opacity=.7*cl((.9-a.p)/.15)}
  // 기다리는 사람들
  const age=t<CUT.got-1.2?io((t-7.7)/5.4):1,gust=(()=>{let g=0;SW.forEach(([q,d],i)=>{const u=t-q-d*.66;if(u>0)g+=Math.exp(-u*(i===REAL?2.2:6))*(i===REAL?1.25:.5)*Math.cos(u*(i===REAL?13:16))});return g})();
  crew.forEach(([p,px],i)=>{p.g.visible=!close&&!ballCut;let lean=0,rz=0,hy=0,F={eye:1,m:'smile',age};
    if(t<CUT.close){F={eye:(t+i*.7)%2.9>2.78?.1:1,ly:-.06,m:'smile',wide:1.1,brow:-.1};if(t>3.75&&t<4.7)F={...F,eye:1.12,m:'line',by:.06};if(t>5.0)F.m='line'}
    else if(t<CUT.lapse){const u=t-CUT.close;F={eye:.8,lx:i===1?0:(i?-1:1)*(u>.75?.1:0),ly:i===1&&u>.6?.02:-.05,m:i===1?'line':'smile',wide:1.2,brow:-.15,sweat:i===2?.1+u*.4:0};if(i===1)F.open=talk('again1',t);if(i===0&&Math.sin(t*21)>.5&&u<1.4)F.eye=.62}
    else if(t<CUT.got){const u=(t*.7+i*.37)%1.6;F={eye:u<.9?.1:.42,ly:-.06,m:'line',brow:-.35,age};hy=Math.sin(t*2.6+i*2)*.1;lean=.12+.08*Math.sin(t*2.6+i)}
    else if(t<18.72){F={eye:1.1,pup:1,ly:-.08,m:'line',brow:.2,age};lean=.16*io((t-16.5)/.8)}
    else if(t<CUT.ball)F={eye:1.25,pup:.6,open:1,brow:-.2,by:.1,age};
    else{F={eye:1.25,pup:.45,open:Math.max(.25,i<2?talk(['what2','what1'][i],t):.7),brow:-.35,by:.1,age}}
    F.wind=gust*.7;const u=t-FALL-i*.07;let fx=0,bob=0;if(u>0){fx=-1.42*Math.min(1,Math.pow(u/.26,2));if(u>.26){bob=Math.max(0,Math.sin((u-.26)*13))*.22*Math.exp(-(u-.26)*5)}F={...F,eye:u>.2?.1:1.25,open:u>.2?.35:1}}
    p.g.rotation.set(fx,0,-gust*.08);p.g.position.y=1.84-Math.abs(px)*.03+bob;p.up.rotation.set(lean,0,rz);p.head.rotation.set(lean*.6,t>=CUT.close&&t<CUT.lapse&&i!==1&&t-CUT.close>.75?(i?-.35:.35):hy*.6,hy);p.face(F);
    const clap=t<3.9&&t>3.4?Math.abs(Math.sin(t*22))*.2:.0,w=t<CUT.close?V(.16+clap,1.05,.62):V(.2,1.02,.58);u>0?p.hands(V(-.95,2.1,.1),V(.95,2.1,.1)):p.hands(V(-w.x,w.y,w.z),w)});
  sprout.visible=age>.12;sprout.scale.setScalar(Math.max(.01,io((age-.1)/.55)));fl.scale.setScalar(Math.max(.01,io((age-.6)/.3)));fl.rotation.z=t;sprout.rotation.z=gust*.5+Math.sin(t*3)*.06;bird.visible=age>.4;bird.scale.setScalar(Math.max(.01,io((age-.4)/.15)));bird.position.y=.86+Math.abs(Math.sin(t*6))*.03;
  // 공과 나비
  const w=t-DROP;ball.position.set(BX,.42,BZ);ball.rotation.set(0,0,0);if(w>0){const v=cl(w/.28),v2=cl((w-.28)/.6);ball.position.set(BX+.2*v+.42*(1-Math.pow(1-v2,2)),mix(.42,.2,v*v)+(v2>0&&v2<.5?Math.sin(v2*6.283)*.05:0),BZ+.05*v);ball.rotation.z=-(.8*v+2.4*v2)}else if(t>BFLY)ball.rotation.z=-.08*io((t-BFLY-.3)/.3);if(t>CUT.prac)ball.position.set(BX+.62,.2,BZ+.05);
  bf.visible=ballCut&&t>19.75;{const u=cl((t-19.75)/(BFLY-19.75)),v=Math.max(0,t-DROP);bf.position.set(BX+mix(-.75,.0,io(u))-v*.5,mix(1.35,.64,io(u))+Math.sin(t*14)*.05*(1-u)+v*1.1,BZ+.02);wings.forEach((m,i)=>m.rotation.y=(i?-1:1)*(.2+.9*Math.abs(Math.sin(t*(u<1||v?26:7)))))}
  tee.visible=true;tuft.forEach((g,i)=>{g.visible=!close;g.rotation.z=Math.sin(t*3+i)*.08-(t>18.75&&t<19.5?.5*Math.sin(t*30):0)});[s.children.find(m=>m===tee)].forEach(m=>m.visible=!close);ball.visible=!close;s.children.forEach(m=>{if(m.isMesh&&m.position.y===.26)m.visible=!close});
  r.render(s,c);
  // 글자
  x2.clearRect(0,0,W,H);
  if(t<2.6){const q=t<2.4?1:1-(t-2.4)/.2;x2.globalAlpha=q;x2.save();x2.translate(540,152);x2.rotate(-.03);x2.fillStyle='#17121a';x2.beginPath();x2.roundRect(-190,-46,380,92,18);x2.fill();x2.restore();txt('오늘의 진상 1',540,154,60,TT,'#ffd93b',null,0,-.03);txt('연습 스윙만 12번',540,286,134,TT,'#fff','#17121a',30,-.03);x2.globalAlpha=1}
  const n=nSw(t);if(n&&t>=2.6&&!close&&!ballCut&&!(n===REAL+1&&t<FALL+.3)&&!(t>=CUT.ready&&t<CUT.end)){const m=Math.min(n,n>REAL?13:12),t0=SW[n-1][0]+SW[n-1][1]*.58,z=1+.22*Math.exp(-(t-t0)*9);txt('연습 스윙',285,215,80,TT,'#fff','#17121a',22,-.05);txt(m+'번째',720,205,m>9?140:150,TT,n>=12?'#ff4040':'#ffd93b','#17121a',30,-.05,z)}
  SAY.forEach(([k,t0,who,say,en])=>{if(!say)return;const u=t-t0,e=voice[k].len+.3;if(u<0||u>e||k==='prac'&&t>=CUT.end||k==='what1'&&t>FALL+.15)return;const P={boss,gal,guy}[who],v=P.head.getWorldPosition(V(0,0,0)),[hx,hy]=scr(v);const at={one:[262,1400],more:[215,1400],again1:[540,400],got:[540,440],prac:[540,440],what1:[540,400]}[k];const sc=pop(u);const top=['one','more'].includes(k);bubble(say,en,...at,top?[hx-95,hy+75]:[hx,hy-(k==='what1'||k==='again1'?120:200)],sc,top?66:92)});
  if(fast&&!ballCut&&a.i!==REAL&&t<CUT.close||fast&&a.i>3&&a.i<12)txt('휙!',a.i%2?860:215,a.i%2?900:1000,150,TT,'#5ad1ff','#17121a',26,a.i%2?.2:-.2,pop((a.p-.58)*SW[a.i][1]*2));
  if(t>=CUT.close&&t<CUT.lapse&&fast)txt('휙!',a.i%2?820:250,1330,190,TT,'#5ad1ff','#17121a',30,a.i%2?.15:-.15,1);
  if(t>18.74&&t<CUT.ball)txt('부웅!!',540,330,260,TT,'#ff4040','#17121a',40,-.06+Math.sin(t*60)*.02,pop(t-18.74)*(1+(t-18.74)*.12));
  if(t>=CUT.ready+.3&&t<18.0){const q=pop(t-CUT.ready-.3);txt('드디어 친다!',540,215,130,TT,'#ffd93b','#17121a',28,-.03,q)}
  if(ballCut&&t<DROP)for(let i=0;i<3;i++)if(t>19.8+i*.22){x2.fillStyle='#fff';x2.strokeStyle='#17121a';x2.lineWidth=14;x2.beginPath();x2.arc(440+i*100,300,30,0,7);x2.stroke();x2.fill()}if(t>DROP+.24&&t<CUT.prac)txt('톡.',800,960,170,TT,'#fff','#17121a',28,.1,pop(t-DROP-.24));
  if(t>FALL+.24)txt('쿵!',850,560,190,TT,'#ff4040','#17121a',32,.15,pop(t-FALL-.24)*(t<24.4?1:cl((24.6-t)*5)));
  if(t>23.3){x2.globalAlpha=cl((t-23.3)*4);x2.fillStyle='#000a';x2.beginPath();x2.roundRect(370,1436,340,56,28);x2.fill();txt('목소리는 AI 음성입니다',540,1465,32,KR,'#fff');x2.globalAlpha=1}};
await Promise.all(['연습 스윙만 번째드디어 친다!휙부웅톡쿵오늘의 진상0123456789.'].map(q=>document.fonts.load(`40px ${TT}`,q)));await document.fonts.load(`40px ${KR}`,SAY.map(a=>(a[3]||'')+(a[4]||'')).join('')+'목소리는 AI 음성입니다');seek(0);window.ok=1;
