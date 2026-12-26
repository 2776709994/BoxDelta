"""Render a static walk-through using captured files only. Run from a clean checkout."""
import csv, json, html
from pathlib import Path
from verify import ROOT, assess, load, read, digest

D=ROOT/'docs'
P=D/'pilot'
report=load(P/'review.json')
line=next(row for row in report['rows'] if row['id']=='R17')
note=next(row for row in load(P/'notes.json') if row['id']==line['id'])
order=next(row for row in load(P/'orders.json') if row['order']==note['order'])
raw=load(P/'raw.json')
reply=next(row for row in raw['records'] if row['id']==line['id'])
receipt=load(P/'receipt.json')
meta=raw['meta']
with (P/'review.csv').open(encoding='utf-8-sig',newline='') as f:
    sheet=next(r for r in csv.reader(f) if r[0]==line['id'])
samples={name:assess(D/name,legacy=name=='before') for name in ['pilot','second','third','before']}
first,second,third,before=samples.values()
assert digest(D/'before/raw.json')==digest(D/'second/raw.json')
assert (order['ordered'],line['received'],line['damaged'],line['review_fen'])==(8,7,1,17000)
assert sheet[8]=='17000' and line['draft'] in read(P/'requests.txt')
def money(fen): return f'¥{fen/100:.2f}'
def enc(s):return html.escape(str(s))
def get(d,rid):
    return next(r for r in load(D/d/'review.json')['rows'] if r['id']==rid)
bad=get('before','H11')
good=get('second','H11')
assert good['status']=='hold' and not good['draft'] and good['review_fen'] is None
assert bad['review_fen']==9140 and bad['raw']==good['raw']
parts=''.join('<div class="piece '+kind+'"><b>'+mark+'</b>'+caption+'</div>' for kind,mark,caption in
    [('ok','✓','完好')]*6+[('broken','!','漏水'),('lost','–','少到')])
