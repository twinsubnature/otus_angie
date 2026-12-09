# ДЗ №5. Оптимизация производительности веб-сервисов

## Сопоставление плана задания

В проверяем клиентский кэш, валидаторы/304 и серверный кэш одной страницы. Для полного охвата используем gzip, brotli, zstd, image_filter, адаптивное изображение, настройку лимитов и сетевого/файлового ввода-вывода. 
Прежние результаты сохраняем в [results/initial/](results/initial/README.md); 
последние сохранённые измерения — в [results/README.md](results/README.md).

| Требование | Реализация в пакетном варианте | Реализация в Docker | Проверка и результат |
|---|---|---|---|
| Высокие нагрузки | 4 workers auto, 4096 соединений/worker, RLIMIT и systemd 16384, reuseport, sendfile/TCP, keepalive, file cache | Та же политика, nofile 16384 в Compose | `/proc` всех workers; 1200 одновременных keepalive с повторным использованием; отдельные статические замеры |
| gzip, brotli, zstd | Angie 1.12.6, официальные модули 1.12.6-1~resolute; сжатие на лету | Тот же Angie, официальный Ubuntu-образ с модулями 1.12.6-1~resolute | Content-Encoding, Vary, q=0, отсутствие поддержки, распаковка трёх ресурсов; размеры и RPS отдельно |
| Клиентский кэш | CSS с версией — год, прочая статика — час, ETag/Last-Modified | То же | Cache-Control, 304 и пустое тело по обоим валидаторам |
| image_filter | libgd и ngx_http_image_filter_module, ограниченные ширины | Те же директивы, модуль и libgd из закреплённого Ubuntu-образа | Реальные JPEG 320×200, 640×400, 960×600, 1280×800; ошибки 404/415 |
| Адаптивные изображения | img srcset/sizes, варианты создаёт image_filter | Та же тема | Chromium: viewport/DPR → currentSrc; 10 сценариев; пропорции 8:5, нет переполнения |
| Динамический серверный кэш | Только анонимный GET/HEAD `/performance/`, TTL 60 s | То же, отдельный кэш контейнера | MISS→HIT, EXPIRED→HIT; настоящий вход WordPress: персональный BYPASS, анонимный кэш неизменен |

## Структура и адреса

- `render.py` — единый генератор `package/angie.conf` и `docker/angie.conf`; профиль `initial` нужен только для изолированных сравнений остальных настроек.
- `package/` — зависимости, установка, PHP-FPM и systemd-служба отдельного экземпляра Angie.
- `docker/`, `compose.yaml` — Angie с модулями, PHP/WordPress, MariaDB; отдельный Dockerfile браузерных тестов.
- `versions.env`, `prepare.sh`, `wp-config.php`, `bootstrap.php` — закреплённый WordPress 7.1.5, проверка SHA-256, подключение БД, установка страницы и администратора.
- `theme/`, `assets/`, `make-image.py`, `mu-plugins/` — тема, исходный JPEG, версии CSS, генератор тестового рисунка и наблюдаемость PHP.
- `check*.py`, `browser-check.py`, `origin-proof.py`, `lifecycle.sh`, `bench*.sh`, `summarize*.py` — проверки и измерения; `results/` — отчёты, JSON, JPEG и скриншоты.

Для проверки открываем пакетный вариант <http://192.168.50.20:8080/performance/> и Docker <http://192.168.50.20:8081/performance/>.
Точный путь `/` пакетного варианта на 8080 возвращает временный `302` на `/performance/` и `Cache-Control: no-store`. Остальные маршруты сохраняем; корень Docker на 8081 не меняем. Проверяем код, Location и содержимое после перехода:

```bash
curl -I http://192.168.50.20:8080/
curl -fsSL --max-redirs 3 http://192.168.50.20:8080/ -o /tmp/hw05-root.html
grep -F '<title>Оптимизация производительности веб-сервисов</title>' /tmp/hw05-root.html
```

