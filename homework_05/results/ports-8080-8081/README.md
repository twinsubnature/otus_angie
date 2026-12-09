# Проверка запуска ДЗ №5 на 8080/8081

2026-12-09. Проверяем «Оптимизация производительности веб-сервисов» на `ubuntu-angie`; внешнюю доступность отдельно проверяем с `ubuntu-main`. Это функциональные запросы, без новых нагрузочных прогонов и выводов о RPS/p99. Исторические результаты в других каталогах не меняем.

| Проверка | Команда / файл | Результат |
|---|---|---|
| Конфигурации и запуск | `angie -t` для обоих вариантов, `docker compose config --quiet`; [configuration.txt](configuration.txt) | Пакетные службы active/enabled, три контейнера healthy; Docker `8081:8085` |
| Кэш страницы, gzip, 304, ограничения доступа | `python3 -u check.py package --expiry`, затем `docker`; [package](check-package.txt), [Docker](check-docker.txt) | MISS→HIT, ожидание 62 s, EXPIRED→HIT; cookie/Authorization/POST/query BYPASS; baseline BYPASS; gzip распаковывается; 304 с пустым телом |
| Три алгоритма, image_filter, персонализация | `python3 check-extended.py ВАРИАНТ --output-dir results/ports-8080-8081`; [package](extended-package.json), [Docker](extended-docker.json) | HTML и два CSS: identity/gzip/br/zstd совпадают после распаковки; JPEG 320×200, 640×400, 960×600, 1280×800; ошибки 404/415; настоящий вход WordPress, личные ответы BYPASS, публичный кэш не изменился |
| Согласование алгоритмов | `python3 check-negotiation.py --output-dir results/ports-8080-8081`; [negotiation-review.json](negotiation-review.json) | 26 случаев; zstd→br→gzip, q=0 запрещает алгоритм, разные положительные q не ранжируются, Vary присутствует |
| Адаптивная доставка | `docker run --rm --network host --ipc host -v "$PWD:/work" otus-hw05-tests --output-dir /work/results/ports-8080-8081`; [browser.json](browser.json) | Chromium: 10 свежих контекстов, viewport/DPR 352/1, 352/2, 512/2, 992/1, 992/2 на вариант; ожидаемые currentSrc, пропорции 8:5, без горизонтального переполнения |
| Остановка и повторный запуск | `bash lifecycle.sh`; [lifecycle.txt](lifecycle.txt) | 8080/8081 закрываются; прежние слушатели не появляются; после старта 200 и побайтово тот же HTML без bootstrap |
| Проверка с ubuntu-main | [from-ubuntu-main.json](from-ubuntu-main.json) | По шесть GET на вариант: страница, CSS и четыре размера изображения; все 200, без старых портов в ссылках HTML; старые внешние порты закрыты |
| Сохранность | [preservation.json](preservation.json) | 338 исторических файлов результатов, 41 materials, 118 файлов ДЗ №1–4 совпадают по SHA-256; БД ДЗ №4, записи страниц обеих БД ДЗ №5, тома, образы и старые контейнеры сохранены |

HTTP/1.1, один проход каждого функционального сценария для каждого варианта. `check.py` начинается с нового ключа кэша после смены Host/порта; baseline не кэшируется, персональные запросы обходят кэш, анонимные прогревают его. В расширенной проверке серверный кэш включён, отдельно не сбрасывается; состояние до каждого запроса не измеряется. Проверки сжатия меняют только Accept-Encoding; gzip level 5, br level 5, zstd level 3. Статика не использует FastCGI-кэш. В браузерных случаях используем новый контекст без прежнего клиентского кэша. Внешние GET с ubuntu-main используют identity; их наблюдаемый X-HW05-Cache сохранён в JSON. Эти проверки не являются сравнением производительности.

Снимок слушателей — [listeners.txt](listeners.txt). Общий Angie и backend ДЗ №4 inactive/disabled; старые контейнеры exited/restart=no. SSH, Samba и общая MariaDB работают с прежними PID. Службы ДЗ №5 и его контейнеры сохраняют автозапуск. Производные JPEG и просмотренные desktop/mobile скриншоты хранятся локально в `.git/port-migration-20261209/`; повторно в Git их не добавляем.

Ручная проверка с ноутбука на новых портах 8080/8081 ожидает подтверждения пользователя. Браузерная автоматическая проверка на VM и curl/HTTP-проверка с ubuntu-main её не заменяют.
