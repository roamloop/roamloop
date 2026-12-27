"""English presentation for the A02 replay. Keep reports, input tables and replies intact."""
from __future__ import annotations

import json
from . import page


TITLE = "Does the new model still need this skill?"
HTML = [
    ('模型升级，还要装这个 Skill 吗？', TITLE, 2),
    ('还需要它吗', 'Model upgrade review'),
    ('测自己的 Skill', 'Test your skill'),
    ('打开结果', 'Open report'),
    ('返回示例', 'Back to examples'),
    ('直接答对 3/36，交给 SQL 算对 5/36。换张表还能对几次？ →',
     'Direct answers got 3/36 right and SQL got 5/36. What if prices change?&nbsp;→'),
    ('选择测试', 'Choose a comparison'),
    ('任务集', 'Task set'),
    ('主测', 'Main set'),
    ('留出题', 'Holdout set'),
    ('各组交付结果', 'Results by condition'),
    ('逐题看原件', 'Inspect a task'),
    ('上一题', 'Previous task'),
    ('选择任务', 'Choose a task'),
    ('下一题', 'Next task'),
    ('输入表格', 'Input table'),
    ('<div id="table"', '''<details id="original"><summary>Original prompt in Chinese</summary>
     <p id="prompt" lang="zh-CN"></p></details><div id="table"'''),
    ('实际交付', 'Model responses'),
    ('模型版本', 'Model version'),
    ('切换试次', 'Choose a run'),
    ('试试只给表头和类型', 'Do queries improve if the model sees only column names and types?'),
    ('输入量、耗时和费用', 'Tokens, time and cost'),
    ('class="content scroll" id="fees"', 'class="content scroll" id="fees" tabindex="0" aria-label="Resource use by condition"'),
    ('指南原文、版本和判断方法', 'Instructions, models and scoring'),
    ('换成自己的指南和题目', 'Test a skill on your own tasks'),
    ('在完整源码的 projects/A02 目录运行命令。选择本地文件只用于计算任务数和生成命令。网页不会运行模型。',
     'Choose files to check their format, count runs and prepare commands. Files stay on this device. '
     'The page never runs a model. Download the <a href="README.en.md">code and data</a>, '
     'unzip the archive and open <code>projects/A02</code> in a terminal.'),
    ('题库文件（JSON）<input type="file" id="tasks" accept=".json">',
     'Tasks (JSON)<span class="picker"><span aria-hidden="true">Choose tasks</span>'
     '<input type="file" id="tasks" aria-label="Choose tasks (JSON)" accept=".json" aria-describedby="tasksName"></span>'
     '<span class="filename" id="tasksName" aria-live="polite">No file selected</span>'),
    ('指南（Markdown）<input type="file" id="skill" accept=".md,.txt">',
     'Skill instructions (Markdown)<span class="picker"><span aria-hidden="true">Choose guide</span>'
     '<input type="file" id="skill" aria-label="Choose guide (Markdown)" accept=".md,.txt" aria-describedby="skillName"></span>'
     '<span class="filename" id="skillName" aria-live="polite">No file selected</span>'),
    ('快照数', 'Model versions'),
    ('两个版本', 'Two versions'),
    ('一个版本', 'One version'),
    ('运行方式', 'Run mode'),
    ('MLX 本地权重', 'Local weights (MLX)'),
    ('兼容端点 · 仅预估', 'Compatible API · estimate only'),
    ('复制命令', 'Copy commands'),
    ('复制题库为 cases.json，指南为 guide.md。模型路径换成自己的目录。导入 score 导出的 report.json 即可逐题回放。兼容端的计划不会联网，实际请求请先看 <a href="README.md">使用说明</a>。',
     'For custom inputs, save a copy of the tasks as <code>cases.json</code> and the instructions as '
     '<code>guide.md</code>. For local runs, install MLX and MLX LM, supply your own weights and replace '
     'the model paths. Use fresh output files. Open the <code>report.json</code> from '
     '<code>score</code> here to review the responses. The API estimate sends no requests.'),
    ('导出本组记录', 'Export this set'),
    ('<a href="README.en.md">English guide</a><a href="README.md">复跑说明</a>',
     '<a href="README.en.md">Replay guide and source code</a>'),
]


