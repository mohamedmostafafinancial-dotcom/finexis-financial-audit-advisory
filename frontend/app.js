"use strict";
const PORTAL = document.getElementById("app").dataset.mode === "portal";
const S = {lang: localStorage.lang || "ar", token: sessionStorage.token || null, user: null, page: "dash", clients: [], cid: "", eid: "", from: "", to: "", cat: []};
const L = {
 ar: {dash:"لوحة التحكم",clients:"العملاء",engagements:"التكليفات",audit:"إدارة المراجعة",wpapers:"أوراق العمل",evidence:"الأدلة",tb:"ميزان المراجعة",sampling:"العينات",findings:"النتائج والملاحظات",analysis:"التحليل المالي",dd:"العناية الواجبة",valuation:"التقييم",feasibility:"دراسات الجدوى",restructuring:"إعادة الهيكلة",costeng:"هندسة التكاليف",fpa:"التخطيط والتحليل",ifrs:"المعايير الدولية",tax:"الضرائب والزكاة",reports:"التقارير",portal:"بوابة العميل",admin:"الإدارة",
  demo:"DEMONSTRATION DATA – FICTIONAL",email:"البريد",password:"كلمة المرور",otp:"رمز التحقق (إن وُجد)",login:"دخول",logout:"خروج",run:"تشغيل",save:"حفظ النموذج",all:"كل العملاء",from:"من",to:"إلى",
  basis:"الأساس",gen:"إنشاء التقرير",lang:"English",client:"العميل",upload:"رفع ورقة ميزان المراجعة",none:"لا توجد بيانات",formula:"المعادلة والمدخلات",verify:"التحقق من سلسلة التدقيق",backup:"نسخة احتياطية",
  kind:"النوع",status:"الحالة",title:"العنوان",analyze:"تحليل",approve:"اعتماد",progress:"التقدم",due:"الاستحقاق",outdocs:"مستندات مطلوبة",fin:"المؤشرات المالية",engs:"التكليفات",download:"تحميل",
  new:"جديد",create:"إنشاء",workflow:"سير المراجعة",stage:"المرحلة",start:"بدء",submit:"تقديم",return:"إرجاع",evi:"مرفقات",savenote:"يُحفظ تلقائيا",send:"إرسال",message:"رسالة",preview:"معاينة",accept:"قبول",reject:"رفض",replay:"إعادة تشغيل",evaluate:"تقييم",import:"استيراد",mapping:"ربط الأعمدة (JSON)",statements:"القوائم المالية",archive:"أرشفة",restore:"استعادة",open:"فتح",
  prev:"السابق",next:"التالي",page:"صفحة",of:"من",perpage:"لكل صفحة",search:"بحث",loading:"جارٍ التحميل…",total:"الإجمالي",reopen:"إعادة فتح",escalate:"تصعيد",cancel:"إلغاء",complete:"إكمال",reassign:"إعادة تعيين",forgot:"نسيت كلمة المرور؟",resetpw:"إعادة تعيين كلمة المرور",resetsent:"إن كان البريد مسجلًا فستصلك رسالة استعادة",newpw:"كلمة مرور جديدة",confirm:"تأكيد",reason:"السبب",reviewer:"المراجع",assignee:"المسؤول",history:"السجل",comments:"الملاحظات",lock:"قفل نهائي",unlock:"فك القفل",duedate:"تاريخ الاستحقاق",runesc:"تشغيل التصعيد"},
 en: {dash:"Dashboard",clients:"Clients",engagements:"Engagements",audit:"Audit Management",wpapers:"Working Papers",evidence:"Evidence",tb:"Trial Balance",sampling:"Sampling",findings:"Findings",analysis:"Financial Analysis",dd:"Due Diligence",valuation:"Valuation",feasibility:"Feasibility",restructuring:"Restructuring",costeng:"Cost Engineering",fpa:"FP&A",ifrs:"IFRS",tax:"Tax & Zakat",reports:"Reports",portal:"Client portal",admin:"Administration",
  demo:"DEMONSTRATION DATA – FICTIONAL",email:"Email",password:"Password",otp:"One-time code (if enabled)",login:"Sign in",logout:"Sign out",run:"Run",save:"Save model",all:"All clients",from:"From",to:"To",
  basis:"Basis",gen:"Generate report",lang:"العربية",client:"Client",upload:"Upload trial balance",none:"No data",formula:"Formula and inputs",verify:"Verify audit chain",backup:"Backup",
  kind:"Type",status:"Status",title:"Title",analyze:"Analyze",approve:"Approve",progress:"Progress",due:"Due",outdocs:"Outstanding documents",fin:"Financial indicators",engs:"Engagements",download:"Download",
  new:"New",create:"Create",workflow:"Audit workflow",stage:"Stage",start:"Start",submit:"Submit",return:"Return",evi:"Attachments",savenote:"autosaves",send:"Send",message:"Message",preview:"Preview",accept:"Accept",reject:"Reject",replay:"Replay",evaluate:"Evaluate",import:"Import",mapping:"Column mapping (JSON)",statements:"Financial statements",archive:"Archive",restore:"Restore",open:"Open",
  prev:"Previous",next:"Next",page:"Page",of:"of",perpage:"per page",search:"Search",loading:"Loading…",total:"Total",reopen:"Reopen",escalate:"Escalate",cancel:"Cancel",complete:"Mark completed",reassign:"Reassign",forgot:"Forgot password?",resetpw:"Reset password",resetsent:"If this email is registered, a reset message was sent",newpw:"New password",confirm:"Confirm",reason:"Reason",reviewer:"Reviewer",assignee:"Assignee",history:"History",comments:"Comments",lock:"Final lock",unlock:"Unlock",duedate:"Due date",runesc:"Run escalations"}};
const t = k => (L[S.lang][k] || k);
const NAV = ["dash","clients","engagements","audit","wpapers","evidence","tb","sampling","findings","analysis","dd","valuation","feasibility","restructuring","costeng","fpa","ifrs","tax","reports","portal","admin"];
const SECTION = {analysis:["analysis"],valuation:["valuation"],dd:["dd"],feasibility:["feasibility"],restructuring:["restructuring"],costeng:["cost"],fpa:["fpa"],ifrs:["ifrs"],tax:["tax"],audit:["audit"]};
function h(tag, attrs, ...kids){const e=document.createElement(tag);for(const[k,v]of Object.entries(attrs||{})){if(k==="on")for(const[ev,fn]of Object.entries(v))e.addEventListener(ev,fn);else if(k==="class")e.className=v;else if(v!==undefined&&v!==null)e.setAttribute(k,v)}
 for(const c of kids.flat())if(c!==null&&c!==undefined&&c!==false)e.append(c.nodeType?c:document.createTextNode(String(c)));return e}
