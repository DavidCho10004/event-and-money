// 오늘의 진상 1편, 미국 만화풍: 12 PRACTICE SWINGS (25초, 세로). seek(t)가 t초의 화면을 그린다. 같은 t는 항상 같은 그림.
import * as T from 'three';import{cl,io,mix,R,flat,ink,add,G,link,human}from'./chars.js';
const TOTAL=25.4,V=(x,y,z)=>new T.Vector3(x,y,z),voice=await(await fetch('voice.json')).json();
// ── 시간표 ── 스윙 [시작, 길이]. 13번째가 '진짜', 그 뒤는 또 연습
const SW=[[2.75,1.25],[4.75,1.0],[5.85,.75],[6.65,.75]];for(let i=0;i<7;i++)SW.push([7.5+i*.83,.8]);SW.push([13.4,1.15]);const REAL=SW.length;SW.push([18.0,1.25],[24.05,1.1]);
const SAY=[['one',.1,'boss','OKAY FOLKS, JUST ONE\nPRACTICE SWING!'],['more',4.0,'boss','ONE MORE!'],['again1',6.5,'gal','SERIOUSLY?'],['got',14.65,'boss','OH YEAH!\nNOW I GOT IT!'],['prac',21.45,'boss','THAT WAS A\nPRACTICE SWING.'],['what1',23.33,'gal','WHAT?!'],['what2',23.35,'old']];
const CUT={close:5.75,lapse:7.45,got:14.6,ready:16.6,ball:19.55,prac:21.3,end:23.3},FALL=23.68,BFLY=20.15,DROP=20.75,BONE=11.2;
window.CUE={total:TOTAL,SW,REAL,SAY:SAY.map(a=>a.slice(0,2)),CUT,FALL,BFLY,DROP,BONE};
const talk=(k,t)=>{const s=SAY.find(a=>a[0]===k);return voice[k].seg.some(([a,b])=>t-s[1]>=a&&t-s[1]<b)?.35+.6*Math.abs(Math.sin(t*17)):0};
// ── 준비 ──
const W=1080,H=1920,r=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});r.setSize(W,H);document.body.prepend(r.domElement);
const s=new T.Scene,FOV=24,c=new T.PerspectiveCamera(FOV,W/H,.5,200);
const sky=new T.Mesh(new T.PlaneGeometry(2,2),new T.ShaderMaterial({depthTest:false,depthWrite:false,uniforms:{a:{value:new T.Color},b:{value:new T.Color},burst:{value:0},t:{value:0}},vertexShader:'varying vec2 u;void main(){u=position.xy;gl_Position=vec4(position.xy,1.,1.);}',
 fragmentShader:'varying vec2 u;uniform vec3 a,b;uniform float burst,t;void main(){vec3 k=mix(b,a,floor(smoothstep(-.1,1.,u.y)*4.+.5)/4.);if(burst>.5){vec2 q=vec2(u.x*.5625,u.y+.1);float g=atan(q.y,q.x)*12./6.28318+t*.35;k=mix(a,b,step(.5,fract(g)));}gl_FragColor=vec4(k,1.);\n#include <colorspace_fragment>\n}'}));sky.frustumCulled=false;sky.renderOrder=-9;s.add(sky);
