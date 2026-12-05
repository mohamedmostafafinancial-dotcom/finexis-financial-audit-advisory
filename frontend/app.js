"use strict";
const PORTAL = document.getElementById("app").dataset.mode === "portal";
const S = {lang: localStorage.lang || "ar", token: sessionStorage.token || null, user: null, page: "dash", clients: [], cid: "", from: "", to: "", cat: []};
const L = {
 ar: {dash:"لوحة التحكم",clients:"العملاء والتكليفات",audit:"التدقيق",documents:"المستندات",analysis:"التحليل المالي",valuation:"التقييم",dd:"العناية الواجبة",feasibility:"دراسات الجدوى",restructuring:"إعادة الهيكلة",cost:"التكاليف والموازنات",ifrs:"المعايير الدولية",tax:"الضرائب والزكاة",risk:"المخاطر",ai:"المساعد الذكي",reports:"التقارير",admin:"الإدارة",
  demo:"DEMONSTRATION DATA – FICTIONAL",email:"البريد",password:"كلمة المرور",otp:"رمز التحقق (إن وُجد)",login:"دخول",logout:"خروج",run:"تشغيل",save:"حفظ النموذج",all:"كل العملاء",from:"من",to:"إلى",
  basis:"الأساس",gen:"إنشاء التقرير",lang:"English",client:"العميل",upload:"رفع ورقة ميزان المراجعة",none:"لا توجد بيانات",formula:"المعادلة والمدخلات",verify:"التحقق من سلسلة التدقيق",backup:"نسخة احتياطية",
  portal:"بوابة العميل",kind:"النوع",status:"الحالة",title:"العنوان",analyze:"تحليل",approve:"اعتماد",progress:"التقدم",due:"الاستحقاق",outdocs:"مستندات مطلوبة",fin:"المؤشرات المالية",engs:"التكليفات",download:"تحميل"},
 en: {dash:"Dashboard",clients:"Clients & Engagements",audit:"Audit",documents:"Documents",analysis:"Financial Analysis",valuation:"Valuation",dd:"Due Diligence",feasibility:"Feasibility",restructuring:"Restructuring",cost:"Cost & FP&A",ifrs:"IFRS",tax:"Tax & Zakat",risk:"Risk",ai:"AI Assistant",reports:"Reports",admin:"Administration",
  demo:"DEMONSTRATION DATA – FICTIONAL",email:"Email",password:"Password",otp:"One-time code (if enabled)",login:"Sign in",logout:"Sign out",run:"Run",save:"Save model",all:"All clients",from:"From",to:"To",
  basis:"Basis",gen:"Generate report",lang:"العربية",client:"Client",upload:"Upload trial balance",none:"No data",formula:"Formula and inputs",verify:"Verify audit chain",backup:"Backup",
  portal:"Client portal",kind:"Type",status:"Status",title:"Title",analyze:"Analyze",approve:"Approve",progress:"Progress",due:"Due",outdocs:"Outstanding documents",fin:"Financial indicators",engs:"Engagements",download:"Download"}};
const t = k => (L[S.lang][k] || k);
const NAV = ["dash","clients","audit","documents","analysis","valuation","dd","feasibility","restructuring","cost","ifrs","tax","risk","ai","reports","admin"];
const SECTION = {audit:["audit"],analysis:["analysis"],valuation:["valuation"],dd:["dd"],feasibility:["feasibility"],restructuring:["restructuring"],cost:["cost","fpa"],ifrs:["ifrs"],tax:["tax"],risk:["risk"]};
function h(tag, attrs, ...kids){const e=document.createElement(tag);for(const[k,v]of Object.entries(attrs||{})){if(k==="on")for(const[ev,fn]of Object.entries(v))e.addEventListener(ev,fn);else if(k==="class")e.className=v;else if(v!==undefined&&v!==null)e.setAttribute(k,v)}
 for(const c of kids.flat())if(c!==null&&c!==undefined&&c!==false)e.append(c.nodeType?c:document.createTextNode(String(c)));return e}
async function api(method, path, body){const r=await fetch(path,{method,headers:{"Content-Type":"application/json",...(S.token?{Authorization:"Bearer "+S.token}:{})},body:body?JSON.stringify(body):undefined});
 let j={};try{j=await r.json()}catch(e){}if(!r.ok){const er=new Error(j.error||r.statusText);er.code=j.code;er.status=r.status;throw er}return j}