async function api(method, path, body){const r=await fetch(path,{method,headers:{"Content-Type":"application/json",...(S.token?{Authorization:"Bearer "+S.token}:{})},body:body?JSON.stringify(body):undefined});
 let j={};try{j=await r.json()}catch(e){}if(!r.ok){const er=new Error(j.error||r.statusText);er.code=j.code;er.status=r.status;throw er}return j}
const pick = o => S.lang==="ar" ? (o.title_ar||o.name_ar||o.title_en||o.name_en||o.key||o) : (o.title_en||o.name_en||o.title_ar||o.name_ar||o.key||o);
const fmt = v => v===null||v===undefined ? "–" : (typeof v==="number"? v.toLocaleString("en-US",{maximumFractionDigits:2}) : (/^-?\d+(\.\d+)?$/.test(String(v)) ? Number(v).toLocaleString("en-US",{maximumFractionDigits:2}) : String(v)));
function setLang(l){S.lang=l;localStorage.lang=l;document.documentElement.lang=l;document.documentElement.dir=l==="ar"?"rtl":"ltr";render()}

function svgBars(data, key, label){const w=360,hh=160,max=Math.max(1,...data.map(d=>Math.abs(Number(d[key])||0)));const ns="http://www.w3.org/2000/svg";const s=document.createElementNS(ns,"svg");s.setAttribute("viewBox",`0 0 ${w} ${hh+24}`);s.setAttribute("style","width:100%;max-width:440px;height:auto");
 data.forEach((d,i)=>{const v=Number(d[key])||0,bw=w/data.length-10,x=i*(w/data.length)+5,bh=Math.abs(v)/max*hh;const r=document.createElementNS(ns,"rect");r.setAttribute("x",x);r.setAttribute("y",hh-bh);r.setAttribute("width",bw);r.setAttribute("height",bh);r.setAttribute("fill",v<0?"#b00020":"#0B2545");
  const tt=document.createElementNS(ns,"title");tt.textContent=`${d.period}: ${fmt(v)}`;r.append(tt);s.append(r);const tx=document.createElementNS(ns,"text");tx.setAttribute("x",x+bw/2);tx.setAttribute("y",hh+14);tx.setAttribute("font-size","10");tx.setAttribute("text-anchor","middle");tx.textContent=d.period;s.append(tx)});
 return h("div",{class:"card"},h("b",{},label),s)}
function table(rows, cols){if(!rows||!rows.length)return h("p",{},t("none"));cols=cols||Object.keys(rows[0]).filter(k=>typeof rows[0][k]!=="object").slice(0,8);
 return h("table",{},h("tr",{},cols.map(c=>h("th",{},c))),rows.map(r=>h("tr",{},cols.map(c=>h("td",{class:/^-?[\d.,]+$/.test(String(r[c]))?"num":""},fmt(r[c]))))))}
const errBox=()=>h("p",{class:"err"});
const actBtn=(label,fn)=>h("button",{class:"alt",on:{click:async ev=>{const b=ev.target;b.disabled=true;try{await fn()}catch(e){alert(e.message)}b.disabled=false;render()}}},label);
const engName=async()=>{const es=await api("GET","/api/engagements");return es};

async function loginView(root, msg){
 const e=h("input",{type:"email",id:"email",autocomplete:"username"}),p=h("input",{type:"password",id:"pw",autocomplete:"current-password"}),o=h("input",{id:"otp",inputmode:"numeric"}),er=h("div",{class:"err",id:"loginerr"},msg||"");
 const go=async()=>{try{const r=await api("POST","/api/auth/login",{email:e.value,password:p.value,otp:o.value});S.token=r.token;sessionStorage.token=r.token;S.user=r.user;await boot()}catch(x){er.textContent=x.code==="mfa_required"?t("otp"):x.message}};
 const fp=h("a",{id:"forgotlink",style:"cursor:pointer;margin-inline-start:8px",on:{click:async()=>{try{const r=await api("POST","/api/auth/password/forgot",{email:e.value});er.textContent=t("resetsent")}catch(x){er.textContent=x.message}}}},t("forgot"));
 root.append(h("div",{class:"login card"},h("h1",{style:"color:#0B2545"},"FINEXIS"),h("label",{},t("email")),e,h("label",{},t("password")),p,h("label",{},t("otp")),o,er,h("button",{id:"loginbtn",on:{click:go}},t("login")),fp,h("button",{class:"alt",style:"margin-inline-start:8px",on:{click:()=>setLang(S.lang==="ar"?"en":"ar")}},t("lang"))))}
async function resetView(root,token){
 const p1=h("input",{type:"password",id:"pw1",autocomplete:"new-password"}),p2=h("input",{type:"password",id:"pw2",autocomplete:"new-password"}),er=h("div",{class:"err",id:"reseterr"});
 const go=async()=>{try{if(p1.value!==p2.value)throw new Error(t("confirm"));const r=await api("POST","/api/auth/password/reset",{token,new_password:p1.value});er.textContent="OK";location.hash="";render()}catch(x){er.textContent=x.message}};
 root.append(h("div",{class:"login card"},h("h1",{style:"color:#0B2545"},"FINEXIS"),h("h3",{},t("resetpw")),h("label",{},t("newpw")),p1,h("label",{},t("confirm")),p2,er,h("button",{id:"resetbtn",on:{click:go}},t("resetpw"))))}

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

const clientSel=(onch)=>{const s=h("select",{id:"clientsel",on:{change:ev=>{S.cid=ev.target.value;S.eid="";onch&&onch()}}},h("option",{value:""},t("all")),S.clients.map(c=>h("option",{value:c.id,...(S.cid===c.id?{selected:""}:{})},pick(c))));return s};
const engSel=es=>h("select",{id:"engsel",on:{change:e=>{S.eid=e.target.value;render()}}},h("option",{value:""},"–"),es.map(e=>h("option",{value:e.id,...(S.eid===e.id?{selected:""}:{})},(e.number?e.number+" ":"")+(e.title||e.service_category||""))));
const need=()=>{if(!S.cid&&S.clients.length)S.cid=S.clients[0].id};

function field(label, el){return h("label",{},label,el)}
function formCard(title, fields, btnLabel, ongo){const btn=h("button",{on:{click:async()=>{try{await ongo()}catch(e){alert(e.message)}}}},btnLabel);return h("div",{class:"card"},h("h3",{},title),h("div",{class:"form"},fields),btn)}

