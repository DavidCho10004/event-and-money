// 02편 2~5장면. v.html의 g, W, H, R, cl, glow, text, seek1을 쓴다. 시간은 전부 초.
const S2=6.9,S3=11.2,S4=15.6,S5=20.6,TOTAL=25;window.TOTAL=TOTAL;
const FLAP=.075,FL0=7.35,STOP=[8.8,9.1,9.4,9.7],SET=STOP[3],LAND=[17.1,18.05,18.5,18.95],CROSS=12.75,SCAN=[21.3,24.4];
const UP='#ff6b61',DN='#5fb2ff',GR='#b9c4dc';
let D,F,P,IX,shot;
const eo=x=>1-Math.pow(1-cl(x),3),io=x=>(x=cl(x),x*x*(3-2*x)),mix=(a,b,p)=>a+(b-a)*p;
const pct=v=>{const s=Math.abs(v).toFixed(1);return s==='0.0'?'0.0%':(v>0?'+':'−')+s+'%'};
const md=d=>`${+d.slice(5,7)}월 ${+d.slice(8)}일`;
function initScenes(k){D=k.kospi;F=k.facts;P=D.map(r=>(r[1]/F.base[1]-1)*100);IX=d=>D.findIndex(r=>r[0]===d);
  seek1(S2);shot=document.createElement('canvas');shot.width=W;shot.height=H;shot.getContext('2d').drawImage(c,0,0);
  const flaps=[];STOP.forEach((e,i)=>{for(let u=FL0+i*.03;u<=e+.001;u+=FLAP)flaps.push([u,i])});
  window.CUES={tiles:ARR,flaps,land:LAND,shatter:S2,cross:CROSS,scan:SCAN,s4:S4,s5:S5,total:TOTAL}}
const reset=bg=>{g.setTransform(1,0,0,1,0,0);g.globalAlpha=1;g.shadowBlur=0;g.fillStyle=bg;g.fillRect(0,0,W,H)};
function label(s,x,y,sz,col,al='center',a=1){g.save();g.globalAlpha=a;g.font=`700 ${sz}px P`;g.textAlign=al;g.fillStyle=col;g.shadowColor='rgba(0,0,0,.95)';g.shadowBlur=14;g.fillText(s,x,y);g.restore()}

// ── 1→2 전환: 1장면 화면이 유리처럼 깨져 떨어진다 ──
function shatter(u){if(u>1.5)return;const nx=8,ny=13,cx=500,cy=900,pt=(i,j)=>[i/nx*W+(i>0&&i<nx?(R(i*17+j*31)-.5)*110:0),j/ny*H+(j>0&&j<ny?(R(i*41+j*13)-.5)*120:0)];
  for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){const a=pt(i,j),b=pt(i+1,j),d=pt(i+1,j+1),e=pt(i,j+1),n=j*nx+i,f=R(n)>.5?[[a,b,d],[a,d,e]]:[[a,b,e],[b,d,e]];f.forEach((v,m)=>{
    const s=n*2+m,mx=(v[0][0]+v[1][0]+v[2][0])/3,my=(v[0][1]+v[1][1]+v[2][1])/3,ds=Math.hypot(mx-cx,my-cy),w=Math.max(0,u-.13-ds/4200),q=220+R(s*3)*420;
    const x=mx+(mx-cx)/(ds+80)*q*w,y=my+(my-cy)/(ds+80)*q*w*.6-120*w+1900*w*w,sc=1+w*(R(s*5)-.2)*.7;if(y>H+260)return;
    g.save();g.translate(x,y);g.rotate((R(s*7)-.5)*7*w);g.scale(sc*Math.cos((R(s*9)-.5)*5*w),sc);g.beginPath();v.forEach(p=>g.lineTo(p[0]-mx,p[1]-my));g.closePath();
    g.save();g.clip();g.drawImage(shot,-mx,-my);g.fillStyle=`rgba(190,220,255,${.22*Math.abs(Math.sin(s+w*9))*cl(w*8)})`;g.fillRect(-400,-400,800,800);g.restore();
    if(ds<u*9000){g.strokeStyle='rgba(225,240,255,.75)';g.lineWidth=2.2;g.stroke()}g.restore()})}
  g.fillStyle=`rgba(220,235,255,${.7*Math.exp(-u*18)})`;g.fillRect(0,0,W,H)}

