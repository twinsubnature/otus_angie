#!/usr/bin/env python3
"""Recalculate recorded statistics; map every published number to inputs and conditions."""
from pathlib import Path
import hashlib
import json
import re
import statistics
ROOT=Path(__file__).parent
R=ROOT/'results'
index={'note':'Historical conditions are reconstructed from scripts/names; old reports lack per-run headers/cache/CPU. Reproduction means repeating the method, not bit-identical RPS.', 'measurements':[], 'script_sha256':{},'historical_source_snapshot':'results/provenance/before-p99-review/manifest.json'}
for name in ['bench.sh','bench-cache.sh','bench-compression.sh','bench-tuning.sh','check-extended.py','check.py','browser-check.py','check-resources.py','lifecycle.sh','render.py','summarize.py','summarize-extended.py']:
 index['script_sha256'][name]=hashlib.sha256((ROOT/name).read_bytes()).hexdigest()

def raw(path):
 return path.read_text()

def phase_info(group,variant,phase):
 port=8084 if variant=='package' else 8085
 params={'tool':'wrk 4.1.0','http':'1.1','threads':2,'connections':128 if group=='tuning' else 16,'duration_s':5,'repeats':3,
         'path':'/assets/style.v2.css' if group=='tuning' else '/performance/', 'accept_encoding':phase if group=='compression' else 'identity'}
 if group=='cache':
  params.update(port=port,cache='BYPASS via Cookie: hw05_cache_probe=1' if phase=='before' else 'enabled, primed by GET; original script did not prove remaining TTL',cookie='hw05_cache_probe=1' if phase=='before' else None)
 elif group=='compression':
  params.update(port=port,cache='cache files deleted then ONE GET; old reports did not verify HIT or origin; warmup boundary is under review')
 else:
  params.update(port=19084 if variant=='package' else 19085,cache='dynamic cache not involved; browser cache not simulated; OS page cache not dropped; one curl prewarm; current file cache enabled, initial disabled',profile=phase)
 return params

