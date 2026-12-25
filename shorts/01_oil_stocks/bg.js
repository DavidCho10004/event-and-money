// 배경 그림: 전부 코드로 그림(사진 없음). t(초)에 따라 결정되므로 몇 번을 뽑아도 같다
const W=1080,H=1920,cv=document.getElementById('bg'),g=cv.getContext('2d');
const rnd=s=>{const x=Math.sin(s*127.1+311.7)*43758.5453;return x-Math.floor(x)};
const lg=(y0,y1,...st)=>{const q=g.createLinearGradient(0,y0,0,y1);st.forEach(([o,c])=>q.addColorStop(o,c));return q};
const glow=(x,y,r,c,a)=>{const q=g.createRadialGradient(x,y,0,x,y,r);q.addColorStop(0,`rgba(${c},${a})`);q.addColorStop(1,`rgba(${c},0)`);g.fillStyle=q;g.fillRect(x-r,y-r,2*r,2*r)};
const poly=(p,c)=>{g.fillStyle=c;g.beginPath();p.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y));g.closePath();g.fill()};
function fire(x,y,s,t,k){g.save();g.globalCompositeOperation='lighter';
 glow(x,y-60*s,330*s,'255,96,20',.34+.05*Math.sin(t*9+k));
 for(let i=0;i<34;i++){const life=(t*(.9+rnd(i+k)*.7)+rnd(i*3+k))%1,w=Math.sin(t*5+i)*16*s*life,r=(46-34*life)*s*(.7+rnd(i*7+k)*.6);glow(x+(rnd(i*5+k)-.5)*44*s+w,y-life*250*s,r,life<.35?'255,214,120':life<.7?'255,140,40':'230,60,16',.42*(1-life))}g.restore()}
function smoke(x,y,s,t,k){for(let i=0;i<46;i++){const l=(t*.055+i/46+rnd(k))%1,r=(40+230*l)*s,px=x+l*l*560*s+Math.sin(i*1.7+t*.4)*34*s*l,py=y-200*s-l*900*s;glow(px,py,r,l<.14?'92,50,34':'24,20,30',.34*(1-l)*Math.min(1,l*9))}}
function derrick(x,y,h){g.strokeStyle='#07070f';g.lineWidth=6;const w=h*.2;g.beginPath();g.moveTo(x-w,y);g.lineTo(x-10,y-h);g.lineTo(x+10,y-h);g.lineTo(x+w,y);for(let i=0;i<6;i++){const a=i/6,b=(i+1)/6,xa=w-(w-10)*a,xb=w-(w-10)*b;g.moveTo(x-xa,y-h*a);g.lineTo(x+xb,y-h*b);g.moveTo(x+xa,y-h*a);g.lineTo(x-xb,y-h*b)}g.stroke()}
function ship(x,y,s){const P=a=>a.map(([u,v])=>[x+u*s,y+v*s]),c='#07070f';
 poly(P([[-330,-34],[-300,0],[300,0],[372,-62],[250,-52],[120,-40]]),c);poly(P([[-120,-38],[-110,-84],[20,-88],[36,-130],[96,-130],[112,-84],[150,-46]]),c);poly(P([[-210,-36],[-200,-70],[-150,-70],[-140,-36]]),c);
 poly(P([[-30,-86],[-22,-200],[-10,-200],[-2,-86]]),c);poly(P([[56,-128],[62,-236],[68,-236],[76,-128]]),c);poly(P([[34,-196],[98,-196],[98,-190],[34,-190]]),c);poly(P([[196,-50],[200,-72],[236,-72],[240,-50]]),c);poly(P([[230,-66],[300,-80],[300,-75],[230,-58]]),c);
 g.fillStyle='rgba(255,196,110,.8)';for(const u of[44,58,72,86])g.fillRect(x+u*s,y-116*s,5*s,5*s)}
