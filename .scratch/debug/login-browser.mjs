import {chromium} from '../../frontend/node_modules/@playwright/test/index.mjs'
import {officeSessionFixture as s,dashboardFixture as d,summarySectionResponse as summary} from '../../frontend/e2e/fixtures/dashboard.ts'
import http from 'node:http'
let calls=[]
const server=http.createServer(async(req,res)=>{
 let body='';for await(const c of req)body+=c
 const path=req.url.split('?')[0].split('/').pop()
 calls.push(path)
 await new Promise(r=>setTimeout(r,Number(process.argv[2]??80)))
 res.setHeader('Content-Type','application/json')
 res.end(JSON.stringify(path==='login'?(JSON.parse(body).otp?{access_token:'fake.eyJleHAiOjQxMDI0NDQ4MDB9.fake',refresh_token:'fake'}:{action:'totp'}):path==='me'?s.user:path==='permissions'?s.permissions:{}))
}).listen(39887,'127.0.0.1')
const b=await chromium.launch()
try{
for(let i=0;i<6;i++){
const p=await b.newPage()
p.setDefaultTimeout(10000)
await p.route('**/api/backend/**',r=>{const u=new URL(r.request().url());return r.fulfill({json:u.pathname.endsWith('/summary')?summary(d,u.searchParams.get('sections')):{items:[],total:0}})})
await p.goto('http://127.0.0.1:39886/login')
await p.waitForLoadState('networkidle')
await p.fill('#email',s.user.email);await p.fill('#password','synthetic')
calls=[]
await p.evaluate(()=>document.addEventListener('click',()=>window.start=performance.now(),{once:true}))
await p.getByRole('button',{name:'Sign in'}).click()
await p.fill('#otp','123456')
await p.getByRole('button',{name:'Verifikasi kode'}).click()
await p.waitForFunction(()=>Array.from(document.querySelectorAll('h1,h2,h3,h4')).some(h=>h.textContent.includes('Peringatan')&&h.offsetHeight))
console.log(i,Math.round(await p.evaluate(()=>performance.now()-window.start)),calls.join(','))
if(calls.filter(x=>x==='me').length>1)process.exitCode=1
await p.close()
}
}finally{await b.close();server.close()}