const pick = o => S.lang==="ar" ? (o.title_ar||o.name_ar||o.title_en||o.name_en) : (o.title_en||o.name_en||o.title_ar||o.name_ar);
const fmt = v => v===null||v===undefined ? "–" : (typeof v==="number"? v.toLocaleString("en-US",{maximumFractionDigits:2}) : (/^-?\d+(\.\d+)?$/.test(String(v)) ? Number(v).toLocaleString("en-US",{maximumFractionDigits:2}) : String(v)));
function setLang(l){S.lang=l;localStorage.lang=l;document.documentElement.lang=l;document.documentElement.dir=l==="ar"?"rtl":"ltr";render()}

function svgBars(data, key, label){ // simple bar chart, drill-down by click
 const w=360,hh=160,max=Math.max(1,...data.map(d=>Math.abs(Number(d[key])||0)));const ns="http://www.w3.org/2000/svg";const s=document.createElementNS(ns,"svg");s.setAttribute("viewBox",`0 0 ${w} ${hh+24}`);s.setAttribute("style","width:100%;max-width:440px;height:auto");
 data.forEach((d,i)=>{const v=Number(d[key])||0,bw=w/data.length-10,x=i*(w/data.length)+5,bh=Math.abs(v)/max*hh;const r=document.createElementNS(ns,"rect");r.setAttribute("x",x);r.setAttribute("y",hh-bh);r.setAttribute("width",bw);r.setAttribute("height",bh);r.setAttribute("fill",v<0?"#b00020":"#0B2545");
  const tt=document.createElementNS(ns,"title");tt.textContent=`${d.period}: ${fmt(v)}`;r.append(tt);s.append(r);const tx=document.createElementNS(ns,"text");tx.setAttribute("x",x+bw/2);tx.setAttribute("y",hh+14);tx.setAttribute("font-size","10");tx.setAttribute("text-anchor","middle");tx.textContent=d.period;s.append(tx)});
 return h("div",{class:"card"},h("b",{},label),s)}
function table(rows, cols){if(!rows||!rows.length)return h("p",{},t("none"));cols=cols||Object.keys(rows[0]).filter(k=>typeof rows[0][k]!=="object").slice(0,8);
 return h("table",{},h("tr",{},cols.map(c=>h("th",{},c))),rows.map(r=>h("tr",{},cols.map(c=>h("td",{class:/^-?[\d.,]+$/.test(String(r[c]))?"num":""},fmt(r[c]))))))}

async function loginView(root, msg){
 const e=h("input",{type:"email",id:"email",autocomplete:"username"}),p=h("input",{type:"password",id:"pw",autocomplete:"current-password"}),o=h("input",{id:"otp",inputmode:"numeric"}),er=h("div",{class:"err",id:"loginerr"},msg||"");
 const go=async()=>{try{const r=await api("POST","/api/auth/login",{email:e.value,password:p.value,otp:o.value});S.token=r.token;sessionStorage.token=r.token;S.user=r.user;await boot()}catch(x){er.textContent=x.code==="mfa_required"?t("otp"):x.message}};
 root.append(h("div",{class:"login card"},h("h1",{style:"color:#0B2545"},"FINEXIS"),h("label",{},t("email")),e,h("label",{},t("password")),p,h("label",{},t("otp")),o,er,h("button",{id:"loginbtn",on:{click:go}},t("login")),h("button",{class:"alt",style:"margin-inline-start:8px",on:{click:()=>setLang(S.lang==="ar"?"en":"ar")}},t("lang"))))}

async function boot(){try{S.user=await api("GET","/api/auth/me")}catch(e){S.token=null;delete sessionStorage.token}
 if(S.token&&S.user){if(S.user.role!=="client_user")S.clients=await api("GET","/api/clients");S.cat=await api("GET","/api/calc").catch(()=>[])}render()}

async function render(){const app=document.getElementById("app");app.replaceChildren();document.documentElement.dir=S.lang==="ar"?"rtl":"ltr";
 app.append(h("div",{class:"demo"},t("demo")));
 if(!S.token||!S.user){loginView(app);return}
 const main=h("main",{id:"main"});
 const navEl=h("nav",{},h("h1",{},"FINEXIS"),(S.user.role==="client_user"?[]:NAV).map(k=>h("a",{class:S.page===k?"on":"","data-nav":k,on:{click:()=>{S.page=k;render()}}},t(k))),
  h("a",{on:{click:()=>setLang(S.lang==="ar"?"en":"ar")}},t("lang")),h("a",{on:{click:async()=>{await api("POST","/api/auth/logout").catch(()=>{});S.token=null;S.user=null;delete sessionStorage.token;render()}}},t("logout")));
 app.append(h("div",{class:"shell"},navEl,main));
 try{ if(S.user.role==="client_user") await portalView(main); else await VIEWS[S.page](main)}catch(e){main.append(h("p",{class:"err"},e.message))}}