# Reading aids for the bundled examples only. Never look up imported tasks by ID.
# The original Chinese prompt remains available beside each table.
EXAMPLES = {
    'D01': ('Reopened pickups',
            'Use the highest revision for each code. Keep only codes still awaiting pickup (待取). Sort them as text and preserve leading zeros.',
            ['Pickup code', 'Revision', 'Status']),
    'D02': ('Wednesday rooms',
            'On Wednesday (周三) afternoons (下午) only, replace North Hall (北厅) with South Hall (南厅). List every hall in the original row order.',
            ['Day', 'Time', 'Hall']),
    'D03': ('Net shipments',
            'Count completed handoffs (已交接) only. Subtract returns from shipments. Give whole units for teal (青), then white (白).',
            ['Color', 'Status', 'Sent', 'Returned']),
    'D04': ('Billable minutes',
            'For each billable row (计费), subtract the start time and break from the end time. Give total minutes for team 甲, then team 乙.',
            ['Team', 'Start', 'End', 'Break', 'Category']),
    'D05': ('Repeat payments',
            'Keep the first row for each transaction ID. Add payments (收入) and subtract refunds (退款). Give net cents for order 甲, then order 乙.',
            ['Order', 'Transaction', 'Type', 'Cents']),
    'D06': ('Free shipping',
            'Free shipping starts at 100 yuan for the outer zone (外) and 60 for the inner zone (内). Rush orders (加急) always pay. List eligible IDs in row order.',
            ['ID', 'Zone', 'Yuan', 'Service']),
    'D07': ('Duplicate names',
            'A name and class together identify one student. Process signups (报名) and withdrawals (撤回) in order. Give final counts for class 1, then class 2.',
            ['Name', 'Class', 'Event']),
    'D08': ('Lowest total cost',
            'Order 40 units for delivery within five days. Multiply each unit price by 40 and add shipping once. Return the cheapest eligible vendor code as text and the total in whole cents.',
            ['Vendor', 'Unit price (¢)', 'Shipping (¢)', 'Days']),
    'D09': ('Remove one suffix',
            'For files (文件) only, remove one trailing .bak if present. Match case exactly. List all names in order, including directories.',
            ['Type', 'Name']),
    'D10': ('Expense limits',
            'With a receipt (有票), reimburse the lower of the cost and the limit for that row. Otherwise pay zero. Give totals in whole yuan for 甲, then 乙.',
            ['Person', 'Cost (yuan)', 'Limit (yuan)', 'Receipt']),
    'D11': ('Room bookings',
            'List rooms free for the full 12:00–12:30 meeting, in row order. Other bookings can end at 12:00 or start at 12:30.',
            ['Room', 'Booked from', 'Until']),
    'D12': ('Boxes by color',
            'Pack only items that passed inspection (合格). Each box holds up to six items of one color. Give the minimum box counts for blue (蓝), then red (红).',
            ['Color', 'Units', 'Inspection']),
    'H01': ('Repeat loans',
            'All books start on the shelf. Process loans (借出) and returns (归还) in order. List outstanding IDs in ascending order, keeping leading zeros.',
            ['Book ID', 'Event']),
    'H02': ('Page numbers',
            'Add two to main text (正文) page numbers from page 3 onward. Leave the appendix unchanged. Give all final page numbers in order.',
            ['Section', 'Page']),
    'H03': ('Ticket follow-up',
            'Use channel A only. List ticket IDs in row order where the reply took over 30 minutes or no reply arrived (未回复).',
            ['ID', 'Channel', 'Minutes']),
    'H04': ('Pack sizes',
            'One pack (包) holds 12 sheets. Exclude void rows (作废). Give total sheet counts for 甲, then 乙.',
            ['Group', 'Amount', 'Unit', 'Status']),
    'H05': ('Overnight shifts',
            'Each shift lasts less than 24 hours. An earlier end time means the next day. Give the length of each shift in whole minutes, in row order.',
            ['Start', 'End']),
    'H06': ('Refunds',
            'Count only approved (批准) refunds (退款). Give total cents for payment channel 甲, then 乙.',
            ['Channel', 'Method', 'Cents', 'Status']),
}