function pagedTable(path, cols, opts){
 opts=opts||{};const st={page:1,size:25,q:"",sort:"",order:"asc"};const box=h("div",{class:"card"});
 const body=h("div",{},h("p",{class:"tag"},t("loading")));
 const q=h("input",{placeholder:t("search"),style:"max-width:220px",value:st.q});
 const size=h("select",{},[10,25,50,100].map(n=>h("option",{value:n,...(n===st.size?{selected:""}:{})},n+" "+t("perpage"))));
 const nav=h("span",{});
 const load=async()=>{body.replaceChildren(h("p",{class:"tag"},t("loading")));
  const u=new URLSearchParams({page:st.page,page_size:st.size});if(st.q)u.set("q",st.q);if(st.sort){u.set("sort_by",st.sort);u.set("order",st.order)}
  try{const r=await api("GET",path+(path.includes("?")?"&":"?")+u);
   st.page=r.page;
   nav.replaceChildren(h("button",{class:"alt",disabled:r.has_prev?null:"",on:{click:()=>{st.page--;load()}}},t("prev"))," ",
    h("b",{},t("page")+" "+r.page+" "+t("of")+" "+(r.total_pages||0)+" ("+t("total")+": "+r.total_records+")")," ",
    h("button",{class:"alt",disabled:r.has_next?null:"",on:{click:()=>{st.page++;load()}}},t("next")));
   const rows=r.items;
   const tbl=rows&&rows.length?h("table",{},h("tr",{},cols.map(c=>h("th",c.sort?{style:"cursor:pointer",on:{click:()=>{st.sort=c.sort;st.order=st.order==="asc"?"desc":"asc";load()}}}:null,c.label||c.key))),rows.map(rw=>h("tr",{},cols.map(c=>h("td",{class:/^-?[\d.,]+$/.test(String(rw[c.key]))?"num":""},c.render?c.render(rw):fmt(rw[c.key])))))):h("p",{},t("none"));
   body.replaceChildren(tbl)}catch(e){body.replaceChildren(h("p",{class:"tag"},"\u26a0 "+e.message))}};
 let deb=null;q.addEventListener("input",()=>{clearTimeout(deb);deb=setTimeout(()=>{st.q=q.value;st.page=1;load()},400)});
 size.addEventListener("change",()=>{st.size=+size.value;st.page=1;load()});
 box.append(h("div",{class:"bar"},q,size,nav),body);load();
 return box}

