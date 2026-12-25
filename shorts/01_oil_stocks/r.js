// 미리보기: node r.js 1,3.5   전체: node r.js (f/ 폴더에 프레임 저장)
require('fs').mkdirSync(__dirname+'/f',{recursive:true});
const {chromium}=require('playwright'),fs=require('fs');const S=__dirname,FPS=30,only=process.argv[2];
(async()=>{const b=await chromium.launch();const d=JSON.parse(fs.readFileSync(S+'/d.json'));const N=4;
const mk=async()=>{const p=await b.newPage({viewport:{width:1080,height:1920}});await p.goto('file://'+S+'/v.html');await p.evaluate(async d=>{init(d);seek(0);await document.fonts.ready;await Promise.all([document.fonts.load('700 40px P'),document.fonts.load('400 40px P')])},d);return p};
if(only){const p=await mk();for(const t of only.split(',')){await p.evaluate(t=>seek(t),+t);await p.screenshot({path:`${S}/t${t}.png`});console.log(t,await p.evaluate(()=>[...document.querySelectorAll('.s')].filter(s=>+s.style.opacity>0).map(s=>[s.id,s.scrollWidth-s.clientWidth,s.scrollHeight-s.clientHeight])))}}
else{const R=(process.env.R||'0,37').split(',').map(x=>Math.round(x*FPS)),total=R[1];await Promise.all([...Array(N)].map(async(_,k)=>{const p=await mk();for(let i=R[0]+k;i<total;i+=N){await p.evaluate(t=>seek(t),i/FPS);await p.screenshot({path:`${S}/f/${String(i).padStart(5,'0')}.jpg`,type:'jpeg',quality:92})}}))}
await b.close()})()
