import json,hashlib
def sha(data):return hashlib.sha256(data).hexdigest()
def digest(obj):return sha(json.dumps(obj,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode())
def binding(row):return digest([row['cut'],row['revision'],row['card_count'],row['paths'],row['pools'],row['work']])
