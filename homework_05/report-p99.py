#!/usr/bin/env python3
from collections import defaultdict
from pathlib import Path
import json
import statistics
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('--original',default='observed-original')
parser.add_argument('--stable',default='stable-cache')
options=parser.parse_args()
r=Path(__file__).parent/'results'
old=json.loads((r/'extended-summary.json').read_text())['compression']
legacy=json.loads((r/'p99-review'/options.original/'manifest.json').read_text())
stable=json.loads((r/'p99-review'/options.stable/'manifest.json').read_text())
assert len(legacy['runs'])==len(stable['runs'])==24
assert legacy.get('finished_utc') and stable.get('finished_utc')
for m in [legacy,stable]:
 for x in m['runs']:
  assert x['error_log_lines']==0,x
  text=(r/'p99-review'/(options.original if m is legacy else options.stable)/(x['name']+'.wrk.txt')).read_text()
  assert 'Socket errors:' not in text and 'Non-2xx or 3xx' not in text,x
for x in stable['runs']:
 a=json.loads((r/'p99-review'/options.stable/(x['name']+'.access.json')).read_text())
 assert x['origin_unchanged'] and x['server_rt_over_100ms']==0 and set(a['cache_counts'])=={'HIT'},x

def groups(m):
 d=defaultdict(list)
 for x in m['runs']:d[x['variant'],x['mode']].append(x)
 return d
lg,sg=groups(legacy),groups(stable)
spikes=[x for x in legacy['runs'] if x['wrk_p99_ms']>100]
summary={'historical_spikes':sum(x['p99_ms']>100 for v in old.values() for d in v.values() for x in d['runs']),
 'repeated_spikes':len(spikes),'stable_spikes':sum(x['wrk_p99_ms']>100 for x in stable['runs']),
 'repeated_spike_names':[x['name'] for x in spikes],
 'maximum_clock_step_ms':max(x['clock_step_max_abs_ms'] for x in legacy['runs']+stable['runs']),
 'max_cpu_steal_pct_50ms_sample':max(x['cpu_steal_max_pct'] for x in legacy['runs']+stable['runs']),
 'max_sample_gap_ms':max(x['sample_gap_max_ms'] for x in legacy['runs']+stable['runs']),
 'stable_p99_min_ms':min(x['wrk_p99_ms'] for x in stable['runs']),'stable_p99_max_ms':max(x['wrk_p99_ms'] for x in stable['runs']),
 'original_series':options.original,'stable_series':options.stable,'cases':[]}
text='''# Разбор p99 и повтор измерений

Повторяем оба варианта, четыре режима и три повтора: **48 новых прогонов** в двух сериях по 24. Старые `compression-*.txt` и `extended-summary.json` сохранены без изменения.

## Условия и доказательства

- HTTP/1.1, `/performance/`, Host `192.168.50.20:8084/8085`, wrk 4.1.0 `-t2 -c16 -d5s --latency`; три повтора на режим. Порядок алгоритмов такой же, как в исходном скрипте. Сжатие identity/gzip(5)/br(5)/zstd(3), по одному выбранному алгоритму; конфигурации сервисов не менялись.
- `observed-original`: повтор исходной подготовки — удаление файлов кэша и один GET. Остаточное состояние открытых файлов и shared-memory кэша специально не скрыто. Проверяем фактические cache/origin до/после и cache counts в журнале, не объявляем все ответы HIT заранее.
- `stable-cache`: файлы не удаляем. Ждём существующий дисковый объект возрастом <40 s при TTL=60 s, затем проверяем 20 последовательных HIT с одним origin. При необходимости ждём естественного обновления TTL вне измерения. Во всех измеряемых ответах подтверждены HIT и неизменный origin.
- В каждой серии одинаковый сбор `/proc` каждые 50 ms: общий CPU, CPU Angie/wrk/dockerd (100%=одно ядро), iowait/steal, pressure/dirty/writeback, realtime-minus-monotonic. Наблюдатель немного нагружает ту же VM, поэтому новые RPS не подменяют старые молча.
- На каждый прогон сохранены команда, UTC-границы, preflight/postflight, CPU JSONL, исходный wrk output, агрегат access log с histogram/счётчиками и до 40 исходных медленных строк, error-log slice. Полные многогигабайтные access logs в Git не копируем; сохраняем путь/inode/границы/хеш прочитанного среза. Эти пути относятся к моменту измерения, контейнерные логи могут исчезнуть при пересоздании.

## Где возникали всплески

Значения — клиентский **скорректированный p99 wrk**, миллисекунды; списки соответствуют трём прогонам, не объединённому распределению запросов. CPU — среднее занятых процентов всей VM по трём прогонам.

| Вариант | Кодировка | Исходные p99 | Повтор исходной подготовки | Стабильный HIT | CPU повтор / stable, % |
|---|---|---|---|---|---|
'''
for variant in ['package','docker']:
 for mode in ['identity','gzip','br','zstd']:
  b=lg[variant,mode];a=sg[variant,mode]
  olds=[x['p99_ms'] for x in old[variant][mode]['runs']]
  vals=lambda xs:', '.join(f'{v:.2f}' for v in xs)
  text+=f"| {variant} | {mode} | {vals(olds)} | {vals([x['wrk_p99_ms'] for x in b])} | {vals([x['wrk_p99_ms'] for x in a])} | {statistics.mean(x['cpu_busy_mean_pct'] for x in b):.1f} / {statistics.mean(x['cpu_busy_mean_pct'] for x in a):.1f} |\n"
  summary['cases'].append({'variant':variant,'encoding':mode,'historical_p99_ms':olds,'repeated_p99_ms':[x['wrk_p99_ms'] for x in b],'stable_p99_ms':[x['wrk_p99_ms'] for x in a]})