function jet(x,y,s){poly([[0,0],[-34,-6],[-60,-30],[-72,-30],[-58,-5],[-92,-4],[-104,-16],[-110,-16],[-104,0],[-110,16],[-104,16],[-92,4],[-58,5],[-72,30],[-60,30],[-34,6]].map(([u,v])=>[x+u*s,y+v*s*.6-u*s*.12]),'#07070f')}
function war(t){const hz=1420;g.fillStyle=lg(0,hz,[0,'#0c0c1e'],[.45,'#1d1530'],[.75,'#4a2030'],[.93,'#a8431f'],[1,'#e0702a']);g.fillRect(0,0,W,hz);
 const F=[[210,hz-4,.95,1],[610,hz-2,.6,2],[900,hz-4,1.12,3]];F.forEach(([x,y,s,k])=>smoke(x,y,s,t+20,k));
 poly([[0,hz],[0,hz-16],[240,hz-26],[520,hz-12],[820,hz-24],[W,hz-14],[W,hz]],'#0b0a14');
 derrick(330,hz-14,230);derrick(735,hz-14,170);derrick(60,hz-14,140);F.forEach(([x,y,s,k])=>fire(x,y,s,t,k));
 g.fillStyle=lg(hz,H,[0,'#7c3420'],[.12,'#3a1c2a'],[.5,'#14122a'],[1,'#0a0a1a']);g.fillRect(0,hz,W,H-hz);
 g.save();g.globalCompositeOperation='lighter';for(let i=0;i<150;i++){const y=hz+6+Math.pow(rnd(i),1.8)*440,w=20+rnd(i*3)*120*(1+(y-hz)/300),near=F[i%3][0],x=near+(rnd(i*7)-.5)*(160+(y-hz)*1.1)+Math.sin(t*1.4+i)*12;g.fillStyle=`rgba(255,128,50,${.17*(1-(y-hz)/460)*(.5+.5*Math.sin(t*3+i*2))})`;g.fillRect(x-w/2,y,w,3)}g.restore();
 ship(80+t*34,hz+118,1.05);
 for(let i=0;i<3;i++)jet(t*330-560-i*150,330+i*62-t*38+(i==1?0:20),.95)}
let city;function mkCity(){const o=document.createElement('canvas');o.width=W;o.height=H;const k=o.getContext('2d');const q=k.createLinearGradient(0,0,0,H);q.addColorStop(0,'#0b0d22');q.addColorStop(.6,'#1a2146');q.addColorStop(1,'#2a2c50');k.fillStyle=q;k.fillRect(0,0,W,H);
 const b=(x,y,w,h,c,sd,lit)=>{k.fillStyle=c;k.fillRect(x,y,w,h);for(let r=y+26;r<y+h-20;r+=34)for(let u=x+16;u<x+w-18;u+=30)if(rnd(r*3.1+u*7.7+sd)<lit){k.fillStyle=`rgba(255,${190+rnd(u+r)*50|0},${110+rnd(u*r)*60|0},${.25+rnd(r+u*3)*.45})`;k.fillRect(u,r,13,18)}};
 b(300,560,150,900,'#161b3c',1,.3);b(620,470,170,1000,'#151a3a',2,.3);b(470,690,140,800,'#1b2148',3,.35);
 b(0,120,215,1500,'#0f1330',4,.33);b(215,400,120,1200,'#12173a',5,.3);b(880,60,200,1560,'#0e122e',6,.33);b(765,340,125,1260,'#12163a',7,.3);return o}
function wall(t){city=city||mkCity();const z=1+t*.004;g.save();g.translate(W/2,1500);g.scale(z,z);g.translate(-W/2,-1500);g.drawImage(city,0,0);
 // 신전 모양 거래소: 삼각 지붕, 기둥 6개
 const x=190,w=700,y=1660,c='#c9b58f';glow(540,1500,620,'255,190,110',.30);
 const st=lg(1130,1660,[0,'#a8946e'],[1,'#6d5c43']);g.fillStyle=st;g.fillRect(x,1250,w,410);g.fillStyle='#241d1c';g.fillRect(x+44,1300,w-88,330);
 for(let i=0;i<5;i++){g.fillStyle='rgba(255,200,120,.75)';g.fillRect(x+118+i*108,1330,32,250);g.fillStyle='rgba(36,29,28,.7)';for(let r=0;r<5;r++)g.fillRect(x+118+i*108,1376+r*48,32,5)}
 for(let i=0;i<6;i++){const u=x+48+i*108,q=g.createLinearGradient(u,0,u+52,0);q.addColorStop(0,'#7d6b4d');q.addColorStop(.35,'#ecd9b0');q.addColorStop(1,'#6b5a40');g.fillStyle=q;g.fillRect(u,1296,52,334);g.fillStyle='#e3cfa4';g.fillRect(u-8,1282,68,18);g.fillRect(u-8,1628,68,14)}
 g.fillStyle='#d6c199';g.fillRect(x-16,1236,w+32,46);poly([[x-30,1236],[540,1110],[x+w+30,1236]],'#e0cda3');poly([[x+50,1224],[540,1132],[x+w-50,1224]],'#a08a62');g.fillStyle='#b9a47c';for(let i=0;i<3;i++)g.fillRect(x-30-i*22,1642+i*20,w+60+i*44,20);
 // 깃발 3개
 for(const u of[330,540,750]){g.fillStyle='#d8d8e4';g.fillRect(u-3,1000,5,(u==540?112:172));for(let s=0;s<90;s++){const dy=Math.sin(s*.07-t*4+u)*7*(s/90),r=Math.floor(s/1);for(let b=0;b<7;b++){g.fillStyle=s<36&&b<4?'#2b3f86':b%2?'#e9e6e6':'#b53140';g.fillRect(u+2+s,1004+b*8+dy,1.6,8.6)}}}
 g.restore();g.fillStyle=lg(1700,H,[0,'#191a30'],[1,'#0a0a18']);g.fillRect(0,1700,W,220);
 g.save();g.globalCompositeOperation='lighter';for(let i=0;i<9;i++){const a=i%2,p=((t*(.10+rnd(i)*.05)+rnd(i*9))%1),x=a?1130-p*1300:-60+p*1300,yy=1762+a*62;glow(x,yy,70,a?'255,70,50':'255,236,190',.7);g.fillStyle=a?'rgba(255,90,70,.35)':'rgba(255,240,200,.3)';g.fillRect(a?x:x-150,yy-2,150,4)}g.restore()}
