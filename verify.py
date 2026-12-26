"""Independent checks for the three synthetic datasets. No inference or network access."""
import argparse
import csv
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parent
ACE=Path(os.environ.get("SPARK_ACE_ROOT",ROOT.parent/"spark-ace-harness"))
SAMPLES={"R":("sample","key"),"H":("evaluation/second","second-key"),"T":("evaluation/third","third-key")}
LABELS={"review":"待核实差额","clear":"已核对","hold":"暂缓","duplicate":"重复"}
MODELSHA="7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7"
REV="547ea7e236a6021ff027eab8e393f1bc38b6de81"
COMMIT="241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6"

def check(ok,reason):
    if not ok:
        raise ValueError(reason)

def read(file):
    return file.read_text(encoding="utf-8-sig")

def load(file):
    return json.loads(read(file))

def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def table(items,id):
    result={item[id]:item for item in items}
    check(len(result)==len(items),f"Duplicate {id}")
    return result

def assess(directory,legacy=False,verify_ace=False):
    """Verify byte hashes and cross-check all deliverables before scoring."""
    receipt=load(directory/'receipt.json')
    check(receipt["commit"]==COMMIT and receipt["operation"]=="reconcile" and receipt["mutations"]==[],"Harness metadata")
    ins={"raw.json","view.html","orders.json","notes.json"}
    outs={"review.json","review.csv","review.html","requests.txt"}
    perms={k:[f for p in receipt["authorizations"] if p["tool"]==k for f in p["files"]] for k in ("read","write")}
    check(set(p["tool"] for p in receipt["authorizations"])=={"read","write"},"Permissions")
    for kind,expected,tool in (("inputs",ins,"read"),("outputs",outs,"write")):
        files=table(receipt[kind],"file")
        check(files.keys()==expected and sorted(perms[tool])==sorted(expected),kind)
        for name in files:
            check(files[name]["sha256"]==digest(directory/name),f"Checksum mismatch: {name}")
    skill=ROOT/("evaluation/first-version" if legacy else "skill")
    scripts=table(receipt["executor"],"file")
    check(set(scripts)=={"reconcile.py","operations.json","execute.py","tabular.py"},"Unexpected code")
    for name,source in scripts.items():
        if name in {"reconcile.py","operations.json"}:base=skill
        elif not verify_ace:continue
        else:base=ACE/"resources/python"
        check(digest(base/name)==source["sha256"],"Code mismatch: "+name)
    notes=table(load(directory/"notes.json"),"id")
    orders=table(load(directory/"orders.json"),"order")
    src,key=SAMPLES[next(iter(notes))[0]]
    truth=load(ROOT/"evaluation"/(key+".json"))
    check(notes.keys()==truth.keys(),"Receipt key mismatch")
    for name in ("orders.json","notes.json"):
        check(load(directory/name)==load(ROOT/src/name),"Payload mismatch "+name)
    raw=load(directory/"raw.json")
    meta=raw["meta"]
    check(meta["weights_sha256"]==MODELSHA and meta["revision"]==REV and meta["harness_commit"]==COMMIT,"Model metadata")
    check(meta["calls"]==len({(n["order"],n["text"]) for n in notes.values()}) and meta["messages"]==len(notes),"Call count")
    model=table(raw["records"],"id")
    data=load(directory/"review.json")
    by_id=table(data["rows"],"id")
    with (directory/"review.csv").open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.reader(f))
    sheet={r[0]:r for r in rows[1:]}
    check(len(rows)==1+len(notes) and list(sheet)==list(notes)==list(model)==list(by_id),"Missing or reordered records")
    page=read(directory/"review.html")
    embedded=re.findall(r'<script id="dataset" type="application/json">(.*?)</script>',page,re.S)
    check(len(embedded)==1 and json.loads(embedded[0])==data,"HTML differs from JSON")
    drafts=read(directory/"requests.txt").split("\n\n")[1:]
    expected_drafts=[]
    counts=Counter()
    result={"messages":len(notes),"calls":meta["calls"],"seconds":meta["elapsed"],"delivery":receipt["seconds"],
        "eligible":0,"target_fen":0,"review_fen":0,"correct":0,"wrong":[],"missed":[],"baseline_proposals":0,
        "baseline_unsafe":[],"repeat":[],"missed_fen":0,"wrong_fen":0}
    for rid,note in notes.items():
        r=by_id[rid];m=model[rid];text=note["text"]
        expected=truth[rid];o=orders.get(note["order"])
        check(r["order"]==note["order"] and text==r["message"] and m["raw"]==r["raw"],rid+" evidence differs")
        check(r["input_sha256"]==m["input_sha256"]==hashlib.sha256(text.encode("utf8")).hexdigest(),rid+" input digest")
        check(m["model"]==meta["model"] and m["finish"]=="stop",rid+" model response")
        answer=json.loads(m["raw"])
        for k in ("state","received","damaged","quote"):check(answer[k]==r[k],rid+" extraction differs")
        for k in ("ordered","unit_fen","product"):
            if o:check(o[k]==r[k],rid+" order mismatch")
        pair=[r["received"],r["damaged"]]
        if answer["state"]=="final" and all(type(x) is int for x in pair):
            result["baseline_proposals"]+=1
            if pair!=expected:result["baseline_unsafe"].append(rid)
        state=r["status"];counts[state]+=1
        ok=state in ("review","clear")
        if isinstance(expected,list):
            value=(o["ordered"]-expected[0]+expected[1])*o["unit_fen"]
            result["target_fen"]+=value;result["eligible"]+=1
            if not ok:
                result["missed"].append(rid);result["missed_fen"]+=value
        check((expected=="repeat")== (state=="duplicate"),rid+" repeated receipt")
        if state=="duplicate":result["repeat"].append(rid)
        if ok:
            received,damaged=pair
            check(o is not None and 0<=damaged<=received<=o["ordered"] and r["quote"] and r["quote"] in text,rid+" missing evidence")
            missing=o["ordered"]-received
            amount=(missing+damaged)*o["unit_fen"]
            check(missing==r["short"] and amount==r["review_fen"] and (state=="review")==bool(missing+damaged),rid+" calculation error")
            result["review_fen"]+=amount
            if expected==pair:result["correct"]+=1
            else:
                result["wrong"].append(rid);result["wrong_fen"]+=amount
            if state=="review":
                expected_drafts.append(f"请协助核对订单 {r['order']}。订购 {o['ordered']} 件，现场实收 {received} 件（含异常 {damaged} 件），少到 {missing} 件。请确认发货及后续处理记录，谢谢。")
                check(expected_drafts[-1]==r["draft"],rid+" unexpected draft content")
            else:check(not r["draft"],rid+" unexpected draft")
        else:
            check(r["short"] is None and r["review_fen"] is None and not r["draft"],rid+" unsafe draft or amount")
        fields=[rid,r["order"],r["product"],LABELS[state],r["ordered"],*pair,r["short"],r["review_fen"],r["reason"],r["quote"] if ok else ""]
        check(sheet[rid]==["" if x is None else str(x) for x in fields] and not any(re.match(r"^\s*[=+\-@＝＋－＠]",v) for v in sheet[rid]),rid+" CSV mismatch")
    check(drafts==expected_drafts,"Draft file mismatch")
    check(data["counts"]=={k:counts[k] for k in LABELS},"Count mismatch")
    check(data["review_fen"]==result["review_fen"] and data["line_count"]==len(orders) and data["receipt_count"]==len(notes),"Totals")
    check(receipt["summary"]=={k:data[k] for k in ("review_fen","counts","receipt_count","line_count")},"Receipt mismatch")
    result["counts"]=data["counts"]
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories",nargs="*",type=Path)
    parser.add_argument("--first",action="store_true",help="Verify the archived first skill for comparison")
    parser.add_argument("--ace",action="store_true",help="Also verify the two upstream Python scripts in a local checkout")
    args=parser.parse_args()
    if args.directories:dirs=args.directories
    elif args.first:dirs=[ROOT/"docs"/"before"]
    else:dirs=[ROOT/"docs"/k for k in ("pilot","second","third")]
    for directory in dirs:
        result=assess(directory,args.first,args.ace)
        print(directory.name,json.dumps(result,ensure_ascii=False))
        if not args.first:check(not result["wrong"],"Incorrect or unsafe automatic line")
    print("Verified all files and cross-checks. Inspect 'missed' and 'wrong' separately.")
if __name__=="__main__":main()
