"use strict";
const $ = id => document.getElementById(id);
const stages={queued:"待分析",review:"待复核",approved:"待同步",sent:"已派单",closed:"已结案"};
const teams={NET:"网络",VISION:"视觉",MECH:"机械",REVIEW:"人工分诊",INVALID:"无效"};
const reasons={demo_rule:"演示规则，未调用模型",agree:"手册与模型一致",check:"模型与手册不一致，请核对",no_source:"没有匹配手册",manual:"人工接管"};
const date=t=>new Date(t*1000).toLocaleString("zh-CN");
function node(tag,text) {
  const el=document.createElement(tag);
  el.textContent=text;
  return el;
}
function notify(msg){$("msg").textContent=msg}
function resetEvent(){$("create").elements.event.value="EV-"+crypto.randomUUID()}
let token="", selected=0, before="", current=null, action="", sequence=0;
for(const [value,text] of Object.entries(stages)) $("filter").add(new Option(text,value));
async function api(path,obj) {
  const resp=await fetch("/api/"+path,{method:obj?"POST":"GET",headers:{
    Authorization:"Bearer "+token,"Content-Type":"application/json"
  },body:obj?JSON.stringify(obj):undefined});
  const result=await resp.json();
  if(!resp.ok)throw Error(resp.status+" "+result.error);
  return result;
}
function detail(t) {
  if(!current || current.id!==t.id || current.version!==t.version){
    $("comment").value="";
    $("team").value="";
  }
  current=t;
  const panel=$("detail"), a=t.analysis;
  panel.replaceChildren(node("b","#"+t.id+" · "+t.asset+" / "+t.code+" · "+stages[t.state]),
    node("p",t.event+" · "+date(t.created)),node("div",t.note));
  if(a){
    panel.append(node("p","建议 "+teams[a.suggest]+" · "+reasons[a.reason]),
      node("small",a.model+(a.team?" / 原始分类 "+teams[a.team]+" / "+a.ms+" ms":"")));
    if(a.source) panel.append(node("blockquote",a.source.id+" · rev "+a.source.rev+" · "+a.source.key+
      " · "+teams[a.source.team]+"班\n"+a.source.quote));
  }
  if(t.team)panel.append(node("p","人工指派 "+teams[t.team]+"班 · "+t.comment));
  if(!t.team&&t.state==="closed")panel.append(node("p","无需派单 · "+t.comment));
  if(t.receipt)panel.append(node("small","回执 "+t.receipt));
  for(const j of t.jobs)panel.append(node("div",j.kind+" · "+j.status+" · 尝试 "+j.tries+" 次 "+(j.error||"")));
  action=t.jobs.some(j=>j.status==="dead")?"retry":({queued:"manual",review:"approve",sent:"close"})[t.state];
  $("decision").hidden=!action;
  $("team").hidden=action!=="approve";
  $("action").textContent=({manual:"转人工复核",approve:"确认并安排发送",close:"确认完工",retry:"重新排队"})[action]||"";
  $("dismiss").hidden=action!=="approve";
  if(t.state==="queued" && action==="retry"){
    const manual=node("button","跳过模型，转人工");
    manual.type="button"; manual.onclick=()=>decide("manual");
    panel.append(manual);
  }
  $("history").replaceChildren(node("b","事件记录"),...t.history.map(h=>
    node("div",date(h.at)+" · "+h.actor+" / "+h.action+" "+h.detail)));
}
async function refresh(){
  if(!token)return;
  const seq=++sequence;
  try{
    const d=await api("tickets?state="+$("filter").value+(before?"&before="+before:""));
    if(seq!==sequence)return;
    $("stats").replaceChildren(...Object.entries({...stages,dead:"重试耗尽"}).map(([s,label])=>{
      const el=node("div",label);
      el.append(node("strong",(s==="dead"?d.jobs.dead:d.states[s])||0));
      return el;
    }));
    $("list").replaceChildren(...d.items.map(t=>{
      const b=node("button","#"+t.id+"　"+t.asset+" / "+t.code+"　"+stages[t.state]);
      b.append(document.createElement("br"),node("small",date(t.created)));
      if(selected===t.id)b.className="active";
      b.onclick=()=>{selected=t.id;refresh()};
      return b;
    }));
    $("more").disabled=d.items.length<50;
    $("more").onclick=()=>{before=d.items.at(-1).id;refresh()};
    if(selected){
      const t=await api("tickets/"+selected);
      if(seq===sequence)detail(t);
    }
  } catch(err){notify(err.message)}
}
$("login").onsubmit=async e=>{
  e.preventDefault();
  token=$("token").value.trim(); $("token").value="";
  try{await api("tickets");notify("已连接 · 每 3 秒更新")}catch(err){token="";notify(err.message);return}
  refresh();
};
$("create").onsubmit=async e=>{
  e.preventDefault();
  try{
    const t=await api("events",Object.fromEntries(new FormData(e.target)));
    selected=t.id;before="";$("filter").value="";
    resetEvent();notify(t.duplicate?"已找到原工单":"已登记 #"+t.id);refresh();
  }catch(err){notify(err.message)}
};
async function decide(cmd){
  if(!current||selected!==current.id)return;
  if(!$("comment").value.trim())return notify("请填写处理依据");
  if(cmd==="approve"&&!$("team").value)return notify("请人工选择班组");
  try{
    await api("tickets/"+current.id+"/"+cmd,{version:current.version,team:$("team").value,comment:$("comment").value});
    notify("已保存 · "+cmd);
  }catch(err){notify(err.message)}
  refresh();
}
$("decision").onsubmit=e=>{e.preventDefault();decide(action)};
$("dismiss").onclick=()=>{
  if($("comment").value.trim()&&confirm("确认无需派单，直接结案？"))decide("dismiss");
  else notify("未结案，需填写依据并确认");
};
$("filter").onchange=$("first").onclick=()=>{before="";refresh()};
resetEvent();
fetch("/health").then(r=>r.json()).then(h=>$("mode").textContent=h.mode==="demo"?"模拟模式":"本地模型模式");
setInterval(refresh,3000);