const VIEWS={
 async dash(m){const q=new URLSearchParams();if(S.cid)q.set("client_id",S.cid);if(S.from)q.set("from",S.from);if(S.to)q.set("to",S.to);
  const d=await api("GET","/api/dashboard?"+q);const pd=await api("GET","/api/practice/dashboard").catch(()=>null);
  m.append(h("div",{class:"bar"},h("h2",{},t("dash")),h("div",{},clientSel(render)," ",h("input",{type:"date",id:"dfrom",value:S.from,on:{change:e=>{S.from=e.target.value;render()}}}),h("input",{type:"date",id:"dto",value:S.to,on:{change:e=>{S.to=e.target.value;render()}}}))));
  if(pd){const names={active_clients:S.lang==="ar"?"عملاء نشطون":"Active clients",active_engagements:S.lang==="ar"?"تكليفات نشطة":"Active engagements",pending_reviews:S.lang==="ar"?"مراجعات معلقة":"Pending reviews",overdue_tasks:S.lang==="ar"?"مهام متأخرة":"Overdue tasks",open_findings:S.lang==="ar"?"نتائج مفتوحة":"Open findings",engagement_revenue_active:S.lang==="ar"?"إيراد نشط":"Active revenue",team_workload:S.lang==="ar"?"أعباء الفريق":"Team workload",completion_rate:S.lang==="ar"?"نسبة الإنجاز %":"Completion %",high_risk_engagements:S.lang==="ar"?"عالية المخاطر":"High-risk"};
   const drill={active_clients:"clients",active_engagements:"engagements",pending_reviews:"wpapers",open_findings:"findings",overdue_tasks:"audit",high_risk_engagements:"engagements"};
   m.append(h("div",{class:"kpis",id:"pkpis"},["active_clients","active_engagements","pending_reviews","overdue_tasks","open_findings","engagement_revenue_active","completion_rate","high_risk_engagements","team_workload"].map(k=>k==="team_workload"?
    h("div",{class:"kpi"},h("b",{},(pd.team_workload||[]).length),names[k],h("small",{},(pd.team_workload||[]).slice(0,3).map(w=>w.user+": "+w.open_items).join("، "))):
    h("div",{class:"kpi",on:{click:()=>{if(drill[k]){S.page=drill[k];render()}}}},h("b",{},fmt(pd[k])),names[k]))));}
  m.append(h("p",{class:"tag"},t("basis")+": "+d.data_basis));
  if(d.financial.length){m.append(svgBars(d.financial,"revenue",S.lang==="ar"?"الإيرادات":"Revenue"),svgBars(d.financial,"net_income",S.lang==="ar"?"صافي الدخل":"Net income"),svgBars(d.financial,"cash",S.lang==="ar"?"النقد":"Cash"))}
  m.append(h("h3",{},t("fin")),h("div",{class:"card"},table(d.financial)),h("h3",{},t("engs")),h("div",{class:"card"},table(d.engagements,["title","status","progress","due_date","risk_level"])),h("h3",{},t("outdocs")),h("div",{class:"card"},table(d.outstanding_documents)))},

 async clients(m){m.append(h("div",{class:"bar"},h("h2",{},t("clients"))));
  m.append(formCard(t("new"),[
   field(S.lang==="ar"?"الاسم (إنجليزي)":"Name (EN)",h("input",{id:"cname"})),
   field(S.lang==="ar"?"الاسم (عربي)":"Name (AR)",h("input",{id:"cnamear"})),
   field(S.lang==="ar"?"الدولة":"Country",h("input",{id:"ccountry",value:"Saudi Arabia"})),
   field(S.lang==="ar"?"العملة":"Currency",h("input",{id:"ccur",value:"SAR"})),
   field(S.lang==="ar"?"القطاع":"Sector",h("input",{id:"csector"}))],t("create"),
   async()=>{await api("POST","/api/clients",{name_en:document.getElementById("cname").value,name_ar:document.getElementById("cnamear").value,country:document.getElementById("ccountry").value,currency:document.getElementById("ccur").value,sector:document.getElementById("csector").value});S.clients=await api("GET","/api/clients");render()}));
  m.append(pagedTable("/api/clients",[{key:"client_code",sort:"client_code"},{key:"name_en",sort:"name_en"},{key:"name_ar"},{key:"industry",sort:"industry"},{key:"country",sort:"country"},{key:"city",sort:"city"},{key:"currency"},{key:"risk_rating",sort:"risk_rating"}]));
  m.append(h("div",{class:"card"},S.clients.map(c=>h("button",{class:"alt",style:"margin:2px",on:{click:async()=>{try{await api("POST",`/api/clients/${c.id}/${c.archived?"restore":"archive"}`);S.clients=await api("GET","/api/clients");render()}catch(e){alert(e.message)}}}},(c.archived?t("restore"):t("archive"))+": "+pick(c)))))},

 async engagements(m){const es=await api("GET","/api/engagements");const cats=await api("GET","/api/service-categories").catch(()=>[]);
  m.append(h("div",{class:"bar"},h("h2",{},t("engagements")),clientSel(render)));
  need();
  m.append(formCard(t("new"),[
   field(t("client"),clientSel(render)),
   field(S.lang==="ar"?"الفئة":"Category",h("select",{id:"ecat"},(cats||[]).map(c=>h("option",{value:c.key||c},pick(c))))),
   field(S.lang==="ar"?"المخاطر":"Risk",h("select",{id:"erisk"},["low","medium","high"].map(r=>h("option",{value:r},r)))),
   field(S.lang==="ar"?"البداية":"Start",h("input",{id:"estart",type:"date",value:"2026-01-01"})),
   field(S.lang==="ar"?"النهاية":"End",h("input",{id:"eend",type:"date",value:"2026-12-31"})),
   field(S.lang==="ar"?"قيمة العقد":"Contract value",h("input",{id:"evalue"})),
   field(S.lang==="ar"?"الأهمية":"Materiality",h("input",{id:"emat"}))],t("create"),
   async()=>{const r=await api("POST","/api/engagements",{client_id:S.cid,service_category:document.getElementById("ecat").value,risk_level:document.getElementById("erisk").value,start_date:document.getElementById("estart").value,end_date:document.getElementById("eend").value,contract_value:document.getElementById("evalue").value||"0",materiality:document.getElementById("emat").value||"0"});S.eid=r.id;render()}));
  m.append(pagedTable("/api/engagements",[{key:"number",sort:"number"},{key:"title",sort:"title"},{key:"service_category"},{key:"status",sort:"status"},{key:"progress"},{key:"risk_level",sort:"risk_level"},{key:"start_date"},{key:"due_date",sort:"due_date"}]));
  m.append(h("div",{class:"card"},h("h3",{},t("workflow")),engSel(es)," ",actBtn(S.lang==="ar"?"تهيئة المراحل الـ20":"Init 20 stages",async()=>{if(!S.eid)return;await api("POST",`/api/engagements/${S.eid}/stages/init`)}),
   S.eid?await workflowView(S.eid):null))},

 async audit(m){const es=await api("GET","/api/engagements");const ap=await api("GET","/api/approvals").catch(()=>[]);
  m.append(h("div",{class:"bar"},h("h2",{},t("audit")),engSel(es)));
  if(S.eid)m.append(h("div",{class:"card"},await workflowView(S.eid)));
  m.append(h("div",{class:"card"},h("h3",{},S.lang==="ar"?"الاعتمادات":"Approvals"),table(ap,["entity_type","action","user","level","reason","created_at"])));
  const hm=await api("GET","/api/risks/heatmap"+(S.cid?"?client_id="+S.cid:"")).catch(()=>null);
  if(hm){const g=h("div",{class:"heat",id:"heatmap"});const sc=c=>c.likelihood*c.impact;g.append(...hm.cells.map(c=>h("div",{style:"background:"+(sc(c)>=15?"#b00020":sc(c)>=8?"#e08a00":"#2a8a4a"),title:"L"+c.likelihood+" x I"+c.impact+": "+c.risks.join(",")},c.count?c.risks.join(", "):sc(c))));m.append(h("div",{class:"card"},h("h3",{},S.lang==="ar"?"خريطة المخاطر":"Risk heatmap"),g))}
  await calcView(m,"audit")},

 async wpapers(m){const es=await api("GET","/api/engagements");const cats=await api("GET","/api/working-paper-categories").catch(()=>[]);
  m.append(h("div",{class:"bar"},h("h2",{},t("wpapers")),engSel(es)));
  const wps=S.eid?await api("GET","/api/working-papers?engagement_id="+S.eid):await api("GET","/api/working-papers");
  m.append(formCard(t("new"),[field(S.lang==="ar"?"المرجع":"Ref",h("select",{id:"wref"},"ABCDEFGHIJKLMNOP".split("").map(l=>h("option",{value:l},l)))),field(t("title"),h("input",{id:"wtitle"}))],t("create"),
   async()=>{if(!S.eid)throw new Error("choose an engagement");await api("POST","/api/working-papers",{engagement_id:S.eid,ref_letter:document.getElementById("wref").value,title:document.getElementById("wtitle").value});render()}));
  m.append(pagedTable("/api/working-papers"+(S.eid?"?engagement_id="+S.eid:""),[{key:"number",sort:"number"},{key:"title",sort:"title"},{key:"status",sort:"status"},{key:"version"},{key:"preparer"},{key:"reviewer"}]));
  m.append(h("div",{class:"card"},wps.map(w=>h("button",{class:"alt",style:"margin:2px",on:{click:async()=>{const full=await api("GET","/api/working-papers/"+w.id);wpEditor(m,full)}}},t("open")+" "+w.number))))},

 async evidence(m){need();const docs=await api("GET","/api/documents");
  m.append(h("div",{class:"bar"},h("h2",{},t("evidence")),clientSel(render)));
  const f=h("input",{type:"file",id:"evfile"});const out=h("pre",{},"");
  m.append(h("div",{class:"card"},f," ",h("button",{id:"evup",on:{click:async()=>{const file=f.files[0];if(!file)return;const buf=new Uint8Array(await file.arrayBuffer());let b="";buf.forEach(c=>b+=String.fromCharCode(c));
   try{const r=await api("POST","/api/documents",{client_id:S.cid,filename:file.name,content_b64:btoa(b)});out.textContent=JSON.stringify({id:r.id,classification:r.classification},null,1);render()}catch(e){out.textContent=e.message}}}},t("upload")),out));
  m.append(pagedTable("/api/documents",[{key:"filename",sort:"filename"},{key:"doc_class",sort:"doc_class"},{key:"review_status",sort:"review_status"},{key:"version"},{key:"size",sort:"size"},{key:"created_at",sort:"created_at"}]));
  const pv=h("div",{class:"card",id:"evpreview"});
  m.append(h("div",{class:"card"},docs.map(d=>h("span",{style:"display:inline-block;margin:3px"},h("button",{class:"alt",on:{click:async()=>{try{const p=await api("GET",`/api/documents/${d.id}/preview`);pv.replaceChildren(h("h3",{},d.filename),h("pre",{},p.text||JSON.stringify(p,null,1)))}catch(e){pv.replaceChildren(h("p",{class:"err"},e.message))}}}},t("preview")+" "+d.filename),
   actBtn(t("accept"),()=>api("POST",`/api/documents/${d.id}/review`,{decision:"accepted"})),actBtn(t("reject"),()=>api("POST",`/api/documents/${d.id}/review`,{decision:"rejected",reason:"rejected in review"}))))),pv)},

 async tb(m){need();const ds=await api("GET","/api/datasets");
  m.append(h("div",{class:"bar"},h("h2",{},t("tb")),clientSel(render)));
  const f=h("input",{type:"file",id:"tbfile",accept:".xlsx,.xls,.csv"});const map=h("textarea",{id:"tbmap",rows:2,placeholder:'{"account":"A","description":"B","debit":"C","credit":"D"}'});const out=h("pre",{id:"importout"},"");
  m.append(h("div",{class:"card"},h("h3",{},t("import")),f," ",h("label",{},t("mapping"),map)," ",
   h("button",{id:"prevbtn",on:{click:async()=>{const file=f.files[0];if(!file)return;const buf=new Uint8Array(await file.arrayBuffer());let b="";buf.forEach(c=>b+=String.fromCharCode(c));try{out.textContent=JSON.stringify(await api("POST","/api/datasets/preview",{filename:file.name,content_b64:btoa(b)}),null,1)}catch(e){out.textContent=e.message}}}},t("preview"))," ",
   h("button",{id:"importbtn",on:{click:async()=>{const file=f.files[0];if(!file)return;const buf=new Uint8Array(await file.arrayBuffer());let b="";buf.forEach(c=>b+=String.fromCharCode(c));
    const body={client_id:S.cid,filename:file.name,content_b64:btoa(b),period_label:"imported"};if(map.value.trim())body.column_map=JSON.parse(map.value);
    try{const r=await api("POST","/api/datasets/import",body);out.textContent=JSON.stringify({rows:r.rows,validation:r.validation},null,1)}catch(e){out.textContent=e.message}}}},t("import")),out));
  m.append(h("h3",{},"Datasets"),pagedTable("/api/datasets"+(S.cid?"?client_id="+S.cid:""),[{key:"period_label",sort:"period_label"},{key:"period_end",sort:"period_end"},{key:"status",sort:"status"},{key:"kind"},{key:"created_at",sort:"created_at"}]));
  const st=h("div",{class:"card",id:"stmtout"});const sel=h("select",{id:"dssel"},ds.map(d=>h("option",{value:d.id},d.period_label)));
  m.append(h("div",{class:"card"},h("h3",{},t("statements")),sel," ",h("button",{id:"stmtbtn",on:{click:async()=>{try{const r=await api("GET","/api/statements?dataset_id="+sel.value);st.replaceChildren(h("pre",{},JSON.stringify(r,null,1)))}catch(e){st.replaceChildren(h("p",{class:"err"},e.message))}}}},t("run")),st))},

 async sampling(m){const es=await api("GET","/api/engagements");const runs=await api("GET","/api/sampling").catch(()=>[]);
  m.append(h("div",{class:"bar"},h("h2",{},t("sampling")),engSel(es)));
  const meth=h("select",{id:"smeth"},["random","systematic","stratified","mus","risk_based"].map(x=>h("option",{value:x},x)));
  const pop=h("textarea",{id:"spop",rows:3,placeholder:"id,amount\n1,1500\n2,2200"});
  const out=h("pre",{id:"sout"},"");
  m.append(formCard(t("new"),[field(S.lang==="ar"?"الطريقة":"Method",meth),field(S.lang==="ar"?"حد الخطأ المقبول":"Tolerable misstatement",h("input",{id:"stol",value:"10000"})),field(S.lang==="ar"?"البذرة":"Seed",h("input",{id:"sseed",value:"42"})),field(S.lang==="ar"?"المجتمع (CSV)":"Population CSV",pop)],t("run"),
   async()=>{if(!S.eid)throw new Error("choose an engagement");const r=await api("POST","/api/sampling",{engagement_id:S.eid,method:meth.value,tolerable_misstatement:document.getElementById("stol").value,seed:document.getElementById("sseed").value,population_csv:pop.value});out.textContent=JSON.stringify({id:r.id,selected_count:r.result.selected_count,population_hash:r.population_hash},null,1);render()}));
  m.append(out,pagedTable("/api/sampling"+(S.eid?"?engagement_id="+S.eid:""),[{key:"name",sort:"name"},{key:"method",sort:"method"},{key:"seed"},{key:"selected_count"},{key:"created_at",sort:"created_at"}]));
  m.append(h("div",{class:"card"},runs.map(r=>h("span",{style:"display:inline-block;margin:3px"},actBtn(t("replay")+" "+r.name,async()=>{const x=await api("POST",`/api/sampling/${r.id}/replay`);alert("identical: "+x.identical)}),actBtn(t("evaluate")+" "+r.name,()=>api("POST",`/api/sampling/${r.id}/evaluate`,{exceptions:[]}))))))},

 async findings(m){const fs=await api("GET","/api/findings").catch(()=>[]);const es=await api("GET","/api/engagements");
  const ajes=S.eid?await api("GET","/api/adjusting-entries?engagement_id="+S.eid).catch(()=>[]):await api("GET","/api/adjusting-entries").catch(()=>[]);
  m.append(h("div",{class:"bar"},h("h2",{},t("findings")),engSel(es)));
  m.append(pagedTable("/api/findings"+(S.eid?"?engagement_id="+S.eid:""),[{key:"ref",sort:"ref"},{key:"title",sort:"title"},{key:"severity"},{key:"status",sort:"status"},{key:"account",sort:"account"}]));
  const fbtns=fs.map(f=>h("span",{style:"display:inline-block;margin:3px"},
   ["responded","resolved","closed","accepted_risk"].map(st=>actBtn(f.title+": "+st,()=>api("POST",`/api/findings/${f.id}/status`,{status:st})))));
  m.append(h("div",{class:"card"},fbtns));
  const ajeForm=formCard(t("new"),[field(S.lang==="ar"?"مدين":"Debit account",h("input",{id:"ajd"})),field(S.lang==="ar"?"دائن":"Credit account",h("input",{id:"ajc"})),field(S.lang==="ar"?"المبلغ":"Amount",h("input",{id:"aja"})),field(S.lang==="ar"?"الوصف":"Description",h("input",{id:"ajdesc"}))],t("create"),
   async()=>{if(!S.eid)throw new Error("choose an engagement");await api("POST","/api/adjusting-entries",{engagement_id:S.eid,debit_account:document.getElementById("ajd").value,credit_account:document.getElementById("ajc").value,amount:document.getElementById("aja").value,description:document.getElementById("ajdesc").value});render()});
  const abtns=ajes.map(a=>h("span",{style:"display:inline-block;margin:3px"},
   ["submit","approve","reject","post"].map(ac=>actBtn(a.number+": "+ac,()=>api("POST",`/api/adjusting-entries/${a.id}/action`,{action:ac,reason:"reviewed"})))));
  m.append(h("h3",{},S.lang==="ar"?"القيود التسويية":"Adjusting entries"),ajeForm,
   pagedTable("/api/adjusting-entries"+(S.eid?"?engagement_id="+S.eid:""),[{key:"ref",sort:"ref"},{key:"debit_account",sort:"debit_account"},{key:"credit_account"},{key:"amount",sort:"amount"},{key:"status",sort:"status"},{key:"classification"},{key:"posting_status"}]),
   h("div",{class:"card"},abtns));
  const ms=S.eid?await api("GET",`/api/engagements/${S.eid}/misstatements`).catch(()=>null):null;
  if(ms)m.append(h("div",{class:"card"},h("h3",{},S.lang==="ar"?"جدول الأخطاء":"Misstatement schedule"),h("pre",{},JSON.stringify(ms,null,1))))},
 async reports(m){need();const kinds=await api("GET","/api/report-kinds");const dl=await api("GET","/api/deliverables"+(S.cid?"?client_id="+S.cid:""));
  const k=h("select",{id:"rkind"},kinds.map(x=>h("option",{value:x.kind},pick(x))));const lg=h("select",{id:"rlang"},h("option",{value:"ar"},"العربية"),h("option",{value:"en"},"English"));const out=h("div",{id:"rout"});
  const dlbtn=(d,f)=>h("button",{class:"alt",on:{click:async()=>{const r=await fetch(`/api/deliverables/${d.id}/file/${f}`,{headers:{Authorization:"Bearer "+S.token}});if(!r.ok){alert("not approved / not available");return}const u=URL.createObjectURL(await r.blob());const a=h("a",{href:u,download:`${d.kind}.${f}`});document.body.append(a);a.click();a.remove()}}},f.toUpperCase());
  m.append(h("div",{class:"bar"},h("h2",{},t("reports")),clientSel(render)),h("div",{class:"card"},k," ",lg," ",h("button",{id:"genbtn",on:{click:async()=>{try{await api("POST","/api/reports",{client_id:S.cid,kind:k.value,lang:lg.value,formats:["pdf","docx","xlsx"]});render()}catch(e){out.replaceChildren(h("p",{class:"err"},e.message))}}}},t("gen")),out),
   h("div",{class:"card"},h("table",{},h("tr",{},["kind","lang","status","files"].map(c=>h("th",{},c))),dl.map(d=>h("tr",{},h("td",{},d.kind),h("td",{},d.lang),h("td",{},d.status),h("td",{},["pdf","docx","xlsx"].map(f=>dlbtn(d,f)),d.status!=="approved"?h("button",{on:{click:async()=>{try{await api("POST",`/api/deliverables/${d.id}/approve`);render()}catch(e){alert(e.message)}}}},t("approve")):null))))))},

 async portal(m){need();const msgs=await api("GET","/api/messages"+(S.cid?"?client_id="+S.cid:"")).catch(()=>[]);const notes=await api("GET","/api/notifications").catch(()=>[]);const qs=await api("GET","/api/portal/queries"+(S.cid?"?client_id="+S.cid:"")).catch(()=>[]);
  const body=h("textarea",{id:"msgbody",rows:3});const out=h("pre",{},"");
  m.append(h("div",{class:"bar"},h("h2",{},t("portal")),clientSel(render)),
   h("div",{class:"card"},h("h3",{},t("message")),body," ",h("button",{id:"sendbtn",on:{click:async()=>{try{await api("POST","/api/messages",{client_id:S.cid,body:body.value});render()}catch(e){out.textContent=e.message}}}},t("send")),out),
   h("div",{class:"card"},h("h3",{},S.lang==="ar"?"الرسائل":"Messages"),table(msgs,["body","sender","created_at"])),
   h("div",{class:"card"},h("h3",{},S.lang==="ar"?"الإشعارات":"Notifications"),pagedTable("/api/notifications",[{key:"text",sort:"text"},{key:"read",sort:"read"},{key:"created_at",sort:"created_at"}])),
   h("div",{class:"card"},h("h3",{},S.lang==="ar"?"استفسارات البوابة":"Portal queries"),table(qs,["body","status","created_at"])))},

 async admin(m){const out=h("pre",{id:"adminout"});const u=await api("GET","/api/users").catch(()=>[]);const al=await api("GET","/api/auditlog").catch(()=>[]);const ss=await api("GET","/api/auth/sessions").catch(()=>[]);
  const rates=await api("GET","/api/fx/rates").catch(()=>[]);
  m.append(h("h2",{},t("admin")),h("div",{class:"card"},table(u,["email","role","active","mfa_enabled"])),
   h("div",{class:"card"},h("h3",{},S.lang==="ar"?"الجلسات":"Sessions"),table(ss,["created_at","ip","current"])," ",h("button",{class:"alt",on:{click:async()=>{try{out.textContent=JSON.stringify(await api("POST","/api/auth/sessions/revoke-others"))}catch(e){out.textContent=e.message}}}},S.lang==="ar"?"إلغاء الجلسات الأخرى":"Revoke other sessions")),
   h("div",{class:"card"},h("h3",{},"FX"),
    field(S.lang==="ar"?"من":"Base",h("input",{id:"fxb",value:"USD"})),field(S.lang==="ar"?"إلى":"Quote",h("input",{id:"fxq",value:"SAR"})),field(S.lang==="ar"?"السعر":"Rate",h("input",{id:"fxr"})),field(S.lang==="ar"?"التاريخ":"Date",h("input",{id:"fxd",type:"date",value:"2026-01-01"})),field(S.lang==="ar"?"المصدر":"Source",h("input",{id:"fxs",value:"demo"})),
    h("button",{on:{click:async()=>{try{await api("POST","/api/fx/rates",{base:document.getElementById("fxb").value,quote:document.getElementById("fxq").value,rate:document.getElementById("fxr").value,rate_date:document.getElementById("fxd").value,source:document.getElementById("fxs").value});render()}catch(e){alert(e.message)}}}},t("create")),table(rates,["base","quote","rate","rate_date","source"])),
   h("div",{class:"card"},h("button",{id:"verifybtn",on:{click:async()=>{out.textContent=JSON.stringify(await api("GET","/api/auditlog/verify"))}}},t("verify"))," ",h("button",{class:"alt",on:{click:async()=>{try{out.textContent=JSON.stringify(await api("POST","/api/backup"))}catch(e){out.textContent=e.message}}}},t("backup")),out),
   await opsCard(),
   h("div",{class:"card"},h("h3",{},S.lang==="ar"?"سجل التدقيق":"Audit log"),pagedTable("/api/auditlog",[{key:"ts",sort:"ts"},{key:"action",sort:"action"},{key:"entity_type",sort:"entity_type"},{key:"entity_id"}])))}
};
for(const k of ["analysis","valuation","dd","feasibility","restructuring","costeng","fpa","ifrs","tax"])VIEWS[k]=m=>calcView(m,k);