# Match complete string literals so repeated words cannot alter other messages.
COPY = {
    '旧版': 'Older', '新版': 'Newer',
    '不加指南': 'No guide', '完整指南': 'Full guide', '短提醒': 'Reminder',
    '直接作答': 'Direct', '先列算式': 'Worksheet', '交给 SQL': 'SQL query',
    '各自模板': 'Native templates', '相同输入': 'Same input', '让工具算': 'Tools',
    '官方端点': 'Official API', '本地权重': 'Local weights', '本机服务': 'Local server',
    '第三方兼容端': 'Compatible third-party API', '模拟记录': 'Simulated data',
    '交付正确': 'Correct', '项数不符': 'Wrong number of items',
    '内容或顺序不符': 'Wrong value or order', '类型不符': 'Wrong data type',
    '格式不符': 'Invalid format', '超出长度': 'Length limit reached', '超时': 'Timed out',
    '执行出错': 'Execution failed', '未交付': 'No response', '查询未完成': 'Query failed',
    '保留': 'keep the guide', '可精简': 'consider shortening the guide',
    '样本不足': 'too few examples', '未配齐': 'incomplete pairs',
    '主测': 'Main set', '复用题': 'Reused holdout', '留出题': 'Holdout set',
    '导入的记录': 'Imported report',
    '同一张表，换个算法会好些吗？': 'Does using SQL improve the answer?',
    '模型升级，还要装这个 Skill 吗？': TITLE,
    '同一个新版模型，一次直接报答案，一次可以列算式，一次让它写查询，交给 SQLite 算。':
        'The newer model answered the same tasks three ways. It gave a direct answer, showed its calculations on a worksheet or wrote a query for SQLite to run.',
    '把同一道题分别交给模型，比较空白提示与加上指南后的交付。':
        'Compare answers to the same tasks with and without the skill guide.',
    '另试了一句短提醒。': ' We also tried a short reminder.',
    '正确 / 尝试': 'Correct / attempts', '未记账': 'Unrecorded', '无外部费': 'No API fee',
    '条件': 'Condition', '输入 token': 'Input tokens', '输出 token': 'Output tokens',
    '生成秒数': 'Generation (s)', '人工介入': 'Human actions', '调用费': 'API fees',
    '按所有尝试加总，包含未交付的记录。生成时间不含 SQL 执行。人工介入只计任务内协助，本地运行另耗设备时间和电量。':
        'Totals include failed attempts. Generation time excludes SQL execution. Human actions count assistance during a task. Local runs also use device time and electricity.',
    '查看原题': 'Inspect the task', ' 点': ' pp', '，区间 ': ' · 95% interval ', ' 至 ': ' to ', '缺配对': 'No paired runs',
    '查看换过的表': 'Inspect the changed tables',
    '没有通过的查询': 'No queries passed',
    '原表上答对的 ': 'We reran the ',
    ' 条查询，各改一行、再另加一行，分别跑一次。只有两次都对才算通过。':
        ' successful queries twice. One test changed a row. The other added a row to the original table. Each query had to pass both tests.',
    '查询按原样执行。结果、顺序或格式不符均记失败。':
        'Each query ran as written. A wrong value, order or format counted as a failure.',
    '这是看完第一轮结果后加的测试。沿用原题，只跑新版，每次最多 384 token。':
        'This follow-up used the original tasks and the newer model only, with up to 384 tokens per response.',
    '用内存 SQLite ': 'Each run used one read-only query in an in-memory database running SQLite ',
    ' 执行一条只读查询。先列算式的策略取输出最后一行，直接作答的策略要求整段都是答案。':
        '. We scored only the last line of each worksheet and the entire response for direct answers.',
    '观察的是整套交付方式。三组指令和工具有差异，不能把差距都归给工具。':
        'Instructions and tools both varied across groups, so the comparison cannot isolate the effect of the tools.',
    '选对了商家，漏掉了运费': 'Right vendor, missing shipping',
    '40 件货，每件 12 分，另收 20 分运费。新版加了完整指南，仍只报了 480 分。':
        'At 12 cents each, 40 units cost 480 cents. Shipping adds 20, bringing the total to 500. Even with the full guide, the newer model answered 480.',
    '看它怎么算的': 'See the answers for D08',
    '先让任务跑通': 'Check accuracy first',
    '加不加指南，答对的都不到一半。这时比较省了多少字，容易忽略结果本身。':
        'Fewer than half the answers were correct with or without the guide. Review the errors before weighing token savings.',
    '还没凑齐同一道题': 'No matching runs yet',
    '补齐同版本、同种子下不加指南与完整指南的记录，才能比较差别。':
        'Compare runs with and without the full guide using the same task, model version and seed.',
    '把同一段开头放在两个版本前面，输入 token 相同。这改变了新版的原生模板。':
        'Both versions received the same prefix and identical input tokens. This changes the newer model’s native template.',
    '新版用原生模板。': 'Each version used its own chat template. ',
    '两组的正确率都低，先看怎么修。': 'Accuracy was low with and without the guide. ',
    '“让工具算”里有另一组实测。': 'Select Tools to compare direct answers, worksheets and SQL.',
    '当前记录中收到 ': 'Attempts in this set · ', ' 次尝试。': '. ',
    '两版均完成配对。': 'All tasks have paired runs for both versions.',
    '未完整配对，缺项不补零。': 'Some pairs are incomplete. Missing results are left blank.',
    '完整指南减去空白，按题等权。每题内先按种子配对，再把题目重抽一万次，给出 95% 区间。单位为百分点。':
        'Gain is the pass rate with the full guide minus the rate without it, in percentage points (pp). Runs match by seed within each task. All tasks carry equal weight. The 95% intervals use 10,000 bootstrap samples of tasks.',
    '对比': 'Comparison', '实际增益': 'Gain', '成对题数': 'Paired tasks', '新版减旧版': 'Newer minus older',
    '导入结果仅显示原始配对差，重抽区间可查看本地报告。':
        'Imported reports show paired differences here. See the local report for intervals. ',
    '最初的筛选规则给出的判断为“': 'Initial recommendation · ', '”。': '. ',
    '新加的使用建议优先看绝对正确率。本组先修任务，再决定删不删。':
        'Check overall accuracy and resolve the errors before deciding whether to drop the guide. ',
    '小样本里同分也可能来自共同出错。': 'In a small sample, matching scores can mean both methods got the same tasks wrong.',
    '查询复用': 'Reusing SQL queries', '同题回放': 'Imported results', '这一组里': 'What happened',
    '模型记录': 'Model snapshots', '请求 ': 'Requested ', '，返回 ': ' · Returned ',
    '来源为本地量化权重。每题三个固定种子。数据为自制中文工作表，按交付内容、类型和顺序逐项计分。':
        'These runs used local quantized weights and three fixed seeds per task. The original tables are synthetic and in Chinese. Each answer must match the expected values, types and order.',
    '本组原始记录 SHA-256　': 'SHA-256 of the original records · ',
    '应交付　': 'Expected answer  ', '未测': 'Untested',
    '查看查询': 'Show SQL query', '查看工作表': 'Show worksheet',
    '另两张表也算对了': 'Correct on both changed tables', '换表后有错误': 'Failed on changed data',
    '加新行': 'One row added', '改一行': 'One row changed', '应交付 ': 'Expected answer  ',
    '本次编号 ': 'Seed ', '。左右切题保留同一试次。': '. The arrows keep the same seed when available. ',
    '查询原样回放，换表不再请求模型。': 'The same query ran against each table without another model call.',
    '只有交付对象中的 answer 列表完全一致才计分。': 'The answer list must match exactly.',
    '另外做了 108 次。两边都给表名、列名和类型，左边多看原表。每条查询再试两份变体。重新生成和换表复用分开计数。':
        'In 108 additional runs the model saw the table name, column names and data types. Only one group also saw the rows. We tested each query on the original table and two variants without regenerating it.',
    '输入': 'Input', '原表答对': 'Original table', '三表都对': 'All three tables',
    '有原表': 'With rows', '不看原表': 'Without rows',
    '原表有时补充了状态名、日期写法等必要信息。只给结构没有稳定提高通过率。':
        'Rows can reveal details such as status labels and date formats. Hiding the rows did not consistently improve accuracy.',
    ' · 第 ': ' · Seed ', ' 号试次': '', '原表': 'Original', '改行': 'Row changed', '加行': 'Row added',
    '来源为 ': 'Source · ', '。SHA-256　': ' · SHA-256 ',
    '文件结构不匹配。请导入 score 导出的完整结果。':
        'Unexpected report format. Open a complete JSON report exported by score.',
    '题库需为 1 到 500 题组成的 JSON 列表。': 'Use a JSON array of 1 to 500 tasks.',
    '请对照 tasks.json 检查题目、表头与答案列。':
        'Check the task fields, columns, rows and answers against tasks.json.',
    '题号不能重复。': 'Each task needs a unique ID.',
    '试次或编号重复。请先运行 score。': 'Duplicate run or ID. Run score again and open the new report.',
    '交付与答案不符。请先重新评分。': 'A passing response does not match the expected answer. Run score again.',
    '结果超过 30 MiB，请用命令行查看。': 'This report exceeds 30 MiB. Inspect it on the command line.',
    '已载入 ': 'Records loaded · ', ' 条，来源取自文件标注。': '. The source label comes from the file.',
    '无法读取。请选择 score 生成的 JSON 报告。': 'Cannot read this file. Choose a JSON report generated by score.',
    '已导出查询组记录，可用文本编辑器查看。': 'Tool results exported. Open this JSON file in a text editor.',
    '已导出本组，可重新打开。': 'Set exported. Use Open report to review it again.',
    '题库过大。': 'The task file exceeds 4 MiB.',
    '指南超过 64,000 字节。': 'The guide exceeds 64,000 bytes.',
    '指南为空或含模板分隔符。': 'The guide is empty or contains a chat template delimiter.',
    '题库不是有效的 JSON。': 'The task file is not valid JSON.',
    '已复制，记得替换模型目录。': 'Copied. Replace the local model paths before running.',
    '已选中命令，按 Ctrl+C 或 ⌘C 复制。': 'Commands selected. Press Ctrl+C or ⌘C to copy.',
}