// ── 골프장: 배경은 선 없이 평평한 색면 ──
const env=new T.Group;s.add(env);const gc=['#8fbf4d','#7dad43','#a3cf5c','#6b9a3c'],grass=gc.map(k=>new T.MeshBasicMaterial({color:k})),g0=grass.map(m=>m.color.clone()),B=(geo,m,x,y,z,q)=>add(env,geo,m,x,y,z,q,false);
B(new T.PlaneGeometry(120,60),grass[0],0,0,-10,1).rotation.x=-Math.PI/2;add(env,G.ball,grass[2],0,-1,-4.4,[6.4,2.9,2.9]);B(G.ball,grass[1],-9,-1,-17,[9,5.4,4]);B(G.ball,grass[3],8,-1,-20,[11,6.6,4]);B(G.ball,grass[1],0,-1,-27,[15,7.2,4]);B(G.ball,'#f0dda6',-3.1,3.35,-14.9,[1.5,.42,.6]).rotation.z=.18;
add(env,G.box(5.2,.1,4.6,.04),grass[2],0,0,.4);for(const x of[-2.2,2.2])add(env,G.ball,'#e2463a',x,.16,2.1,.15);
const tree=(x,y,z,q,k)=>{B(G.cyl,'#7a5233',x,y+.7*q,z,[.13*q,1.5*q,.13*q]);const A=['#4f8a3a','#5f9c44'];for(const[a,b,w,h]of[[0,1.75,1.0,.62],[-.35,2.25,.72,.55],[.4,2.35,.66,.5],[.05,2.75,.5,.42]])B(G.ball,A[0],x+a*q,y+b*q,z,[w*q,h*q,.4*q]);B(G.ball,A[1],x-.2*q,y+2.35*q,z+.5*q,[.6*q,.42*q,.1]);B(G.ball,A[1],x-.25*q,y+1.8*q,z+.5*q,[.55*q,.25*q,.1])};tree(-4.3,.6,-8.5,1.9);tree(4.5,.6,-8.8,2);tree(-1.0,5.5,-24.5,1.3);
// 클럽하우스와 깃발
B(G.box(4.2,1.5,.5,.02),'#f3ead6',3.4,6.0,-24,1);B(new T.CylinderGeometry(.01,2.6,1.2,4,1),'#b5493c',3.4,7.3,-24,[1,1,.3]).rotation.y=0;for(const x of[2.1,3.0,3.9,4.8])B(G.box(.45,.6,.1,.02),'#7fb6cf',x,6.0,-23.6,1);B(G.cyl,'#f5f5f5',-3.4,5.0,-16.4,[.05,2.6,.05]);const flag=B(new T.PlaneGeometry(1.1,.6),'#e2463a',-2.85,6.0,-16.4,1);
const clouds=[[-4,11.4,-30,1.3],[4.6,13,-31,1.6],[1,15.5,-32,1.2]].map(([x,y,z,q])=>{const g=new T.Group;g.position.set(x,y,z);env.add(g);for(const[a,w,h,b]of[[0,2.2,.4,0],[-.5,.9,.55,.35],[.6,.75,.45,.3]])add(g,G.ball,'#ffffff',a*q,b*q,0,[w*q,h*q,.1],false);return g});
const sunB=B(G.ball,'#ffe28a',0,0,-40,1.9),moonB=B(G.ball,'#fbf3d0',0,0,-40,1.7);for(const[x,y,q]of[[-.35,.3,.22],[.3,-.2,.3],[.1,.5,.12]])add(moonB,G.ball,'#e6dcae',x,y,.85,q,false);const stars=[...Array(40)].map((_,i)=>B(G.ball,'#fffbe0',(R(i)-.5)*24,8+R(i*3)*14,-42,.05+R(i*5)*.07));
const snow=[...Array(110)].map((_,i)=>B(G.ball,'#ffffff',0,-9,0,.05+R(i*7)*.06));
const BX=.7,BZ=1.56,ball=new T.Group;s.add(ball);add(ball,G.ball,'#ffffff',0,0,0,.15);for(let i=0;i<30;i++){const y=1-2*(i+.5)/30,q=Math.sqrt(1-y*y),a=i*2.39996;add(ball,G.ball,'#c9cfd6',q*Math.cos(a)*.147,y*.147,q*Math.sin(a)*.147,.016,false)}
const tee=new T.Group;s.add(tee);add(tee,G.cyl,'#f08a2c',BX,.13,BZ,[.03,.24,.03]);add(tee,G.cyl,'#f08a2c',BX,.26,BZ,[.08,.03,.08]);
const tuft=[...Array(20)].map((_,i)=>{const g=new T.Group,a=R(i)*6.283,d=.55+R(i*3)*1.6;g.position.set(BX+Math.cos(a)*d,.05,BZ+Math.sin(a)*d*.7);s.add(g);for(const k of[-1,0,1])add(g,new T.ConeGeometry(.022,.16,8),'#5f8f33',k*.045,.07,0,1,false).rotation.z=-k*.35;return g});
const fly=new T.Group;s.add(fly);add(fly,G.ball,'#2a2424',0,0,0,[.05,.045,.07],false);for(const i of[-1,1])add(fly,G.ball,'#c22',i*.028,.02,.06,.022,false);const wings=[-1,1].map(i=>{const w=new T.Group;fly.add(w);add(w,G.ball,'#dff2fb',i*.08,.03,-.02,[.08,.035,.03]);return w});
// ── 등장인물 ──
const boss=human({leg:.72,gap:.3,skin:'#f0b58c',dark:'#d99a70',nose:'#e88f74',noseS:[.16,.14,.2],top:'#e4574c',collar:'#ffffff',pants:'#d8c08a',shoe:'#ffffff',body:[[.6,0],[.84,.3],[.86,.55],[.66,.95],[.46,1.2],[.2,1.3]],face:[[.001,0],[.42,.02],[.66,.2],[.68,.42],[.55,.72],[.52,.95],[.44,1.2],[.22,1.36],[.001,1.4]],eyeY:.88,eyeR:.22,eyeZ:.42,earX:.56,lid:.62,hair:'sides',hairC:'#8d8378',hat:'visor',hatC:'#ffffff',hatR:.545,stache:'#8d8378',browC:'#6e655b',browR:.055,mouthY:.24,mouthZ:.6,sh:[.5,1.72],glove:1});s.add(boss.g);
const guyO={leg:1.0,skin:'#f7cfae',dark:'#e3b08a',top:'#4f9ec4',pants:'#5b6472',shoe:'#ffffff',body:[[.36,0],[.4,.3],[.4,.8],[.34,1.05],[.16,1.15]],face:[[.001,0],[.26,.02],[.36,.16],[.36,.6],[.4,1.0],[.34,1.25],[.001,1.35]],eyeY:.92,eyeR:.2,eyeZ:.3,earX:.4,lid:.8,noseS:[.08,.08,.24],mouthY:.3,mouthZ:.34,sh:[.36,2.0]};
const guy=human({...guyO,hair:'short',hairC:'#d9702f',browC:'#b5551f',beard:'#d9702f'}),bone=human({...guyO,skin:'#f4eedd',bone:'#f4eedd',thin:1,skull:1,face:[[.001,.3],[.2,.31],[.3,.42],[.36,.62],[.46,.9],[.4,1.22],[.001,1.36]],hat:null,mouthY:.32,mouthZ:.4,eyeZ:.38,eyeR:.17});
const gal=human({leg:.86,long:1,skin:'#f7cfae',dark:'#e3b08a',top:'#ffffff',collar:'#ffd24a',pants:'#7a4f9e',shoe:'#ffffff',body:[[.42,0],[.38,.25],[.4,.6],[.34,.92],[.14,1.02]],face:[[.001,0],[.24,.03],[.4,.22],[.44,.55],[.42,.9],[.3,1.12],[.001,1.2]],eyeY:.72,eyeR:.21,eyeZ:.31,earX:.42,lid:.7,lash:1,hair:'curly',hairC:'#e8b740',browC:'#a87a20',noseS:[.08,.08,.11],mouthY:.24,mouthZ:.37,sh:[.36,1.74]});
const old=human({leg:.7,skin:'#8f5c3c',dark:'#744629',nose:'#7d4c30',noseS:[.13,.13,.16],top:'#f08a3c',pants:'#4c7a5a',shoe:'#ffffff',body:[[.5,0],[.6,.3],[.58,.6],[.44,.95],[.16,1.08]],face:[[.001,0],[.36,.02],[.52,.2],[.52,.5],[.48,.85],[.36,1.1],[.001,1.18]],eyeY:.7,eyeR:.19,eyeZ:.37,earX:.52,lid:.75,glasses:1,hat:'bucket',hatC:'#f4ecd2',hatR:.5,stache:'#e9e6e0',browC:'#cfcac2',beard:'#e9e6e0',mouthY:.2,mouthZ:.45,sh:[.42,1.6]});
const crew=[[guy,-1.6],[gal,0],[old,1.6]],GY=1.86;crew.forEach(([p,x])=>{p.g.position.set(x,GY,-4);s.add(p.g);B(G.ball,'#86b047',x+.25,GY-.02,-3.95,[.75,.05,.34])});bone.g.position.set(-1.6,GY,-4);s.add(bone.g);const bs=add(s,G.ball,'#86b047',.3,.05,-.3,[1.15,.03,.55],false);
const sprout=new T.Group;sprout.position.y=1.34;old.head.add(sprout);add(sprout,G.cyl,'#4f8a3a',0,.3,0,[.04,.62,.04]);for(const i of[-1,1])add(sprout,G.ball,'#6fae4c',i*.22,.4,0,[.22,.09,.1]).rotation.z=i*.4;const fl=new T.Group;fl.position.y=.7;sprout.add(fl);for(let i=0;i<6;i++)add(fl,G.ball,'#f06fa4',Math.cos(i*1.047)*.18,Math.sin(i*1.047)*.18,0,[.12,.12,.05]);add(fl,G.ball,'#ffd24a',0,0,.05,[.11,.11,.07]);
const bird=new T.Group;gal.head.add(bird);add(bird,G.tor(.34,.12,6.2832),'#8f6239').rotation.x=Math.PI/2;add(bird,G.ball,'#3f8fd0',0,.26,0,[.24,.25,.22]);for(const i of[-1,1]){add(bird,G.ball,'#ffffff',i*.085,.36,.17,.085);add(bird,G.ball,'#1a1212',i*.085,.35,.25,.028,false)}add(bird,new T.ConeGeometry(.06,.16,12),'#f0962c',0,.25,.27,1).rotation.x=1.57;
// 뼈 무더기: 마지막에 와르르
const pile=new T.Group;s.add(pile);const bones=[...Array(11)].map((_,i)=>{const b=new T.Group;pile.add(b);add(b,G.cyl,'#f4eedd',0,0,0,[.05,.5,.05]);for(const y of[-.26,.26])for(const x of[-.05,.05])add(b,G.ball,'#f4eedd',x,y,0,.075);return b}),shirt=add(pile,G.ball,'#4f9ec4',0,.1,0,[.55,.2,.35]);
// 채
const club=new T.Group;boss.g.add(club);add(club,G.cyl,'#2a2424',0,.05,0,[.055,.42,.055]);add(club,G.cyl,'#dde3e8',0,-.72,0,[.03,1.2,.03]);add(club,G.ball,'#4a4a55',.06,-1.34,.05,[.27,.15,.2]);
const NT=48,trG=new T.BufferGeometry;trG.setAttribute('position',new T.BufferAttribute(new Float32Array(NT*6),3));{const ix=[];for(let i=0;i<NT-1;i++)ix.push(i*2,i*2+1,i*2+2,i*2+1,i*2+3,i*2+2);trG.setIndex(ix)}const trail=new T.Mesh(trG,new T.MeshBasicMaterial({color:'#ffffff',transparent:true,side:T.DoubleSide,depthWrite:false}));trail.frustumCulled=false;s.add(trail);
// ── 동작 ──
const D1=V(0,-1,.9).normalize(),D2=V(0,-.75,.66).normalize(),X=V(1,0,0);
function angle(p){return p<.5?-2.5*io(p/.5):p<.58?-2.5-.08*Math.sin((p-.5)/.08*3.14):p<.72?mix(-2.5,2.55,Math.pow((p-.58)/.14,1.35)):p<.88?2.55:2.55*(1-io((p-.88)/.12))}
function swing(t){const i=SW.findIndex(([a,d])=>t>=a&&t<a+d);if(i<0)return{i:-1,th:Math.sin(t*5)*.05,p:0};const p=(t-SW[i][0])/SW[i][1];return{i,p,th:angle(p)}}
function grip(t){const q=t>=CUT.ball&&t<CUT.prac?{i:-1,p:0,th:2.55}:swing(t),th=q.th,rad=.93*(1+.45*Math.min(1,Math.abs(th)/2)),al=th*(th<0?1.55:1.45),h=V(0,1.75,.27).addScaledVector(D1,Math.cos(th)*rad).addScaledVector(X,Math.sin(th)*rad);h.y+=q.i===REAL&&q.p>.5&&q.p<.8?.3:0;return{...q,h,d:D2.clone().multiplyScalar(Math.cos(al)).addScaledVector(X,Math.sin(al))}}
const bossAt=t=>{const z=t>CUT.prac?-.6:mix(-.6,-.08,io((t-16.4)/.5));let ry=.42;if(t>18.72&&t<CUT.ball)ry+=Math.PI*4*(1-Math.pow(1-cl((t-18.78)/.62),2.2));return{z,ry}};
const tip=t=>{const a=grip(t),b=bossAt(t),f=k=>a.h.clone().addScaledVector(a.d,k).applyAxisAngle(V(0,1,0),b.ry).add(V(0,0,b.z));return[f(1.36),f(.8)]};
const hour=t=>t<CUT.lapse+.2?12:12+72*cl((t-CUT.lapse-.2)/5.5),K=[[0,'#1b2350','#39457f'],[5,'#46508f','#f0b08a'],[7,'#7fc0e0','#f6e2b8'],[12,'#6fc1e6','#cfeaf2'],[16.5,'#74b4dc','#f4dfa0'],[18.5,'#8a5a9e','#f08a50'],[20.5,'#2c3268','#6d4d86'],[24,'#1b2350','#39457f']].map(([h,a,b])=>[h,new T.Color(a),new T.Color(b)]);
// ── 카메라 [보는 x, y, 화면 높이, 내려보는 정도, z] ──
function cam(t){if(t<CUT.close){const p=io((t-2.7)/1.2);return[0,3.1,mix(9.2,9.5,p),.12]}if(t<CUT.lapse)return[0,4.75,mix(5.6,5.2,(t-CUT.close)/1.7),.1,-4];if(t<CUT.got)return[0,3.1,mix(9.5,9.2,io((t-7.5)/7)),.12];if(t<CUT.ready)return[0,2.55,mix(4.9,4.3,io((t-CUT.got)/.4)),.02];
  if(t<18.72)return[0,3.05,mix(9.5,8.3,io((t-16.5)/1.9)),.12];if(t<CUT.ball){const e=Math.exp(-(t-18.78)*5)*.12;return[Math.sin(t*95)*e,3.1+Math.cos(t*80)*e,9.3,.12]}if(t<CUT.prac)return[BX,.52,mix(2.7,2.3,(t-CUT.ball)/1.8),.12,BZ];if(t<CUT.end)return[0,2.5,mix(4.7,4.4,io((t-CUT.prac)/1.6)),.02];const e=t>FALL+.2?Math.exp(-(t-FALL-.2)*7)*.12:0;return[0,3.1+Math.cos(t*80)*e,9.4,.12]}
