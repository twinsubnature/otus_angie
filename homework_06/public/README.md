# ДЗ №6. Публичный стенд ACME

## Выпуск Let's Encrypt Production

На `ubuntu-angie` публичный контейнер Angie 1.12.6 работает с Production. Применяем `challenge=http`, `profile=shortlived`, `renew_before_expiry=2d` и IPv4-резолвинг. Ключ аккаунта Production отличается от ключа Staging. Состояние двух сред хранится в отдельных постоянных каталогах.

Из `/home/andrey/OTUS/otus_angie/homework_06/public` с sudo и существующим файлом WAN IPv4 выполняем:

```bash
sudo ./production.sh
sudo python3 verify-staging.py --environment production --timeout 100
sudo docker compose -f compose.yaml -f compose.production.yaml ps
```

Для пересоздания и повторной проверки используем:

```bash
sudo docker compose -f compose.yaml -f compose.production.yaml up -d --force-recreate --wait
sudo python3 verify-staging.py --environment production --timeout 30
```

Получили сертификат с единственным IP SAN, совпадающим с локальным WAN-файлом. Издатель `Let's Encrypt YE2`, serial `065730FEEF986296B87F3742FF53B9696E78`. Срок действия с **25.12.2026 10:58:27 UTC** по **01.01.2027 02:58:26 UTC**, 575999 секунд. Цепочка реально отдаваемого сертификата проверена штатным хранилищем CA в Python, curl и HTTP/3-клиенте aioquic. [Отчёт выдачи](results/production-before-recreate.json) · [Журнал Angie](results/production-issuance.txt)

| Путь проверки | Результат |
|---|---|
| LAN с ubuntu-angie на `18443` | IP SAN, цепочка штатных CA, HTTP/2 200 и полноценный HTTP/3 GET с ответом 200 и телом тестовой страницы |
| LAN с ubuntu-main на `18443` | IP SAN, serial и отпечаток совпали, цепочка штатных CA и HTTP/2 200 |
| Публичный IPv4 из ubuntu-angie на `443` | HTTP/2 и HTTP/3 GET вернули 200, цепочка проверена. Для этого пути возможен NAT loopback |
| Независимый мобильный интернет пользователя, Wi-Fi и VPN отключены | Пользователь подтвердил открытие `OTUS Angie Homework 06 Public` по публичному HTTPS без предупреждений о сертификате |
| Входящая проверка CA из интернета | Успешная выдача Production через HTTP-01 |

Пользовательская проверка из мобильной сети подтверждает внешний HTTPS. Версия HTTP в браузере телефона при этой проверке не фиксировалась. [LAN на ubuntu-main](results/production-lan.json) · [Публичный адрес из ubuntu-angie](results/production-wan-path.json) · [Подтверждение пользователя](results/production-user-external.json)

После пересоздания публичного контейнера совпали serial, отпечаток, даты и все файлы состояния Production. Побайтовая сверка сохранила состояние Staging. Файлы и процессы локальной лабораторной также совпали с исходным снимком. [Сохранность](results/production-persistence.json) · [HTTPS после пересоздания](results/production-after-recreate.json)

Начало продления рассчитали как `notAfter - 2d`: **30.12.2026 02:58:26 UTC**. Эта дата совпала с расписанием Angie. Фактическое плановое продление Production пока не наблюдалось.

## Выпуск Let's Encrypt Staging

До переключения на Production проверили Staging. Входящая HTTP-01 проверка прошла после настройки Keenetic и ручной проверки пользователя из мобильной сети. В сертификате единственный IP SAN совпал с адресом из локального файла. Адрес и PEM-файлы храним под `/var/lib/otus-hw06-public/`.

Из `/home/andrey/OTUS/otus_angie/homework_06/public` используем sudo и файл `/var/lib/otus-hw06-public/private/wan-ipv4` с WAN IPv4 провайдера:

```bash
sudo ./staging.sh
sudo python3 verify-staging.py --timeout 300
sudo docker compose -f compose.yaml -f compose.staging.yaml ps
```

Для пересоздания действующего Staging-контейнера применяем оба Compose-файла:

```bash
sudo docker compose -f compose.yaml -f compose.staging.yaml up -d --force-recreate --wait
sudo python3 verify-staging.py --timeout 30
```