Favicon явно подключаем в `theme/index.php`: используем существующий PNG WordPress `/wp-includes/images/w-logo-blue-white-bg.png` размером 80×80, `rel="icon"`, `type="image/png"`. Файл уже входит в закреплённый архив WordPress, отдельная генерация не нужна. На обоих портах проверяем `Content-Type: image/png` и PNG-сигнатуру; в корне пакета проверяем HTML после перехода на `/performance/`.

```bash
curl -I http://192.168.50.20:8080/wp-includes/images/w-logo-blue-white-bg.png
curl -I http://192.168.50.20:8081/wp-includes/images/w-logo-blue-white-bg.png
```

Исходные серверы без сжатия/кэша доступны только на VM: `127.0.0.1:18084/18085`. 
Порты 19084/19085 используются временно только в тестах настройки. 
На стенде активна только ДЗ №5. Предыдущие лабораторные остановлены, их автозапуск отключён; исходники, БД, образы и тома сохранены. Старые конфигурации общего Angie выведены из `/etc/angie/http.d/`, сам `angie.service` и `otus-hw04-backend.service` отключены. ДЗ №5 использует отдельные `otus-hw05-angie` и `otus-hw05-php`.
В Docker меняем только публикацию `8081:8085` и `WP_URL` на внешний адрес; listener и healthcheck внутри контейнера остаются на 8085.
Исторические `results/` сохраняют фактические порты 8084/8085 и условия прошлых прогонов. Новые порты в текущих скриптах не меняют эти результаты.

## Освобождение стенда

На `ubuntu-angie` перед переносом останавливаем старые пакетные службы и отключаем их автозапуск:

```bash
sudo systemctl disable --now angie otus-hw04-backend
retired=/etc/angie/disabled-http.d/hw01-04-20261209
sudo install -d -m 755 "$retired"
for name in default.conf otus-static.conf otus-hw04.conf; do
    if sudo test -f "/etc/angie/http.d/$name"; then
        sudo mv -n "/etc/angie/http.d/$name" "$retired/"
    fi
done
sudo angie -t
```

Контейнеры ДЗ №3–4 уже остановлены, имеют `restart=no` и не занимают порты. При повторении на запущенном стенде выполняем `sudo docker update --restart=no ИМЯ` и `sudo docker stop ИМЯ` только для контейнеров `otus-angie-homework-03-angie-1`, `otus-angie-homework-04-angie-1`, `otus-angie-homework-04-backend-1`. ДЗ №1–2 отдельных запущенных компонентов не имеют. SSH, Samba, Docker и общую MariaDB сохраняем работающими.

## Подготовка и пакетный запуск

Используем Ubuntu 26.04, sudo и Docker Engine с Compose. Работаем из `homework_05` на `ubuntu-angie`. Проверяем свободные порты 8080/8081 командой `sudo ss -ltnp`.
На стенде официальный APT-репозиторий Angie уже настроен; на чистой Ubuntu 26.04 сначала добавляем его:

```bash
sudo install -d -m 0755 /etc/apt/keyrings
sudo curl -fsSL https://angie.software/keys/angie-signing.gpg -o /etc/apt/keyrings/angie-signing.gpg
echo 'deb [signed-by=/etc/apt/keyrings/angie-signing.gpg] https://download.angie.software/angie/ubuntu/26.04 resolute main' | sudo tee /etc/apt/sources.list.d/angie.list
```

Устанавливаем совместимые версии модулей и зависимости проверок, готовим сайт, запускаем:

```bash
sudo bash package/dependencies.sh
bash prepare.sh
python3 render.py package package/angie.conf
python3 render.py docker docker/angie.conf
sudo systemctl enable --now mariadb
sudo bash package/install.sh
sudo angie -t -c /etc/otus-hw05/angie.conf
systemctl is-active otus-hw05-php otus-hw05-angie
curl -I http://192.168.50.20:8080/performance/
```