// ── 2장면: 공항 전광판이 넘어가다 0.0%에서 멈춘다 ──
const REEL='7−3%9.1584206';
function cell(x,y,w,h,ch,nx,p){const half=(s,top)=>{g.save();g.beginPath();g.rect(-w/2,top?-h/2:0,w,h/2);g.clip();const q=g.createLinearGradient(0,-h/2,0,h/2);q.addColorStop(0,'#30343f');q.addColorStop(.5,top?'#20232c':'#2a2e39');q.addColorStop(1,'#171a21');g.fillStyle=q;g.beginPath();g.roundRect(-w/2,-h/2,w,h,16);g.fill();g.fillStyle='#f3efe4';g.font=`700 ${h*.78}px P`;g.textAlign='center';g.textBaseline='middle';const m=g.measureText(s).width,z=Math.min(1,w*.84/(m||1));g.scale(z,z);g.fillText(s,0,h*.03/z);g.restore()};
  g.save();g.translate(x+w/2,y+h/2);half(nx,true);half(ch,false);
  if(p<1){const k=Math.cos(p*Math.PI);g.save();g.scale(1,Math.max(.02,Math.abs(k)));half(k>0?ch:nx,k>0);g.fillStyle=`rgba(0,0,0,${.5*(1-Math.abs(k))})`;g.fillRect(-w/2,k>0?-h/2:0,w,h/2);g.restore()}else half(nx,false);
  g.fillStyle='#07080c';g.fillRect(-w/2,-3,w,6);g.fillStyle='#4a4f5e';g.fillRect(-w/2-5,-16,8,32);g.fillRect(w/2-3,-16,8,32);g.restore()}
function scene2(t){reset('#0b0c11');glow(500,820,1000,'120,112,92',.30);
  for(let i=0;i<7;i++){const y=60+i*22;g.fillStyle=`rgba(255,240,205,${.05-.006*i})`;g.fillRect(0,y,W,3)}
  g.save();const q=g.createLinearGradient(0,1160,0,H);q.addColorStop(0,'rgba(200,190,160,.10)');q.addColorStop(1,'rgba(0,0,0,0)');g.fillStyle=q;g.fillRect(0,1160,W,760);g.restore();
  const a=eo((t-S2-.25)/.4);text('첫 거래일',440,104,a,'#fff',(1-a)*30);text('S&P 500은',585,118,a,'#ffd98a',(1-a)*30);
  g.save();g.shadowColor='rgba(0,0,0,.9)';g.shadowBlur=50;g.fillStyle='#14161d';g.beginPath();g.roundRect(56,670,888,500,30);g.fill();g.restore();g.strokeStyle='#3c4150';g.lineWidth=3;g.beginPath();g.roundRect(56,670,888,500,30);g.stroke();
  const tg='0.0%',ws=[222,120,222,246];let x=71;STOP.forEach((e,i)=>{const t0=FL0+i*.03,N=Math.floor((e-t0)/FLAP+.001),k=Math.floor((t-t0)/FLAP),ch=n=>n<0?' ':n>=N?tg[i]:REEL[(n*5+i*4)%REEL.length];
    if(t<t0)cell(x,700,ws[i],330,' ',' ',1);else if(k>=N+1)cell(x,700,ws[i],330,tg[i],tg[i],1);else cell(x,700,ws[i],330,ch(k-1),ch(k),(t-t0)/FLAP-k);x+=ws[i]+16});
  const b=cl((t-SET-.15)/.3);label('같은 전쟁, 코스피의 첫 거래일',86,1118,38,'#c9c5b8','left',b);label(pct(F.d0),914,1122,62,DN,'right',b);
  if(t>SET){g.save();g.globalCompositeOperation='lighter';glow(500,865,620,'255,225,150',.32*Math.exp(-(t-SET)*3));g.restore()}
  text(`S&P 500 ${md(F.spx_date)} · 코스피 ${md(F.d0_date)}(2일 휴장) · 전 거래일 종가 대비`,1440,28,a,GR);text('자료: Yahoo Finance',1484,28,a,GR)}