async function opsCard(){
 const ar=S.lang==="ar", bk=await api("GET","/api/backups").catch(()=>[]), lim=await api("GET","/api/admin/security-settings").catch(()=>null), la=await api("GET","/api/admin/login-attempts?limit=15").catch(()=>[]);
 const ai=await api("GET","/api/ai/status").catch(()=>null), kinds=await api("GET","/api/ai/draft-kinds").catch(()=>[]), cls=await api("GET","/api/clients").catch(()=>[]);
 const out=h("pre",{id:"opsout"}), kind=h("select",{id:"aikind"},kinds.map(k=>h("option",{value:k},k))), cl=h("select",{id:"aicl"},(Array.isArray(cls)?cls:[]).map(c=>h("option",{value:c.id},c.name_en||c.name_ar)));
 return h("div",{class:"card",id:"opscard"},h("h3",{},ar?"النسخ الاحتياطي والأمان والذكاء الاصطناعي":"Backups, security and AI"),
  h("h4",{},ar?"سجل النسخ الاحتياطي":"Backup history"),table(Array.isArray(bk)?bk.slice(0,10):[],["created_at","kind","dialect","status","size","encrypted"]),
  h("h4",{},ar?"حدود الحماية من تخمين كلمة المرور":"Login protection limits"),h("pre",{id:"limits"},lim?JSON.stringify(lim,null,1):"-"),
  h("h4",{},ar?"آخر محاولات الدخول":"Recent login attempts"),table(Array.isArray(la)?la:[],["ts","email","ip","success"]),
  h("h4",{},ar?"الذكاء الاصطناعي":"AI drafting"),h("div",{id:"aistatus"},ai?`${ai.provider} | ${ai.note}`:"-"),
  field(ar?"العميل":"Client",cl),field(ar?"النوع":"Draft kind",kind),
  h("button",{id:"aidraftbtn",on:{click:async()=>{try{const r=await api("POST","/api/ai/draft",{client_id:cl.value,kind:kind.value});out.textContent=`[${r.ai_status}] ${r.ai_note||""}\n${r.status||""}\n\n`+(r.draft_text||JSON.stringify(r,null,1))}catch(e){out.textContent=e.message}}}},ar?"إنشاء مسودة":"Generate draft"),out)}