`prepare.sh` скачивает WordPress, проверяет SHA-256, добавляет тему/исходники и создаёт `.env` с правами 600 и случайными паролями. 
Для другого адреса меняем `LAB_HOST` в `.env` **до** первой установки. 
Сохраняем `.env` для повторного запуска. Администратор — `hw05admin`, пароль — локальный `WP_ADMIN_PASSWORD`. 
Bootstrap использует правильную сигнатуру `wp_install` и исправляет пароль администратора у прежней установки с ошибочным порядком аргументов.

Пакетный сайт находится в `/var/www/otus-hw05/wordpress`; БД/пользователь — `hw05`, доступ пользователя только к своей БД. 
Окружение службы — `/etc/otus-hw05/package.env` с правами 600. 
PHP-FPM слушает только `127.0.0.1:9084`, до пяти PHP workers. 
У Angie отдельные PID, логи и кэш: `/var/log/otus-hw05/`, `/var/cache/otus-hw05/`. 
Повторная установка сохраняет БД и существующее окружение. В уже установленном варианте отдельно обновляем `WP_URL=http://192.168.50.20:8080` в `/etc/otus-hw05/package.env` через `sudoedit`, сохраняем права 600 и перезапускаем `otus-hw05-php` перед запуском Angie. Остальные значения окружения сохраняем.

При изменении конфигурации генерируем и проверяем её перед reload. 
При изменении RLIMIT/systemd требуется restart, чтобы обновить лимиты master-процесса:

```bash
python3 render.py package package/angie.conf
sudo install -m 644 package/angie.conf /etc/otus-hw05/angie.conf
sudo angie -t -c /etc/otus-hw05/angie.conf
sudo systemctl reload otus-hw05-angie
```

## Docker Compose

На `ubuntu-angie`, из `homework_05`, после `prepare.sh` и генерации конфигураций выполняем:

```bash
sudo docker compose config --quiet
sudo docker compose build
sudo docker compose up -d --wait
sudo docker compose exec -T wordpress php /opt/hw05/bootstrap.php
sudo docker compose exec -T angie angie -t
curl -I http://192.168.50.20:8081/performance/
sudo docker compose ps
```

Dockerfile использует официальный `angie:1.12.6-ubuntu`, закреплённый digest, с готовыми модулями `angie-module-brotli`, `angie-module-zstd`, `angie-module-image-filter` версии 1.12.6-1~resolute. Загружаем только эти три фильтра. Выбран Ubuntu-образ: при установке модулей в Alpine из меняющегося APK-репозитория возникало предупреждение о сборке zstd с 1.5.7 при runtime 1.6.0; в окончательном образе libzstd 1.5.7 согласована, `angie -t` проходит без предупреждения. 
В конфигурации явно загружаем три filter-модуля из `/usr/lib/angie/modules/`. 
Совместимость проверена загрузкой модулей и `angie -t` в обеих ОС. 
БД Docker отдельная, хранится в именованном томе; порт наружу не опубликован.
DNS upstream обновляется через resolver Docker. 
Healthcheck Angie запрашивает CSS через HTTP, поэтому up --wait дожидается готового слушателя. 
После изменения исходников повторяем `prepare.sh`, генерацию, `build` и `up -d --wait`.

Логи контейнерного Angie направлены в stdout/stderr: `sudo docker compose logs --tail 30 angie`. 
Не читаем `/dev/stdout` через отдельный процесс tail внутри контейнера. 
Для пакета используем `/var/log/otus-hw05/access.log`, `error.log`, `php.log`, `php-access.log`.

## Значения для высоких нагрузок

На VM 4 vCPU и 7.2 GiB RAM. `worker_processes auto` реально создаёт четыре workers в каждом варианте; CPU-квоты контейнеру не заданы. 
Явную привязку к CPU не вводим: распределением занимается планировщик VM.

