import os, tempfile, subprocess, pathlib, gzip, json, re, hashlib
import requests, runpod
from urllib.parse import urlparse, unquote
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
        scene=json.loads(src.read_text())
        refs=scene.pop('asset_refs',{})
        if refs:
            owner=unquote(urlparse(i['scene_url']).path).split('/booth-projects/')[1].split('/')[0]
            total=0
            for key,ref in refs.items():
                if not re.fullmatch(r'texture_\d+',key): raise ValueError('Invalid texture key')
                p=urlparse(url(ref))
                match=re.fullmatch('/storage/v1/object/sign/booth-projects/'+re.escape(owner)+r'/assets/([a-f0-9]{64})\.png',unquote(p.path))
                if not match: raise ValueError('Invalid private asset reference')
                dest=root/(key+'.png'); digest=hashlib.sha256()
                with requests.get(ref,stream=True,timeout=(15,120),allow_redirects=False) as response:
                    response.raise_for_status()
                    with dest.open('wb') as f:
                        for chunk in response.iter_content(1024*1024):
                            total+=len(chunk)
                            if total>2*1024**3 or f.tell()+len(chunk)>50*1024**2: raise ValueError('Texture transfer safety limit exceeded')
                            digest.update(chunk);f.write(chunk)
                if digest.hexdigest()!=match.group(1): raise ValueError('Texture checksum mismatch')
                scene['assets'][key]={'local':key+'.png'}
            src.write_text(json.dumps(scene))
        subprocess.run(['blender','-b','--python-exit-code','1','-P','/app/render.py','--',str(src),str(out),str(edge),str(samples)],check=True,timeout=900)
        with out.open('rb') as f:
            r=requests.put(url(i['output_url']),data=f,headers={'Content-Type':'image/png'},timeout=120,allow_redirects=False);r.raise_for_status()
        return {'status':'rendered','bytes':out.stat().st_size}
runpod.serverless.start({'handler':handler})
