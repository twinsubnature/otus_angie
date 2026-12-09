#!/usr/bin/env python3
"""Record exact Accept-Encoding -> Content-Encoding behavior, including positive q priority."""
import argparse
import gzip
import hashlib
import http.client
import json
from pathlib import Path
import subprocess

parser=argparse.ArgumentParser()
parser.add_argument('--output-dir', type=Path, default=Path('results'))
a=parser.parse_args()
a.output_dir.mkdir(parents=True, exist_ok=True)

cases=[(None,None),('',None),('identity',None),('deflate',None),('gzip','gzip'),('br','br'),('zstd','zstd'),
       ('gzip, br, zstd','zstd'),('br;q=1, zstd;q=0.1, gzip;q=0.9','zstd'),
       ('gzip;q=1, br;q=0.1, zstd;q=0','br'),('zstd;q=0, br;q=0, gzip','gzip'),
       ('br;q=0, gzip;q=0, zstd;q=0',None),('zstd;q=0.000, br;q=0.5, gzip;q=1','br')]
report=[]
for variant,port in [('package',8080),('docker',8081)]:
    original=None
    for header,expected in cases:
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
        c.putrequest('GET','/assets/style.v2.css',skip_host=True,skip_accept_encoding=True)
        c.putheader('Host',f'192.168.50.20:{port}')
        if header is not None:c.putheader('Accept-Encoding',header)
        c.endheaders();r=c.getresponse();b=r.read();h={k.lower():v for k,v in r.getheaders()};c.close()
        assert r.status==200 and h.get('content-encoding')==expected,(variant,header,h)
        assert 'accept-encoding' in h.get('vary','').lower()
        if expected=='gzip': decoded=gzip.decompress(b)
        elif expected in ['br','zstd']:
            args=['brotli','-d','-c'] if expected=='br' else ['zstd','-d','-q','-c']
            decoded=subprocess.run(args,input=b,capture_output=True,check=True).stdout
        else:decoded=b
        if original is None:original=decoded
        assert decoded==original
        report.append({'variant':variant,'port':port,'path':'/assets/style.v2.css','http':'1.1','repeats':1,
                       'accept_encoding':header,'content_encoding':expected,'status':r.status,'vary':h.get('vary'),
                       'bytes':len(b),'identity_sha256':hashlib.sha256(decoded).hexdigest(),'cache':'static file; no dynamic cache; no browser cache simulated'})
(a.output_dir / 'negotiation-review.json').write_text(json.dumps(report,indent=2)+'\n')
for x in report:print(x['variant'],repr(x['accept_encoding']),'->',x['content_encoding'] or '(absent/identity)')
print('ALL 26 NEGOTIATION REVIEW CHECKS PASSED')