fingerprints=''.join(f'<div class="hash"><a href="pilot/{e["file"]}">{e["file"]}</a><code>{e["sha256"]}</code></div>' for e in receipt['outputs'])
table=''.join(f'<tr><td><a href="{name}/review.html{link}">{title}</a></td><td>{d["messages"]}</td><td>{d["correct"]} / {d["eligible"]}</td><td>{len(d["wrong"])}</td><td>{len(d["missed"])}</td><td>{money(d["review_fen"])}</td></tr>' for name,title,d,link in [('pilot','开发样例',first,'#R17'),('second','修复复测',second,'#H11'),('third','新一批',third,'#T06')])
examples=[first,second,third]
total=lambda k:sum(d[k] for d in examples)
assert total('correct')==31 and total('eligible')==36 and sum(len(d['wrong']) for d in examples)==0
page="""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="箱差把收货留言与订单逐笔核对。用真实本地 Spark 运行记录查看少到、破损和退款重复报账。">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'">
<title>箱差 BoxDelta · 一条收货留言的去向</title>
<style>
:root{--forest:#103e34;--ink:#193e36;--green:#14684f;--lemon:#f8c859;--line:#d7e0d8;--paper:#f3f4ed;--muted:#506961;--brick:#a7402d}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif}
header{background:var(--forest);color:white}nav,main,footer{width:min(1160px,92vw);margin:auto}nav{min-height:68px;display:flex;align-items:center;gap:24px}nav a,nav a:visited{color:#eef6ee;text-decoration:none;font-size:14px}nav a:first-child{display:flex;align-items:center;gap:9px;margin-right:auto;font-weight:850;font-size:21px;letter-spacing:-.7px}nav svg{width:31px}
a{color:var(--green);text-underline-offset:4px;text-decoration-thickness:1px}a:hover{text-decoration:underline}a:focus-visible,button:focus-visible{outline:3px solid #dc9127;outline-offset:3px}
.hero{display:grid;grid-template-columns:1.12fr 1fr;gap:44px;margin:46px 0 36px;align-items:center}
h1,h2,h3,p{margin:0}h1{font-size:clamp(32px,3.65vw,52px);letter-spacing:-1.5px;line-height:1.24;margin:13px 0 18px}h2{font-size:clamp(23px,2.6vw,34px);letter-spacing:-1px;line-height:1.4;margin:9px 0}h3{font-size:16px;margin-bottom:6px}
p{max-width:52em}p+p{margin-top:9px}.hero p{color:var(--muted);max-width:32em}.eyebrow,.num{font-weight:750;font-size:13px;color:var(--green);letter-spacing:.5px}.num{font:700 13px/1 monospace;background:var(--lemon);color:var(--forest);padding:7px 10px;border-radius:5px;display:inline-block;margin-right:8px}
.actions{display:flex;align-items:center;gap:15px;margin-top:20px;flex-wrap:wrap}.button,button{display:inline-block;background:var(--forest);color:white;font-size:15px;font-weight:650;padding:10px 17px;border-radius:8px;border:0;text-decoration:none;cursor:pointer}button:hover,.button:hover{background:var(--green);text-decoration:none}button:disabled{opacity:.6;cursor:wait}
.card{border:1px solid var(--line);background:#fff;border-radius:16px;padding:25px;min-width:0}.parcel{position:relative;box-shadow:0 8px 0 #e3e7da;border-top:7px solid var(--lemon)}
.kicker,.total{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.kicker{font-weight:700}.kicker span{color:var(--muted);font-size:14px;font-weight:500}
.pieces{display:grid;grid-template-columns:repeat(4,1fr);gap:9px;margin:17px 0}.piece{border-radius:8px;background:#e7f3e8;text-align:center;padding:6px 0 9px;color:var(--green);font-size:12px}.piece b{font:700 22px/1.25 system-ui;display:block}.piece.broken{background:#fff0e9;color:var(--brick)}.piece.lost{background:#fff9e7;color:#7a4c06;border:1px dashed #cd9234}
.total{padding-top:12px;border-top:1px dashed #acbbb3;font-size:15px}.total b{font-weight:780;font-size:24px}.strip{border-block:1px solid #cad6ca;padding:16px 0;display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;font-size:14px}.strip a{font-weight:650;text-decoration:none}
section{scroll-margin-top:20px;padding:40px 0;border-bottom:1px solid #cad6ca}
section>p,.card p,small{color:var(--muted)}.duo{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:20px}
blockquote{margin:15px 0 0;border-left:4px solid var(--lemon);background:#fff7df;border-radius:0 8px 8px 0;padding:14px 16px;font-weight:600}
code,pre{font-family:ui-monospace,Consolas,monospace;overflow-wrap:anywhere;font-size:13px}pre{padding:18px 20px;border-radius:10px;margin:12px 0;background:#102f2a;color:#f3faeb;white-space:pre-wrap;line-height:1.65}
.dark{background:var(--forest);color:white;border-color:var(--forest)}.dark a{color:var(--lemon)}.dark p,.dark small{color:#d0e3d9}.dark h3{color:#ffe29a}.footlink{margin-top:15px;display:flex;gap:17px;flex-wrap:wrap;font-size:14px}
.hash{display:grid;grid-template-columns:130px 1fr;align-items:center;border-top:1px solid var(--line);padding:11px 0;gap:14px}.hash code{font-size:13px}.hash a{font-weight:650}.verify{margin-top:18px}.verify .kicker{margin-bottom:15px}.verify footer{width:auto;font-size:14px;display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:9px 0 0}
.formula{display:flex;gap:12px;flex-wrap:wrap;align-items:center;background:#e6efdf;border-radius:10px;padding:15px;margin-top:15px;font-variant-numeric:tabular-nums}.formula b{font-size:22px}.number{font-size:32px;letter-spacing:-1px;font-weight:750;margin-bottom:8px}
.red{color:var(--brick)}.board{overflow:auto;padding:14px 22px;margin:18px 0}
table{border-collapse:collapse;width:100%;font-size:15px;white-space:nowrap;text-align:right;font-variant-numeric:tabular-nums}td,th{padding:11px 7px;border-bottom:1px solid var(--line)}td:first-child,th:first-child{text-align:left}th{font-weight:650;color:var(--muted)}tbody tr:last-child td{border:0}
footer{padding:23px 0 48px;color:var(--muted);font-size:14px}p strong{color:var(--ink)}.mono{display:block;color:var(--muted);font-size:12px;margin-top:12px}
@media(max-width:820px){.hero,.duo{grid-template-columns:1fr;gap:15px}.hero{margin:23px 0}.parcel{margin-top:10px}.strip{justify-content:start;gap:14px}section{padding:28px 0}.card{padding:17px}.hash{grid-template-columns:1fr;gap:2px}nav{gap:15px}nav a:first-child{font-size:18px}nav a{font-size:13px}.hash code{font-size:12px}}
@media(max-width:480px){body{font-size:15px}nav a:nth-child(2){display:none}.board{padding:7px 10px}h1{font-size:30px}.formula{gap:4px}.number{font-size:25px}.strip a{font-size:13px}.actions{gap:11px}.button{font-size:14px;padding:9px 12px}.piece{padding:5px}.total b{font-size:21px}.hash a{overflow-wrap:anywhere}}
</style></head><body>
<header><nav><a href="./"><svg viewBox="0 0 36 36" aria-hidden="true"><path d="M2 9 18 1l16 8v18l-16 8L2 27Z" fill="#f5c557"/><path d="m2 9 16 8 16-8M18 17v18M10 5l16 8v7" fill="none" stroke="#163d34" stroke-width="2"/><path d="m5 20 9 4v4l-9-4Z" fill="#163d34"/></svg>箱差 BoxDelta</a><a href="#test">测试结果</a><a href="https://github.com/2776709994/BoxDelta">查看源码 ↗</a></nav></header>
"""
page+=f"""
<main><div class="hero"><div><div class="eyebrow">门店收货复核　/　合成订单演示</div>
<h1>订了 8 个壶，到了 7 个。<br>其中 1 个漏水。</h1>
<p>晚班同事需要核对两件事。一个没到，一个到了却不能用。箱差把收货留言、采购单和核对草稿放在一起，逐笔查证，交班时不用再翻聊天记录。</p>
<div class="actions"><a class="button" href="pilot/review.html#R17">打开这笔收货单　↗</a><a href="#trace">查看计算过程 ↓</a></div></div>
<div class="card parcel"><div class="kicker">玻璃冷壶 <span>R17　/　PO-417</span></div><div class="pieces">{parts}</div>
<div class="total"><span>待核货值　2 件 × ¥85.00</span><b>{money(line['review_fen'])}</b></div>
<small>仅供对账，未发起退款或联系商家。</small></div></div>
<div class="strip"><a href="#trace">01　收货原文</a><a href="#delivery">02　交付文件</a><a href="#check">03　逐笔核算</a><a href="#failure">04　退款误报</a><a href="#test">05　测试结果</a></div>
<section id="trace"><div class="eyebrow"><span class="num">01</span> R17　/　读取留言</div>
<h2>给模型看的，只有这条收货留言</h2>
<p>采购数量、价格和验收答案都留在模型之外。下方展示本机运行后保存的记录，打开网页不会调用模型。</p>
<div class="duo"><div class="card"><h3>收货原文　·　{enc(note['id'])}</h3>
<blockquote>{enc(note['text'])}</blockquote>
<div class="footlink"><a href="pilot/notes.json">留言原件</a><a href="pilot/orders.json">采购单原件</a></div>
<code class="mono">SHA-256　{reply['input_sha256']}</code>
<p style="margin-top:16px">库存系统另存的采购单</p><b>{enc(order['order'])}　{enc(order['product'])}　{order['ordered']} 个 × {money(order['unit_fen'])}</b>
</div><div class="card dark"><h3>Spark-X2.6-1.7B　·　Q4_K_M</h3>
<p>本机 {meta['local_endpoint']}　·　{reply['seconds']:.3f} 秒</p>
<pre>{enc(reply['raw'])}</pre>
<small>完整响应结束　·　输入 {reply['usage']['prompt_tokens']} / 输出 {reply['usage']['completion_tokens']} tokens</small>
<div class="footlink"><a href="pilot/raw.json">原始输出、提示词与版本 ↗</a></div></div></div></section>
<section id="delivery"><div class="eyebrow"><span class="num">02</span> R17 所在批次　/　交付文件</div>
<h2>先找到原文依据，再让程序算钱</h2>
<p>本批共 {len(report['rows'])} 条留言。程序先比对原文和引文，再查数量、重复、售后与冲突。SparkACEHarness 执行本项目的核对程序，生成下列 4 个文件。</p>
<div class="card verify"><div class="kicker">{enc(receipt['implementation'])}<span>reconcile　·　{receipt['seconds']:.3f} 秒</span></div>
<p>读取 orders.json、notes.json、raw.json 和 view.html。原始文件改写 {len(receipt['mutations'])} 项。</p>
<code class="mono">SparkACEHarness　{receipt['commit']}</code>
<div class="footlink" style="margin-bottom:10px"><a href="pilot/receipt.json">查看实际执行回执</a><a href="https://github.com/2776709994/BoxDelta/blob/main/skill/reconcile.py">查看校验规则</a></div>
{fingerprints}
<footer><button id="verify" type="button">核对这 4 个文件</button><span id="status" role="status">与执行回执中的 SHA-256 逐个比对</span></footer></div></section>
<section id="check"><div class="eyebrow"><span class="num">03</span> R17　/　核对结果</div>
<h2>少到 1 个，破损 1 个</h2>
<p>实收 7 个包含漏水的那个。用订单上的 8 减去实收的 7，得到短缺 1 个。再加上损坏的 1 个，合计要查 2 个。</p>
<div class="duo"><div class="card"><h3>从 review.csv 找到 R17</h3>
<p>订购 {sheet[4]}　实收 {sheet[5]}　破损 {sheet[6]}　少到 {sheet[7]}</p>
<div class="formula">（1 + 1）× {money(order['unit_fen'])}　=　<b>{money(int(sheet[8]))}</b></div>
<p style="margin-top:12px">表内金额以分计算，{sheet[8]} 分与网页金额相符。</p></div>
<div class="card"><h3>从 requests.txt 核对询问草稿</h3><blockquote>{enc(line['draft'])}</blockquote><p style="margin-top:12px">草稿没有采购单价或内部留言。需先查验照片与售后进度。</p></div></div>
<div class="actions"><a class="button" href="pilot/review.html#R17">尝试标记并导出交班表 ↗</a><a href="pilot/review.csv">下载核对表</a></div></section>
<section id="failure"><div class="eyebrow"><span class="num">04</span> H11　/　退款误报</div>
<h2>数字对了，也可能重复报账</h2>
<blockquote>{enc(good['message'])}</blockquote>
<div class="duo"><div class="card"><h3>第一次运行　·　挂钟</h3><div class="number red">错误列入 {money(bad['review_fen'])}</div>
<p>模型只摘到“{enc(bad['quote'])}”。初版漏看了后半句的退款申请，生成了多余的询问草稿。</p><div class="footlink"><a href="before/review.csv">初版核对表（保留错误）</a></div></div>
<div class="card"><h3>同一条模型输出　·　修复后</h3><div class="number">暂缓，金额留空</div>
<p>规则改为查整条消息中的售后动作。{enc(good['reason'])}，不再生成询问草稿。</p><div class="footlink"><a href="second/review.html#H11">打开修复后的 H11 ↗</a></div></div></div>
<p style="margin-top:15px">两次使用同一份 raw.json。第二批另有两条经改进后可复核的记录，H01 与 H04 合计 {money(before['missed_fen'])}。总额从 {money(before['review_fen'])} 减去 {money(bad['review_fen'])} 再加回 {money(before['missed_fen'])}，得到 {money(second['review_fen'])}。</p></section>
<section id="test"><div class="eyebrow"><span class="num">05</span> 三批合成样例　/　逐条核对</div>
<h2>36 条有明确答案，程序处理了 31 条</h2>
<p>我们按事先写好的答案逐笔比较。31 条的实收、破损和计算结果均相符，另 5 条被暂缓。其余 44 条应暂缓或去重，均未计入金额。</p>
<div class="card board"><table><thead><tr><th>可打开的结果</th><th>留言</th><th>正确 / 可核</th><th>误列</th><th>漏列</th><th>待核货值</th></tr></thead><tbody>{table}</tbody></table></div>
<p><strong>第三批是在修复后新增的 32 条。</strong> 其中 13 条有明确答案，9 条自动处理，4 条被暂缓。比如 <a href="third/review.html#T06">T06</a> 中，模型把小票的 35 当成实收，原文实际写了 32。程序拦下了这个结果，仍需人来核对。</p>
<p>所有记录均为本次演示编写。样本小，结果不能代表真实门店准确率。每笔金额均需核查实物、订单和售后凭证。页面没有发消息或支付的功能。</p></section></main>
<footer>箱差 BoxDelta　·　个人参赛作品　·　<a href="https://github.com/2776709994/BoxDelta#readme">运行方法、原始记录与局限</a></footer>
"""
page+="""
<script>
const button=document.getElementById('verify'),statusLine=document.getElementById('status')
button.addEventListener('click',async()=>{
 button.disabled=true
 try{
   if(location.protocol==='file:'||!window.crypto?.subtle)throw Error('请通过 HTTPS 或本机服务打开，也可在项目中运行 python verify.py')
   const get=async url=>{const r=await fetch(url,{cache:'no-store',credentials:'omit'});if(!r.ok)throw Error('无法读取 '+url);return r}
   const proof=await (await get('pilot/receipt.json')).json()
   const files=['review.json','review.csv','review.html','requests.txt']
   let n=0
   for(const f of files){
     statusLine.textContent='正在检查 '+f
     const raw=await (await get('pilot/'+f)).arrayBuffer()
     const fp=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),v=>v.toString(16).padStart(2,'0')).join('')
     if(fp!==proof.outputs.find(x=>x.file===f)?.sha256)throw Error('校验值不符 '+f)
     n++
   }
   statusLine.textContent=n+' / 4 文件与执行回执一致。仍需人工核对收货事实。'
 }catch(error){statusLine.textContent=error.message}finally{button.disabled=false}
})
</script></body></html>
"""
out=D/"index.html"
if out.exists():
    if read(out)!=page:raise SystemExit("Use a new, empty destination for a changed page.")
    print("Page matches captures.")
else:
    with out.open("x",encoding="utf8",newline="\n") as f:f.write(page)
    print("Page generated from verified outputs.")
