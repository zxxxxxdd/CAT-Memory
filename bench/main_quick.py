"""Build main-board references with the API organizer from the recorded evaluation. No judge."""
import argparse
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent / "xiaojing_memory" / "engine"))
import memory
import run
sys.path.insert(0,str(Path(__file__).resolve().parent))
import api_organize

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("exam"); p.add_argument("out")
    p.add_argument("--history-root"); p.add_argument("--cache",required=True)
    p.add_argument("--public-synthetic",action="store_true")
    p.add_argument("--max-decisions",type=int,required=True)
    a=p.parse_args()
    if not a.public_synthetic or a.max_decisions <= 0:
        p.error("provide --public-synthetic and a positive --max-decisions; the organizer is metered separately")
    if not os.environ.get("XJ_ORGANIZE_GATEWAY"):
        p.error("set XJ_ORGANIZE_GATEWAY to an authorized budgeted gateway")
    memory.organize=api_organize.organize
    backend=run.Go(a.cache,a.max_decisions,True)
    run.batch(a.exam,a.out,"quick",backend,a.cache,a.history_root)
if __name__=="__main__": main()