const clientSel=(onch)=>{const s=h("select",{id:"clientsel",on:{change:ev=>{S.cid=ev.target.value;onch&&onch()}}},h("option",{value:""},t("all")),S.clients.map(c=>h("option",{value:c.id,...(S.cid===c.id?{selected:""}:{})},pick(c))));return s};
const need=()=>{if(!S.cid&&S.clients.length)S.cid=S.clients[0].id};

const VIEWS={
 async dash(m){const q=new URLSearchParams();if(S.cid)q.set("client_id",S.cid);if(S.from)q.set("from",S.from);if(S.to)q.set("to",S.to);const d=await api("GET","/api/dashboard?"+q);
  const names={total_clients:S.lang==="ar"?"العملاء":"Clients",active_engagements:S.lang==="ar"?"تكليفات نشطة":"Active engagements",completed_engagements:S.lang==="ar"?"مكتملة":"Completed",pending_reviews:S.lang==="ar"?"مراجعات معلقة":"Pending reviews",advisory_projects:S.lang==="ar"?"مشاريع استشارية":"Advisory projects",reports_generated:S.lang==="ar"?"تقارير":"Reports",outstanding_requests:S.lang==="ar"?"طلبات معلقة":"Outstanding requests",high_risk_engagements:S.lang==="ar"?"عالية المخاطر":"High-risk engagements"};
  const drill={pending_reviews:"audit",reports_generated:"reports",total_clients:"clients",active_engagements:"clients",outstanding_requests:"documents"};
  m.append(h("div",{class:"bar"},h("h2",{},t("dash")),h("div",{},clientSel(render)," ",h("input",{type:"date",id:"dfrom",value:S.from,on:{change:e=>{S.from=e.target.value;render()}}}),h("input",{type:"date",id:"dto",value:S.to,on:{change:e=>{S.to=e.target.value;render()}}}))),
   h("div",{class:"kpis"},Object.entries(d.kpis).map(([k,v])=>h("div",{class:"kpi",on:{click:()=>{if(drill[k]){S.page=drill[k];render()}}}},h("b",{},fmt(v)),names[k]||k))));
  m.append(h("p",{class:"tag"},t("basis")+": "+d.data_basis));
  if(d.financial.length){m.append(svgBars(d.financial,"revenue",S.lang==="ar"?"الإيرادات":"Revenue"),svgBars(d.financial,"net_income",S.lang==="ar"?"صافي الدخل":"Net income"),svgBars(d.financial,"cash",S.lang==="ar"?"النقد":"Cash"))}
  m.append(h("h3",{},t("fin")),h("div",{class:"card"},table(d.financial)),h("h3",{},t("engs")),h("div",{class:"card"},table(d.engagements,["title","status","progress","due_date","risk_level"])),h("h3",{},t("outdocs")),h("div",{class:"card"},table(d.outstanding_documents)))},
 async clients(m){const eng=await api("GET","/api/engagements");m.append(h("h2",{},t("clients")),h("div",{class:"card"},table(S.clients,["name_en","name_ar","sector","country","currency"])),h("div",{class:"card"},table(eng,["title","type","status","progress","due_date","risk_level"])))},
 async documents(m){need();const ds=await api("GET","/api/datasets");const docs=await api("GET","/api/documents");
  const f=h("input",{type:"file",id:"tbfile",accept:".xlsx,.xls,.csv"});const out=h("pre",{id:"importout"},"");
  const up=h("button",{id:"importbtn",on:{click:async()=>{const file=f.files[0];if(!file)return;const buf=new Uint8Array(await file.arrayBuffer());let b="";buf.forEach(c=>b+=String.fromCharCode(c));
   try{const r=await api("POST","/api/datasets/import",{client_id:S.cid,filename:file.name,content_b64:btoa(b),period_label:"imported"});out.textContent=JSON.stringify({rows:r.rows,validation:r.validation},null,1);}catch(e){out.textContent=e.message}}}},t("upload"));
  m.append(h("div",{class:"bar"},h("h2",{},t("documents")),clientSel(render)),h("div",{class:"card"},f," ",up,out),h("h3",{},"Datasets"),h("div",{class:"card"},table(ds,["period_label","period_end","status","source_filename","rows"])),h("h3",{},t("documents")),h("div",{class:"card"},table(docs,["filename","classification","status","created_at"])))},
 async risk(m){await calcView(m,"risk",async()=>{const hm=await api("GET","/api/risks/heatmap"+(S.cid?"?client_id="+S.cid:""));const g=h("div",{class:"heat",id:"heatmap"});const sc=c=>c.likelihood*c.impact;g.append(...hm.cells.map(c=>h("div",{style:"background:"+(sc(c)>=15?"#b00020":sc(c)>=8?"#e08a00":"#2a8a4a"),title:"L"+c.likelihood+" x I"+c.impact+": "+c.risks.join(",")},c.count?c.risks.join(", "):sc(c))));return g})},
 async ai(m){need();const kinds=await api("GET","/api/ai/kinds");const sel=h("select",{id:"aikind"},kinds.map(k=>h("option",{value:k},k)));const out=h("div",{id:"aiout"});
  m.append(h("div",{class:"bar"},h("h2",{},t("ai")),clientSel(render)),h("div",{class:"card"},sel," ",h("button",{on:{click:async()=>{try{const r=await api("POST","/api/ai/analyze",{client_id:S.cid,kind:sel.value,lang:S.lang});out.replaceChildren(h("pre",{},JSON.stringify(r,null,1)))}catch(e){out.replaceChildren(h("p",{class:"err"},e.message))}}}},t("analyze")),h("p",{class:"tag"},S.lang==="ar"?"مساعد قائم على قواعد، لا يرحّل قيودا، ويعرض مصادره.":"Rule-based assistant. It cannot post entries and cites its sources."),out))},
 async reports(m){need();const kinds=await api("GET","/api/report-kinds");const dl=await api("GET","/api/deliverables"+(S.cid?"?client_id="+S.cid:""));
  const k=h("select",{id:"rkind"},kinds.map(x=>h("option",{value:x.kind},pick(x))));const lg=h("select",{id:"rlang"},h("option",{value:"ar"},"العربية"),h("option",{value:"en"},"English"));const out=h("div",{id:"rout"});
  const dlbtn=(d,f)=>h("button",{class:"alt",on:{click:async()=>{const r=await fetch(`/api/deliverables/${d.id}/file/${f}`,{headers:{Authorization:"Bearer "+S.token}});if(!r.ok){alert("not approved / not available");return}const u=URL.createObjectURL(await r.blob());const a=h("a",{href:u,download:`${d.kind}.${f}`});document.body.append(a);a.click();a.remove()}}},f.toUpperCase());
  m.append(h("div",{class:"bar"},h("h2",{},t("reports")),clientSel(render)),h("div",{class:"card"},k," ",lg," ",h("button",{id:"genbtn",on:{click:async()=>{try{await api("POST","/api/reports",{client_id:S.cid,kind:k.value,lang:lg.value,formats:["pdf","docx","xlsx"]});render()}catch(e){out.replaceChildren(h("p",{class:"err"},e.message))}}}},t("gen")),out),
   h("div",{class:"card"},h("table",{},h("tr",{},["kind","lang","status","files"].map(c=>h("th",{},c))),dl.map(d=>h("tr",{},h("td",{},d.kind),h("td",{},d.lang),h("td",{},d.status),h("td",{},["pdf","docx","xlsx"].map(f=>dlbtn(d,f)),d.status!=="approved"?h("button",{on:{click:async()=>{try{await api("POST",`/api/deliverables/${d.id}/approve`);render()}catch(e){alert(e.message)}}}},t("approve")):null))))))},
 async admin(m){const out=h("pre",{id:"adminout"});const u=await api("GET","/api/users").catch(()=>[]);const al=await api("GET","/api/auditlog").catch(()=>[]);
  m.append(h("h2",{},t("admin")),h("div",{class:"card"},table(u,["email","role","active","mfa_enabled"])),h("div",{class:"card"},h("button",{id:"verifybtn",on:{click:async()=>{out.textContent=JSON.stringify(await api("GET","/api/auditlog/verify"))}}},t("verify"))," ",h("button",{class:"alt",on:{click:async()=>{try{out.textContent=JSON.stringify(await api("POST","/api/backup"))}catch(e){out.textContent=e.message}}}},t("backup")),out),h("div",{class:"card"},table(Array.isArray(al)?al.slice(0,30):[],["ts","action","entity","entity_id"])))},
 async audit(m){await calcView(m,"audit",async()=>{need();const e=await api("GET","/api/workpapers").catch(()=>[]);return h("div",{class:"card"},h("h3",{},"Workpapers"),table(e,["kind","status","created_at"]))})}
};
for(const k of ["analysis","valuation","dd","feasibility","restructuring","cost","ifrs","tax"])VIEWS[k]=m=>calcView(m,k);

