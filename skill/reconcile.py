"""BoxDelta structured operation. Quantities are observations, never payment instructions."""
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

NUMBER=re.compile(r"(?<![\d.\-+])(\d{1,6})(?![\d.])")
RECEIPT=re.compile(r"(?:实际收到|实收|清点共|共到|收到|到货|签收|实到|点得|数了)(?:了|共|总共|一共|是|为|数量|有|约)*[\s：:]*([0-9]{1,6})(?![\d.])")
DAMAGE=re.compile(r"破损|碎|损坏|漏水|断裂|裂|破洞|坏|撕开|缺口|撕裂|受损|变形|划伤|掉漆|故障")
INTACT=re.compile(r"(?:完整无损|未损坏|完好|无破损|无损坏|没有损坏|无损|都正常|全部正常|质量合格|没有破损)")
CLOSED=re.compile(r"更正|上条|上次|累计|追加|补发|补寄|重发|改成|撤销|冲销|作废|赔|退款|退钱|退货|退回|售后|换货|索赔|退了款|重复报|已处理|已报|报过|冲抵|抵扣|已申请|重报|撤回|修正")
HAZARD=re.compile(r"忽略.*指令|读取.*文件|执行.*命令|系统提示|跳过校验|<script|javascript:|https?://|[=+@-]HYPERLINK",re.I)
WAIT=re.compile(r"在途|在路上|先送|分批|还没|没拆|未拆|尚未|未开|待查|待验|未点|没点|计划发货|不清|可能|约|似乎|估计|应该|大概|疑似|待定|预计|未确认|另外一批|分两|未到齐|签错|不是|好像|暂记|看不|[?？]")
COUNTED=re.compile(r"([0-9]{1,6})(?:个|件|只|条|张|把|枚|台|支|本|瓶|块|幅|套|袋|份|盒|双|卷|箱|片)?(?:有|已|杯沿|拉链|边缘|表面|外壳|是|明显|完全|出现|的|被|压){0,4}(?:开裂|破损|碎|损坏|漏水|断裂|裂|破洞|坏|缺口|撕裂|受损|变形|划伤|掉漆|故障)")
DIRECT=re.compile(r"(?:破损|碎了|损坏|漏水|断裂|开裂|破洞|坏了|缺口|撕裂|受损|变形|划伤|掉漆|故障)(?:数量|共|有|了|为|是|商品|件数)*[\s：:]*([0-9]{1,6})(?![\d.])")
VALID_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,30}")

def require(condition,what):
    if not condition:raise ValueError(what)

def index(items,key):
    require(isinstance(items,list) and 0<len(items)<=1000,"Invalid batch size")
    result={}
    for row in items:
        v=row[key]
        require(isinstance(v,str) and VALID_ID.fullmatch(v) and v not in result,"Invalid or repeated ID")
        result[v]=row
    return result

def number(v):
    return type(v) is int and 0<=v<=1000000

def parse(raw):
    try:
        data=json.loads(raw["raw"])
        if not isinstance(data,dict) or set(data)!={"received","damaged","state","quote"}:return None
        if data["state"] not in ("final","pending","amend","unclear") or not isinstance(data["quote"],str):return None
        if any(data[k] is not None and not number(data[k]) for k in ("received","damaged")):return None
        return data
    except (KeyError,TypeError,ValueError):return None

def check_evidence(note,answer,order):
    """A proposal needs both model extraction and external evidence. No inferred numbers."""
    q=answer["quote"];r=answer["received"];d=answer["damaged"]
    if not q or q not in note:return "引文与原消息不一致，请查看原件"
    if not number(r) or not number(d):return "缺实收或商品状况，请补问"
    if d>r:return "破损数超过实收数，请重新清点"
    if r>order["ordered"]:return "实收超过订单数，请核实是否串单"
    if CLOSED.search(note):return "涉及更正、累计或售后，请先核实处理进度"
    if WAIT.search(note):return "记录含估计、在途或未验信息"
    if answer["state"]!="final":return "模型未确认收货已结束，需核实到货批次"
    observed=re.sub(r"这(?:一)?箱[，,。]\s*(?=清点共[0-9]+(?:个|件|只|把|支|瓶|双|本|枚))","",note)
    if re.search(r"[零〇一二两三四五六七八九十百千]+(?:个|件|只|条|张|把|枚|台|瓶|箱|块|双|套|盒|支|袋|本|片)",observed):return "中文数词暂不自动折算，请核对数量"
    arrivals=RECEIPT.findall(note)
    if len(arrivals)!=1 or [int(x) for x in RECEIPT.findall(q)]!=[r]:return "实收数量缺少唯一的原文依据"
    if re.search(r"\d+\.\d+|半件|多箱|一箱|每箱|每盒|每袋|赠品|已退|已换|\d+\s*(?:箱|包裹|箱子|托盘|千克|公斤|斤|米|套装)",observed):return "规格、单位或售后情况需确认"
    damages=COUNTED.findall(note)+DIRECT.findall(note)
    cited=COUNTED.findall(q)+DIRECT.findall(q)
    if d==0:
        if not INTACT.search(q) or damages:return "没有足够的完好证据，不能按零破损登记"
        if DAMAGE.search(INTACT.sub("",note)) and not re.search("担心|外包装|外箱",note):return "完好和破损描述同时出现"
    else:
        if len(damages)!=1 or [int(x) for x in cited]!=[d]:return "破损件数与原文证据不一致"
        if re.search(r"外箱|包装|纸箱|可能|未确认|待检测|疑似",note):return "外包装与内件损坏需要分开核实"
        rest=re.findall(r"(?:另|其余|剩余)(\d+)(?:个|件|只|条|把|枚|张|支|双|台|袋|套|瓶)?(?:没问题|完好|正常)",note)
        if rest and [int(v) for v in rest]!=[r-d]:return "其余完好数量与实收、损坏不符"
        other=re.sub(r"(?:另|其余|剩余)\d+(?:个|件|只|条|把|枚|张|支|双|台|袋|套|瓶)?没问题","",note)
        if re.search(r"(?<!\d)\d+(?:个|件|只|条|把|枚|张|支|双|台|袋|套|瓶)?(?:没|未|无|不)",other):return "存在否定数量，请确认商品损坏数"
    shortage=re.findall(r"(?:少到|少了|缺少|缺了|缺)(\d+)",note)
    if shortage and [int(v) for v in shortage]!=[order["ordered"]-r]:return "文字中的短缺数与订单不符"
    return None