// ── 코스피 선. 전쟁 전 종가보다 위는 빨강, 아래는 파랑 ──
function chart(v,e,box){const[x0,x1,y0,y1]=box,X=i=>x0+(i-v.a)/(v.b-v.a)*(x1-x0),Y=p=>y0+(v.hi-p)/(v.hi-v.lo)*(y1-y0),n=Math.min(D.length-1,Math.floor(e)),fr=e-n,yb=Y(0);
  g.save();g.setLineDash([14,12]);g.strokeStyle='rgba(255,255,255,.55)';g.lineWidth=3;g.beginPath();g.moveTo(x0-10,yb);g.lineTo(x1+10,yb);g.stroke();g.restore();
  const pts=[];for(let i=Math.max(0,Math.floor(v.a));i<=n;i++)pts.push([X(i),Y(P[i])]);if(fr>0&&n<D.length-1)pts.push([X(e),Y(mix(P[n],P[n+1],fr))]);
  for(const[top,col,rgb]of[[true,UP,'255,107,97'],[false,DN,'95,178,255']]){g.save();g.beginPath();top?g.rect(0,-500,W,yb+500):g.rect(0,yb,W,3000);g.clip();
    g.beginPath();g.moveTo(pts[0][0],yb);pts.forEach(p=>g.lineTo(...p));g.lineTo(pts.at(-1)[0],yb);g.closePath();const q=g.createLinearGradient(0,top?y0:yb,0,top?yb:y1);q.addColorStop(0,`rgba(${rgb},${top?.42:.05})`);q.addColorStop(1,`rgba(${rgb},${top?.05:.42})`);g.fillStyle=q;g.fill();
    g.beginPath();pts.forEach(p=>g.lineTo(...p));g.strokeStyle=col;g.lineWidth=7;g.lineJoin='round';g.shadowColor=col;g.shadowBlur=20;g.stroke();g.restore()}
  return{X,Y,yb,tip:pts.at(-1)}}
const months=(X,y,a,ms)=>ms.forEach(m=>{const i=D.findIndex(r=>r[0]>=`2026-${m}-01`);label(+m+'월',X(i),y,28,GR,'center',a)});

// ── 3장면: 선이 전쟁 전 종가를 뚫고 올라간다 / 4장면: 정점을 찍고 떨어지며 얼음 글자가 내려앉는다 ──
function slab(s,x,base,sz,t0,t,seed){const u=t-t0;if(u<-.38)return;const k=u<0?Math.pow(-u/.38,1.6):0,sq=u>0?Math.exp(-u*14)*Math.cos(u*40)*.10:0,y=base-k*1300;
  g.save();g.translate(x,y);g.rotate((R(seed)-.5)*.5*k);g.scale(1+sq,1-sq);g.font=`700 ${sz}px P`;g.textAlign='center';
  for(let i=22;i>0;i-=2){g.fillStyle=`rgb(${14+22-i},${44+(22-i)*2},${98+(22-i)*3})`;g.fillText(s,i*.55,i*.7)}
  const q=g.createLinearGradient(0,-sz*.75,0,0);q.addColorStop(0,'#f2faff');q.addColorStop(.42,'#a9d6ff');q.addColorStop(.5,'#5fa9f5');q.addColorStop(1,'#cfe8ff');g.fillStyle=q;g.fillText(s,0,0);g.strokeStyle='rgba(255,255,255,.8)';g.lineWidth=2;g.strokeText(s,0,0);g.restore();
  if(u>0&&u<.9)for(let i=0;i<26;i++){const a=-Math.PI*R(seed*50+i),v=180+R(seed*70+i)*460,q=v*(1-Math.exp(-u*4))/4,r=4+R(i)*11;g.save();g.globalAlpha=(1-u/.9)*.8;g.fillStyle=i%3?'#bfe0ff':'#fff';g.translate(x+(R(seed*90+i)-.5)*130+Math.cos(a)*q,base+Math.sin(a)*q+620*u*u);g.rotate(a+u*8);g.beginPath();g.moveTo(-r,0);g.lineTo(0,-r*.7);g.lineTo(r,r*.3);g.fill();g.restore()}}