async function calcView(m, sec, extra){need();const keys=SECTION[sec]||[sec];const items=S.cat.filter(c=>keys.includes(c.section));
 const sel=h("select",{id:"calcsel"},items.map(c=>h("option",{value:c.key},pick(c))));const box=h("div",{id:"calcbox"});
 m.append(h("div",{class:"bar"},h("h2",{},t(sec)),clientSel(render)),h("div",{class:"card"},sel),box);
 if(extra)m.append(await extra());
 const load=async()=>{if(!sel.value)return;const sc=await api("GET","/api/calc/"+sel.value+"/schema");const inputs={};const form=h("div",{class:"form"});const out=h("div",{id:"calcout"});
  const ds=(await api("GET","/api/datasets").catch(()=>[])).filter(d=>d.client_id===S.cid&&d.status==="approved");
  for(const f of sc.fields){let el;const lab=S.lang==="ar"?f.label_ar:f.label_en;
   if(f.type==="select")el=h("select",{},(f.options||[]).map(o=>h("option",{value:o},o)));
   else if(f.type==="dataset"){el=h("select",{},h("option",{value:""},"–"),ds.map(d=>h("option",{value:d.id},d.period_label)))}
   else if(f.type==="dataset_multi"){el=h("select",{multiple:""},ds.map(d=>h("option",{value:d.id},d.period_label)))}
   else if(["table","list","json"].includes(f.type)){el=h("textarea",{rows:4})}
   else el=h("input",{type:f.type==="number"?"text":"text"});
   const set=()=>{inputs[f.key]=el.value};
   if(f.type==="dataset_multi"){el.addEventListener("change",()=>inputs[f.key]=[...el.selectedOptions].map(o=>o.value));inputs[f.key]=[]}
   else if(["table","list","json"].includes(f.type)){el.value=JSON.stringify(f.default);inputs[f.key]=f.default;el.addEventListener("change",()=>{try{inputs[f.key]=JSON.parse(el.value);el.style.borderColor=""}catch(e){el.style.borderColor="#b00020"}})}
   else{el.value=f.default===null||f.default===undefined?"":f.default;inputs[f.key]=el.value;el.addEventListener("input",set);el.addEventListener("change",set)}
   form.append(h("label",{},lab,el))}
  const result=r=>{out.replaceChildren(...[r.summary?h("pre",{},JSON.stringify(r.summary,null,1)):null,h("h3",{},t("formula")),h("pre",{},JSON.stringify(r.trace||r,null,1)),(r.warnings||[]).length?h("p",{class:"err"},r.warnings.join(" | ")):null])};
  box.replaceChildren(h("div",{class:"card"},form,h("button",{id:"runbtn",on:{click:async()=>{try{result(await api("POST","/api/calc/"+sel.value,{inputs}))}catch(e){out.replaceChildren(h("p",{class:"err"},e.message))}}}},t("run"))," ",
   h("button",{class:"alt",on:{click:async()=>{try{const r=await api("POST","/api/models",{client_id:S.cid,kind:sel.value,inputs,name:sel.value});out.replaceChildren(h("p",{class:"ok"},"saved "+r.id))}catch(e){out.replaceChildren(h("p",{class:"err"},e.message))}}}},t("save")),out))};
  sel.addEventListener("change",load);await load()}

async function portalView(m){const p=await api("GET","/api/portal/summary");m.append(h("h2",{},t("portal")+": "+pick(p.client)),h("div",{class:"card"},table(p.engagements,["title","status","progress","due_date"])),h("h3",{},t("outdocs")),h("div",{class:"card"},table(p.requests,["title","status","due_date"])),h("h3",{},t("reports")),h("div",{class:"card"},table(p.deliverables,["kind","lang","status"])))}
if(S.token)boot();else render();