// ── 글자 ──
const x2=document.querySelector('#o').getContext('2d'),F1='"Luckiest Guy"',F2='Bangers';
function txt(a,x,y,z,f,fill,lw=0,rot=0,sc=1){x2.save();x2.translate(x,y);x2.rotate(rot);x2.scale(sc,sc);x2.font=`${z}px ${f}`;x2.textAlign='center';x2.textBaseline='middle';x2.lineJoin='round';if(lw){x2.strokeStyle='#1a1212';x2.lineWidth=lw;x2.strokeText(a,0,0);x2.save();x2.translate(0,z*.055);x2.strokeText(a,0,0);x2.restore()}x2.fillStyle=fill;x2.fillText(a,0,0);x2.restore()}
const pop=u=>u<=0?0:u<.12?mix(.4,1.12,u/.12):u<.2?mix(1.12,1,(u-.12)/.08):1,nSw=t=>{let n=0;SW.forEach(([a,d],i)=>{if(t>=a+d*.58)n=i+1});return n};
// ── 한 장 그리기 ──
window.seek=t=>{const[lx,ly,vh,el,lz=0]=cam(t),dist=vh/2/Math.tan(FOV*Math.PI/360),close=t>=CUT.got&&t<CUT.ready||t>=CUT.prac&&t<CUT.end,ballCut=t>=CUT.ball&&t<CUT.prac;
  c.position.set(lx,ly+dist*el,lz+dist);c.lookAt(lx,ly,lz);c.updateMatrixWorld();ink.uniforms.px.value=cl(52/vh,5.5,11);
  const h=hour(t),hh=h%24;let k=0;while(k<K.length-2&&hh>=K[k+1][0])k++;const q=cl((hh-K[k][0])/(K[k+1][0]-K[k][0])),u0=sky.material.uniforms;u0.a.value.lerpColors(K[k][1],K[k+1][1],q);u0.b.value.lerpColors(K[k][2],K[k+1][2],q);u0.t.value=t;u0.burst.value=close?1:0;
  if(close){u0.a.value.set(t<17?'#f7c948':'#7fa6a0');u0.b.value.set(t<17?'#f2a93b':'#6f968f')}env.visible=!close;const day=cl(.5-Math.cos(hh/24*6.2832)*.9+.12),sa=(hh-12)/12*Math.PI;
  sunB.position.set(Math.sin(sa)*8+2.8*Math.cos(sa),4+Math.cos(sa)*12.6,-40);moonB.position.set(-Math.sin(sa)*8+2.6,4-Math.cos(sa)*12.6,-40);stars.forEach(m=>m.visible=day<.3);clouds.forEach((g,i)=>g.position.x=[-4,4.6,1][i]+Math.sin((h-12)*.12+i*2)*3+t*.05);flag.scale.x=.85+.15*Math.sin(t*6);
  const sn=io((t-9.4)/.4)*io((11.4-t)/.5);grass.forEach((m,i)=>m.color.copy(g0[i]).lerp(new T.Color(['#f2f5fa','#e3e9f2','#ffffff','#d8e0ec'][i]),sn*.95));snow.forEach((m,i)=>{m.visible=sn>.05&&R(i*13)<sn;m.position.set((R(i)-.5)*9+Math.sin(t*2+i)*.3,((R(i*3)*11-t*(3+R(i*9)*2))%11+11)%11-1,-3+R(i*5)*7)});
  // 부장님
  const a=grip(t),b=bossAt(t),tw=a.th*.2;boss.g.position.set(0,0,b.z);boss.g.rotation.y=close?0:b.ry;boss.up.rotation.set(.06,tw,Math.sin(a.th)*-.04);boss.head.rotation.set(.06,close?0:-tw*.7-.34,0);bs.visible=!close;
  let f={eye:.62,ly:-.3,lx:.25,m:'smile',brow:.1};
  if(t<2.7){f={eye:.72,ly:.1,open:talk('one',t),m:'grin',wide:1.1,brow:-.2,by:.03+.04*Math.sin(t*12)};boss.head.rotation.z=.05*Math.sin(t*9)}else if(t>=3.95&&t<4.8)f={eye:.75,open:talk('more',t),m:'grin',brow:-.25,by:.06};
  else if(a.i>=0&&a.i!==REAL)f=a.p<.5?{eye:.4,ly:-.3,lx:.3,brow:.4,m:'line'}:a.p<.72?{eye:0,open:.7,brow:.5}:{eye:.0,m:'grin',wide:1.1,brow:-.2,by:.05};
  if(close&&t<17){f={eye:.55,ly:.05,open:talk('got',t),m:'grin',wide:1.35,brow:t>16.1?-.35:.1,by:.05};boss.head.rotation.set(-.02,Math.sin(t*9)*.05,Math.sin(t*6)*.07)}
  if(t>=CUT.ready&&t<18)f={eye:.42,ly:-.3,lx:.3,brow:.5,m:'line'};if(a.i===REAL)f=a.p<.58?{eye:.4,ly:-.3,lx:.3,brow:.6,m:'line'}:t<CUT.ball?{eye:1.2,pup:.7,open:1.2,wide:1.3,brow:.4}:f;
  if(t>=CUT.prac&&t<CUT.end){const u=t-CUT.prac,sh=u<.55;f={eye:u<.08?0:sh?1.1:.55,lx:sh?(u<.3?-.6:.6):0,ly:.03,open:talk('prac',t),m:t>21.45+voice.prac.len?'grin':'line',wide:1.25,brow:sh?-.3:-.1,by:.05,sweat:.05+cl(u/1.6)};boss.head.rotation.set(0,sh?(u<.3?-.3:.3)*io(u*8):0,sh?0:.05*Math.sin(t*5))}
  if(t>=CUT.end&&a.i<0)f={eye:.5,m:'grin',wide:1.1,brow:-.3,by:.04};boss.face(f);
  if(close){const w=t<17,hL=V(-1.0,w?1.75:1.3,.7),hR=w?V(1.1,2.2+Math.sin(t*16)*.07,.5):V(.95,1.0,.55);club.position.copy(hL);club.quaternion.setFromUnitVectors(V(0,-1,0),V(-.12,1,-.12).normalize());boss.hands(hL,hR,0)}else{club.position.copy(a.h);club.quaternion.setFromUnitVectors(V(0,-1,0),a.d);boss.hands(a.h.clone().addScaledVector(a.d,-.16),a.h.clone(),tw)}
  // 채 자국
  const fast=a.i>=0&&a.p>.58&&a.p<.86&&!close;trail.visible=fast&&!ballCut;if(fast){const d=SW[a.i][1],t0=SW[a.i][0]+.58*d,span=a.i===REAL?.15:.13;for(let i=0;i<NT;i++){const tt=Math.max(t0,t-span*i/(NT-1)),[p1,p2]=tip(tt),m=p2.lerp(p1,i/(NT-1));trG.attributes.position.setXYZ(i*2,p1.x,p1.y,p1.z);trG.attributes.position.setXYZ(i*2+1,m.x,m.y,m.z)}trG.attributes.position.needsUpdate=true;trail.material.opacity=.8*cl((.9-a.p)/.15)}
  // 기다리는 사람들
  const age=t<CUT.got-1.2?io((t-7.7)/5.4):1,gust=(()=>{let g=0;SW.forEach(([q,d],i)=>{const u=t-q-d*.66;if(u>0)g+=Math.exp(-u*(i===REAL?2.2:6))*(i===REAL?1.25:.5)*Math.cos(u*(i===REAL?13:16))});return g})(),isB=t>=BONE;
  [[guy,-1.6,0],[gal,0,1],[old,1.6,2],[bone,-1.6,0]].forEach(([p,px,i],j)=>{const u=t-FALL-i*.07;p.g.visible=!close&&!ballCut&&(j===0?!isB:j===3?isB&&u<.0:true);if(!p.g.visible)return;let lean=0,hy=0,hr=0,F={age};
    if(t<CUT.close){F={eye:(t+i*.7)%2.9>2.78?0:[.8,.7,.75][i],lx:[.35,0,-.35][i],ly:-.25,m:t<3.7?'smile':'line',brow:-.05};if(t>3.75&&t<4.7)F={...F,eye:1.0,by:.05}}
    else if(t<CUT.lapse){const u=t-CUT.close,look=u>.7;F={eye:i===1?(u>.55?.45:.6):.62,lx:look?[.7,0,-.7][i]:0,ly:i===1?.05:look?.1:-.2,m:i===1?'line':'grin',wide:i===0?.75:.85,brow:i===1?.25:-.15,sweat:i===2?.1+u*.4:0};if(i===1)F.open=talk('again1',t)}
    else if(t<CUT.got){F={eye:(t*.7+i*.37)%1.6<.8?0:.35,ly:-.2,m:'line',brow:-.2,age};hy=Math.sin(t*2.6+i*2)*.09;lean=.08+.06*Math.sin(t*2.6+i)}
    else if(t<18.72){F={eye:.95,ly:-.3,lx:[.3,0,-.3][i],m:'line',brow:.1,age};lean=.13*io((t-16.5)/.8)}
    else if(t<CUT.ball)F={eye:1.2,pup:.6,open:1,brow:-.2,by:.06,age};
    else F={eye:1.2,pup:.5,open:Math.max(.25,i?talk(['','what1','what2'][i],t):.8),brow:-.3,by:.06,age};
    F.wind=gust*.6;let fx=0,bob=0;if(u>0){fx=-1.42*Math.min(1,Math.pow(u/.26,2));if(u>.26)bob=Math.max(0,Math.sin((u-.26)*13))*.22*Math.exp(-(u-.26)*5);F={...F,eye:u>.2?0:1.2,open:u>.2?.4:1}}
    hr=t>=CUT.close&&t<CUT.lapse&&i!==1&&t-CUT.close>.7?(i?-.35:.35):0;p.g.rotation.set(fx,0,-gust*.07);p.g.position.y=GY+bob;p.up.rotation.set(lean,0,0);p.head.rotation.set(lean*.6,hr,hy);p.face(F);
    const sy=p.o.leg+.28,sz=[.46,.44,.66][i],cross=i===1&&t>=4.7;u>0?p.hands(V(-.95,1.9,.1),V(.95,1.9,.1)):cross?p.hands(V(.24,sy+.32,.42),V(-.24,sy+.26,.48)):p.hands(V(-.14,sy,sz),V(.14,sy,sz))});
  sprout.visible=age>.12;sprout.scale.setScalar(Math.max(.01,io((age-.1)/.55)));fl.scale.setScalar(Math.max(.01,io((age-.6)/.3)));fl.rotation.z=t;sprout.rotation.z=gust*.5+Math.sin(t*3)*.06;bird.visible=age>.4;bird.scale.setScalar(Math.max(.01,io((age-.4)/.15)));bird.position.y=.78+.8*(1+age*.72)-.1+Math.abs(Math.sin(t*6))*.03;
  // 뼈 와르르
  const pu=t-FALL;pile.visible=pu>=0&&!close;if(pile.visible){pile.position.set(-1.6,GY-.02,-3.9);const drop=(y,v)=>{const T0=(v+Math.sqrt(v*v+18*2*y*1))/18;return pu<T0?y+v*pu-9*pu*pu:Math.max(0,Math.sin((pu-T0)*14))*.18*Math.exp(-(pu-T0)*6)};bones.forEach((m,i)=>{const p=cl(pu/.45);m.position.set((R(i*3)-.5)*1.5*p,.1+R(i)*.18+drop(.4+i*.22,1),(R(i*7)-.5)*.5+.1);m.rotation.set(0,0,mix(0,(R(i*5)-.5)*5+1.4,p))});shirt.position.y=.16+drop(1.5,0)}
  // 해골 머리는 무더기 위로 떨어진다
  skullH.visible=pile.visible;if(pile.visible){const T0=.52,y0=2.0;skullH.position.set(-1.6,GY+(pu<T0?mix(y0,.25,Math.pow(pu/T0,2)):.25+Math.abs(Math.sin((pu-T0)*9))*.3*Math.exp(-(pu-T0)*4)),-3.6);skullH.rotation.z=.25*Math.sin(pu*9)*Math.exp(-pu*1.5)+.18}
  // 공과 파리
  const w=t-DROP;ball.position.set(BX,.42,BZ);ball.rotation.set(0,0,0);if(w>0){const v=cl(w/.28),v2=cl((w-.28)/.6);ball.position.set(BX+.2*v+.42*(1-Math.pow(1-v2,2)),mix(.42,.2,v*v)+(v2>0&&v2<.5?Math.sin(v2*6.283)*.05:0),BZ+.05*v);ball.rotation.z=-(.8*v+2.4*v2)}else if(t>BFLY)ball.rotation.z=-.08*io((t-BFLY-.3)/.3);if(t>CUT.prac)ball.position.set(BX+.62,.2,BZ+.05);
  fly.visible=ballCut&&t>19.6;{const u=cl((t-19.6)/(BFLY-19.6)),v=Math.max(0,t-DROP);fly.position.set(BX+mix(-.8,0,io(u))+Math.sin(t*19)*.07*(1-u)-v*.7,mix(1.2,.61,io(u))+Math.sin(t*26)*.06*(1-u)+v*1.0,BZ+.04);wings.forEach((m,i)=>m.rotation.z=(i?1:-1)*(.5+.7*Math.sin(t*(u<1||v?90:6))))}
  tuft.forEach((g,i)=>{g.visible=!close;g.rotation.z=Math.sin(t*3+i)*.08-(t>18.75&&t<19.5?.5*Math.sin(t*30):0)});tee.visible=ball.visible=!close;r.render(s,c);
  // 글자
  x2.clearRect(0,0,W,H);if(!close&&day<1){x2.fillStyle=`rgba(24,28,92,${.34*(1-day)})`;x2.fillRect(0,0,W,H)}
  if(t<2.65){x2.globalAlpha=t<2.45?1:1-(t-2.45)/.2;txt('12 PRACTICE',540,150,150,F1,'#ffd24a',30,-.03);txt('SWINGS',540,298,170,F1,'#ffffff',32,-.03);x2.globalAlpha=1}
  const n=nSw(t);if(n&&t>=2.65&&!close&&!ballCut&&!(n===REAL+1&&t<FALL+.3)&&!(t>=CUT.ready&&t<CUT.end)){const m=Math.min(n,n>REAL?13:12),t0=SW[n-1][0]+SW[n-1][1]*.58;txt('PRACTICE SWING',395,205,80,F1,'#ffffff',22,-.04);txt('#'+m,865,195,m>9?165:190,F1,n>=12?'#ff5a48':'#ffd24a',32,-.04,1+.22*Math.exp(-(t-t0)*9))}
  SAY.forEach(([k,t0,who,say])=>{if(!say)return;const u=t-t0;if(u<0||u>voice[k].len+.25||k==='prac'&&t>=CUT.end||k==='what1'&&t>FALL+.15)return;const L=say.split('\n'),[y,z]={one:[1420,82],more:[1420,100],again1:[395,120],got:[320,150],prac:[320,124],what1:[330,170]}[k];L.forEach((l,i)=>txt(l,540,y+(i-(L.length-1)/2)*z*1.1,z,F1,'#ffffff',z*.2,0,pop(u)))});
  if(fast&&!ballCut&&a.i!==REAL&&(t<CUT.close||a.i>3&&a.i<12))txt('SWISH!',a.i%2?850:225,a.i%2?1000:1080,120,F2,'#8fe0ff',22,a.i%2?.2:-.2,pop((a.p-.5)*SW[a.i][1]*2));if(t>=CUT.close&&t<CUT.lapse&&fast)txt('SWISH!',a.i%2?780:300,1400,170,F2,'#8fe0ff',28,a.i%2?.15:-.15);
  if(t>18.74&&t<CUT.ball)txt('WHIFF!',540,290,290,F2,'#ff5a48',40,-.06+Math.sin(t*60)*.02,pop(t-18.74)*(1+(t-18.74)*.1));if(t>=CUT.ready+.3&&t<18.0)txt('HERE WE GO...',540,200,130,F1,'#ffd24a',28,-.03,pop(t-CUT.ready-.3));
  if(t>DROP+.24&&t<CUT.prac)txt('plop.',790,960,170,F2,'#ffffff',26,.1,pop(t-DROP-.24));if(t>FALL+.24)txt('THUD!',800,560,190,F2,'#ff5a48',30,.12,pop(t-FALL-.24)*(t<24.7?1:cl((24.9-t)*5)));
  // 반짝이는 이
  if(t>16.2&&t<16.6){const u=(t-16.2)/.4,z=150*Math.sin(u*3.14);x2.save();x2.translate(610,1085);x2.rotate(u*1.2);x2.fillStyle='#fff';x2.strokeStyle='#1a1212';x2.lineWidth=8;x2.beginPath();for(let i=0;i<8;i++){const a=i*Math.PI/4,q=i%2?z*.16:z;x2.lineTo(Math.cos(a)*q,Math.sin(a)*q)}x2.closePath();x2.stroke();x2.fill();x2.restore()}
  if(t>23.6){x2.globalAlpha=cl((t-23.6)*4);txt('Voices are AI-generated',540,1470,40,F1,'#ffffff',10);x2.globalAlpha=1}};
bone.sweat.visible=false;const skullH=bone.head.clone(true);s.add(skullH);
await Promise.all([document.fonts.load(`40px ${F1}`),document.fonts.load(`40px ${F2}`)]);seek(0);window.ok=1;
