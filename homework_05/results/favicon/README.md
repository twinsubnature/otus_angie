# Favicon и подтверждение приватного окна

2026-12-09. Пользователь подтвердил корректное открытие корня 8080 в приватном окне. Маршрутизацию повторно не меняем. Обычный профиль ранее показывал Dimension; успешный результат после Disable cache пока не подтверждён, причина на клиенте не доказана.

В access log отдельного пакетного Angie найден единственный пользовательский маркер:

```text
2026-12-09T13:38:57+00:00 port=8080 "GET /?check=hw05-20261209-2 HTTP/1.1" status=302 bytes=188 rt=0.000 cache=- urt=-
```

Сразу после него записаны `/performance/` → 200, `/assets/style.v2.css` → 200 и `/images/1280/scene.v1.jpg` → 200. Этот маркер сами инструментальными запросами не посылали. В текущем log_format нет Remote Address и Location; нельзя задним числом приписывать им значения. Активный точный location возвращает 302 `/performance/`; это отдельно подтверждено свежими HTTP-проверками. Для разбора обычного профиля при необходимости нужны из Network: полный URL, Status, Remote Address, заголовок Location и отметка Size/Transferred о memory cache, disk cache либо service worker. Полный HAR с cookie/паролями не публикуем.

Используем существующий WordPress PNG `/wp-includes/images/w-logo-blue-white-bg.png` (80×80), который входит в закреплённый архив WordPress. Добавляем в общую тему ровно один `link rel="icon" type="image/png" sizes="80x80"`; новый файл изображения и новые маршруты не нужны.

Пакет: копируем обновлённый `theme/index.php` в установленную тему, перезапускаем свой PHP-FPM для обновления opcode cache. Прежний HTML FastCGI-кэша удаляем только при остановленном отдельном Angie, затем запускаем его. Docker: `bash prepare.sh`, `docker compose build angie wordpress`, `docker compose up -d --no-deps --wait wordpress angie`. БД не пересоздаём, bootstrap не выполняем. Конфигурации пакета/Docker, compose.yaml и render.py сохранились побайтово.

| Проверка | Результат |
|---|---|
| `php -l theme/index.php`, Python AST, оба `angie -t`, `docker compose config --quiet` | Успешно |
| Свежие HTTP/1.1 запросы с ubuntu-main к `/` и `/performance/` обоих портов | Четыре проверки проходят: правильный HTML ДЗ №5 и ровно одна явная иконка; корень 8080 следует существующему 302, корень Docker остаётся 200 |
| Иконка на всех четырёх страницах | 200, image/png, PNG-сигнатура/IHDR 80×80, 4119 байт, SHA-256 `6bdb369337ac2496761c6f063bffea0aa6a91d4662279c399071a468251f51f0`; совпадает с core-файлом, HTML-подмены нет |
| `docker run --rm --network host --ipc host -v "$PWD:/work" otus-hw05-tests --output-dir /work/results/favicon` | 10 Chromium-контекстов: DOM-ссылка, тип/размер иконки и загрузка настоящего PNG; проверки адаптивных изображений также прошли |
| Сохранность | Старые results/materials не менялись; конфигурации маршрутизации совпали по SHA-256; ID контейнера БД и его volume mount сохранены |

Параметры внешней проверки: HTTP/1.1, identity, Cache-Control no-cache, один проход каждого URL; Chromium использует свежий контекст для каждого viewport/DPR. Отчёты: [http.json](http.json), [browser.json](browser.json), [browser.txt](browser.txt). Скриншоты сохранены только локально в `.git/favicon-20261209/screenshots/`. Это функциональные проверки, новых нагрузочных прогонов нет. HTML теперь содержит дополнительный link; исторические размеры/замеры относятся к прежней теме и не пересчитываются.