async function workflowView(eid){
 const wf=await api("GET",`/api/engagements/${eid}/workflow`);
 const box=h("div",{class:"flow",id:"flow"});
 const act=(st,a,needReason,minLen)=>actBtn(st.seq+". "+t(a),async()=>{let reason;
  if(needReason){reason=prompt(t("reason")+(minLen?" (10+)":""));if(!reason||reason.trim().length<(minLen||1))throw new Error(t("reason"))}
  await api("POST",`/api/stages/${st.id}/action`,{action:a,...(reason?{reason}:{})})});
 const engAct=(path,a,needReason)=>actBtn(t(a),async()=>{let reason;
  if(needReason){reason=prompt(t("reason")+" (10+)");if(!reason||reason.trim().length<10)throw new Error(t("reason"))}
  await api("POST",`/api/engagements/${eid}/${path}`,reason?{reason}:{})});
 wf.stages.forEach(st=>{const cls=st.status==="approved"?"ok":st.status==="submitted"||st.status==="in_review"?"wait":st.status==="returned"||st.status==="rejected"?"bad":st.status==="in_progress"?"cur":"";
  box.append(h("div",{class:"chev "+cls,title:st.key+" – "+st.status+(st.overdue?" (overdue)":"")},
   st.seq+". "+(S.lang==="ar"?st.title_ar||st.name_ar||st.key:st.title_en||st.name_en||st.key),
   h("div",{class:"tag"},(st.assigned_name?(t("assignee")+": "+st.assigned_name+" "):"")+(st.reviewer_name?(t("reviewer")+": "+st.reviewer_name+" "):"")+(st.due_date?(t("duedate")+": "+st.due_date):"")+(st.overdue?" OVERDUE":"")),
   h("div",{class:"chevbtns"},
    st.status==="pending"||st.status==="returned"?act(st,"start"):null,
    st.status==="in_progress"?act(st,"submit"):null,
    st.status==="submitted"?[act(st,"approve"),act(st,"return",true),act(st,"reject",true)]:null,
    st.status==="approved"||st.status==="rejected"?act(st,"reopen",true,true):null,
    st.status!=="approved"?act(st,"escalate",true):null),
   (st.comments&&st.comments.length)?h("details",{},h("summary",{},t("comments")+" ("+st.comments.length+")"),st.comments.map(c=>h("p",{class:"tag"},(c.user||"")+": "+c.body))):null,
   (st.approval_history&&st.approval_history.length)?h("details",{},h("summary",{},t("history")+" ("+st.approval_history.length+")"),st.approval_history.map(a=>h("p",{class:"tag"},a.at+" "+a.action+" "+(a.user||"")+(a.reason?" – "+a.reason:"")))):null))});
 const engBtns=h("div",{class:"card"},h("h3",{},t("workflow")),
  engAct("reassign","reassign",true),engAct("due-date","duedate",true),engAct("complete","complete"),engAct("cancel","cancel",true),
  engAct("lock","lock"),engAct("unlock","unlock",true),actBtn(t("runesc"),()=>api("POST","/api/workflow/escalations/run")));
 return h("div",{},engBtns,h("p",{class:"tag"},(wf.completion_pct||0)+"% – "+(wf.overdue_count||0)+" overdue – "+(wf.engagement?wf.engagement.status:"")),box);
}