function scene34(t){const rec=IX(F.recover_date),pk=IX(F.peak_date),lw=IX(F.low_date),wr=IX(F.base[0]),d1=IX(F.d1_date);let sh=0;LAND.forEach((l,i)=>{if(t>l)sh+=(12+i*5)*Math.exp(-(t-l)*9)});
  reset('#060913');const dawn=io((t-CROSS)/.6)*(1-io((t-16.8)/.8)),storm=io((t-16.9)/.8);
  g.translate(Math.sin(t*93)*sh,Math.cos(t*79)*sh);glow(500,1250,1200,'36,62,130',.5);glow(500,1000,1100,'190,70,60',.42*dawn);
  if(storm>0){g.save();g.strokeStyle=`rgba(130,185,255,${.20*storm})`;g.lineWidth=2;for(let i=0;i<90;i++){const v=1500+R(i)*1500,y=(R(i*3)*2300+t*v)%2300-200,x=R(i*7)*1300-60-y*.08;g.beginPath();g.moveTo(x,y);g.lineTo(x-9,y+80+R(i)*70);g.stroke()}g.restore()}
  const z=io((t-S4+.15)/1.1),v={a:mix(wr-6,wr-6,z),b:mix(rec+2,D.length-1,z),lo:mix(-24,-32,z),hi:mix(6,52,z)};
  // 선의 끝: 회복일까지 → 정점까지 → 11월 최저까지 (모두 실제 종가를 따라간다)
  let e=mix(wr,rec-1,io((t-S3-.1)/(CROSS-S3-.2)));if(t>CROSS-.1)e=mix(rec-1,rec,cl((t-CROSS+.1)/.1));if(t>S4)e=mix(rec,pk,io((t-S4)/1.05));if(t>16.75)e=mix(pk,lw,io((t-16.75)/1.5));
  const C=chart(v,e,[80,910,880,1390]),[tx,ty]=C.tip;g.save();g.globalCompositeOperation='lighter';glow(tx,ty,70,'255,255,255',.7);g.restore();
  label('전쟁 전 종가',470,C.yb-16,30,'#e8ecf7','left',t<S4?1:0);
  const u=t-CROSS;if(u>0&&u<1.4){g.save();g.globalCompositeOperation='lighter';for(let i=0;i<3;i++){const w=u-i*.12;if(w<0)continue;g.strokeStyle=`rgba(255,190,160,${cl(.8-w*1.1)})`;g.lineWidth=8*cl(1-w);g.beginPath();g.arc(tx,ty,w*620,0,7);g.stroke()}
    for(let i=0;i<70;i++){const a=-Math.PI*(.05+.9*R(i*11)),d=(200+R(i*13)*620)*(1-Math.exp(-u*3))/1.6;glow(tx+Math.cos(a)*d,ty+Math.sin(a)*d+160*u*u,9,'255,205,150',cl(1-u/1.4))}g.restore()}
  if(t<S4){const a=eo((t-S3)/.35),n=e>=rec?F.days:Math.max(0,Math.round((new Date(D[Math.floor(e)][0])-new Date(F.war))/864e5)),pop=u>0?1+.18*Math.exp(-u*7):1;
    text('코스피는',400,96,a);g.save();g.translate(500,580);g.scale(pop,pop);g.translate(-500,-580);text(`${n}일 뒤`,580,176,a,u>0?'#ffb3a8':'#fff');g.restore();const b=eo((t-S3-1.2)/.4);text('전쟁 전 종가를 회복',730,92,b,'#fff',(1-b)*30);months(C.X,1440,1,['03','04']);
    label(pct(P[d1]),C.X(d1),C.Y(P[d1])+44,34,DN,'center',e>d1?1:0);label(md(F.recover_date),C.X(rec)-10,C.Y(P[rec])-34,34,UP,'right',cl(u*4))}
  else{const a=eo((t-S4-.35)/.35);text('11월에 다시',420,112,a,'#fff',(1-a)*30);
    label(`${md(F.peak_date)} ${pct(F.peak)}`,C.X(pk)+24,C.Y(P[pk])+4,36,UP,'left',cl((t-16.6)*5));label(md(F.low_date),C.X(lw)-6,C.Y(P[lw])+50,36,DN,'center',cl((t-18.2)*5));
    g.font='700 236px P';const ps=['−','24','.8','%'],wd=ps.map(s=>g.measureText(s).width+8);let x=495-wd.reduce((a,b)=>a+b)/2;ps.forEach((s,i)=>{slab(s,x+wd[i]/2,700,236,LAND[i],t,i+1);x+=wd[i]});
    months(C.X,1440,z,['04','06','08','10','12'].slice(0,4));text('전쟁 전 종가 대비 · 하락 원인이 전쟁이라는 뜻은 아님 · 자료: Yahoo Finance',1505,28,cl((t-S4-.5)*3),GR)}
  if(t<S4)text('일별 종가 · 자료: Yahoo Finance',1505,28,1,GR);
  const fl=.55*Math.exp(-Math.max(0,t-S3)*9);g.setTransform(1,0,0,1,0,0);g.fillStyle=`rgba(235,240,255,${fl})`;g.fillRect(0,0,W,H)}