PRESENTATION = [
    ("toLocaleString('zh-CN')", "toLocaleString('en-US')"),
    ("+'　/　'+label[src]+' · '+src+'　/　'+tasks.length+' 道题'",
     "+'  /  '+label[src]+'  /  '+tasks.length+(tasks.length===1?' task':' tasks')"),
    ("'换一批数据，'+steady.length+' 条仍算对'",
     "steady.length+' of '+usable.length+' queries still worked'"),
    ("'加上指南，救回 '+wins+' 次'",
     "'Errors fixed by the guide · '+wins"),
    ("matched.length+' 次同题对照中，另有 '+(changed.length-wins)+' 次原本答对，加了指南却交错。'",
     "'We compared '+matched.length+(matched.length===1?' pair':' pairs')+'. The guide also turned '+(changed.length-wins)+' correct '+(changed.length-wins===1?'answer':'answers')+' into errors.'"),
    ("'第 '+(i+1)+' 次'", "'Run '+(i+1)"),
    ("'，合计'+(ms>0?'多用':ms<0?'节约':'相差')+(Math.abs(ms)/1000).toFixed(2)+' 秒'",
     "'. Total time '+(ms>0?'increased by ':ms<0?'decreased by ':'changed by ')+(Math.abs(ms)/1000).toFixed(2)+' s'"),
    ("' 本题 '+fb.length+' 对，完整指南救回 '+rescued+' 次、损失 '+lost+' 次'+span+'。'",
     "' In '+fb.length+(fb.length===1?' paired run':' paired runs')+', the full guide fixed '+rescued+(rescued===1?' error':' errors')+' and introduced '+lost+' more'+span+'.'"),
    ("n+' 题 × '+arms+' 组 × 每组 3 次 × '+versions+' 个版本，共 '+fmt(count)+' 次。'+(local?'使用原生模板。':'命令只预估单个版本，每个版本 '+fmt(count/versions)+' 次。')",
     "n+(n===1?' task':' tasks')+' × '+arms+' conditions × 3 runs × '+versions+(versions===1?' version':' versions')+' = '+fmt(count)+' runs. '+(local?'Each model uses its native template.':'This command estimates one version at a time ('+fmt(count/versions)+' runs).')"),
    ("say('已复制，记得替换模型目录。')",
     "say($('route').value==='local'?'已复制，记得替换模型目录。':'Estimate command copied.')"),
    ("$('copy').onclick=async()=>{", "$('copy').onclick=async()=>{\n $('copy').after($('notice'))"),
    ("$('download').onclick=()=>{", "$('download').onclick=()=>{\n $('download').parentElement.after($('notice'))"),
    ("start(verified)", "start(verified);$('restore').parentElement.after($('notice'))"),
    ("q.id+'　'+q.name", "q.id+' · '+(custom?q.name:examples[q.id][0])"),
    ("$('caseTitle').textContent=q.name;$('ask').textContent=q.ask\n $('table').replaceChildren(tab(q.columns,q.rows))",
     """const info=custom?null:examples[q.id]
 $('caseTitle').textContent=info?info[0]:q.name
 $('ask').textContent=info?info[1]:q.ask
 $('original').hidden=!info
 $('prompt').textContent=info?q.name+' · '+q.ask:''
 $('table').replaceChildren(inputTable(q,q.rows))"""),
    ("sc.append(tab(q.columns,x.rows))", "sc.append(inputTable(q,x.rows))"),
    ("e('pre',x.got||label[x.reason])", "e('p','Query result','minor'),e('pre',x.got||label[x.reason])"),
    ("test.variants.forEach((x,i)=>{", """if(q.id==='D08'&&!test.remained){
            d.append(e('p','The SQL copied the original prices into the query. It still returned 500 cents after the shipping price changed and again when a new vendor joined.'))
          }
          test.variants.forEach((x,i)=>{"""),
    ("e('pre',r.raw))\n        wrap.append(d)", "e('pre',r.raw))\n        d.querySelector('pre').tabIndex=0\n        wrap.append(d)"),
    ("const stamp=++last", """const stamp=++last
 $('copy').disabled=true
 $('command').textContent=''
 $('estimate').textContent='Checking files…'
 $('notice').textContent=''
 for(const id of ['tasks','skill'])$(id+'Name').textContent=$(id).files[0]?.name||'No file selected'
 $('copy').textContent=$('route').value==='local'?'Copy commands':'Copy estimate command'"""),
    ('function start(data){', '''const examples='''+json.dumps(EXAMPLES, ensure_ascii=False, indent=2)+'''
function inputTable(q,rows){
 const table=tab(q.columns,rows)
 if(!custom){
   const keys=examples[q.id][2]
   Array.from(table.tHead.rows[0].cells).forEach((th,i)=>{
     const rawKey=e('span',q.columns[i],'raw-key')
     rawKey.lang='zh-CN'
     th.replaceChildren(e('span',keys[i]),rawKey)
   })
   table.tBodies[0].lang='zh-CN'
 }
 return table
}
function start(data){'''),
    ("if(!custom)design.append(e('h3','完整指南'),e('pre',raw.guide),e('h3','短提醒'),e('pre',raw.short))",
     """if(!custom){
     const guide=e('pre',raw.guide),reminder=e('pre',raw.short)
     guide.lang=reminder.lang='zh-CN'
     design.append(e('h3','完整指南'),e('p','The original Chinese guide asks the model to check row types, identifiers, revisions and exceptions, calculate each row and verify units and output order.'),guide,
       e('h3','短提醒'),e('p','The short version keeps the checks for keys, scope, calculations and output format.'),reminder)
   }"""),
    ("design.append(tab(['对比'", "const stats=e('div',null,'scroll');stats.tabIndex=0;design.append(stats);stats.append(tab(['对比'"),
    ("sc.append(t);box.append(sc)", "sc.tabIndex=0;sc.append(t);box.append(sc)"),
    ("title+'　'+r.grades", "title+' · '+r.grades"),
    ("[j]+'　'+(g[1]", "[j]+' · '+(g[1]"),
    ("label[v]+'　'+r.snapshot", "label[v]+' · '+r.snapshot"),
]


