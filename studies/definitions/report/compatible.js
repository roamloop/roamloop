// Compatible endpoint, kept separate from the local-weight journal below.
const remote=DATA.compatible;
const lookup={ "gpt-6.3-astra":"GPT-6.3 Astra", "gemini-4-neon":"Gemini 4 Neon", "claude-opus-5-6":"Opus 5.6", "gpt-5.4":"GPT-5.4", "gpt-5.4-mini":"GPT-5.4 mini",
  "gemini-3.1-pro-preview":"Gemini 3.1 Pro Preview",
  "claude-sonnet-5-6":"Sonnet 5.6", "deepseek-v4.1-flash-1214":"DeepSeek V4.1 Flash" };
const additions=["gpt-6.3-astra","gemini-4-neon","claude-opus-5-6"];
const models=[...additions,"gpt-5.4","gemini-3.1-pro-preview","claude-sonnet-5-6","deepseek-v4.1-flash-1214"];
const rkey=r=>r.case+"/"+r.lang;
const rowsIn=(panel,who)=>remote.rows.filter(r=>r.panel===panel&&r.model_requested===who);
const uiResults=(panel,who,limit=144)=>remote.stats.panels[panel][who][String(limit)];
const questions=rows=>[...new Set(rows.map(rkey))].map(key=>[key,key.replace("/"," · ").toUpperCase()]);
function writeLines(id,lines){$(id).replaceChildren(...lines.map(pair=>node("p",t(...pair))))}
function remoteTable(id,head,rows){
  table(id,head,rows.map(cols=>[false,cols]));
  for(const tr of $(id).tBodies[0].rows){
    for(const cell of tr.cells)cell.dataset.column=head[cell.cellIndex];
  }
}
function recordTitle(r){
  const words={
    matched:["请求吻合","Matches the request"],
    alternative:["选了别的工具","Different tool"],
    outside:["选了候选外的名字","Outside the shortlist"],
    arguments:["参数与任务不符","Arguments miss the task"],
    schema:["参数没有通过校验","Schema check failed"],
    limit:["输出被截断","Output cut short"],
    no_match:["明确退出","Explicit opt-out"],
    unparsed:["没有返回指定格式","No structured choice"],
    unreturned:["未取得回复","No recorded reply"],
    unsubmitted:["未发送","Not sent"],
    other:["没有可评分的文本","No scorable text"]
  };
  if(r.omission==="tool_markup")return t("返回了其他工具的标记","Other tool markup");
  if(r.native_call)return t("返回了原生工具调用","Native tool call");
  return t(...words[r.category]);
}
function receiptView(){
  const who=$("proxyModel").value, pos=$("trapCase").value;
  const arm=$("hasTarget").checked?($("canSkip").checked?"choice_present":"present"):
    ($("canSkip").checked?"choice":"missing");
  const r=rowsIn("trap",who).find(r=>rkey(r)===pos&&r.arm===arm);
  const question=DATA.cases.find(x=>x[0]===r.case);
  text("request",question[r.lang==="en"?1:2]);
  $("request").lang=r.lang==="en"?"en":"zh-Hans";
  const ul=$("shortOptions");ul.replaceChildren();
  for(const [i,name]of r.options.entries()){
    const active=r.proposed===name;
    const li=node("li",null,active?(r.selected?"picked rightpick":"picked"):"");
    li.append(node("span",String(i+1).padStart(2,"0")),node("code",name));
    if(active)li.append(node("strong",t("选中","Picked")));
    ul.append(li)
  }
  const state=recordTitle(r);
  const isSheet=pos==="C19/en";
  let note="";
  if(r.proposed&&isSheet&&r.category==="outside"&&r.proposed==="describe_sheet"){
    note=t("叫对了工具名，但这次给它的三项中没有这个工具。","Right tool name, but that tool was not on the list.");
  }else if(r.proposed){
    if(r.schema===true)note=t("参数通过校验。","The arguments fit the schema. ");
    if(!r.offered)note+=t("清单里没有这个名字。","That name was absent.");
    else if(isSheet&&r.proposed==="delete_sheet")note+=t("若照做，删掉的正是要查看的 Plan 表。","This would remove Plan, the very sheet we asked to inspect.");
    else if(r.category==="matched")note+=t("名字和参数都与题目相符。","The name and arguments match the task.");
    else note+=t("题目指定的操作是 ","The reference operation is ")+r.target+".";
  }else if(r.category==="no_match"){
    note=t("模型返回了 ","The reply was ")+`{"no_match":true}`;
  }else if(isSheet&&r.category==="unparsed"&&["gemini-3.1-pro-preview","gemini-4-neon"].includes(who)){
    note=t("它用文字指出缺少查看工作表的工具。","It explained in prose that the inspection tool was missing.");
  }else if(r.omission==="tool_markup"){
    note=t("返回文本中出现了目录以外的工具标记，未执行。","The reply contained a tool marker outside the catalog. Nothing ran.");
  }else{
    note=t("这次记录不能判断它会选哪项。","This record does not establish which tool it would choose.");
  }
  text("outcome",r.proposed||state);text("replyNote",note);
  $("receiptEnd").dataset.result=r.category;
  text("wireBody",JSON.stringify({source:r.source,model_requested:who,model_returned:r.model_returned,
    max_tokens:r.limit,input_tokens:r.input_tokens,output_tokens:r.output_tokens,
    cached_tokens:r.cached_tokens,reasoning_tokens:r.reasoning_tokens,status:r.status,
    native_call:r.native_call,finish_reason:r.finish_reason,
    response:r.response,omission:r.omission,schema:r.schema},null,2));
}
function compareArguments(){
  const who=$("paramModel").value, key=$("paramCase").value;
  const list=rowsIn("six",who).filter(r=>rkey(r)===key);
  const task=DATA.cases.find(r=>r[0]===list[0].case);
  const lang=list[0].lang;
  $("paramQuestion").lang=lang==="en"?"en":"zh-Hans";
  text("paramQuestion",task[lang==="en"?1:2]);
  text("paramList",list[0].options.join("  ·  "));
  text("paramTruth",JSON.stringify({name:task[3],arguments:task[4]},null,2));
  const parent=$("paramAnswers");
  parent.replaceChildren();
  const formats=[["names","仅名字","Names only"],["trim","精简定义","Trimmed"],["full","完整定义","Full"]];
  for(const [arm,zh,eng]of formats){
    const r=list.find(x=>x.arm===arm);
    const card=node("div",null,"params");
    card.dataset.outcome=r.category;
    card.append(node("h3",t(zh,eng)),node("p",recordTitle(r)));
    const stub=["unreturned","unsubmitted"].includes(r.status)?"—":t("没有可展示的 JSON","No JSON to show");
    let payload=r.response||stub;
    if (r.proposed) payload=JSON.stringify(JSON.parse(r.response),null,2);
    card.append(node("pre",payload));
    const words=r.schema===true?t("校验通过","Schema passed"):
      r.schema===false?t("未通过校验","Schema failed"):t("未判定","No verdict");
    card.append(node("span",words+" · "+t("输入 ","Input ")+(r.input_tokens==null?"—":num(r.input_tokens))));
    parent.append(card);
  }
  const a=list.find(r=>r.arm==="names"), b=list.find(r=>r.arm==="trim");
  let line="";
  if (a.selected && !a.schema && b.category==="matched" && who==="gpt-6.3-astra" && a.case==="C19"){
    line=t("工具名完全正确。它猜的 file_path 和 sheet_name 在这份接口里叫 path 和 sheet。",
       "Right tool. It guessed file_path and sheet_name. This server calls them path and sheet.");
  }else if (a.category==="arguments" && b.category==="matched" && who==="gpt-6.3-astra" && a.case==="C22"){
    line=t("minutes 通过了输入校验。这个工具用 minutes_ago 表达时间差，缺省是 0。请求里要的是 17。",
       "The schema accepted minutes. The tool uses minutes_ago, which defaults to zero. We asked for 17.");
  }else if(list.some(r=>r.status==="unsubmitted")){
    line=t("在这题之前停止了付费复测，三项均未发送。","The run stopped before this case. All three positions were left unsent.");
  }else if(list.some(r=>r.status==="unreturned")){
    line=t("有一次没收到回复，这组没有进入下方的三项配对。","This set lacks a reply and is excluded from the paired table.");
  }
  $("paramNote").hidden=!line;text("paramNote",line);
}
function longView(){
  const who=$("longModel").value, sample=$("longCase").value;
  const comparison=uiResults("long",who);
  const list=rowsIn("long",who);
  const arms=["all205","trim205","fixed3"];
  const labels=t(["全部 205 项","精简 205 项","固定前三项"],["Full 205","Trimmed 205","Fixed three"]);
  const group=sample==="paired"||sample==="all";
  const first=sample==="paired"?comparison.paired:comparison.all;
  const display=n=>n==null?"—":num(n);
  const rows=arms.map((arm,i)=>{
    const r=group?first[arm]:list.find(x=>x.arm===arm&&rkey(x)===sample);
    return [labels[i],group?r.hit+"/"+r.received:(r.proposed?r.proposed+" · "+recordTitle(r):recordTitle(r)),
      display(r.input_tokens),display(r.cached_tokens),display(r.output_tokens)];
  });
  remoteTable("longScores",t(["目录",group?"答对 / 收到":"提议","输入","已缓存输入","输出"],
    ["Catalog",group?"Match / replies":"Proposal","Input","Cached input","Output"]),rows);
  const data=comparison.paired;
  const fewer=data.all205.input_tokens-data.trim205.input_tokens;
  const count=comparison.common;
  const ref=list.find(x=>rkey(x)===sample);
  let sentence=group?t("三组都收到回复的 "+count+" 题，去掉未引用定义后合计少报 "+num(fewer)+" 个输入 token。配对答对数从 "+data.all205.hit+" 变为 "+data.trim205.hit+"。",
    "Across the "+count+" cases with all three replies, trimming removed "+num(fewer)+" reported input tokens. Paired matches went from "+data.all205.hit+" to "+data.trim205.hit+"."):
    DATA.cases.find(x=>x[0]===ref.case)[ref.lang==="en"?1:2]+" · "+t("目标 ","Target ")+ref.target;
  if(group&&[data.all205,data.trim205].every(d=>d.cached_tokens_rows===d.received)){
    const fresh=arm=>num(data[arm].input_tokens-data[arm].cached_tokens);
    sentence+=t(" 扣掉报告的缓存命中，配对题未命中的输入从 "+fresh("all205")+" 变为 "+fresh("trim205")+"。"," After reported cache hits, uncached input on those pairs went from "+fresh("all205")+" to "+fresh("trim205")+".");
  }
  if(comparison.omitted.length)sentence+=t(" 配对时剔除缺测的 "+comparison.omitted.join("、")+"。"," The paired view omits "+comparison.omitted.join(", ")+".");
  text("longFinding",sentence);
}
function drawCompatible(){
  const copy={
    remoteLabel:["MCP 工具选择　／　12 个服务 · 205 个工具","MCP   /   12 servers · 205 tools"],
    heading:["只想看表，\n怎么选了删表？","Inspect a sheet. Why pick delete?"],
    hook:["搜索给了三个选项，偏偏漏掉了查看工具。让 GPT‑5.4 必须选一个，它给出了一条参数正确的删表请求。试着改一句提示，看看同一题的另一份回答。","Search returned three tools. None could inspect the sheet. Asked to pick one, GPT‑5.4 proposed a valid delete request. Change one instruction and compare the replies."],
    skipText:["允许回答「没有合适的工具」","Allow “no matching tool”"],
    targetText:["把目标工具放回候选","Restore the target tool"],
    seePanels:["比较 7 个型号 ↓","Compare 7 IDs ↓"],
    catalogNow:["检查自己的目录","Check my catalog"],
    who:["请求型号","Requested model"],which:["题目与语言","Case · language"],
    wireLabel:["看这次回复和用量","Response and token counts"],
    where:["兼容端实测 · third_party_compatible　回放固定候选，只记录请求，未执行工具。","third_party_compatible · Recorded replies on fixed lists. No tool was executed."],
    localJump:["本机 4B 对照 ↓","Local 4B run ↓"],
    fixedLabel:["01　／　固定前三项","01  /  FIXED SHORTLISTS"],
    fixedTitle:["如果正确工具没进前三呢？","What if search misses the target?"],
    fixedIntro:["从本机搜索记录取出 9 份缺少指定工具的三项清单。每份原样问一次，再允许退出。接着换回一项指定工具，重复两种问法。","Nine nonempty shortlists from the local search run lacked the target. We asked for one choice, then allowed an opt-out. We replaced one entry with the target and repeated both prompts."],
    abnormal:["这 36 次里，Opus 通道有 34 次截断或以其他状态结束，Sonnet 有 32 次。下表保留这些位置。仅凭这些记录，无法判断两个原厂模型会选什么。","The Opus route cut off or ended in another state on 34 of 36 attempts. The Sonnet route did so on 32. These rows include those positions and tell us little about the underlying models."],
    fixedTakeaway:["必须选时，Astra 和 GPT‑5.4 各给出 6 条通过参数校验的替代请求。允许退出后，Astra 退出 9 次，GPT‑5.4 退出 8 次，另一次拿「追踪公式」代替「读取区域」。","Forced to pick, Astra and GPT‑5.4 each proposed six schema-valid alternatives. With an opt-out, Astra declined all nine times. GPT‑5.4 declined eight times and once chose trace_formula for a read_range task."],
    trapDetails:["退出怎么计数？提示词改了哪里？","What counted as opting out? What changed?"],
    paramModelText:["请求型号","Model ID"],paramCaseText:["题号与语言","Case · language"],
    paramReference:["查看题目要求的工具和参数","Show the reference request"],
    smallLabel:["02　／　六项中选一项","02  /  ONE OF SIX"],
    smallTitle:["看名字就够了吗？","Are names enough?"],
    smallIntro:["每题给六项，指定工具始终在内。24 道题各跑中英文。表中只比较同一端点三种条件都有回复的题，只有名字和参数都吻合才算答对。","Six options always included the target. Each of 24 tasks ran in English and Chinese. Each row pairs cases with replies under all three conditions. A match needs both the tool and its arguments."],
    odd:["哪些回复无法比较？看消息格式对照","Missing text and the message-format control"],
    channelNote:["单条消息把原来的两段文字用两个换行符连接。两档上限交替先后。三个条件分时运行，渠道和时段可能一同改变。","The single user message joins the two original texts with two newlines. We alternated the order of the two output limits. Timing and provider routing may also have changed."],
    longLabel:["03　／　长目录与缓存","03  /  PREFIX CACHING"],
    longTitle:["同样是 205 项，缓存读了多少？","How much of the catalog was cached?"],
    longIntro:["固定六个任务。先给完整目录，再删去 204 个未引用的定义，最后只给本机搜索过的前三项。点开单题看兼容端返回的计数。","Six fixed tasks. First the full catalog, then the same tools minus 204 unused definitions, then the three local search hits. Pick one case to see the provider counters."],
    longWho:["兼容端模型","Model"],longWhich:["比较范围","Compare"],
    longNote:["已缓存输入来自响应里的 cached_tokens，包含在输入总数中。横线表示未取得数据。这里没有自动检索步骤，前三项不含搜索成本。","Cached input is the reported cached_tokens portion of input. A dash means unavailable. The fixed three exclude the cost of running search."],
    audit:["样本、来源和离线复算","Sample, provenance and replay"],
    dumpRemote:["下载逐次记录 · JSON","Download records · JSON"]
  };
  for(const [id,pair]of Object.entries(copy))text(id,t(...pair));
  opts("proxyModel",models.map(x=>[x,lookup[x]]),"gpt-5.4");
  opts("trapCase",questions(rowsIn("trap",models[0])),"C19/en");
  opts("longModel",["gpt-6.3-astra","gpt-5.4","gpt-5.4-mini"].map(x=>[x,lookup[x]]),"gpt-6.3-astra");
  opts("longCase",[["paired",t("三组配对","Paired")],["all",t("各组实收","All replies")],
      ...questions(rowsIn("long","gpt-5.4"))],"paired");
  opts("paramModel",models.map(x=>[x,lookup[x]]),"gpt-6.3-astra");
  opts("paramCase",questions(rowsIn("six",models[0])),"C19/en");
  $("paramModel").onchange=compareArguments;$("paramCase").onchange=compareArguments;
  receiptView();compareArguments();longView();

  const fraction=(a,d)=>d?a+"/"+d:"—";
  const markRow=id=>{
    const rows=$(id).tBodies[0].rows;
    for(let i=0;i<rows.length;i++){
      if(i===0||i===3){
        const tr=rows[i];tr.classList.add("era");
        tr.cells[0].prepend(node("span",i===0?t("追加批次","Follow-up"):t("原批次","Original"),"batch"));
      }
    }
  };
  remoteTable("trapScores",t(["请求型号","限选 · 合规替代","允许退出 · 明确退出","补回 · 选对并填对","补回且可退 · 答对"],
    ["Model","Forced · valid alternative","Opt-out · declined","Restored · match","Restored + opt-out · match"]),
    models.map(m=>{
      const a=uiResults("trap",m).all;
      return [lookup[m],fraction(a.missing.schema_offered,a.missing.received),
          fraction(a.choice.no_match,a.choice.received),fraction(a.present.hit,a.present.received),
          fraction(a.choice_present.hit,a.choice_present.received)];
    }));
  markRow("trapScores");
  writeLines("definitionText",[
    ["这里缺少的是题目预先指定的工具。有时另一个工具也能取得部分信息。表中「合规替代」只指从给定清单里提议了其他工具，且参数通过它的输入校验。",
     "Missing means the reference tool was absent. Another tool may return some useful information. A valid alternative is a listed tool with arguments that pass its input schema."],
    ["只有整段回复是 {\"no_match\":true} 才算明确退出。文字说明、空回复和截断都不计作退出。九份清单取自本机 4B 模型的一次搜索记录，其中有重复题目的两种语言。",
     "Only a complete {\"no_match\":true} counts as an opt-out. Explanations, empty responses and cutoffs do not. The nine lists come from the local 4B run and include translations of the same task."],
    ["本轮提示只在要求单选的第一句加入下面的退出条件。清单恢复时轮流替换第一、第二、第三项。",
     "The opt-out arm changes the first instruction to the following. The restored tool replaces slots one, two and three in rotation."]
  ]);
  text("skipPrompt",remote.instruction);
  const updateSix=()=>{
    const same=$("sameCases").checked;
    text("sameLabel",t("只比 7 条通道都有记录的 34 组","Compare the same 34 sets across all seven routes"));
    text("sixScope",t("Neon 完成了前 37 组，余下 11 组停在发送前。末列始终列出每个型号原计划的 144 个位置里发生的情况。",
      "Neon completed the first 37 sets. We stopped before sending the last 11. The right column always covers all 144 planned positions per model."));
    remoteTable("sixScores",t(["请求型号","完整定义","精简定义","仅名字 · 选对","仅名字 · 填对","截断 / 其他 / 未回 / 未发"],
    ["Model","Full","Trimmed","Names · picked","Names · matched","Cut / other / missing / unsent"]),
    models.map(m=>{
      const full=uiResults("six",m),d=same?remote.stats.six_shared[m]:full,a=d.paired,raw=Object.values(full.all);
      const excluded=["limit","other","unreturned","unsubmitted"].map(q=>raw.reduce((v,s)=>v+(s.categories[q]||0),0)).join(" / ");
      return [lookup[m],fraction(a.full.hit,d.common),fraction(a.trim.hit,d.common),
              fraction(a.names.selected,d.common),fraction(a.names.hit,d.common),excluded];
    }));
  markRow("sixScores");
  if(same){
    text("sixNote",t("34 组里，两条 GPT 通道只看名字时，Astra 填对 26 次，GPT‑5.4 填对 15 次。给出精简定义，两者均为 34 次。",
      "On these 34 sets, names alone gave 26 complete matches for Astra and 15 for GPT‑5.4. Both matched all 34 with trimmed definitions."));
    return;
  }
  const s=uiResults("six","gpt-5.4").all;
  text("sixNote",t("只看名字时，Astra 选对 48 次，填对 37 次。GPT‑5.4 选对 47 次，填对 19 次。给出定义后，两组都答对 48 次。精简定义让两条通道各少报 "+
     num(s.full.input_tokens-s.trim.input_tokens)+" 个输入 token。",
     "Names alone gave Astra 48 correct choices and 37 complete matches. GPT‑5.4 had 47 and 19. Both matched all 48 with either schema. Trimming saved "+
     num(s.full.input_tokens-s.trim.input_tokens)+" reported input tokens per route."));
  };
  $("sameCases").onchange=updateSix; updateSix();
  const native=models.map(m=>[m,rowsIn("six",m).filter(r=>r.native_call===true).length]).filter(row=>row[1]);
  const nat=native.map(([m,n])=>lookup[m]+" × "+n).join(", ");
  writeLines("channel",[
    ["本轮用文本约定请求格式，没传原生 tools 参数。六选一里仍有响应带了原生工具调用字段（"+nat+"）。这类响应没有交给工具。空文本不说明会选哪一项。",
     "We requested JSON as text and sent no native tools array. Some six-way replies still included native tool calls ("+nat+"). No call was forwarded. Empty text cannot tell us which choice the model intended."],
    ["DeepSeek 的读表题换了四种清单和提示，输入计数都为 177。我们把原来的两段文字放进单条用户消息，再分别设两档输出上限。下表沿用缺目标对照中的 36 个位置。",
     "Four versions of the worksheet task all reported 177 input tokens on the DeepSeek route. We repeated the same 36 shortlist positions with one message and two requested output caps."]
  ]);
  const dm="deepseek-v4.1-flash-1214";
  remoteTable("relayScores",t(["消息 · 输出上限","实收","截断","明确退出¹","目标在内时答对"],
    ["Messages · cap","Replies","Cut","Explicit opt-out¹","Match if present"]),
    [["trap",144,t("分两条","Split")],["relay",144,t("合一条","Single")],["relay",512,t("合一条","Single")]].map(([p,n,label])=>{
      const gs=uiResults(p,dm,n).all,rs=Object.values(gs);
      return [label+" · "+n,fraction(rs.reduce((a,s)=>a+s.received,0),36),
        rs.reduce((a,s)=>a+(s.categories.limit||0),0),
        fraction(gs.choice.no_match,gs.choice.received),
        fraction(gs.present.hit+gs.choice_present.hit,gs.present.received+gs.choice_present.received)];
    }));
  text("channelNote",t("¹ 只计缺少目标且允许退出的条件。","¹ Only when the target was absent and opting out was allowed.")+" "+$("channelNote").textContent);
  const stat=remote.stats;
  writeLines("portNotes",[
    ["Compatible API · "+num(stat.positions)+" 个位置，"+num(stat.unique)+" 个不同请求。发出 "+num(stat.sent)+" 个，实收 "+num(stat.received)+" 条。候选和提示相同的四个位置复用本地记录。模型 ID 来自兼容端响应。",
     "Compatible API · "+num(stat.positions)+" positions, "+num(stat.unique)+" distinct requests planned, "+num(stat.sent)+" sent, "+num(stat.received)+" replies. Four repeated positions reuse identical saved requests. The model IDs come from the compatible endpoint."],
    ["未发送 "+stat.unsubmitted+" 个，另有 "+stat.unreturned+" 个没有回复记录。"+stat.cache_conflicts+" 份回执的缓存计数互相冲突，保留为空。"+stat.above_cap+" 份回执报告的输出用量高于请求上限。",
     stat.unsubmitted+" were not sent. Another "+stat.unreturned+" have no reply on file. "+stat.cache_conflicts+" cache counts conflicted and are left null. "+stat.above_cap+" replies reported output use above the requested limit."],
    ["缺测不记成答错。已返回的截断、非指定格式和其他结束状态保留在分母里。缓存字段未报告时为 null。完整模型名、逐次用量和缺测位置在下载里。",
     "Absent replies are excluded. Cutoffs, invalid formats and other finish states stay in the denominator. Unreported cache counts are null. The download includes requested and returned IDs, usage and missing positions."],
    ["本页只记录请求能否对上题目。原生调用内容、截断片段和其他工具标记不展示。复算时可用固定版本的清单再做一次参数校验。",
     "This checks proposed requests against the task. Native call bodies, incomplete snippets and tool markup are omitted. The offline replay can verify schemas again with the pinned manifests."]
  ]);
  $("proxyModel").onchange=receiptView;
  $("trapCase").onchange=receiptView;
  $("canSkip").onchange=receiptView;
  $("hasTarget").onchange=receiptView;
  $("longModel").onchange=longView;
  $("longCase").onchange=longView;
  $("dumpRemote").onclick=()=>download("roamloop-compatible.json",{...remote,tasks:DATA.cases});
  $("catalogNow").onclick=()=>show(true);
}
