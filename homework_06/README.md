# ДЗ №6. Настройка HTTPS для веб-сервисов

## Сопоставление плана задания

| Требование | Реализация и проверка |
|---|---|
| Выпуск сертификатов | Локальный Smallstep step-ca 0.30.0, CoreDNS 1.13.1 и встроенный ACME Angie 1.12.6. Получили шесть локальных сертификатов и проверил Let's Encrypt Staging/Production на публичный IPv4 |
| Настройки HTTPS | Проверил цепочку до корня лаборатории, SAN, издателя, serial, даты, TLS 1.2 и TLS 1.3 на семи адресах |
| Возобновление сессий | Используем общий кэш 10 МБ, таймаут 10 минут и TLS tickets. OpenSSL показал `New → Reused` для TLS 1.2 и TLS 1.3 в обеих установках |
| Перенаправление и HSTS | На семи локальных адресах HTTP вернул `308` с сохранением пути и запроса, HTTPS вернул `Strict-Transport-Security: max-age=86400` |
| HTTP/2 и HTTP/3 | Получили HTTP/2 200 на всех адресах и HTTP/3 200 по QUIC в пакетной и контейнерной установках |
| Внешний сервис проверки | выполнил проверку через веб-интерфейс [webops.tools](public/results/external-check-webops-2026-12-25.json): VALID, IP совпал с SAN, доверенная публичная цепочка, TLS 1.3. Отдельно сохранён результат неудачной попытки [SSLchecker.com](public/results/external-check-sslchecker-2026-12-25.json) |
Предложенный сервис https://www.sslshopper.com/ssl-checker.html не открывается корректно, результата нет

В локальной части используем частный CA со своим корнем. В примерах для DNS-01 показаны делегирование и хуки. Здесь CoreDNS передаёт запросы точных имён `_acme-challenge` встроенному ACME-ответчику Angie. Публичный сертификат, его сохранение после пересоздания и внешняя пользовательская проверка описаны в [public/README.md](public/README.md). Аутентификация клиента по сертификату в материалах указана как дополнительное задание.

Обязательный пункт внешней проверки выполнен: сервис webops.tools подтвердил Production-сертификат, IP в SAN и публичную цепочку. SSLchecker.com при отдельной попытке ответил `No certificates were found`; причина не установлена. Связь с отсутствием CN рассматриваем только как гипотезу. Однако внешняя проверка с телефона также подтвердила доступность сайта и доверие браузера. Настройки публичного тестового контейнера содержат HTTP/2, HTTP/3 и кэш сессий. HTTP-перенаправление и HSTS проверены в обоих локальных вариантах. Фактическое автопродление доказано на коротких локальных сертификатах. Для Production подтверждены настройки и расписание; фактическое плановое продление пока не наблюдалось.

## Адреса и порты

| Сценарий | Метод | HTTP → HTTPS с LAN |
|---|---|---|
| `http-pkg.angie.test` | HTTP-01 | `192.168.50.20:80 → :443` |
| `dns-pkg.angie.test` | DNS-01 | `192.168.50.20:80 → :443` |
| `*.wildcard.angie.test` | DNS-01, пакетный Angie | `192.168.50.20:80 → :443` |
| `192.168.50.20` | HTTP-01, пакетный Angie | `192.168.50.20:80 → :443` |
| `http-docker.angie.test` | HTTP-01 | `192.168.50.20:8086 → :8444` |
| `dns-docker.angie.test` | DNS-01 | `192.168.50.20:8086 → :8444` |

Пакетный Angie слушает `192.168.50.20:80/tcp` и `443/tcp+udp`. В Compose Angie слушает `172.30.60.20:80/443`, Docker публикует эти порты на LAN как `8086/tcp` и `8444/tcp+udp`. UDP на обоих HTTPS-портах используется для QUIC. Отдельный публичный контейнер занимает `18080/tcp` и `18443/tcp+udp`. ДЗ №5 работает на прежних `8080/8081`.

Compose-сеть `172.30.60.0/24` использует шлюз `172.30.60.1`. ACME API доступен внутри стенда как `https://ca.angie.test:9443` (`172.30.60.10`). Каждый из каталогов `/acme/http/directory` и `/acme/dns/directory` принимает свой вид challenge. CoreDNS отвечает на `172.30.60.53:53/tcp+udp`, из LAN обращаемся к нему по `192.168.50.20:1053/tcp+udp`. Используем локальный DNS только для проверок этой лабораторной.

- Для HTTP-01 CA обращается на порт 80 по A-записи или прямо по LAN IP. A-записи Docker-имён указывают на контейнер, чтобы CA попадал на его порт 80.
- Для DNS-01 CoreDNS передаёт TXT-запросы для `dns-pkg` и `wildcard` на `172.30.60.1:5353/udp`, а для `dns-docker` на `172.30.60.20:5353/udp`. Ответы формирует Angie. На период проверки DNS-01 TXT в CoreDNS не кэшируются.
- С LAN для Docker используем `curl --resolve` с LAN-адресом и портом `8444`. Он сохраняет имя для SNI и проверки SAN. Для IP-сертификата пакетный Angie выбирает TLS-сервер по умолчанию.

[Compose и адресация](compose.yaml) · [Corefile](coredns/Corefile) · [Зона angie.test](coredns/angie.test.zone) · [Конфигурации Angie и CA](configure.py)

## Подготовка и запуск

С `ubuntu-main` подключаемся к стенду:

```bash
ssh -F /home/andrey/.ssh/config angie
```