summary=json.loads((R/'extended-summary.json').read_text())
for group, phases in [('cache',['before','after']),('compression',['identity','gzip','br','zstd']),('tuning',['initial','current'])]:
 for variant in ['package','docker']:
  for phase in phases:
   runs=[]
   for n in range(1,4):
    p=R/f'{group}-{variant}-{phase}-{n}.txt';t=raw(p)
    assert f'2 threads and {128 if group=="tuning" else 16} connections' in t,p
    assert 'Running 5s test' in t and 'Socket errors:' not in t and 'Non-2xx or 3xx' not in t,p
    rps=float(re.search(r'Requests/sec:\s+([\d.]+)',t)[1]);m=re.search(r'99%\s+([\d.]+)(us|ms|s)',t)
    p99=float(m[1])*{'us':.001,'ms':1,'s':1000}[m[2]]
    runs.append({'file':str(p.relative_to(ROOT)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'rps':rps,'p99_ms':p99})
   expected=summary[group][variant][phase]
   assert statistics.median(x['rps'] for x in runs)==expected['median_rps']
   assert statistics.median(x['p99_ms'] for x in runs)==expected['median_p99_ms']
   index['measurements'].append({'id':f'{group}-{variant}-{phase}','parameters':phase_info(group,variant,phase),'runs':runs,'statistics':'median of 3 independent run RPS and run-p99; not pooled request p99'})

for sub in ['', 'initial/']:
 summary_ab=json.loads((R/sub/'summary.json').read_text())
 for variant in ['package','docker']:
  for phase in ['before','after']:
   runs=[]
   for n in range(1,4):
    p=R/sub/f'{variant}-{phase}-{n}.txt';t=raw(p)
    def f(pattern): return float(re.search(pattern,t,re.M)[1])
    assert f(r'^Failed requests:\s+(\d+)')==0
    assert 'Non-2xx responses:' not in t
    assert f(r'^Concurrency Level:\s+(\d+)')==10
    assert f(r'^Keep-Alive requests:\s+(\d+)')==0
    assert 10<=f(r'^Time taken for tests:\s+([\d.]+)')<12
    runs.append({'file':str(p.relative_to(ROOT)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'rps':f(r'^Requests per second:\s+([\d.]+)'), 'p95_ms':f(r'^\s*95%\s+(\d+)'),'body_bytes':int(f(r'^Document Length:\s+(\d+)'))})
   assert statistics.median(x['rps'] for x in runs)==summary_ab[variant][phase]['median_rps']
   assert statistics.median(x['p95_ms'] for x in runs)==summary_ab[variant][phase]['median_p95_ms']
   index['measurements'].append({'id':f'{sub or "current/"}ab-{variant}-{phase}','parameters':{'tool':'ApacheBench 2.3','http':'1.0','duration_s':10,'request_cap':1000000,'connections':10,'repeats':3,'accept_encoding':'identity','keepalive_flag':True,'actual_keepalive_requests':0,'path':'/performance/','cache':'BYPASS baseline port' if phase=='before' else 'enabled on public port; primed once per series; MISS/EXPIRED during series not excluded','source_epoch':'historical initial theme 24259 bytes, old limits/image' if sub else 'current theme 24921 bytes'},'runs':runs})

for variant in ['package','docker']:
 d=json.loads((R/f'extended-{variant}.json').read_text())
 for row in d['compression']:
  index['measurements'].append({'id':f'body-size-{variant}-{row["path"]}','file':f'results/extended-{variant}.json','script':'check-extended.py','parameters':{'repeats':1,'requests_per_encoding':1,'http':'1.1','accept_encoding':['identity','gzip','br','zstd'],'cache':'HTML cache primed; static direct, no dynamic cache' if row['path']=='/performance/' else 'static direct, no dynamic cache; validators absent'},'value':row})
 index['measurements'].append({'id':f'images-{variant}','file':f'results/extended-{variant}.json','script':'check-extended.py','parameters':{'repeats':1,'requests_per_width':1,'accept_encoding':'identity','widths':[320,640,960,1280],'source':[1600,1000],'cache':'image_filter per request, browser cache not simulated, no dynamic image cache'},'value':d['images']})
 index['measurements'].append({'id':f'resources-{variant}','file':f'results/resources-{variant}.json','script':'check-resources.py','parameters':{'repeats':1,'connections':1200,'requests_per_connection':2,'path':'/assets/style.v2.css','accept_encoding':'identity','cache':'no dynamic cache; keepalive socket reuse verified'}})
index['measurements'] += [
 {'id':'browser','file':'results/browser.json','script':'browser-check.py','parameters':{'repeats_per_viewport_dpr_variant':1,'contexts':10,'cache':'fresh browser context; HTML server cache enabled; JPEG image_filter, no dynamic image cache','accept_encoding':'browser default gzip, deflate; JPEG not compressed','cases':[[352,1],[352,2],[512,2],[992,1],[992,2]]}},
 {'id':'cache-correctness','files':['results/check-package.txt','results/check-docker.txt'],'script':'check.py --expiry','parameters':{'repeats_per_variant':1,'expiry_wait_s':62,'cache':'cold/expired -> HIT -> EXPIRED -> HIT; cookie/auth/query/POST bypass','accept_encoding':'identity and explicit gzip roundtrip'}},
 {'id':'private-cache','files':['results/extended-package.json','results/extended-docker.json'],'script':'check-extended.py','parameters':{'repeats_per_variant':1,'private_requests':2,'cache':'public primed HIT, real login BYPASS, public HIT unchanged','accept_encoding':'identity'}},
 {'id':'lifecycle','file':'results/lifecycle.txt','script':'lifecycle.sh','parameters':{'repeats_per_variant':1,'cache':'package disk cache retained, Docker cache recreated; HTML compared, no latency measurement','accept_encoding':'absent, identity response','scope':'DB-backed page contents preserved; prior running ports checked'}}]
for label in ['observed-original','stable-cache']:
 m=json.loads((R/'p99-review'/label/'manifest.json').read_text())
 assert m.get('finished_utc') and len(m['runs'])==24
 for variant in ['package','docker']:
  for mode in ['identity','gzip','br','zstd']:
   runs=[x for x in m['runs'] if x['variant']==variant and x['mode']==mode]
   assert len(runs)==3
   for run in runs:
    base=R/'p99-review'/label/run['name']
    t=Path(str(base)+'.wrk.txt').read_text()
    pm=re.search(r'99%\s+([\d.]+)(us|ms|s)',t)
    assert float(pm[1])*{'us':.001,'ms':1,'s':1000}[pm[2]]==run['wrk_p99_ms']
    assert 'Socket errors:' not in t and 'Non-2xx or 3xx' not in t
    access=json.loads(Path(str(base)+'.access.json').read_text())
    assert set(access['status_counts'])=={'200'} and run['error_log_lines']==0
    if label=='stable-cache':assert set(access['cache_counts'])=={'HIT'} and run['origin_unchanged']
   index['measurements'].append({'id':f'p99-{label}-{variant}-{mode}',
    'parameters':{'tool':'wrk 4.1.0','threads':2,'connections':16,'duration_s':5,'repeats':3,'accept_encoding':mode,'cache':m['parameters']['cache'],'telemetry_interval_s':.05},
    'manifest':f'results/p99-review/{label}/manifest.json','runs':[{'file':f'results/p99-review/{label}/{x["name"]}.wrk.txt','p99_ms':x['wrk_p99_ms'],'rps':x['wrk_rps']} for x in runs]})
index['measurements'].append({'id':'negotiation-review','file':'results/negotiation-review.json','script':'check-negotiation.py',
 'parameters':{'repeats_per_case_variant':1,'cases_per_variant':13,'path':'/assets/style.v2.css','http':'1.1','cache':'static direct, no browser cache or dynamic cache','accept_encoding':'exact header matrix recorded per request'}})
for name in ['diagnose-p99.py','warm-cache.py','report-p99.py','check-negotiation.py']:
 index['script_sha256'][name]=hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
index['measurements'].append({'id':'cold-start-review','file':'results/cold-start-review.json','parameters':{'repeats_per_variant':1,'requests_per_variant':2,'cache':'stop/clear/start package; recreate Docker frontend only, then MISS -> HIT','accept_encoding':'identity','path':'/performance/'}})
(R/'measurement-index.json').write_text(json.dumps(index,indent=2,ensure_ascii=False)+'\n')
print('AUDIT PASSED: 48 monitored repeats validated in addition to 48 current wrk + 12 current ab + 12 historical ab; JSON medians exactly match raw reports. Functional result conditions indexed.')

lines=['# Реестр опубликованных измерений', '',
 'Числа из разных серий не объединяем. Старые параметры восстановлены из снимка скриптов и имён файлов; их per-run CPU/cache headers отсутствуют. Новые p99-серии сохраняют фактические команды, cache/origin/encoding и журналы в manifest.json. Отдельные скрипты текущей версии используют исправленный прогрев; снимок прежних скриптов лежит в provenance/before-p99-review/.', '',
 'Для статистики указывается медиана трёх **отдельных** RPS/p95/p99, не pooled percentile запросов. Размеры тел и функциональные проверки имеют один сохранённый результат на случай, а не три независимых повтора. Время подготовки/ожидания TTL не входит в длительность нагрузки.', '',
 '| Результат / файлы | Параметры | Повторы | Кэш | Сжатие |', '|---|---|---:|---|---|']
for m in index['measurements']:
 q=m.get('parameters',{})
 names=m.get('file') or m.get('manifest') or ', '.join(x['file'] for x in m.get('runs',[])[:1]) or ', '.join(m.get('files',[]))
 params=[]
 for key in ['tool','http','threads','connections','duration_s','request_cap','port','path','requests_per_encoding','requests_per_width','expiry_wait_s','contexts','requests_per_connection','telemetry_interval_s']:
  if key in q:params.append(f'{key}={q[key]}')
 if q.get('actual_keepalive_requests')==0:params.append('actual keepalive=0')
 n=q.get('repeats',q.get('repeats_per_variant',q.get('repeats_per_viewport_dpr_variant',q.get('repeats_per_case_variant','1'))))
 encoding=q.get('accept_encoding','identity')
 encoding=', '.join(encoding) if isinstance(encoding,list) else str(encoding)
 lines.append('| '+m['id']+'<br>'+str(names)+' | '+'; '.join(params)+' | '+str(n)+' | '+q.get('cache','see manifest')+' | '+encoding+' |')
lines+=['', 'Полные имена всех повторов, хеши входных отчётов и исходников, результаты пересчёта — measurement-index.json. Пересчёт: python3 audit-measurements.py.', '',
 'Исторические initial/ ab относятся к другой теме HTML (24259 байт), старым лимитам и Alpine-образу без дополнительных модулей; текущие отчёты — к 24921 байту и окончательному Ubuntu-образу. Точные прежние RPS при текущем HTML не воспроизводятся; архив сохранён для истории, не используется как контроль нового дизайна.', '',
 'Для byte/image/browser/resource/lifecycle результатов команды находятся в основном README и указанных скриптах; сырые JSON/логи и состояние кэша перечислены в таблице. Число HTTP-запросов в одиночной функциональной проверке не следует трактовать как число независимых нагрузочных повторов.']
(R/'MEASUREMENTS.md').write_text('\n'.join(lines)+'\n')