text+=f'''
Изначально всплески >100 ms были в {summary['historical_spikes']}/24 прогонах, при всех четырёх режимах, включая identity. Повтор исходной подготовки воспроизвёл их в {summary['repeated_spikes']}/24. После корректного прогрева — {summary['stable_spikes']}/24, p99 {summary['stable_p99_min_ms']:.2f}–{summary['stable_p99_max_ms']:.2f} ms. Это подтверждает отличие стартового состояния теста, а не универсальное улучшение хвостов приложения.

## Сопоставление с CPU, часами и журналами

'''
for x in spikes:
 a=json.loads((r/'p99-review'/options.original/(x['name']+'.access.json')).read_text())
 text+=f"- `{x['name']}`: wrk p99 {x['wrk_p99_ms']:.2f} ms, server max {x['server_max_ms']} ms; {a['rt_over_100ms']} запросов ≥100 ms из {a['requests']}; cache={a['cache_counts']}; origin сменился: {not x['origin_unchanged']}.\n"
text+=f'''
В error log за эти окна новых ошибок нет. CPU остаётся высоким и в стабильных прогонах без всплесков; высокая стоимость сжатия реальна, но она не объясняет дискретные 500 ms. Максимальный измеренный скачок realtime относительно monotonic — {summary['maximum_clock_step_ms']:.4f} ms, максимальный промежуток между CPU-сэмплами — {summary['max_sample_gap_ms']:.1f} ms; скачка часов/паузы наблюдателя на 500 ms не зафиксировано. Steal/iowait доступны в JSONL; не делаем из кратких процентов CPU заключения о причинах каждого исторического запроса.

`rt` access log имеет разрешение 1 ms; p99=0 в этих срезах не означает физически нулевую задержку. Важное наблюдение — немного длинных HIT около 500 ms рядом с единственным MISS, а не 1% реально зарегистрированных запросов по 440 ms.

## Установленный механизм воспроизведённых всплесков

1. `find ... -delete` удалял файл на диске при работающем `open_file_cache`. Открытый дескриптор удалённого объекта остаётся доступен некоторым workers до валидации. Один прогревочный GET иногда возвращал старый **HIT**, хотя файла уже не было; это видно по preflight и смене origin в нагрузке.
2. Первый worker, которому потребовался объект с диска, получил MISS и начал новое заполнение. Примерно остальные 15 соединений ждали `fastcgi_cache_lock` и затем завершились как HIT примерно через 500 ms. [Код Angie 1.12.6](https://github.com/webserver-llc/angie/blob/Angie-1.12.6/src/http/ngx_http_file_cache.c) использует open_file_cache при открытии объекта и таймер ожидания lock до 500 ms. Наблюдения соответствуют этому пути исполнения.
3. [wrk 4.1.0](https://github.com/wg/wrk/blob/4.1.0/src/wrk.c) вызывает коррекцию гистограммы, реализованную в [stats_correct](https://github.com/wg/wrk/blob/4.1.0/src/stats.c). Длинные ожидания добавляют синтетические наблюдения для coordinated omission. Поэтому несколько реальных запросов около 500 ms способны дать скорректированный клиентский p99 около 440 ms. Это не эмпирический p99 access log; сравнивать эти две цифры как одинаковую статистику нельзя.

Связка cache MISS/смена origin/ожидания по 500 ms воспроизведена, а при устранении удаления работающего кэша исчезла при тех же параметрах нагрузки. Для новых серий механизм установлен по нескольким независимым признакам. У старых прогонов не было CPU-сэмплов и точных границ журналов: по каждому старому запросу нельзя ретроспективно доказать ту же причину, хотя характер всплесков совпадает.

## Исправление методики и вывод

`warm-cache.py` заменяет удаление файлов в `bench-compression.sh` и в HIT-фазах `bench-cache.sh`. Проверяем файл, возраст и стабильный origin; сохраняем `*.preflight.json`. Измеряем по-прежнему 5 s, не меняем настройки ради максимального RPS. Старые скрипты/конфиги сохранены в `results/provenance/before-p99-review/`.

Сжатие уменьшает байты ответа и требует CPU. Кэш исключает PHP/SQL на HIT. **Не утверждаем улучшение производственных хвостовых задержек** по этому опыту: короткий закрытый нагрузочный тест и устранение артефакта подготовки такого вывода не доказывают. Отдельных данных о длительном пике, внешней сети и медленных клиентах нет.

## Повторение

На ubuntu-angie из homework_05 без параллельной нагрузки выполняем (label должен быть новым):

```bash
sudo python3 diagnose-p99.py --label another-original
sudo python3 diagnose-p99.py --label another-stable --stable-warmup
sudo chown -R "$(id -u):$(id -g)" results/p99-review
python3 report-p99.py --original another-original --stable another-stable
```

Первые команды повторяют 24×5s каждая плюс подготовка, чтение журналов и ожидание естественного TTL. Скрипт не меняет конфигурации/службы; исходная серия специально воспроизводит небезопасную методику удаления **только кэша ДЗ №5**. Для новых обычных замеров используем стабильный прогрев.
'''
(r/'p99-review/summary.json').write_text(json.dumps(summary,indent=2)+'\n')
(r/'p99-review/README.md').write_text(text)
print(json.dumps({k:v for k,v in summary.items() if k!='cases'},indent=2))
