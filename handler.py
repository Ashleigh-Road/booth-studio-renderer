import os, tempfile, subprocess, pathlib, gzip
import requests, runpod
from urllib.parse import urlparse
HOST='vlrfcevgufsqxqybwagg.supabase.co'
def url(value):
    p=urlparse(value)
    if p.scheme!='https' or p.netloc!=HOST or not p.path.startswith('/storage/v1/object/'): raise ValueError('Expected signed project storage URL')
    return value

def handler(job):
    i=job['input']; edge=int(i.get('long_edge',1920)); samples=int(i.get('samples',64))
    if not 256<=edge<=8192 or not 1<=samples<=512: raise ValueError('Invalid render settings')
    with tempfile.TemporaryDirectory() as d:
        root=pathlib.Path(d); src=root/'scene.json'; out=root/'render.png'
        with requests.get(url(i['scene_url']),stream=True,timeout=(15,120),allow_redirects=False) as r:
            r.raise_for_status(); r.raw.decode_content=True
            stream=gzip.GzipFile(fileobj=r.raw) if i.get('gzip') else r.raw
            with src.open('wb') as f:
                total=0
                while chunk:=stream.read(1024*1024):
                    total+=len(chunk)
                    if total>512*1024*1024: raise ValueError('Scene too large')
                    f.write(chunk)
        subprocess.run(['blender','-b','--python-exit-code','1','-P','/app/render.py','--',str(src),str(out),str(edge),str(samples)],check=True,timeout=900)
        with out.open('rb') as f:
            r=requests.put(url(i['output_url']),data=f,headers={'Content-Type':'image/png'},timeout=120,allow_redirects=False);r.raise_for_status()
        return {'status':'rendered','bytes':out.stat().st_size}
runpod.serverless.start({'handler':handler})