- `worker_connections 4096` задаёт лимит соединений worker, включая upstream. Для динамики нужны также соединения к PHP; 4×4096 не означает столько же одновременно обрабатываемых PHP-запросов.
- `worker_rlimit_nofile 16384`, systemd `LimitNOFILE=16384` и Compose `ulimits.nofile=16384` согласованы. Есть запас для файлов статики/кэша, журналов и слушающих сокетов. Фактические soft/hard лимиты всех workers проверяем через `/proc`.
- `fs.nr_open=2147483584`, `fs.file-max=9223372036854775807` не ограничивают выбранный RLIMIT. `somaxconn=4096` допускает `listen backlog=1024`; `reuseport` создаёт очередь приёма для каждого worker. Это снимок текущей VM, а не значения для переноса на любую систему. Общие sysctl не меняем.
- `keepalive_timeout 30`, `keepalive_requests 1000` допускают повторное использование соединения и ограничивают удержание простаивающих клиентов. Проверено 1200 одновременно открытых соединений с повторным запросом на том же TCP-соединении.
- `sendfile on`, `tcp_nopush on`, `tcp_nodelay on` настраивают отдачу файлов и работу TCP. `pcre_jit on` ускоряет повторные регулярные выражения. Таймауты заголовка/тела/отправки по 10 s и сброс timed-out соединений подходят для небольшой учебной страницы.
- `open_file_cache max=512 inactive=30s`, `valid=10s`, `min_uses=2` уменьшают повторные открытия/проверки горячей статики. Ошибки файлов не кэшируем. CSS обновляем новым именем, что согласуется с браузерным immutable.

Размеры лимитов выбраны с запасом для этой VM; предыдущие лабораторные сейчас остановлены. Изолированные замеры статики оценивают пакет этих изменений; отдельным директивам прирост не приписываем.
Замер при малом количестве параллельных запросов не доказывает предельную ёмкость сервера.

## Сжатие и согласование

Для HTML и текстовых MIME-типов используем динамические фильтры: gzip level 5, brotli level 5, zstd level 3, порог 512 байт. 
Уровни умеренные, без максимальной нагрузки кодировщика. 
JPEG повторно не сжимаем. `.gz`, `.br`, `.zst` заранее не создаём, 
static-модули не загружаем: даже HIT HTML проходит кодирование на лету под запрос клиента.

Для каждого алгоритма проверяем его единственный токен Accept-Encoding, заголовок Content-Encoding, Vary, распаковку и совпадение с identity. 
Дополнительно проверяем отсутствующий/пустой заголовок, unsupported deflate, запреты q=0 и положительные q. 
Среди одновременно разрешённых алгоритмов текущая цепочка фильтров выбирает zstd → br → gzip; положительные веса разных алгоритмов между собой не ранжируются. 
Запрещённый q=0 алгоритм не используется. 
Это политика штатных фильтров; она отражена в тестовой матрице, не обещаем выбор максимального положительного q.

Проверенные примеры для обоих вариантов (`results/ports-8080-8081/negotiation-review.json`):

| Accept-Encoding | Фактический Content-Encoding |
|---|---|
| `gzip` / `br` / `zstd` | соответственно `gzip` / `br` / `zstd` |
| `gzip, br, zstd` | `zstd` |
| `br;q=1, zstd;q=0.1, gzip;q=0.9` | `zstd`: положительные веса не ранжируются |
| `gzip;q=1, br;q=0.1, zstd;q=0` | `br`: zstd запрещён, затем действует порядок фильтров |
| `zstd;q=0, br;q=0, gzip` | `gzip` |
| `br;q=0, gzip;q=0, zstd;q=0` | заголовок отсутствует, identity допустим по умолчанию |
| отсутствует, пустой, `identity` или `deflate` | заголовок отсутствует, identity |

На ubuntu-angie из homework_05 повторяем матрицу с распаковкой ответов и проверкой Vary:

```bash
out="results/negotiation-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$out"
python3 check-negotiation.py --output-dir "$out" > "$out/negotiation.txt"
curl -sS -o /dev/null -D - -H 'Accept-Encoding: br;q=1, zstd;q=0.1' http://192.168.50.20:8080/assets/style.v2.css
curl -sS -o /dev/null -D - -H 'Accept-Encoding: zstd;q=0, br;q=0, gzip' http://192.168.50.20:8081/assets/style.v2.css
```

Первый curl даёт `Content-Encoding: zstd`, второй — `gzip`; Vary содержит Accept-Encoding. В скрипте также проверены `q=0.000`. 
Веса — разрешение/запрет в этой цепочке, а не строгий выбор максимального q. 
Случай запрета одновременно всех кодировок **и identity** этими проверками не покрыт; полной реализации всех форм Accept-Encoding не заявляем.

На обычном HTTP по LAN Chromium может не объявлять brotli/zstd: браузерные ограничения secure context отличаются от возможностей сервера. 
Эти алгоритмы проверены прямыми HTTP-клиентами с явным Accept-Encoding; HTTPS/HTTP2/HTTP3 в состав шести запрошенных направлений не добавлялись.

## Клиентский и серверный кэш

`style.v1.css` сохранён без изменений, новый дизайн использует `style.v2.css`. 
Оба версионированных имени получают `public, max-age=31536000, immutable`; при следующем изменении меняем версию имени и ссылку. 
Остальная статика WordPress — TTL 1 час с Expires, ETag и Last-Modified. 
Проверяем 304 с пустым телом по обоим валидаторам. 
Свежий браузерный ресурс повторно по сети не загружается; 304 проверяет сценарий валидации.

Серверный FastCGI-кэш сохранён: только точный `/performance/`, GET/HEAD, без cookie, Authorization и параметров. 
Зона ключей 10 MiB, диск до 100 MiB, inactive 10 минут, TTL 60 s, cache lock. 
Ключ включает схему, Host с портом и исходный URI. 
Не игнорируем Set-Cookie/Cache-Control/Expires приложения. 
HTML получает клиентский `no-cache`; `X-HW05-Cache` и `X-HW05-Origin` показывают источник ответа.

Проверяем не только фиктивную cookie, но и настоящий вход WordPress. MU-plugin добавляет `hw05-personal` только авторизованному пользователю. 
Два персональных запроса дают BYPASS и разные origin; следующий анонимный HIT возвращает прежний публичный HTML без персонального маркера.

## image_filter и адаптивные изображения

Исходный `assets/scene.v1.jpg` — JPEG 1600×1000, созданный `make-image.py`; он уже включён в проект. Для повторной генерации выполняем `python3 make-image.py` с Pillow. 
Прямоугольник, окружность и сетка позволяют увидеть растяжение. Производные JPEG заранее не генерируем: `/images/320|640|960|1280/scene.v1.jpg` используют alias на один исходник и `image_filter resize WIDTH -`, quality 85. 
Проверяем реальные размеры библиотекой Pillow. 
Буфер чтения ограничен 1 MiB, размеры URI — белым списком, произвольные огромные преобразования недоступны.

В теме используем width-descriptor `srcset` и `sizes="(max-width: 672px) calc(100vw - 32px), 640px"`. CSS задаёт ту же ширину слота, максимум 640 px, `height:auto`; атрибуты width/height сохраняют пропорцию 8:5. Браузер сопоставляет ширину слота с DPR: слот 320 px при DPR=1 выбирает 320w, при DPR=2 — 640w; слот 480 при DPR=2 — 960w; слот 640 при DPR=2 — 1280w. 
Выбор зависит также от браузерного кэша и условий сети; тестируем свежие контексты Chromium.

