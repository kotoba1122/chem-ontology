"""Download one public publisher-hosted reference; no credentials or project writes."""
from pathlib import Path
import hashlib
import json
import requests

URL='https://pubs.rsc.org/en/content/articlepdf/2016/sc/c5sc04751j'
ROOT=Path(__file__).resolve().parents[1]/'research'/'ord_pilot'/'references'

if __name__=='__main__':
    response=requests.get(URL,timeout=60)
    response.raise_for_status()
    raw=response.content
    if not raw.startswith(b'%PDF') or len(raw)>20*1024*1024: raise ValueError('Unexpected reference format or size')
    ROOT.mkdir(exist_ok=True)
    target=ROOT/'c5sc04751j.pdf'
    target.write_bytes(raw)
    (ROOT/'source.json').write_text(json.dumps({'url':URL,'doi':'10.1039/c5sc04751j','sha256':hashlib.sha256(raw).hexdigest(),
                                             'copyright':'Original publisher document; license statement retained inside PDF.'},indent=2))
    print({'downloaded':target.name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
