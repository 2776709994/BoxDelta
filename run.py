"""Replay a sample or process your own local, single-item receipts in a new folder."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import webbrowser
from verify import ROOT, assess, digest, load

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("destination",type=Path,help="New folder outside the project")
source=parser.add_mutually_exclusive_group()
source.add_argument("--sample",choices=["pilot","second","third"],default="pilot")
source.add_argument("--input",type=Path,help="Folder with your own notes.json and orders.json. Requires --live.")
parser.add_argument("--live",action="store_true",help="Use the separately started local Spark server on 127.0.0.1:18874")
parser.add_argument("--weights",type=Path)
parser.add_argument("--open",action="store_true",help="Open the resulting HTML with your default browser")
args=parser.parse_args()
dest=args.destination.resolve()
if dest.is_relative_to(ROOT) or dest.exists():parser.error("Choose a new folder outside the repository")
if args.input and not args.live:parser.error("Pass --live to process a new input")
if args.weights and not args.live:parser.error("Weights are only used with --live")
captured=ROOT/"docs"/args.sample
dest.mkdir(parents=True)
raw=captured
env={**os.environ, "PYTHON":sys.executable,"PYTHONUTF8":"1"}
if args.live:
    raw=dest/"inference"
    src=args.input or ROOT/{"pilot":"sample","second":"evaluation/second","third":"evaluation/third"}[args.sample]
    cmd=[sys.executable,str(ROOT/"extract.py"),str(raw),"--input",str(src)]
    if args.weights:cmd+=["--weights",str(args.weights)]
    subprocess.run(cmd,check=True,env=env)
else:
    assess(captured)
review=dest/"result"
subprocess.run(["node",str(ROOT/"deliver.mjs"),str(raw),str(review)],check=True,env=env)
if not args.input:
    report=assess(review,verify_ace=True)
    print("Correct",report["correct"],"of",report["eligible"],"Held back",report["missed"],"Wrong",report["wrong"])
    if report["wrong"]:raise SystemExit("Review these discrepancies before use.")
    if not args.live:
        # Newline conventions can differ on other operating systems.
        for f in load(captured/"receipt.json")["outputs"]:
            file=f["file"]
            if digest(review/file)!=f["sha256"]:
                if (review/file).read_text("utf8")!=(captured/file).read_text("utf8"):
                    raise SystemExit("Replay differs: "+file)
                print("Line endings differ:",file)
page=(review/"review.html").as_uri()
print(page)
if args.open:webbrowser.open(page)