Конфигурацию `staging.conf` генерируем вне Git. Отдельный корень `(STAGING) Pretend Pear X1` скачиваем с официального сайта в `/var/lib/otus-hw06-public/trust/staging-root.pem` и явно передаём тестовым клиентам. [Тестовые корни Let’s Encrypt](https://letsencrypt.org/docs/staging-environment/#root-cas)

Получили сертификат с издателем `(STAGING) Artificial Amaranth YE1`, serial `2CC24C249B9236B955B5B7B3450401AB32E5`. Интервал действия с 25.12.2026 10:50:31 UTC по 01.01.2027 02:50:30 UTC составляет 575999 секунд. Angie запланировал продление на 30.12.2026 02:50:30 UTC с `renew_before_expiry=2d`. Проверили конфигурацию и расписание, фактического планового продления Staging в этом этапе ещё не наблюдали.

HTTPS отдал выданный сертификат, HTTP/2 и HTTP/3 вернули 200. После пересоздания сохранились serial, отпечаток, даты и все файлы ACME. С `ubuntu-main` дополнительно проверили IP SAN, цепочку с отдельным PEM, HTTP/2 и QUIC. [До пересоздания](results/staging-before-recreate.json) · [После пересоздания](results/staging-after-recreate.json) · [Сохранение состояния](results/staging-persistence.json) · [Проверки с ubuntu-main](results/staging-lan.json)

Во время начального выпуска несколько соединений Angie с CA завершились тайм-аутом. Прямые запросы curl по IPv4 проходили. В `@acme` добавили явный IPv4-резолвинг и таймаут соединения 10 секунд, затем повторили запросы через reload публичного Angie. Выдача завершилась успешно. Причину перемежающихся сетевых тайм-аутов не установили. [Журнал выдачи без адресов](results/staging-issuance.txt)

## Первоначальный запуск с временным сертификатом

Из `/home/andrey/OTUS/otus_angie/homework_06/public` с sudo запускаем отдельный Compose-проект с Angie 1.12.6:

```bash
sudo ./check-acme-configs.sh
sudo ./prepare.sh
sudo docker compose ps
```

[Compose](compose.yaml) использует отдельную Docker-сеть. Активная конфигурация `bootstrap.conf` содержит только тестовую страницу по HTTP и HTTPS и контрольный HTTP-путь. Для HTTPS создаём самоподписанный сертификат на семь дней с IP SAN `192.168.50.20`. Закрытый ключ имеет права `600` и хранится в `/var/lib/otus-hw06-public/bootstrap/`. Открытую копию для проверки читаем из `/var/lib/otus-hw06-public/trust/bootstrap.crt`.

## Проверки с ubuntu-main

Из локального `homework_06/public` копируем открытый сертификат во временный файл. Используем curl с HTTP/2 и OpenSSL с QUIC. Сертификат проверяем только для этих запросов:

```bash
cert=$(mktemp)
scp -F /home/andrey/.ssh/config angie:/var/lib/otus-hw06-public/trust/bootstrap.crt "$cert"
./check.sh "$cert"
```

| Проверка | Результат |
|---|---|
| `http://192.168.50.20:18080/` | HTTP/1.1 200, текст `OTUS Angie Homework 06 Public` |
| `https://192.168.50.20:18443/` | HTTP/2 200, тот же текст, проверка сертификата по LAN IP прошла |
| `/.well-known/acme-challenge/otus-check` по HTTP | 200, `text/plain`, ровно `OTUS-ACME-OK`, заголовка `Location` нет |
| UDP `18443` | QUICv1, проверка сертификата прошла |
| API, статус, метрики, путь локального CA и неизвестный challenge | HTTP и HTTPS возвращают 404 |

[Отчёт с ubuntu-main](results/lan.txt) · [Запуск и angie -t](results/deploy.txt)

## Проброс на Keenetic

Пользователь настроил на WAN-интерфейсе провайдера следующие правила.

| Входящий порт WAN | Назначение на ubuntu-angie | Порт контейнера |
|---|---|---|
| TCP `80` | `192.168.50.20:18080` | TCP `80`, HTTP-01 и контрольный путь |
| TCP `443` | `192.168.50.20:18443` | TCP `443`, HTTPS |
| UDP `443` | `192.168.50.20:18443` | UDP `443`, QUIC |

После настройки проброса пользователь проверил контрольный путь с независимой внешней сети по публичному IPv4. Для HTTP-01 Let’s Encrypt использует внешний TCP `80`. Первоначальный самоподписанный сертификат содержал LAN IP в SAN. [Переадресация в Keenetic](https://support.keenetic.com/titan/kn-1810/en/15748-port-forwarding.html) · [HTTP-01 в Let’s Encrypt](https://letsencrypt.org/docs/challenge-types/#http-01-challenge)

## Подготовленные конфигурации Let’s Encrypt

| Среда | ACME directory | Постоянное состояние на ubuntu-angie |
|---|---|---|
| Staging | `https://acme-staging-v02.api.letsencrypt.org/directory` | `/var/lib/otus-hw06-public/acme/staging/` |
| Production | `https://acme-v02.api.letsencrypt.org/directory` | `/var/lib/otus-hw06-public/acme/production/` |

[Генератор](render.py) задаёт отдельный ACME-клиент для каждой среды, `challenge=http`, `profile=shortlived`, `renew_before_expiry=2d` и проверку TLS-соединения с CA. Для проверки конфигураций используем `--offline`, адрес из диапазона документации и одноразовый контейнер без сети. Первоначальный запуск загружает `bootstrap.conf`, для Staging применяем [дополнительный Compose-файл](compose.staging.yaml).

К выпуску переходим после подтверждения входящего доступа. Для целевой конфигурации передаём генератору `--ip-file` с одним WAN IPv4 из локального файла вне Git. Начинаем со Staging и используем его состояние. Production подключаем отдельной конфигурацией после проверки Staging. При первом запуске каждой ACME-конфигурации TLS начинает отдавать сертификат после успешной выдачи. [Проверки шаблонов](results/acme-configs.txt) · [Профиль shortlived](https://letsencrypt.org/docs/profiles/#shortlived)