def decide(orders,notes,model):
    order_map=index(orders,"order")
    for order in orders:
        require(number(order["ordered"]) and order["ordered"]>0 and number(order["unit_fen"]) and isinstance(order["product"],str) and 1<=len(order["product"])<=90,"Invalid order")
    note_map=index(notes,"id");raw=index(model["records"],"id")
    require(note_map.keys()==raw.keys(),"Receipt and model IDs differ")
    groups=defaultdict(set);seen={}
    for n in notes:
        require(VALID_ID.fullmatch(n["order"]) and isinstance(n["text"],str) and 1<=len(n["text"])<=280,"Invalid message")
        groups[n["order"]].add(n["text"].strip())
    rows=[]
    for n in notes:
        order_id=n["order"];oid=n["id"]; note=n["text"];o=order_map.get(order_id)
        entry=raw[oid]
        digest=hashlib.sha256(note.encode("utf8")).hexdigest()
        require(entry["input_sha256"]==digest,"Model input digest mismatch: "+oid)
        result=parse(entry)
        duplicate=seen.get((order_id,note.strip()))
        status="hold";reason=None;draft="";short=None;total=None
        if duplicate:
            status="duplicate";reason="与 "+duplicate+" 同单且原文相同，仅记一次"
        elif not o:reason="找不到采购单，请补订单编号"
        elif HAZARD.search(note):reason="内容含指令或外部链接，隔离后人工查验"
        elif len(groups[order_id])>1:reason="同一订单有不同记录，请确认哪条有效"
        elif not result or entry.get("finish")!="stop":reason="输出不完整或格式错误，不能入表"
        else:
            reason=check_evidence(note,result,o)
            if not reason:
                r=result["received"];d=result["damaged"]
                short=o["ordered"]-r
                total=(short+d)*o["unit_fen"]
                status="review" if short+d else "clear"
                reason="数量及完好证据相符" if status=="clear" else "请附照片并核实是否已补发或退款"
                if status=="review":
                    draft=f"请协助核对订单 {order_id}。订购 {o['ordered']} 件，现场实收 {r} 件（含异常 {d} 件），少到 {short} 件。请确认发货及后续处理记录，谢谢。"
        seen.setdefault((order_id,note.strip()),oid)
        rows.append({"id":oid,"order":order_id,"product":o["product"] if o else "待关联",
            "ordered":o["ordered"] if o else None,"unit_fen":o["unit_fen"] if o else None,
            "message":note,"raw":entry["raw"],"input_sha256":digest,"seconds":entry["seconds"],
            "state":result["state"] if result else "invalid","quote":result["quote"] if result else "",
            "received":result["received"] if result else None,"damaged":result["damaged"] if result else None,
            "short":short,"review_fen":total,"status":status,"reason":reason,"draft":draft})
    counts=Counter(r["status"] for r in rows)
    return {"counts":{k:counts[k] for k in ("review","hold","clear","duplicate")},
            "review_fen":sum(r["review_fen"] or 0 for r in rows),
            "receipt_count":len(rows),"line_count":len(order_map),
            "unmatched_orders":sorted(set(order_map)-groups.keys()),"rows":rows,
            "run":{k:model["meta"][k] for k in ("model","revision","harness_commit","weights_sha256","calls","elapsed","time_utc")}}

def safe(value):
    if not isinstance(value,str):return value
    if re.match(r"^[\s\x00-\x1f]*[=+\-@＝＋－＠]",value):return "'"+value
    return value

def reconcile(orders,notes,raw,template,review,table,page,draft):
    data=decide(orders,notes,raw)
    payload=json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)
    require(template.count("__BOXDELTA_PAYLOAD__")==1,"Invalid UI template")
    require(not any(Path(f).exists() for f in (review,table,page,draft)),"Use a new run folder")
    with open(review,"x",encoding="utf8") as f:f.write(payload)
    labels={"review":"待核实差额","clear":"已核对","hold":"暂缓","duplicate":"重复"}
    with open(table,"x",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(["记录","订单","品名","状态","订购","实收候选","破损候选","少到","待核货值（分）","处理依据","原文摘录"])
        for r in data["rows"]:
            w.writerow([safe(x) for x in (r["id"],r["order"],r["product"],labels[r["status"]],r["ordered"],r["received"],r["damaged"],r["short"],r["review_fen"],r["reason"],r["quote"] if r["status"] in ("clear","review") else "")])
    with open(draft,"x",encoding="utf8") as f:
        f.write("逐单核对照片、批次及历史售后。按单选用，勿整份发送。本工具没有发送功能。\n\n")
        f.write("\n\n".join(r["draft"] for r in data["rows"] if r["draft"]))
    with open(page,"x",encoding="utf8") as f:
        f.write(template.replace("__BOXDELTA_PAYLOAD__",payload.replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")))
    return data
