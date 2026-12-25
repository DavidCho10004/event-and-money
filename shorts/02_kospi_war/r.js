// 미리보기: node r.js 1,3.5   전체: node r.js (f/ 폴더에 프레임 저장)
require('fs').mkdirSync(__dirname+'/f',{recursive:true});
const {chromium}=require('playwright'),fs=require('fs');const S=__dirname,only=process.argv[2];(async()=>{const b=await chromium.launch();const k=JSON.parse(fs.readFileSync(S+'/k.json')),src='data:image/png;base64,'+fs.readFileSync(S+'/t.png').toString('base64');
const mk=async()=>{const p=await b.newPage({viewport:{width:1080,height:1920}});p.on('pageerror',e=>console.log(e.message));await p.goto('file://'+S+'/v.html');await p.evaluate(([k,s])=>init(k,s),[k,src]);return p};
if(only){const p=await mk();fs.writeFileSync(S+'/arr.json',JSON.stringify(await p.evaluate(()=>ARR)));for(const t of only.split(',')){await p.evaluate(t=>seek(t),+t);await p.screenshot({path:`${S}/s${t}.png`})}}
else await Promise.all([0,1,2,3].map(async q=>{const p=await mk();for(let i=q;i<210;i+=4){await p.evaluate(t=>seek(t),i/30);await p.screenshot({path:`${S}/f/${String(i).padStart(4,'0')}.jpg`,type:'jpeg',quality:93})}}));await b.close()})()