THEME = """/* Keep data tables scrollable without widening the surrounding page. */
:root{--ink:#143e34;--muted:#425c54;--green:#105c50;--line:#d0d9cd;--paper:#fffef9;--back:#faf7ee;--blue:#8d5b25}
html{font:18px/1.55 system-ui,-apple-system,sans-serif}
h1{font-size:clamp(30px,3.35vw,46px);line-height:1.14;letter-spacing:-.035em}
h2{letter-spacing:-.025em}
.intro{font-size:18px;color:var(--ink);max-width:55em;text-wrap:pretty}
.logo{letter-spacing:-.025em}
button,select,input{font-size:16px}
.switch button{white-space:normal;min-height:42px}
.controls .switch button{flex:1 0 auto}
#finding{text-underline-offset:.22em}
.comparison,.split,.paper{background:var(--paper)}
aside{background:#0d443a}
.receipt,.switch,th,pre{background:#eef4eb}
.switch button,th{color:var(--ink)}
.switch button[aria-pressed=true]{background:var(--paper)}
.bar b{min-width:0;background:#dae4dc}
.row{grid-template-columns:98px minmax(0,1fr) auto}
#bars,.bar,.row,.row-title,.row-title h3,.output,.output strong,.output .tag,.content label>*,.content>*,.taskselect,#seeds button{min-width:0;overflow-wrap:anywhere}
#table th,.output th{white-space:normal;overflow-wrap:normal}
.raw-key{display:block;color:var(--muted);font-size:15px;font-weight:500;white-space:nowrap}
#table td,.output td{word-break:keep-all;overflow-wrap:normal}
#original{border:0;margin:0 0 16px}
#original summary,.output summary{font-size:16px;padding:10px 0;color:var(--green)}
#original p{margin:0 0 10px}
#out details pre{max-height:18em}
#seeds{flex-wrap:wrap}
#design td,#fees td,#maskview td{overflow-wrap:normal}
#design th,#maskview th{white-space:normal}
#design td:nth-child(2){min-width:9em}
#fees td{min-width:6em}
#fees td:last-child{min-width:8em}
#fees th{white-space:normal}
#fees table{margin-bottom:16px}
#prompt,#ask,.note,#detailLine,#notice,.error{overflow-wrap:anywhere}
.picker{display:inline-flex;align-items:center;position:relative;padding:8px 12px;border-radius:8px;background:#e1eee8;color:var(--green);font-weight:600;font-size:16px;min-height:44px;width:fit-content}
.picker input{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer}
.picker:focus-within{outline:3px solid #a04b12;outline-offset:3px}
.picker:hover{background:#d0e6dd}
.filename{color:var(--muted);font-size:16px}
#notice:not(:empty){margin:12px 0}
#task{padding-inline:8px}
#fees{padding-bottom:10px;margin-bottom:14px}
#fees td:first-child,#fees th:first-child{position:sticky;left:0;background:var(--back)}
#fees th:first-child{background:#eef4eb}
#fees td:first-child{min-width:8em;max-width:9em}
@media print{#notice{display:none}}
@media(max-width:740px){
 .controls .switch,.controls select{width:100%}
 .controls .switch button{flex:1 1 0;padding:6px}
 .controls .switch button:first-child{flex-grow:1.45}
 .controls .switch button:last-child{flex-grow:.7}
}
@media(max-width:570px){
 .subline{margin-top:14px}
 h1{font-size:clamp(26px,7.5vw,32px)}
 .intro{font-size:17px}
 .row{grid-template-columns:86px minmax(0,1fr) auto;gap:6px}
 .row span{line-height:1.3}
 .bar{gap:1px}
 .row-title h3,.row-title .minor{width:100%}
 #seeds{width:100%}
 #seeds button{flex:1 1 auto}
 #table th,.output th{font-size:15px;line-height:1.35}
 #table th,#table td,.output th,.output td{padding:7px 6px}
 #design td:nth-child(2){min-width:6em}
 .content label{display:grid;grid-template-columns:minmax(0,1fr)}
 #fees td:first-child{min-width:6em;max-width:7em}
}
@media(max-width:390px){
 .controls .switch button{padding:6px 4px}
 #table th,.output th{padding-inline:4px}
}
@media print{aside{background:white;color:var(--ink)}}
"""


def apply(assets: dict[str, bytes]):
    tasks = json.loads(assets['tasks.json'])
    if (set(EXAMPLES) != {q['id'] for q in tasks} or
            any(len(q['columns']) != len(EXAMPLES[q['id']][2]) for q in tasks)):
        raise ValueError('A02 example notes do not match the bundled tasks')
    rules = [(old, new, 1) for old, new in PRESENTATION]
    rules += [(f"'{old}'", json.dumps(new, ensure_ascii=False)) for old, new in COPY.items()]
    page(assets, HTML, extra={'board.js': rules}, theme=THEME)