Отсутствующий файл или неподдерживаемая ширина дают 404. `/image-test/not-image` и `/image-test/too-small-buffer` специально показывают 415. 
Ответы resize получают часовой клиентский TTL. Image_filter декодирует и кодирует JPEG при каждом сетевом обращении: это экономия передаваемых пикселей/байтов, а не бесплатный серверный CPU. 
Кэш браузера уменьшает повторные преобразования; дисковый серверный кэш изображений здесь не добавляли.

## Общая проверка

На `ubuntu-angie`, из `homework_05`, начинаем проверку динамики с холодного кэша без параллельной нагрузки:

```bash
# Останавливаем только Angie ДЗ №5, чтобы очистить и открытые дескрипторы.
sudo systemctl stop otus-hw05-angie
sudo find /var/cache/otus-hw05 -type f -delete
sudo systemctl start otus-hw05-angie
# Пересоздаём только frontend: его кэш эфемерный, БД/PHP не затрагиваем.
sudo docker compose up -d --no-deps --force-recreate --wait angie
out="results/check-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$out"
python3 -u check.py package --expiry > "$out/check-package.txt"
python3 -u check.py docker --expiry > "$out/check-docker.txt"
python3 check-extended.py package --output-dir "$out" > "$out/extended-package.txt"
python3 check-extended.py docker --output-dir "$out" > "$out/extended-docker.txt"
python3 check-negotiation.py --output-dir "$out" > "$out/negotiation.txt"
```

TTL-сценарий ждёт 62 секунды. Расширенные тесты требуют brotli, zstd и Pillow; приватность проверяется с паролем из локального `.env`, без записи паролей/cookie в отчёты. 
В уже настроенной установке используем bootstrap новой версии, если прежний пароль администратора ещё не исправлен.

Для браузерных тестов собираем закреплённый Playwright 1.56.0 и запускаем с доступом к адресам VM:

```bash
sudo docker build -f docker/Dockerfile.tests -t otus-hw05-tests .
out="results/browser-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$out"
sudo docker run --rm --network host --ipc host -v "$PWD:/work" otus-hw05-tests \
    --output-dir "/work/$out" > "$out/browser.txt"
sudo chown -R "$(id -u):$(id -g)" "$out"
```

Скриншоты и `browser.json` фиксируют выбранные URL, DPR, натуральные и отображаемые размеры. С `ubuntu-main` проверяем оба публичных адреса через curl. 
После переноса проверяем оба новых адреса с `ubuntu-main`. Ручная проверка `/performance/` на обоих портах подтверждена пользователем. Корень 8080 в приватном окне также подтверждён пользователем. В обычном профиле оставалась Dimension; после отключения кэша в DevTools результат ещё не подтверждён. Маршрутизацию повторно не меняем.

## Нагрузочные измерения

Все группы запускаем **последовательно**, без других тестов/нагрузки на VM:

```bash
bash bench.sh package
bash bench.sh docker
python3 summarize.py
bash bench-cache.sh package
bash bench-cache.sh docker
bash bench-compression.sh package
bash bench-compression.sh docker
bash bench-tuning.sh package
bash bench-tuning.sh docker
python3 summarize-extended.py
```

- `bench.sh`: прежнее комплексное сравнение портов baseline/optimized, ApacheBench HTTP/1.0, три прогона по 10 s, cap 1 000 000, c=10, флаг -k, identity. 
Фактически отчёты показывают `Keep-Alive requests: 0`: динамический ответ HTTP/1.0 завершает соединение. Это относится также к прежним отчётам в initial/. 
Для реального keepalive используем следующие wrk-сравнения HTTP/1.1. Эффект включает серверный кэш и различия серверных настроек; сжатию его не приписываем.
- `bench-cache.sh`: wrk HTTP/1.1, t=2, c=16, 5 s, три прогона. Один публичный порт и одна конфигурация, одинаковые несжатые тела; безвредная cookie включает BYPASS, её отсутствие — HIT. 
Это отдельная оценка серверного кэша.
- `bench-compression.sh`: тот же wrk и прогретый HTML; перед каждым прогоном warm-cache.py без удаления работающего кэша проверяет файл возрастом <40 s и 20 HIT с одинаковым origin, сохраняя preflight JSON; меняем только identity/gzip/br/zstd. Таблица байтов и локальный RPS показывают экономию трафика и стоимость кодирования. На loopback сокращение байтов не гарантирует рост RPS.
- `bench-tuning.sh`: отдельный временный экземпляр на loopback 19084/19085, только CSS identity, t=2, c=128, 5 s, три прогона. Меняем только профиль общих/сетевых/файловых настроек initial/current. У PHP и кэша динамики в этом сравнении работы нет. Trap удаляет тестовый контейнер/процесс; production-порты не останавливаем.