function floor(t,D,u){g.fillStyle=lg(0,H,[0,'#0a0c1e'],[1,'#141a36']);g.fillRect(0,0,W,H);
 const S=[['spx','95,178,255',1300,190],['oil','255,138,43',1400,270]];g.strokeStyle='rgba(120,140,200,.13)';g.lineWidth=2;for(let y=1290;y<1720;y+=75){g.beginPath();g.moveTo(0,y);g.lineTo(W,y);g.stroke()}for(let x=0;x<W;x+=90){g.beginPath();g.moveTo(x,1290);g.lineTo(x,1720);g.stroke()}
 for(const[k,c,y0,h]of S){const v=D.px[k],lo=Math.min(...v),hi=Math.max(...v),n=v.length,m=Math.max(2,Math.floor(n*Math.min(1,.25+u*.16)));g.beginPath();let X,Y;for(let i=0;i<m;i++){X=i/(n-1)*W;Y=y0+h-(v[i]-lo)/(hi-lo)*h;i?g.lineTo(X,Y):g.moveTo(X,Y)}g.strokeStyle=`rgba(${c},.75)`;g.lineWidth=6;g.stroke();glow(X,Y,60,c,.8);g.lineTo(X,1720);g.lineTo(0,1720);g.fillStyle=lg(y0,1720,[0,`rgba(${c},.16)`],[1,`rgba(${c},0)`]);g.fill()}
 // 거래소 사람들 실루엣
 g.fillStyle='#05060f';for(let i=0;i<11;i++){const x=i*108-10+rnd(i)*40,b=Math.sin(t*1.6+i*2)*5,y=1720+rnd(i*4)*50+b;g.beginPath();g.arc(x,y,36,0,7);g.fill();g.beginPath();g.ellipse(x,y+118,74,86,0,0,7);g.fill();if(i%3==1){g.save();g.translate(x+44,y+70);g.rotate(.35+Math.sin(t*2+i)*.12);g.fillRect(-11,-190,22,190);g.beginPath();g.arc(0,-196,15,0,7);g.fill();g.restore()}}g.fillRect(0,1880,W,40)}
// 글자가 놓이는 가운데를 어둡게
function veil(a,b){g.fillStyle=lg(0,H,[0,`rgba(8,8,24,${a*.6})`],[.12,`rgba(8,8,24,${a})`],[b,`rgba(8,8,24,${a})`],[Math.min(.98,b+.14),`rgba(8,8,24,${a*.25})`],[1,'rgba(8,8,24,.25)']);g.fillRect(0,0,W,H)}
window.drawBg=(t,D)=>{const L=[[0,10.8,()=>{war(t);veil(t<5.2?.38:.66,t<5.2?.5:.62)}],[10.8,26.6,()=>{wall(t-10.8);veil(t<20.6?.66:.86,t<20.6?.62:.78)}],[26.6,33.4,()=>{floor(t,D,t-26.6);veil(.5,.56);g.font='400 28px P';g.fillStyle='rgba(200,205,230,.8)';g.fillText('배경 선: 2026년 2~5월 실제 유가(주황)와 S&P 500(파랑)의 흐름',80,1262)}],[33.4,99,()=>{war(t-25);veil(.55,.6)}]];
 const i=L.findIndex(l=>t>=l[0]&&t<l[1]);L[i][2]();const u=t-L[i][0];if(i&&u<.35){g.fillStyle=`rgba(8,8,24,${1-u/.35})`;g.fillRect(0,0,W,H)}};