function wpEditor(m, w){
 const old=m.querySelector("#wpeditor");if(old)old.remove();
 const fields=["objectives","risk_assessment","procedures","sample_details","findings_text","conclusion"];
 const nums=["opening","debit","credit"];
 const ed=h("div",{class:"card",id:"wpeditor"},h("h3",{},w.number+" – "+w.title),h("p",{class:"tag"},w.status+" v"+w.version+" | "+t("savenote")),h("p",{class:"tag"},S.lang==="ar"?"المستوى التالي: ":"Next level: "+(w.next_reviewer_role||"–")));
 const els={};
 for(const f of fields){const el=h("textarea",{rows:3});el.value=w[f]||"";els[f]=el;ed.append(field(S.lang==="ar"?f:f,el))}
 for(const f of nums){const el=h("input",{});el.value=w[f]||"0";els[f]=el;ed.append(field(f,el))}
 const ev=h("input",{id:"wpev"});ev.value=(w.evidence_refs||[]).join(",");ed.append(field("evidence_refs",ev));
 const msg=h("p",{class:"tag"},"");
 let timer=null;
 const save=async()=>{const body={base_version:w.version,evidence_refs:ev.value.split(",").map(s=>s.trim()).filter(Boolean)};
  for(const f of fields)body[f]=els[f].value;for(const f of nums)body[f]=els[f].value;
  try{const r=await api("PUT","/api/working-papers/"+w.id,body);w.version=r.version;w.status=r.status;msg.textContent=(S.lang==="ar"?"حُفظ v":"saved v")+r.version+" "+new Date().toLocaleTimeString();msg.className="tag"}
  catch(e){msg.textContent=e.message;msg.className="err";if(e.code==="version_conflict"){alert(e.message);render()}}};
 for(const f of [...fields,...nums]){els[f].addEventListener("input",()=>{clearTimeout(timer);timer=setTimeout(save,800)})}
 ev.addEventListener("change",save);
 const ab=(act)=>actBtn(act,()=>api("POST",`/api/working-papers/${w.id}/action`,{action:act,reason:act==="reopen"?"documented reopening reason":act==="return"?"returned for correction":act==="reject"?"rejected in review":undefined}));
 ed.append(h("div",{},ab("submit"),ab("review"),ab("return"),ab("reject"),ab("reopen")),msg,
  h("button",{class:"alt",on:{click:async()=>{const vs=await api("GET",`/api/working-papers/${w.id}/versions`);msg.textContent="";msg.append(h("pre",{},JSON.stringify(vs.map(v=>({version:v.version,saved_at:v.saved_at,note:v.note})),null,1)))}}},S.lang==="ar"?"النسخ":"Versions"));
 m.append(ed);ed.scrollIntoView();
}

