"""Compare installed third-party code with the locally audited manifest; never reads benchmark records."""
from pathlib import Path
import json, hashlib, sys
def main():
    if len(sys.argv)!=2:
        raise SystemExit("usage: python tools/verify_harness.py <benchmark-2.2>")
    base=Path(sys.argv[1])
    manifest=json.loads((Path(__file__).resolve().parents[1]/"docs"/"harness-files.json").read_text(encoding="utf-8"))
    bad=[]
    for name,want in manifest.items():
        f=base/name
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=want: bad.append(name)
    if bad: raise SystemExit("missing or changed: "+", ".join(bad))
    print("matched",len(manifest),"harness files; this does not certify the whole upstream checkout")
if __name__=="__main__":main()
