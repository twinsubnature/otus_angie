#!/usr/bin/env python3
"""Verify a stable HIT with enough TTL left; never unlink an active Angie's cache."""
import argparse
import hashlib
import http.client
import json
from pathlib import Path
import subprocess
import time

def probe(port, host, encoding):
    start=time.monotonic()
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=30)
    c.request('GET','/performance/',headers={'Host':f'{host}:{port}','Accept-Encoding':encoding})
    r=c.getresponse();r.read()
    result={'status':r.status,'cache':r.getheader('X-HW05-Cache'),'encoding':r.getheader('Content-Encoding'),'origin':r.getheader('X-HW05-Origin'),'elapsed_ms':(time.monotonic()-start)*1000}
    c.close()
    assert result['status']==200 and result['encoding']==(None if encoding=='identity' else encoding),result
    return result

def warm(variant,encoding,host='192.168.50.20'):
    port={'package':8084,'docker':8085}[variant]
    key=hashlib.md5(f'http|{host}:{port}|/performance/'.encode()).hexdigest()
    path=f'/var/cache/otus-hw05/{key[-1]}/{key[-3:-1]}/{key}'
    start=time.monotonic();probes=[]
    while time.monotonic()-start<80:
        info=probe(port,host,encoding);probes.append(info)
        try:
            if variant=='package': mtime=Path(path).stat().st_mtime
            else: mtime=float(subprocess.check_output(['docker','exec','otus-angie-homework-05-angie-1','stat','-c','%Y',path],text=True,stderr=subprocess.DEVNULL))
        except (OSError,subprocess.CalledProcessError):
            time.sleep(.2);continue
        age=time.time()-mtime
        if info['cache']=='HIT' and 0<=age<40:
            batch=[probe(port,host,encoding) for _ in range(20)]
            probes.extend(batch)
            if all(x['cache']=='HIT' and x['origin']==info['origin'] for x in batch):
                return {'probes':probes,'cache_path':path,'cache_file_mtime_epoch':mtime,'cache_age_s':age,
                        'ttl_s':60,'minimum_ttl_margin_s':20,'setup_elapsed_s':time.monotonic()-start,
                        'method':'no unlink; natural refresh if needed; file exists, age<40s, 20 stable HIT probes'}
        time.sleep(.5)
    raise RuntimeError('No stable cache HIT with >=20s margin within 80s')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('variant',choices=['package','docker']);p.add_argument('encoding',choices=['identity','gzip','br','zstd']);p.add_argument('--host',default='192.168.50.20');p.add_argument('--output');a=p.parse_args()
    data=warm(a.variant,a.encoding,a.host)
    value=json.dumps(data,indent=2)+'\n'
    if a.output: Path(a.output).write_text(value)
    else: print(value,end='')