async function calcView(m, sec, extra){need();const keys=SECTION[sec]||[sec];const items=S.cat.filter(c=>keys.includes(c.section));
 const sel=h("select",{id:"calcsel"},items.map(c=>h("option",{value:c.key},pick(c))));const box=h("div",{id:"calcbox"});
 if(!items.length){box.append(h("p",{},t("none")))}
 m.append(h("div",{class:"card"},sel),box);
 if(extra)m.append(await extra());
 const load=async()=>{if(!sel.value)return;const sc=await api("GET","/api/calc/"+sel.value+"/schema");const inputs={};const form=h("div",{class:"form"});const out=h("div",{id:"calcout"});
  const ds=(await api("GET","/api/datasets").catch(()=>[])).filter(d=>d.client_id===S.cid&&d.status==="approved");
  for(const f of sc.fields){let el;const lab=S.lang==="ar"?f.label_ar:f.label_en;
   if(f.type==="select")el=h("select",{},(f.options||[]).map(o=>h("option",{value:o},o)));
   else if(f.type==="dataset"){el=h("select",{},h("option",{value:""},"–"),ds.map(d=>h("option",{value:d.id},d.period_label)))}
   else if(f.type==="dataset_multi"){el=h("select",{multiple:""},ds.map(d=>h("option",{value:d.id},d.period_label)))}
   else if(["table","list","json"].includes(f.type)){el=h("textarea",{rows:4})}
   else el=h("input",{type:"text"});
   const set=()=>{inputs[f.key]=el.value};
   if(f.type==="dataset_multi"){el.addEventListener("change",()=>inputs[f.key]=[...el.selectedOptions].map(o=>o.value));inputs[f.key]=[]}
   else if(["table","list","json"].includes(f.type)){el.value=JSON.stringify(f.default);inputs[f.key]=f.default;el.addEventListener("change",()=>{try{inputs[f.key]=JSON.parse(el.value);el.style.borderColor=""}catch(e){el.style.borderColor="#b00020"}})}
   else{el.value=f.default===null||f.default===undefined?"":f.default;inputs[f.key]=el.value;el.addEventListener("input",set);el.addEventListener("change",set)}
   form.append(h("label",{},lab,el))}
  const result=r=>{out.replaceChildren(...[r.summary?h("pre",{},JSON.stringify(r.summary,null,1)):null,h("h3",{},t("formula")),h("pre",{},JSON.stringify(r.trace||r,null,1)),(r.warnings||[]).length?h("p",{class:"err"},r.warnings.join(" | ")):null])};
  box.replaceChildren(h("div",{class:"card"},form,h("button",{id:"runbtn",on:{click:async()=>{try{result(await api("POST","/api/calc/"+sel.value,{inputs}))}catch(e){out.replaceChildren(h("p",{class:"err"},e.message))}}}},t("run"))," ",
   h("button",{class:"alt",on:{click:async()=>{try{const r=await api("POST","/api/models",{client_id:S.cid,kind:sel.value,inputs,name:sel.value});out.replaceChildren(h("p",{class:"ok"},"saved "+r.id))}catch(e){out.replaceChildren(h("p",{class:"err"},e.message))}}}},t("save")),out))};
  sel.addEventListener("change",load);if(items.length)await load()}

async function portalView(m){const p=await api("GET","/api/portal/summary");m.append(h("h2",{},t("portal")+": "+pick(p.client)),h("div",{class:"card"},table(p.engagements,["title","status","progress","due_date"])),h("h3",{},t("outdocs")),h("div",{class:"card"},table(p.requests,["title","status","due_date"])),h("h3",{},t("reports")),h("div",{class:"card"},table(p.deliverables,["kind","lang","status"])))}
if(location.hash.startsWith("#reset=")){const tk=location.hash.slice(7);const app=document.getElementById("app");app.replaceChildren();resetView(app,tk)}else if(S.token)boot();else render();
