// 미리보기: node r.js 1,3.5   전체: node r.js (f/ 폴더에 프레임 저장)
// 미리보기를 하면 효과음 시각(arr.json)도 갱신된다
const {chromium}=require('playwright'),fs=require('fs');const S=__dirname,FPS=30,N=4,only=process.argv[2];fs.mkdirSync(S+'/f',{recursive:true});
(async()=>{const b=await chromium.launch();const k=JSON.parse(fs.readFileSync(S+'/k.json')),src='data:image/png;base64,'+fs.readFileSync(S+'/t.png').toString('base64');
const mk=async()=>{const p=await b.newPage({viewport:{width:1080,height:1920}});p.on('pageerror',e=>{console.log(e.message);process.exitCode=1});await p.goto('file://'+S+'/v.html');await p.evaluate(([k,s])=>init(k,s),[k,src]);return p};
if(only){const p=await mk();fs.writeFileSync(S+'/arr.json',JSON.stringify(await p.evaluate(()=>CUES)));for(const t of only.split(',')){await p.evaluate(t=>seek(t),+t);await p.screenshot({path:`${S}/s${t}.png`})}}
else await Promise.all([...Array(N)].map(async(_,q)=>{const p=await mk(),total=Math.round(await p.evaluate(()=>TOTAL)*FPS);for(let i=q;i<total;i+=N){await p.evaluate(t=>seek(t),i/FPS);await p.screenshot({path:`${S}/f/${String(i).padStart(4,'0')}.jpg`,type:'jpeg',quality:93})}}));
await b.close()})()
