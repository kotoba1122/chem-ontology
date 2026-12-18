"""Download a bounded, reproducible ORD pilot; never execute remote code."""
import datetime, hashlib, json
from pathlib import Path
import requests

import argparse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output-dir', type=Path, default=Path(__file__).resolve().parent/'ord_pilot')
args=parser.parse_args()
OUT=args.output_dir
OUT.mkdir(parents=True,exist_ok=True)
s=requests.Session()
def get(url):
    r=s.get(url,timeout=60)
    r.raise_for_status()
    return r

revision='46980f8cb68aa43ed9707edec319d4eac5a2bfed'
tree=get(f'https://huggingface.co/api/datasets/open-reaction-database/ord-data/tree/{revision}?recursive=true&limit=1000').json()
(OUT/'upstream_tree.json').write_text(json.dumps(tree,indent=2))
files=sorted([r for r in tree if r.get('type')=='file' and r['path'].endswith('.parquet') and 30000 <= r.get('size',0) <= 1500000],key=lambda r:r['size'])
# Four complete small datasets allow inspecting varied real records, not one cherry-picked row.
selected=files[:4]
if len(selected)<4:
    raise RuntimeError('Insufficient bounded datasets in upstream inventory')
manifest={'retrieved_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'repository':'open-reaction-database/ord-data','revision':revision,'license':'CC-BY-SA-4.0','selection':'four smallest complete parquet datasets with file size 30 KB to 1.5 MB; pilot, not representative of ORD','files':[]}
for name in ['LICENSE','CITATION.cff','README.md']:
    r=get(f'https://huggingface.co/datasets/open-reaction-database/ord-data/resolve/{revision}/{name}')
    (OUT/name).write_bytes(r.content)
for f in selected:
    url=f'https://huggingface.co/datasets/open-reaction-database/ord-data/resolve/{revision}/{f["path"]}'
    raw=get(url).content
    if raw[:4]!=b'PAR1' or raw[-4:]!=b'PAR1':
        raise ValueError('Not a parquet dataset: '+f['path'])
    if len(raw)!=f['size']:
        raise ValueError('Size mismatch: '+f['path'])
    digest=hashlib.sha256(raw).hexdigest()
    upstream_hash=(f.get('lfs') or {}).get('oid')
    if upstream_hash and digest!=upstream_hash:
        raise ValueError('Upstream SHA-256 mismatch')
    dest=OUT/Path(f['path']).name
    dest.write_bytes(raw)
    entry={'path':dest.name,'source_path':f['path'],'url':url,'bytes':len(raw),'sha256':digest,'upstream_lfs_oid':upstream_hash}
    manifest['files'].append(entry)
    print(json.dumps(entry),flush=True)
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2))
print('Downloaded',len(selected),'datasets; revision',revision,flush=True)