// ── 5장면: 질문. 세로선이 실제 선 위를 훑으며 그날 팔았을 때의 값을 보여 준다 ──
function scene5(t){reset('#080a14');glow(500,520,1000,'70,62,140',.42);const u=t-S5,a=eo(u/.35),b=eo((u-.55)/.35),wr=IX(F.base[0]);
  text('당신이라면',400,104,a,'#fff',(1-a)*30);text('언제 팔았을까요?',550,112,b,'#ffd98a',(1-b)*30);
  const C=chart({a:wr-6,b:D.length-1,lo:-32,hi:52},D.length-1,[80,910,760,1180]),i=mix(wr,D.length-1,cl((t-SCAN[0])/(SCAN[1]-SCAN[0]))),n=Math.round(i),x=C.X(n),y=C.Y(P[n]),s=cl((t-SCAN[0]+.2)*5),col=P[n]>=.05?UP:P[n]<=-.05?DN:GR;
  g.save();g.globalAlpha=s;g.fillStyle='#fff';g.fillRect(x-2,770,4,430);g.beginPath();g.arc(x,y,15,0,7);g.fill();g.fillStyle=col;g.beginPath();g.arc(x,y,9,0,7);g.fill();g.restore();
  const lx=cl(x,190,800);label(pct(P[n]),lx,700,76,col,'center',s);label(md(D[n][0]),lx,744,32,'#e8ecf7','center',s);
  const d=eo((u-.3)/.4);text(`전쟁 전 종가(${md(F.base[0])}) 대비 · 2026년 ${md(F.end_date)}까지`,1280,32,d,GR);text('자료: Yahoo Finance (코스피, S&P 500)',1330,32,d,GR);text('투자 조언이 아닙니다 · 내레이션은 AI 음성',1385,34,d,'#fff');text('Event & Money',1470,46,d,'#ffd98a');
  g.fillStyle=`rgba(8,10,20,${1-cl(u/.25)})`;g.fillRect(0,0,W,H)}

window.seek=t=>{if(t<S2)seek1(t);else if(t<S3){scene2(t);shatter(t-S2)}else if(t<S5)scene34(t);else scene5(t)};