Чередуем порядок прогонов. Итоги — медианы повторов, сырые отчёты сохраняем. 
Всплески старой серии исследованы: 12/24 исходных прогонов >100 ms; при повторении удаления кэша 11/24, при корректном прогреве 0/24. В повторе обнаружены один MISS и около 15 ожидающих HIT по 500 ms: удаление файлов не сбрасывало open_file_cache workers, а новый MISS запускал cache-lock ожидание. Коррекция гистограммы wrk превращала несколько таких ожиданий в p99 около 0.44 s. Это артефакт подготовки/старта кэша, а не свойство только gzip/br/zstd. Для каждого старого запроса нет сохранённой телеметрии; соответствие причины установлено для воспроизведённых случаев. **Улучшения производственных хвостовых задержек не заявляем.** Полные CPU/журналы/параметры и контрольная серия — [разбор p99](results/p99-review/README.md). Краткие тесты на VM не заменяют длительный нагрузочный/сетевой тест и не определяют производственную ёмкость. Пакетный вариант и Docker не ранжируем: версии PHP/MariaDB различаются.

## Воспроизводимость чисел

[Реестр измерений](results/MEASUREMENTS.md) для каждой группы указывает команду/файлы, параметры, число повторов, состояние кэша и сжатие; полный машинный индекс с SHA-256 — `results/measurement-index.json`. `python3 audit-measurements.py` независимо пересчитывает медианы из 48 текущих wrk, 12 текущих ab и 12 архивных ab и сверяет с JSON. Прежние числа не перезаписываем. Снимок прежних скриптов/конфигураций — `results/provenance/before-p99-review/`.

Исходные сырые отчёты не содержали per-run cache/encoding заголовков и CPU, поэтому их параметры частично восстановлены из скриптов/имён. Это ограничение ретроспективного аудита. В новых диагностических сериях фиксируются полная команда, времена UTC, фактические cache/encoding/origin, все статусы из журналов и CPU; старые RPS не подменяются новыми молча. `p99` в отчётах — медиана p99 трёх отдельных прогонов, а не pooled p99 всех запросов; wrk использует корректированную гистограмму.

```bash
sudo python3 diagnose-p99.py --label another-original
sudo python3 diagnose-p99.py --label another-stable --stable-warmup
sudo chown -R "$(id -u):$(id -g)" results/p99-review
python3 report-p99.py --original another-original --stable another-stable
python3 audit-measurements.py
```

Для новых обычных замеров `bench-compression.sh`/HIT-фаз `bench-cache.sh` применяют warm-cache.py. При холодной функциональной проверке сначала останавливаем экземпляр или пересоздаём контейнер, как показано выше: удалять файл у работающего open_file_cache и считать один GET достаточным прогревом нельзя.

## Остановка и повторный запуск

На `ubuntu-angie`, из `homework_05`, останавливаем только новую работу:

```bash
sudo systemctl stop otus-hw05-angie otus-hw05-php
sudo docker compose down
```

Общую MariaDB не останавливаем, том Docker не удаляем. Возвращаем работу:

