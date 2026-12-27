const $=id=>document.getElementById(id);
const text=(id,s)=>{$(id).textContent=s};
const node=(tag,value,cls)=>{
  const item=document.createElement(tag);
  if(value!=null)item.textContent=value;
  if(cls)item.className=cls;
  return item;
};
const num=n=>Math.round(n).toLocaleString("en-US");
let en=new URL(location.href).searchParams.get("lang")==="en"||location.hash==="#en";
const t=(a,b)=>en?b:a;
const terms={
  results:["实验记录","Results"],own:["查我的目录","My catalog"],
  kicker:["local_weights · 12 个服务","local_weights · 12 servers"],
  title:["205 个工具，给 AI 看几个？","205 tools. How many should an agent see?"],
  deck:["让模型看一张工作表的结构，前三项里只有改设置、删图和删表。它选了删图。正确工具排在第八。","We asked for a worksheet’s structure. Search offered three tools. The model picked delete_image. The right tool ranked eighth."],
  read:["看这一次选择 ↓","Replay the choice ↓"],test:["试自己的目录","Try my catalog"],
  way:["模型先看到什么","What the model sees first"],metric:["请求答对次数","Correct requests"],
  scope:["本机 Qwen3-4B，4 位量化。24 道题各跑中英文、正反序。只记录请求，没执行删除或其他业务操作。","Local Qwen3-4B, 4-bit. 24 tasks, two languages, two orders. We recorded requests. No deletion or other service action ran."],
  full:["完整目录","All schemas"],trim:["删未引用定义","Trimmed"],index:["只看名字","Names first"],search:["先搜 3 项","Search → 3"],both:["名字＋搜索","Index + search"],ten:["补测 · 搜 10 项","Follow-up → 10"],
  trace:["01　／　逐题回放","01  /  REPLAY"],traceTitle:["它当时看到了什么？","What was on the shortlist?"],
  item:["任务","Task"],langcase:["题目语言","Task language"],order:["目录顺序","Catalog order"],
  first:["方案 A","Method A"],second:["方案 B","Method B"],next:["下一处胜负变化 →","Next changed outcome →"],
  receipt:["两种方案用同一道题。补测沿用原先的搜索词。即使答对了名字，选到候选之外的工具也不算通过。","Each pair uses the same task. The follow-up reuses the original query. An answer outside the shortlist gets no credit, even with the right name."],
  budget:["02　／　五组主实验","02  /  FIVE MAIN METHODS"],priceTitle:["缓存算多少钱，答案会变吗？","What if repeated text costs less?"],
  priceBody:["把一个新输入 token 当作 1 个单位。拖动两项价格，比较答对一次平均要花多少，失败也算在内。","Set the cost of one new input token to 1. Change the other rates to compare cost per correct request. Failed attempts stay in the total."],
  totalTab:["总用量","Total units"],matchTab:["每答对一次","Per match"],
  reuse:["复用输入相对单价","Reused input rate"],rate:["输出相对单价","Output rate"],
  priceNote:["复用量来自同一组、同一目录顺序连续跑题时的本机前缀缓存。关掉跨题缓存、换客户端或改计费方式都会改变估计。","Reused prefixes include earlier tasks in the same run and order. A fresh session or different cache policy will change the estimates."],
  follow:["03　／　单独补测","03  /  EXPLORATORY FOLLOW-UP"],followTitle:["同一句搜索词，多看七项会怎样？","Same query. Seven more options."],
  seeFollow:["看哪些题改变了结果 ↑","See which answers changed ↑"],
  corpus:["04　／　原始清单","04  /  SOURCE CATALOGS"],corpusTitle:["12 个服务里，只有一个变短了。","Only one of the 12 catalogs got smaller."],
  corpusText:["把每个工具的输入规则单独展开，移走它引用不到的顶层 $defs。205 个工具中，24 个变短，全部来自同一版 Notion。","We followed the references in each input schema and set aside unreachable top-level $defs. All 24 shorter tools came from the same release of Notion’s server."],
  tokenNote:["这里用 o200k_base 数紧凑 JSON，只含名称、描述和输入规则。合并后 55,173 → 42,962。分组名称索引另计 869，后续还要加载工具。上方成本表用模型自己的分词器。","o200k_base on compact JSON for names, descriptions and input schemas. Combined, 55,173 → 42,962. The 869-token grouped index still needs a lookup. The cost table uses Qwen’s tokenizer."],
  download:["下载 480 条记录","Download 480 trials"],method:["数据、算法和复算","Method and reproduction"],
  top:["回到顶部 ↑","Back to top ↑"],
  testK:["MCP　／　本机检查","MCP  /  LOCAL CHECK"],testTitle:["你的目录能省多少？","What can your catalog leave out?"],
  testBody:["打开 tools/list 的 JSON 结果，或粘贴一份清单。内容只在当前页面计算。下方先用 3 个包裹工具演示。","Open a tools/list JSON response or paste a catalog. The file stays in this tab. Start with three example parcel tools."],
  load:["选 JSON 文件","Open JSON"],example:["载入示例","Load sample"],clear:["清空","Clear"],paste:["粘贴清单","Paste JSON"],
  json:["支持 tools、result.tools 或按服务分组的 servers，最多 1 MiB。","Accepts tools, result.tools or a servers map up to 1 MiB."],
  check:["检查这份清单","Check catalog"],saveIndex:["保存名字索引","Save name index"],saveView:["保存精简视图","Save compact view"],
  select:["检查一项工具","Inspect a tool"],arguments:["试填这项工具的参数","Test an arguments object"],validate:["核对参数","Check arguments"],
  how:["检查如何工作","How this works"]
};
const tr=k=>t(...terms[k]);
const arms=["full","trim","index","search","both"];
const variants=[...arms,"ten"];
function download(name,payload){
  const url=URL.createObjectURL(new Blob([JSON.stringify(payload)],{type:"application/json"}));
  const a=node("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),15000);
}
function opts(id,rows,initial){
  const select=$(id),v=select.value;
  select.replaceChildren(...rows.map(([key,label])=>new Option(label,key)));
  select.value=rows.some(([k])=>String(k)===v)?v:initial;
}
function show(bench,focus=true){
  $("article").hidden=bench;$("bench").hidden=!bench;
  $("results").setAttribute("aria-pressed",String(!bench));$("try").setAttribute("aria-pressed",String(bench));
  if(focus){$(bench?"benchheading":"heading").focus({preventScroll:true});window.scrollTo(0,0)}
}
function table(id,fields,rows){
  const table=$(id);table.replaceChildren();
  const head=table.createTHead().insertRow();
  for(const caption of fields){const cell=node("th",caption);cell.scope="col";head.append(cell)}
  const body=table.createTBody();
  for(const [win,cols] of rows){
    const line=body.insertRow();if(win)line.className="win";
    for(const v of cols)line.insertCell().textContent=v;
  }
}
function bars(){
  $("bars").replaceChildren();
  for(const k of arms){
    const d=DATA.totals[k],row=node("div",null,"bar"+(k==="trim"?" best":""));
    const b=node("span",null,"track"),ink=node("i");
    ink.style.width=100*d.match/d.n+"%";b.append(ink);
    const score=node("strong",d.match);score.append(node("b"," / "+d.n));
    row.append(node("span",tr(k)),b,score);$("bars").append(row)
  }
}
function costs(){
  const price=Number($("percent").value)/100,rate=Number($("rate").value);
  text("reuseVal",$("percent").value+"%");text("rateVal",rate+"×");
  const values=arms.map(k=>{
    const d=DATA.totals[k],total=d.in-(1-price)*d.reused+rate*d.out;
    return {k,total,cost:total/d.match};
  });
  const column=$("costs").classList.contains("show-sum")&&window.matchMedia("(max-width:790px)").matches?"total":"cost";
  const min=Math.min(...values.map(r=>r[column]));
  table("costs",t(["方式","答对","总用量","每答对一次"],["Method","Right","Total units","Per match"]),
    values.map(({k,total,cost})=>[(column==="total"?total:cost)===min,[tr(k),DATA.totals[k].match+"/96",num(total),num(cost)]]));
  for(const button of document.querySelectorAll("[data-percent]")){
    button.setAttribute("aria-pressed",String(Number(button.dataset.percent)===Number($("percent").value)));
  }
  const a=DATA.totals.trim,b=DATA.totals.search;
  function crossing(perMatch){
    const i=perMatch?a.match:1,j=perMatch?b.match:1;
    const fixed=d=>d.in-d.reused+rate*d.out;
    return (100*(fixed(b)/j-fixed(a)/i)/(a.reused/i-b.reused/j)).toFixed(4)+"%";
  }
  text("resultnote",t("只比较精简目录和先搜 3 项。复用单价为 "+crossing(false)+" 时，总用量打平。按每次答对算，打平点是 "+crossing(true)+"。",
    "Trim vs. Search → 3. Total costs tie at "+crossing(false)+" of the fresh input price. Cost per match ties at "+crossing(true)+"."));
}
function pretty(v){
  try{return JSON.stringify(JSON.parse(v),null,2)}catch{return v}
}
function selectCase(i){
  $("question").value=String(Math.floor(i%48/2));
  $("order").value=i>=48?"1":"0";
  $("qlang").value=String(i%2);
}
function key(){return +$("question").value*2 + +$("qlang").value + 48*Number($("order").value)}
function detail(id,arm,i){
  const [status,inp,out,,steps,slate,limit,recorded,valid]=DATA.trials[arm][i];
  const area=$(id);area.replaceChildren();
  const messages={
    absent:["目标没进候选","Target missing from shortlist"],format:["未形成可记录请求","No eligible request"],
    other:["选了别的工具","Wrong tool"],schema:["选对了，输入未通过","Right name, input failed"],
    arguments:["输入合法，没按要求填","Valid input, wrong arguments"],match:["工具和参数都对","Request matches"]
  };
  const goal=DATA.cases[Number($("question").value)][3];
  area.append(node("p",t(...messages[status]),status==="match"?"good":"bad"));
  if(slate){
    const first=steps[0];let v=first;try{v=JSON.parse(first)[arm==="index"?"name":"query"]??first}catch{}
    area.append(node("p",t("第一步","First step"),"step"),node("code",String(v)));
    if(slate.length){
      const ol=node("ol");
      slate.forEach(n=>ol.append(node("li",n,n===goal?"goal":"")));
      area.append(ol);
    }else area.append(node("p",t("没有可选项，流程到此结束。","No candidates. The run ended here.")))
  }else area.append(node("p",t("205 项一起给出","All 205 tools shown"),"step"));
  if(!slate||slate.length){
    area.append(node("p",t("模型的请求","Proposed request"),"step"),node("pre",pretty(steps.at(-1))));
  }
  const verdict=limit?t("达到输出上限","Output limit reached"):!recorded?t("未记录请求","No request recorded"):
    valid===true?t("通过所选工具的输入检查","Passed the chosen input schema"):
    valid===false?t("没通过所选工具的输入检查","Failed the chosen input schema"):t("输入检查未定","Input status unknown");
  area.append(node("p",verdict+" · "+num(inp+out)+" token"+(en?"s":""),"step"));
}
function flips(){
  const a=DATA.trials[$("left").value],b=DATA.trials[$("right").value],indices=[];
  let gains=0;
  for(let i=0;i<a.length;i++){
    const x=a[i][0]==="match",y=b[i][0]==="match";
    if(x!==y){indices.push(i);if(y)gains++}
  }
  return [indices,gains]
}
function redraw(){
  const i=key();
  const q=DATA.cases[+$("question").value];
  text("q",q[1+i%2]);text("expected",t("期望请求","Expected request"));
  $("expected").append(node("code",q[3]+" "+JSON.stringify(q[4])));
  $("decision").replaceChildren();
  for(const side of ["left","right"]){
    const k=$(side).value;
    detail(side+"body",k,i);
    const [status,,,,steps,slate]=DATA.trials[k][i];
    const place=slate?.indexOf(q[3])??-1;
    let actual="—";
    if(!slate||slate.length)try{
      const obj=JSON.parse(steps.at(-1));if(typeof obj?.name==="string")actual=obj.name;
    }catch{}
    const line=node("span",null,status==="match"?"good":"bad");
    line.append(node("b",tr(k)+"  "),node("code",actual));
    line.append(node("span",slate?(place>=0?t("目标排第 "+(place+1),"target #"+(place+1)):t("没给目标项","target absent")):
      status==="match"?t("答对","match"):t("未答对","miss")));
    $("decision").append(line);
  }
  const [indices,g]=flips(),loss=indices.length-g;
  text("flip",t("96 次对照中，换成 B 多答对 "+g+" 次，又丢了 "+loss+" 次。",
    "Across 96 pairs, B gained "+g+" and lost "+loss+" matches."));
  $("next").disabled=!indices.length;
}
function nextChanged(){
  const [indices]=flips(),i=key();
  if(!indices.length)return;
  selectCase(indices.find(n=>n>i)??indices[0]);redraw();
  $("traceheading").focus({preventScroll:true});$("trace").scrollIntoView();
}
function replay(first){
  $("left").value="search";$("right").value="ten";selectCase(36);redraw();
  if(first){$("traceheading").focus({preventScroll:true});$("trace").scrollIntoView()}
  else nextChanged()
}
const methods=[
["从固定版本的 12 个公开软件包离线启动本机服务，只读取工具列表。每个工具保留工具名、可能存在的描述和输入规则。手写 24 个任务，目标分布在 10 个包，另外 181 个名字充当备选。","We started 12 pinned packages offline to list their tools. Each entry retains the name, description if present, and input schema. We wrote 24 tasks for tools from 10 packages. The other 181 tools are distractors."],
["Qwen3-4B-Instruct-2507，MLX 4 位，贪心解码。每题有中英文与两种目录顺序。语言和顺序都属于重复测量。纯搜索组的首轮看不到顺序，正反序的命中结果完全一样。","Qwen3-4B-Instruct-2507, MLX 4-bit, greedy decoding. Languages and catalog orders are repeated measures of 24 tasks. Search alone sees no catalog order on turn one. Its two orders have identical pass patterns."],
["完整与精简目录一次给出，名字组先选一项再看详情。后两组强制在本机 FastMCP CodeMode 搜索一次，最多看三份完整输入规则。‘名字＋搜索’会先给出按服务分组的工具名。控制程序提供执行模板，所有实现只记录请求。","Full and trimmed catalogs take one turn. Names first exposes one chosen contract. Both search methods require one FastMCP CodeMode search and show up to three full input schemas. Names + search also shows the grouped names. The harness supplies the execution template. Every implementation is a recorder."],
["请求必须进入候选、选对名字、通过输入检查，并按题意填好参数。计分时补上声明的可选默认值，忽略两个筛选数组的顺序。没有重试，错误和截断全计入分母。","A match requires an eligible request, the target name, valid input and the expected arguments. Scoring fills in declared optional defaults and ignores ordering for two filter arrays. No retries. Errors and truncated answers count."],
["主实验重放 480 次试验。补测先看到了三项搜索的结果，再决定检查十项。复算命令在源码包根目录运行。","The main study contains 480 trials. We chose the ten-result follow-up after seeing the three-result run. From the root of the source bundle, run the command below."]
];
const how=[
["只看本次请求会读到的输入定义。从最外层沿本地引用追踪，保留用到的每一项。遇到变更引用范围的标识、外部引用或不认识的扩展，保留整份。原文件不变。","We follow local references from the schema root. Alternate identifier scopes, external references and unfamiliar extensions leave the schema intact. Your original file stays unchanged."],
["显示的是紧凑 JSON 的 UTF-8 字节。索引只有分组和名字。精简视图另带描述和输入规则，供模型选工具用。保留原清单用于输出、注解和完整协议交互。","The figures are UTF-8 bytes in compact JSON. The index contains names by source. The compact view adds descriptions and input schemas for model selection. Keep the original catalog for output validation, annotations and full protocol use."],
["反例逐条试去掉必填、枚举或其他输入规则，再检查同一个参数。输入检查采用 2020-12 的一个子集，format 仅作注解。参数通过仍可能答非所问。","Counterexamples drop one rule at a time and recheck the same arguments. The checker implements a subset of Draft 2020-12. It treats format as an annotation. Passing the schema can still miss the task."],
["更大的目录、OpenAPI 及 CLI 清单可分组交给本机命令行。单份文件上限 1 MiB。","Use the local CLI for grouped files, OpenAPI and CLI catalogs. Split large inputs into files of at most 1 MiB each."]
];
function draw(){
  document.documentElement.lang=t("zh-Hans","en");
  document.title=tr("title")+" · "+DATA.brand[+en];
  document.querySelectorAll("[data-i]").forEach(el=>el.textContent=tr(el.dataset.i));
  text("name",DATA.brand[+en]);text("lang",t("English","中文"));
  text("date",DATA.brand[+en]+"　/　2026.12.26");
  drawCompatible();bars();costs();
  for(const [k,rows] of [["methods",methods],["how",how]])$(k).replaceChildren(...rows.map(pair=>node("p",t(...pair))));
  $("how").append(node("pre","roamloop audit --catalog tools.json"));
  opts("question",DATA.cases.map(([id,,,name],i)=>[i,id+" · "+name]),18);
  opts("qlang",[[0,"English"],[1,"中文"]],0);
  opts("order",[[0,t("正序","Forward")],[1,t("逆序","Reverse")]],0);
  for(const q of ["left","right"])opts(q,variants.map(k=>[k,tr(k)]),q==="left"?"search":"ten");
  redraw();
  const f=DATA.followup,now=f.totals,prior=DATA.totals.search;
  const lost=f.change.loss.length,gain=f.change.gain.length;
  text("followbody",t("目标进入候选的次数从 "+prior.offered+" 增到 "+now.offered+"，最后答对 "+now.match+"/96。救回 "+gain+" 次，丢了 "+lost+" 次。总用量从 "+num(prior.all_tokens)+" 增到 "+num(now.all_tokens)+" token。这是看过第一轮结果后追加的实验。",
    "The target appeared in "+now.offered+" shortlists, up from "+prior.offered+". Correct requests reached "+now.match+"/96 with "+gain+" gains and "+lost+" losses. Total tokens rose from "+num(prior.all_tokens)+" to "+num(now.all_tokens)+". We chose this follow-up after seeing the first run."));
  const all=Object.entries(DATA.overview.per_server).sort((a,b)=>(b[1].full-b[1].trim)-(a[1].full-a[1].trim)||b[1].full-a[1].full);
  table("servers",t(["服务","项数","完整","精简后"],["Server","Tools","Full","Trim"]),all.map(([k,r])=>
    [r.affected>0,[k,r.count,num(r.full),num(r.trim)]]));
  for(let i=0;i<all.length;i++)$("servers").tBodies[0].rows[i].cells[0].title=all[i][1].version;
}
$("lang").onclick=()=>{en=!en;draw();refreshChecker()};
for(const id of ["percent","rate"])$(id).oninput=costs;
for(const which of ["total","unit"]){
  $("show-"+which).onclick=()=>{
    $("costs").classList.toggle("show-sum",which==="total");
    for(const tab of ["total","unit"])$("show-"+tab).setAttribute("aria-pressed",String(tab===which));
    costs();
  };
}
window.matchMedia("(max-width:790px)").addEventListener("change",costs);
for(const button of document.querySelectorAll("[data-percent]")){
  button.onclick=()=>{$("percent").value=button.dataset.percent;costs()};
}
for(const id of ["left","right","question","qlang","order"])$(id).onchange=redraw;
$("jump").onclick=()=>replay(true);
$("next").onclick=nextChanged;
$("seeFollow").onclick=()=>replay(false);
$("results").onclick=()=>show(false);
for(const id of ["try","start","bring"])$(id).onclick=()=>show(true);
$("dump").onclick=()=>{
  const rows=arms.flatMap(arm=>DATA.trials[arm].map(([status,inp,out,reused,responses,slate,limit,recorded,valid],i)=>{
    const c=DATA.cases[Math.floor(i%48/2)];
    return {case:c[0],model:"Qwen3-4B-Instruct-2507",source:"local_weights",quantization:"MLX 4-bit",
      arm,language:i%2?"zh":"en",order:i>=48?"reverse":"forward",task:c[1+i%2],
      expected:{name:c[3],arguments:c[4]},status,recorded,valid,slate,responses,limit,
      input_tokens:inp,output_tokens:out,prefix_tokens:reused};
  }));
  download("mcp-205-trials.json",rows);
};
