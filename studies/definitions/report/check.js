const schema=require("./contract.js"), pv=require("./projection.cjs"), proof=require("./witness.cjs");
const {shape,dict}=require("./validate.cjs");
let state=null, failure="", why="", answer=null, generation=0;
const problems={
  data:["请给一份 UTF-8 JSON 清单。检查重复字段、特殊数字和层数。","Check UTF-8 JSON, duplicate keys, numbers and nesting."],
  size:["单份清单最多 1 MiB。","The limit is 1 MiB."],
  file:["没有读到 UTF-8 文本，请重新选择文件。","Could not read UTF-8. Choose another file."],
  list:["需要完整的 MCP 工具列表。每项给出 name 和 inputSchema，同一服务内名字不能重复。","Use a complete MCP tools/list with name and inputSchema on each row and distinct names within a server."],
  page:["这份清单还有下一页。请先合并全部 tools 后再检查。","This response has another page. Merge all tools first."],
  large:["最多 64 个服务、512 个工具。请分批检查。","Check up to 64 servers and 512 tools at a time."],
  contract:["请修正输入规则后再试。MCP 的顶层类型应为 object。","Fix the declaration first. MCP needs an object at the input root."]
};
const ok=(v,key)=>{if(!v)throw new Error(key)};
const maxInput=1048576;
function readSafe(s){
  ok(byte(s)<=maxInput,"size");
  const item=shape(readJSON(s));
  // Match number lexemes outside strings only. Keep user-visible values stable.
  for(const m of s.matchAll(/"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g)){
    if(m[0][0]==='"')continue;
    const token=m[0],v=Number(token);
    const significant=token.split(/[eE]/)[0].replace(/[-.]/g,"").replace(/^0+|0+$/g,"");
    ok(v!==0||!significant.length,"data");
    ok(significant.length<=15 || Number.isSafeInteger(v)&&!/[.eE]/.test(token),"data");
  }
  return item;
}
function study(raw,sample=false){
  generation++;why="";
  try{
    const doc=readSafe(raw);
    ok(dict(doc),"list");
    const bundle=Object.hasOwn(doc,"servers")&&!doc.tools&&!doc.result;
    ok(!bundle||dict(doc.servers),"list");
    const groups=bundle?Object.entries(doc.servers):[["local",doc]];
    ok(groups.length>0,"list");
    ok(groups.length<=64,"large");
    const rows=[],index=Object.create(null),views=Object.create(null);
    for(const [key,value] of groups){
      ok(dict(value)&&/^[A-Za-z0-9_.-]{1,80}$/.test(key)&&!(value.tools&&value.result),"list");
      const v=value.result??value;
      ok(dict(v)&&Array.isArray(v.tools)&&v.tools.length,"list");
      ok(v.nextCursor==null,"page");
      ok(rows.length+v.tools.length<=512,"large");
      const names=new Set();
      views[key]={tools:[]};
      for(const item of v.tools){
        ok(dict(item)&&typeof item.name==="string"&&item.name.trim()===item.name&&
          item.name.length>0&&item.name.length<=512&&!/[\x00-\x1f\u007f]/.test(item.name)&&
          !names.has(item.name)&&dict(item.inputSchema)&&
          (!Object.hasOwn(item,"description")||typeof item.description==="string"),"list");
        names.add(item.name);
        const contract=schema.inspect(item.inputSchema);
        const issue=contract.issues[0];
        if(item.inputSchema.type!=="object"||issue&&["invalid_schema","invalid_ref","unresolved_ref"].includes(issue.code)){
          why=" · "+key+" / "+item.name+" · "+(item.inputSchema.type!=="object"?"/type":(issue.path||"/")+" · "+issue.code);
          throw new Error("contract")
        }
        const p=pv.view(item);
        // No automatic edits to declarations outside this checker's fragment.
        if(!contract.supported){
          p.after=p.before;p.removed=[];p.trimmedBytes=p.bytes;p.skip="unverified";
        }
        const row={key,entry:{kind:"mcp"},original:item,contract,p};
        rows.push(row);views[key].tools.push(p.after);
      }
      index[key]=[...names];
    }
    const before=pv.size(rows.map(r=>r.p.before)),after=pv.size(rows.map(r=>r.p.after));
    const changed=rows.filter(r=>r.p.removed.length).length,skipped=rows.filter(r=>r.p.skip).length;
    state={rows,index,before,after,changed,skipped,sample,view:bundle?{servers:views}:views.local};
    failure="";answer=null;$("tools").replaceChildren();$("paste").open=false;
  }catch(e){
    state=null;failure=Object.hasOwn(problems,e.message)?e.message:"data";
  }
  refreshChecker()
}
function details(row){
  let result;
  try{result=proof.witnesses(row,undefined,6)}catch{return {cases:[],available:false}}
  return result
}
function toolView(reset=false){
  if(!state)return;
  const row=state.rows[Number($("tools").value)];
  const {p,contract}=row;
  const base=$("finding");
  base.replaceChildren(node("p",num(p.bytes)+" → "+num(p.trimmedBytes)+t(" 字节"," bytes")));
  if(p.removed.length){
    base.append(node("p",t("从输入根节点走不到的定义","Definitions unreachable from the root")));
    const ul=node("ul");
    for(const key of p.removed.slice(0,12))ul.append(node("li",key));
    if(p.removed.length>12)ul.append(node("li","… +"+(p.removed.length-12)));
    base.append(ul)
  }else if(p.skip){
    base.append(node("p",t("引用或关键字超出检查范围，原样保留。","Kept intact. This rule or reference needs a separate check."),"bad"));
    const issue=contract.issues[0];
    base.append(node("code",issue?(issue.path||"/")+" · "+issue.code:p.skip))
  }else base.append(node("p",t("没有能移走的顶层定义。","No unused definitions at the top level.")));
  const spec=node("details");
  spec.append(node("summary",t("展开输入规则","View input schema")),node("pre",JSON.stringify(row.original.inputSchema,null,2)));
  base.append(spec);
  const witness=details(row);
  if(reset||answer!==row){
    $("args").value=JSON.stringify(witness.base||{},null,2);
    answer=row;
  }
  $("verify").disabled=!contract.supported;
  checkArguments();
}
function checkArguments(){
  if(!state)return;
  const row=state.rows[Number($("tools").value)];
  const box=$("examples");box.replaceChildren();
  const msg=$("verified");msg.className="";
  if(!row.contract.supported){
    msg.textContent=t("输入检查未覆盖这份规则。","This schema is outside the supported subset.");return;
  }
  let args,verdict;
  try{
    args=readSafe($("args").value);ok(dict(args),"data");
    verdict=schema.check(row.original.inputSchema,args)
  }catch{
    msg.textContent=t("请填写一份 JSON 对象，检查重复属性和数字精度。","Check the JSON object, duplicate keys and numeric precision.");msg.className="bad";return;
  }
  if(verdict.valid!==true){
    const v=verdict.errors[0]||{};
    msg.textContent=(verdict.valid===false?t("没通过","Does not pass"):t("未判定","Unable to decide"))+" · "+(v.path||"/")+" · "+(v.keyword||v.code||"");
    msg.className="bad";return;
  }
  msg.textContent=t("输入通过。没有调用工具。","Input passes. No tool was called.");msg.className="good";
  let cases;
  try{cases=proof.witnesses(row,args,6).cases}catch{cases=[]}
  if(!cases.length){box.append(node("p",t("这份参数没生成单条规则反例。","No single-rule counterexample found for this input."),"note"));return}
  box.append(node("h2",t("哪些规则得留着？","Which rules matter?")),
    node("p",t("下面的参数原来过不了。只拿掉标题里的那一条规则，它就会通过。","Each input below fails. Drop just the rule in its heading and it passes.")));
  for(const [i,c]of cases.entries()){
    const d=node("details");d.open=i===0;
    d.append(node("summary",c.erase+" · "+c.field),node("pre",JSON.stringify(c.request,null,2)));
    box.append(d)
  }
}
function refreshChecker(){
  $("checked").hidden=!state;
  text("error",failure?t(...problems[failure])+why:"");
  if(!state){
    for(const id of ["kind","count","savings","advice","finding","verified","examples","tools"])$(id).replaceChildren();
    $("args").value="";answer=null;return;
  }
  const {sample,rows,index,before,after,changed,skipped}=state;
  text("kind",sample?t("示例 · 包裹查询","Example · Parcels"):t("这份清单","Your catalog"));
  text("count",t(rows.length+" 项工具 · 已查 "+(rows.length-skipped)+" 项 · "+changed+" 项变短",
    rows.length+(rows.length===1?" tool · ":" tools · ")+(rows.length-skipped)+" checked · "+changed+" shorter"));
  text("savings",t("名字、描述和输入规则合计 "+num(before)+" → "+num(after)+" 字节。分组索引 "+num(pv.size(index))+" 字节。",
    "Names, descriptions and input schemas take "+num(before)+" → "+num(after)+" bytes. The grouped index takes "+num(pv.size(index))+" bytes."));
  const compact=pv.size(state.view);
  const advice=before>after?t("可省 ","Savings of ")+((1-after/before)*100).toFixed(1)+t("%。","%. "):
    skipped===rows.length?t("这批规则都超出检查范围，暂时算不出能省多少。","None could be checked. Savings are unknown. "):
    t("已查部分没有未引用定义。可以试试搜索后再取完整规则。只凭名字选工具，实验里只答对了 37/96。","No unused definitions in the checked inputs. Try searching before fetching a schema. Names alone scored 37/96. ");
  text("advice",advice+
    (skipped?t(skipped+" 项未检查，保留原样。",skipped+" skipped and kept unchanged. "):"")+
    t("连同外层 JSON，精简视图 "+num(compact)+" 字节。","The compact export takes "+num(compact)+" bytes including its JSON wrapper."));
  $("exportView").disabled=skipped===rows.length;
  opts("tools",rows.map(({key,original},i)=>[i,key+" / "+original.name]),0);
  toolView()
}
function empty(){
  generation++;state=null;failure="";why="";answer=null;
  $("text").value="";$("file").value="";$("paste").open=false;
  refreshChecker()
}
$("clear").onclick=empty;
$("reset").onclick=()=>{empty();study(JSON.stringify(DATA.example),true)};
$("run").onclick=()=>{const s=$("text").value;study(s);if(state)$("text").value=""};
$("text").oninput=()=>{generation++;state=null;failure="";refreshChecker()};
$("tools").onchange=()=>toolView(true);
$("verify").onclick=checkArguments;
$("args").oninput=()=>{text("verified","");$("examples").replaceChildren()};
$("pick").onclick=()=>$("file").click();
$("file").onchange=async()=>{
  const file=$("file").files[0];if(!file)return;empty();
  if(file.size>maxInput){failure="size";refreshChecker();return}
  const seq=generation;
  try{
    const b=await file.arrayBuffer();
    if(seq===generation)study(new TextDecoder("utf-8",{fatal:true}).decode(b));
  }catch{if(seq===generation){failure="file";refreshChecker()}}
};
$("exportMap").onclick=()=>{if(state)download("name-index.json",state.index)};
$("exportView").onclick=()=>{if(state)download("model-view.json",state.view)};
draw();study(JSON.stringify(DATA.example),true);
if (new URL(location.href).searchParams.get("view")==="catalog" && location.hash!=="#trace") show(true,false);