На `ubuntu-angie` используем установленный Angie 1.12.6 с HTTP ACME, HTTP/2 и HTTP/3, Docker Engine с Compose и sudo. Для проверок нужны Python 3, OpenSSL, curl с HTTP/2, dig и `python3-aioquic`. На стенде устанавливаем недостающие зависимости проверок, затем запускаем:

```bash
cd /home/andrey/OTUS/otus_angie/homework_06
sudo apt-get install -y --no-install-recommends dnsutils python3-aioquic
sudo docker compose config --quiet
sudo ./lab.sh up normal
sudo ./lab.sh check-config
python3 certificates.py snapshot --min-validity 82800 --timeout 120
python3 check.py --http3
```

Пакетный экземпляр работает в службе [otus-hw06-angie](package/otus-hw06-angie.service). Конфигурации генерируем в `/var/lib/otus-hw06/{package,docker}/angie.conf`. Публичный корень лаборатории читаем из `/var/lib/otus-hw06/trust/root_ca.crt`. При соединении с CA Angie проверяет TLS в `@acme`; HTTPS-проверки клиента используют тот же корень. Базу CA, пароль и ключ промежуточного CA храним в `ca/`, зашифрованный ключ корня в `offline/`, состояние ACME в `package-acme/` и `docker-acme/` под `/var/lib/otus-hw06`. Для Docker эти каталоги подключены с хоста. Глобальное хранилище доверия системы не требуется.

На `ubuntu-angie` проверяем A-записи и HTTPS с явным доверием:

```bash
dig @192.168.50.20 -p 1053 http-docker.angie.test A +short
root=/var/lib/otus-hw06/trust/root_ca.crt
curl --noproxy '*' --cacert "$root" --http2 --resolve http-pkg.angie.test:443:192.168.50.20 -i https://http-pkg.angie.test/
curl --noproxy '*' --cacert "$root" --http2 --resolve http-docker.angie.test:8444:192.168.50.20 -i https://http-docker.angie.test:8444/
curl --noproxy '*' --cacert "$root" -i https://192.168.50.20/
```

На `ubuntu-main` из локального `homework_06` копируем открытый корневой сертификат во временный файл и повторяем проверки через LAN:

```bash
root=$(mktemp)
scp -F /home/andrey/.ssh/config angie:/var/lib/otus-hw06/trust/root_ca.crt "$root"
python3 check.py --root "$root"
```

## Автопродление и перезапуск

На чистом стенде на `ubuntu-angie`, из `homework_06`, для повторения опыта начинаем с `short`. В этом режиме CA выдаёт сертификаты с `notAfter` через 10 минут, Angie запускает продление за 7 минут до окончания. В наблюдателе сравниваем серийные номера и обе даты из TLS-рукопожатий. С момента замера до результата проверяем неизменность идентификаторов контейнеров, master и worker-процессов Angie.

```bash
sudo ./lab.sh up short
sudo python3 certificates.py renew --timeout 275 > results/renewal.json
sudo python3 challenge-proof.py results/renewal.json > results/short-issuance.json
sudo ./lab.sh up normal
python3 certificates.py snapshot --min-validity 82800 --timeout 120 > results/normal-issuance-snapshot.json
sudo python3 challenge-proof.py results/normal-issuance-snapshot.json > results/normal-issuance.json
sudo python3 certificates.py persistence --timeout 100 > results/persistence.json
python3 check.py --http3 > results/https.json
```

На уже работающем стенде `up short` сохраняет действующие сертификаты. Короткий срок применяется при следующем выпуске. Получение коротких сертификатов и проверку сохранения после перезапуска выполняем отдельно. На действующем стенде оставляем `normal` с выдачей на 24 часа и началом продления за 8 часов. Smallstep сдвигает `notBefore` на одну минуту назад, поэтому наблюдаем интервалы X.509 660 и 86460 секунд.

## Результаты 25 декабря 2026 года

- [Проверка конфигураций и портов локального этапа](results/config-and-ports.txt). Обе команды `angie -t` прошли. В этом историческом отчёте порты 18080/18443 ещё свободны.
- [Выпуск коротких сертификатов](results/short-issuance.json). Сверили 12 серийных номеров из TLS с журналом CA. CoreDNS записал успешные запросы TXT для обеих установок и wildcard.
- [Автопродление](results/renewal.json). Между 10:25:46 и 10:27:44 UTC обновились все шесть сертификатов. Например, у `http-pkg.angie.test` serial сменился с `9614A94DD777233B252BBE13AF2AC894` на `FB7758FE99C0B3744D318092662D5A31`, а `notAfter` с 10:34:40 на 10:37:40 UTC. Оба имени wildcard показали один и тот же новый serial.
- [Сохранение после перезапуска](results/persistence.json). Перезапустили пакетную службу и пересоздали три контейнера. Все шесть серийных номеров, даты и отпечаток корня совпали. [Выпуск суточных сертификатов](results/normal-issuance.json).
- [Проверка HTTPS на ubuntu-angie](results/https.json) и [проверка HTTPS с ubuntu-main](results/lan-https.json). На семи адресах проверили редирект, цепочку, SAN, HSTS, HTTP/2 и обе версии TLS. На HTTP-именах двух вариантов проверили возобновление сессий и HTTP/3. [QUIC с ubuntu-main](results/lan-quic.txt) · [DNS с ubuntu-main и доступность ДЗ №5](results/lan-network.txt).

CoreDNS выводит предупреждение о предпочтительном синтаксисе DNS-имён из-за подчёркивания в стандартной метке `_acme-challenge`. В журнале проверенных TXT-запросов получен `NOERROR`. Системные службы и контейнеры ДЗ №5 продолжили работу. Результаты завершённого публичного этапа собраны в [public/README.md](public/README.md).
