# Задание 3. Angie как веб-сервер

На `ubuntu-angie` (Ubuntu 26.04.1 LTS) сайт работает на порту `8080` под управлением системной службы Angie. Адрес для проверки из локальной сети — `http://192.168.50.20:8080/`.

## Установка и запуск системной службы

На чистой Ubuntu 26.04 установите Angie из официального репозитория. Если репозиторий уже настроен, используйте существующую запись APT. Для других версий Ubuntu подставьте путь и кодовое имя из документации. [Пакетная установка Angie](https://en.angie.software/angie/docs/installation/oss_packages/)

```bash
sudo install -d -m 0755 /etc/apt/keyrings
sudo curl -fsSL https://angie.software/keys/angie-signing.gpg \
  -o /etc/apt/keyrings/angie-signing.gpg
echo 'deb [signed-by=/etc/apt/keyrings/angie-signing.gpg] https://download.angie.software/angie/ubuntu/26.04 resolute main' \
  | sudo tee /etc/apt/sources.list.d/angie.list
sudo apt-get update
sudo apt-get install angie
```

Поместите предоставленный OTUS архив `static_site-252831-96c1e2.zip` в каталог `materials/` в корне репозитория. Из корня репозитория выполните следующую последовательность в Bash. Она рассчитана на первое размещение и останавливается, если целевой каталог или файл конфигурации уже существуют. Перед запуском проверьте, что `8080` свободен, а конфигурация включает `/etc/angie/http.d/*.conf` внутри `http`.

```bash
(
  set -eu
  sudo test ! -e /var/www/otus-static
  sudo test ! -e /etc/angie/http.d/otus-static.conf
  backup=$(sudo mktemp -d /var/backups/angie-otus-static.XXXXXXXX)
  sudo cp -a /etc/angie "$backup/"
  sudo diff -qr /etc/angie "$backup/angie"
  echo "Резервная копия: $backup/angie"

  site=$(mktemp -d)
  trap 'rm -rf -- "$site"' EXIT
  python3 -m zipfile -t materials/static_site-252831-96c1e2.zip
  python3 -m zipfile -e materials/static_site-252831-96c1e2.zip "$site"
  sed -i -E 's/(href|src)="assets\//\1="\/assets\//g' "$site/error/index.html"
  sudo install -d -m 0755 /var/www/otus-static
  sudo cp -R "$site/." /var/www/otus-static/
  sudo install -m 0644 homework_03/otus-static.conf /etc/angie/http.d/otus-static.conf

  sudo angie -t
  sudo systemctl enable --now angie
  sudo systemctl reload angie
)
```

Главная страница уже находится в корне архива и использует абсолютные пути ресурсов. В `error/index.html` пути `assets/…` заменены на `/assets/…`, чтобы CSS и JS загружались и с `/error/`, и с произвольного URI, который вернул 404. `error_page 404 /error/index.html` подставляет тело страницы, сохраняя код 404.

## Запуск в Docker

**Необходимые условия.** Установите Docker Engine и плагин Docker Compose. Выполняйте команды пользователем с доступом к Docker Engine. На учебной VM для проверки применялся `sudo docker`. [Установка Docker Engine](https://docs.docker.com/engine/install/ubuntu/) · [Установка Docker Compose](https://docs.docker.com/compose/install/linux/)

1. Перейдите в каталог задания на VM. Все последующие команды выполняются из него.

   ```bash
   cd /home/andrey/OTUS/otus_angie/homework_03
   docker version
   docker compose version
   ```

2. Соберите образ и запустите службу.

   - [Dockerfile](Dockerfile) использует официальный образ Angie 1.12.6 и копирует конфигурацию и сайт в образ.
   - [compose.yaml](compose.yaml) собирает и запускает контейнер. По умолчанию порт `8081` VM сопоставлен с портом `8080` контейнера. Системная служба на порту `8080` VM может работать одновременно.
   - [docker/angie.conf](docker/angie.conf) задаёт MIME-типы и вывод логов в потоки контейнера. Он включает общий [otus-static.conf](otus-static.conf) в контексте `http`. Относительные заголовки `Location` сохраняют опубликованный порт при переходе.
   - [site/](site/) содержит копию развёрнутого сайта, включая страницу ошибки с абсолютными путями ресурсов и исходные указания авторства. Для сборки архив отдельно скачивать не требуется. [Dimension by HTML5 UP](https://html5up.net/dimension).

   ```bash
   docker compose config --quiet
   docker compose build
   docker compose run -T --rm --no-deps angie angie -t
   docker compose up -d
   docker compose ps
   ```

   С ноутбука в локальной сети откройте `http://192.168.50.20:8081/`. Если `8081` занят, перед запуском выполните `export ANGIE_HTTP_PORT=8082` или выберите другой свободный порт. В следующих командах используйте тот же порт и сохраните значение переменной до остановки.

3. Проверьте конфигурацию запущенного контейнера и HTTP-ответы.

   ```bash
   docker compose exec -T angie angie -t
   base="http://127.0.0.1:${ANGIE_HTTP_PORT:-8081}"
   curl -fsS -D - -o /dev/null "$base/"
   curl -sS -D - -o /dev/null "$base/old-home?from=docker"
   bash ./check.sh "$base" ./site ''
   ```

   Главная страница должна вернуть `200`, а `/old-home` — `301` с `Location: /?from=docker`. Пустой третий аргумент `check.sh` задаёт ожидаемый относительный `Location`. Скрипт проверяет ресурсы, оба внешних редиректа, внутренний rewrite, `map` и `404`.

4. Просмотрите логи выполнения запросов и сообщения Angie. Для выхода из просмотра нажмите Ctrl+C.

   ```bash
   docker compose logs --tail=50 angie
   docker compose logs -f angie
   ```

5. После редактирования конфигурации или файлов сайта пересоберите образ. Проверка нового образа выполняется перед заменой рабочего контейнера. При ошибке исправьте конфигурацию и повторите шаг.

   ```bash
   docker compose build &&
     docker compose run -T --rm --no-deps angie angie -t &&
     docker compose up -d
   ```

6. Остановите и удалите контейнер и его Compose-сеть командой `docker compose down`.


### Результаты проверки Docker на ubuntu-angie

Docker Engine 29.1.3 и Docker Compose 2.40.3. Проверка Compose, сборка и запуск прошли. `angie -t` успешен и в проверочном контейнере перед запуском, и в запущенном контейнере. `check.sh` подтвердил отдачу страницы и ресурсов, обе ветви `map`, 301 и 302 с относительным `Location`, внутреннее перенаправление и 404. Запрос с ubuntu-codex к порту 8081 вернул 200. Повторный запуск `check.sh` для системной службы на 8080 также прошёл.

## Каталоги и маршрутизация

| Каталог архива | URL | location | Настройки и назначение |
|---|---|---|---|
| Корень | `/` | `/` | `index index.html` и `try_files` для страниц. Для отсутствующего файла — 404. |
| `assets/` | `/assets/` | `/assets/` | 404 для общего префикса. Более длинные префиксы обслуживают нужные ресурсы. |
| `assets/css/` | `/assets/css/` | `/assets/css/` | Проверка существования, кэш на час. |
| `assets/js/` | `/assets/js/` | `/assets/js/` | Проверка существования, кэш на час. |
| `assets/fonts/` | `/assets/fonts/` | `/assets/fonts/` | Проверка существования, кэш на сутки для шрифтов. |
| `assets/sass/` и вложенные каталоги | `/assets/sass/` | `^~ /assets/sass/` | 404 для исходников Sass. `^~` исключает проверку регулярных выражений для этой ветки. |
| `images/` | `/images/` | `/images/` | Проверка существования. Для растровых расширений срабатывает регулярный блок ниже. |
| `error/` | `/error/` | `/error/` | Выдача страницы ошибки через `index`, `Cache-Control: no-store` даже при 404. |

Общий `root /var/www/otus-static` образует путь на диске добавлением URI. Для `/images/pic01.jpg` Angie запоминает префикс `/images/`, затем выбирает первое совпавшее регулярное выражение `~* \.(jpe?g|png|gif)$`. `~*` игнорирует регистр при выборе блока. На файловой системе Ubuntu имя запрашиваемого файла должно совпадать с регистром на диске. В регулярном блоке действуют собственные `try_files` и заголовок кэширования. Директивы префиксного блока при этом не применяются. Такой же приоритет действует для изображений внутри `/assets/css/`, `/assets/js/` и `/assets/fonts/`. В ветке Sass действует исключение `^~`.

`map` объявлен в `http` благодаря подключению файла из `http.d`. По `$arg_preview` он вычисляет `$otus_static_image_cache_control`. При обычном просмотре браузер может кэшировать картинку пять минут. При `?preview=1` заголовок `no-store` помогает проверять обновлённые изображения без сохранения ответа в кэше. `add_header` использует это значение в блоке изображений.

`/old-home` возвращает постоянный 301, `/temporary-home` — временный 302. Оба маршрута ведут на `/`, а `$is_args$args` добавляет исходные параметры и вопросительный знак только при наличии параметров. `/internal-home` выполняет `rewrite ^ /index.html last`. Флаг `last` вызывает повторный выбор `location` для нового URI на сервере. Исходные параметры сохраняются, поскольку у цели нет новой строки запроса или завершающего `?`. Точные блоки для трёх демонстрационных маршрутов совпадают только с исходными путями, поэтому переходы завершаются.

## Проверки и соответствие заданию

На сервере из корня репозитория выполнены следующие команды. [check.sh](check.sh) содержит все GET-запросы `curl`, проверяет статусы и заголовки и побайтово сравнивает ответы с файлами.

```bash
sudo angie -t
systemctl is-active angie
systemctl is-enabled angie
bash homework_03/check.sh
```

| Требование | Ожидалось | Фактический результат на ubuntu-angie |
|---|---|---|
| Служба и загрузка конфигурации | Успешный `angie -t` до reload, служба активна | Синтаксис корректен, reload успешен, `active` и `enabled`, Angie 1.12.6 |
| Сайт из архива | Главная и ресурсы возвращают 200 и содержимое файлов | `/`, `main.css`, `main.js`, WOFF2, JPG и PNG вернули 200, тела совпали, MIME ресурсов корректны |
| Отдельные location | Политики из таблицы каталогов | CSS получил `max-age=3600`, WOFF2 — `max-age=86400`, `/error/` — `no-store`, `/assets/` и Sass — 404 |
| Регулярный location для JPG, JPEG, PNG, GIF | Совпадение расширений без учёта регистра | JPG и PNG из архива вернулись с корректным MIME, JPG с политикой из `map`. Успешная выдача JPEG, GIF и файлов с прописными расширениями отдельно не проверялась, таких примеров нет в архиве. |
| `map` влияет на ответ | Два разных заголовка для одного изображения | `pic01.jpg` без параметра — `public, max-age=300`, с `preview=1` — `no-store`. Оба ответа 200 с одинаковыми телами. |
| Внешние 301 и 302 | Без следования нужный код и `Location` с параметрами. С `-L --max-redirs 1` конечный 200. | Получены 301 и 302. В обоих случаях `Location: http://127.0.0.1:8080/?from=check&n=1`. После одного перехода — 200, тело совпало с `index.html`. |
| Внутренний `rewrite … last` | 200, нет `Location`, тело главной страницы | `/internal-home?from=check` вернул 200 без `Location`, тело совпало с `index.html`. Параметры сохраняются по конфигурации, отдельно при обработке цели не наблюдались. |
| Отсутствующие файлы | HTTP 404 | `/does-not-exist.html` и `/images/does-not-exist.JPG` вернули 404, тело первого совпало с `error/index.html`. |

С `ubuntu-codex` запрос к `http://192.168.50.20:8080/` также вернул 200. Пользователь вручную проверил сайт в браузере с ноутбука. Главная страница открывается, переходы по сайту работают, внешняя ссылка на [HTML5 UP](https://html5up.net/) открывается. Пакетный сайт на порту 80 после reload вернул 200. Резервная копия на стенде — `/var/backups/angie-otus-static.WANfGemc/angie`. Поскольку конфигурация задания добавлена отдельным файлом, для отката её можно переместить за пределы `http.d/*.conf`, выполнить `sudo angie -t` и перезагрузить настройки службы через `sudo systemctl reload angie`.

## Повторная проверка перенаправлений с ubuntu-codex

Командой `sudo angie -T` подтверждены три точных блока `location`. Первые ответы получены через GET без `-L`. Для внешних редиректов затем выполнен GET с `-L --max-redirs 1`.

| URL запроса | Директива | Первый код | Location | Конечный результат |
|---|---|---|---|---|
| `http://192.168.50.20:8080/old-home?from=check&n=1` | `return 301 /$is_args$args` | 301 | `http://192.168.50.20:8080/?from=check&n=1` | 200 за один переход |
| `http://192.168.50.20:8080/temporary-home?from=check&n=1` | `return 302 /$is_args$args` | 302 | `http://192.168.50.20:8080/?from=check&n=1` | 200 за один переход |
| `http://192.168.50.20:8080/internal-home?from=check&n=1` | `rewrite ^ /index.html last` | 200 | Отсутствует | Главная страница в первом ответе |

Тела всех трёх конечных ответов побайтово совпали с ответом на прямой GET к `/`.

## Дополнительные задания

В разделе домашнего задания вебинарного PDF перечислены три обязательных пункта. Отдельных дополнительных заданий в двух предоставленных PDF не обнаружено.