```bash
sudo systemctl start otus-hw05-php otus-hw05-angie
sudo docker compose up -d --wait
curl -I http://192.168.50.20:8080/performance/
curl -I http://192.168.50.20:8081/performance/
```

Для автоматической проверки выполняем `bash lifecycle.sh > "$out/lifecycle.txt" 2>&1` (каталог `$out` создаём как в общей проверке): порты 8080/8081 перестают отвечать, слушатели прежних работ остаются закрыты, после старта HTML совпадает без повторного bootstrap. БД сохраняются; контейнерный дисковый кэш после пересоздания прогревается заново. Службы включены в автозагрузку, контейнеры используют `restart: unless-stopped`.

`.env`, `runtime/`, Python bytecode и все `STATUS.md` в Git не добавляем. Статусы сохраняем только на `ubuntu-angie`; результаты тестов секретов не содержат.

## Проверка текущего запуска

Favicon на `/` и `/performance/` обоих портов проверяем по HTML и содержимому PNG, отчёты — [results/favicon/](results/favicon/README.md). При обновлении темы повторяем `prepare.sh`, копируем тему в пакетную установку и пересобираем Docker. Старый HTML FastCGI-кэша очищаем только при остановленном frontend, как в общей проверке.

Точный корень пакета: GET/HEAD `/` → 302 `/performance/`, конечный HTML ДЗ №5, CSS и четыре размера изображений проверены с `ubuntu-main`. Результаты — [results/package-root-redirect/](results/package-root-redirect/README.md). Редирект применяем только к пакету; маршрутизацию Docker сохраняем.

Новые функциональные отчёты сохраняем отдельно в [results/ports-8080-8081/](results/ports-8080-8081/README.md). Оба варианта прошли проверку конфигурации, HTTP 200, MISS→HIT/TTL, трёх кодировок, 304, изображений и персонализации. Chromium прошёл 10 сценариев viewport/DPR. После остановки/старта HTML совпал, старые порты остались закрыты; записи страниц в обеих БД сохранились. Команды общей и браузерной проверки выше создают каталог с временем запуска, чтобы не переписать прошлые результаты. `lifecycle.sh` проверяет остановку и повторный запуск; отчёт также направляем в новый каталог.

При переносе проверяем gzip/br/zstd и распаковку, q=0/Vary, 304, JPEG всех размеров и ошибки, настоящий вход WordPress и изоляцию персональных ответов, MISS→HIT и TTL. Это функциональные запросы; нагрузочные замеры и `check-resources.py` с 1200 соединениями не запускаем. Скрипты `audit-measurements.py` и `report-p99.py` описывают архивные серии: указанные там старые порты относятся к сохранённым данным.

Для возврата ДЗ №3 сначала освобождаем 8080/8081 остановкой ДЗ №5. Возвращаем `otus-static.conf` из `/etc/angie/disabled-http.d/hw01-04-20261209/` в `/etc/angie/http.d/`, проверяем `sudo angie -t` и включаем `sudo systemctl enable --now angie`. Для ДЗ №4 также возвращаем `otus-hw04.conf` и включаем `sudo systemctl enable --now otus-hw04-backend`; после изменения конфигурации перезагружаем общий Angie. Контейнерные варианты прежних работ запускаем из соответствующего каталога через `sudo docker compose up -d`. `default.conf` на порту 80 возвращаем только при необходимости. При одновременной работе снова выбираем свободные порты.

## Официальные источники

[Brotli](https://angie.software/angie/docs/configuration/modules/external-modules/brotli/), 
[Zstd](https://angie.software/angie/docs/configuration/modules/external-modules/zstd/), 
[Image Filter](https://angie.software/angie/docs/configuration/modules/http/http_image_filter/), 
[Docker-образы Angie](https://angie.software/angie/docs/installation/docker/), 
[FastCGI](https://angie.software/angie/docs/configuration/modules/http/http_fastcgi/), 
[установка WordPress](https://developer.wordpress.org/advanced-administration/before-install/howto-install/).
