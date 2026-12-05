// Frontend test: drives headless Chrome over the DevTools protocol (Node 22 built-in WebSocket).
// usage: node tests/frontend_cdp.js BASE_URL PASSWORD OUTDIR
const {spawn}=require("child_process");const fs=require("fs");
const [base,pw,out]=process.argv.slice(2);fs.mkdirSync(out,{recursive:true});
const chrome=spawn("google-chrome",["--headless=new","--no-sandbox","--disable-gpu","--remote-debugging-port=9333","--window-size=1280,900","--user-data-dir=/tmp/fxchrome","about:blank"],{stdio:"ignore"});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));let results=[];
const check=(n,ok,d)=>{results.push({n,ok:!!ok,d});console.log((ok?"PASS ":"FAIL ")+n+(d?" :: "+d:""))};
(async()=>{let tabs;for(let i=0;i<40;i++){try{tabs=await (await fetch("http://127.0.0.1:9333/json")).json();if(tabs.length)break}catch(e){}await sleep(300)}
 const ws=new WebSocket(tabs.find(t=>t.type==="page").webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);let id=0;const pend={};const errs=[];
 ws.onmessage=m=>{const d=JSON.parse(m.data);if(d.id&&pend[d.id]){pend[d.id](d);delete pend[d.id]}if(d.method==="Runtime.exceptionThrown")errs.push(JSON.stringify(d.params.exceptionDetails.exception&&d.params.exceptionDetails.exception.description||d.params.exceptionDetails.text))};
 const send=(method,params={})=>new Promise(r=>{pend[++id]=r;ws.send(JSON.stringify({id,method,params}))});
 const ev=async e=>{const r=await send("Runtime.evaluate",{expression:e,awaitPromise:true,returnByValue:true});if(r.result.exceptionDetails)throw new Error(JSON.stringify(r.result.exceptionDetails.exception.description));return r.result.result.value};
 const shot=async n=>{const r=await send("Page.captureScreenshot",{format:"png"});fs.writeFileSync(out+"/"+n+".png",Buffer.from(r.result.data,"base64"))};
 const goto=async u=>{await send("Page.navigate",{url:u});await sleep(1200)};
 await send("Runtime.enable");await send("Page.enable");
 const waitFor=async(cond,ms=8000)=>{const t=Date.now();while(Date.now()-t<ms){if(await ev(cond))return true;await sleep(200)}return false};
 await goto(base+"/");
 check("login page renders with demo banner",await ev("document.body.innerText.includes('DEMONSTRATION DATA – FICTIONAL')"));
 check("default language is Arabic RTL",await ev("document.documentElement.dir==='rtl'&&document.documentElement.lang==='ar'"));
 await shot("login_ar");
 await ev("(()=>{const s=(id,v)=>{const e=document.getElementById(id);e.value=v};s('email','manager@demo.finexis.invalid');s('pw','wrong-password');document.getElementById('loginbtn').click()})()");
 check("wrong password shows error",await waitFor("document.getElementById('loginerr').innerText.length>0"));
 await ev("(()=>{document.getElementById('pw').value="+JSON.stringify(pw)+";document.getElementById('loginbtn').click()})()");
 check("login succeeds, 21 nav sections",await waitFor("document.querySelectorAll('nav a[data-nav]').length===21"));
 check("dashboard KPIs render",await waitFor("document.querySelectorAll('.kpi').length>=8"));
 check("dashboard has SVG charts from approved data",await waitFor("document.querySelectorAll('svg rect').length>0"));
 await shot("dashboard_ar");
 const sections=await ev("[...document.querySelectorAll('nav a[data-nav]')].map(a=>a.dataset.nav)");
 for(const s of sections){await ev(`document.querySelector('nav a[data-nav="${s}"]').click()`);
  await waitFor("document.getElementById('main').innerText.length>20||!!document.querySelector('#main .err')",5000);
  const r=await ev("({len:document.getElementById('main').innerText.length,err:!!document.querySelector('#main .err'),title:(document.querySelector('#main h2')||{}).innerText})");
  check("section "+s+" renders",r.len>20&&!r.err,r.title)}
 await ev("document.querySelector('nav a[data-nav=\"valuation\"]').click()");await sleep(900);
 await ev("document.getElementById('runbtn').click()");
 check("calculator runs and shows formula trace",await waitFor("!!document.querySelector('#calcout pre')"));
 await shot("valuation_ar");
 await ev("[...document.querySelectorAll('nav a')].find(a=>a.innerText==='English').click()");await sleep(900);
 check("switch to English gives LTR",await ev("document.documentElement.dir==='ltr'&&document.querySelector('nav a[data-nav=dash]').innerText==='Dashboard'"));
 await shot("dashboard_en");
 await ev("document.querySelector('nav a[data-nav=\"audit\"]').click()");await sleep(1500);
 check("risk heatmap renders 25 cells",await ev("document.querySelectorAll('#heatmap div').length===25"));await shot("risk_en");
 await ev("document.querySelector('nav a[data-nav=\"admin\"]').click()");await sleep(1800);
 check("admin shows backups/security/AI card",await ev("!!document.getElementById('opscard')&&!!document.getElementById('limits')"));
 await ev("document.getElementById('aikind').selectedIndex=0;document.getElementById('aidraftbtn').click()");
 check("AI draft with no key shows offline, labelled rule-based draft",await waitFor("/offline/i.test(document.getElementById('opsout').innerText)&&/DRAFT/.test(document.getElementById('opsout').innerText)",8000),await ev("document.getElementById('opsout').innerText.slice(0,160)"));
 await shot("admin_ops_en");
 check("no uncaught JS exceptions",errs.length===0,errs.join(" | "));
 // portal confinement
 await ev("sessionStorage.clear();localStorage.lang='en'");await goto(base+"/portal.html");
 await ev("(()=>{document.getElementById('email').value='client@demo.finexis.invalid';document.getElementById('pw').value="+JSON.stringify(pw)+";document.getElementById('loginbtn').click()})()");
 const portalOk=await waitFor("document.body.innerText.includes('Client portal')",5000);
 check("client user sees portal, no admin nav",portalOk&&await ev("document.querySelectorAll('nav a[data-nav]').length===0"));
 fs.writeFileSync(out+"/results.json",JSON.stringify(results,null,1));
 const failed=results.filter(r=>!r.ok);console.log(`FRONTEND: ${results.length-failed.length}/${results.length} passed`);
 chrome.kill();process.exit(failed.length?1:0)})().catch(e=>{console.log("ERROR",e.message);chrome.kill();process.exit(2)});
