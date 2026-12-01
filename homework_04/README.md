# Обратный прокси (reverse proxy)

Разворачиваем сайт публикаций на Python и SQLite. Используем один backend и одни правила маршрутизации для двух способов запуска, с отдельной базой у каждого экземпляра. TLS и балансировка есть среди примеров вебинара, обязательные критерии их не требуют.

| Вариант | Адрес для ноутбука | Динамика | Статика |
|---|---|---|---|
| Пакетный | `http://192.168.50.20:8082/` | Angie → HTTP → `127.0.0.1:9082` → Python → SQLite | Angie → файл в `/opt/otus-homework-04/static/` |
| Docker | `http://192.168.50.20:8083/` | Порт VM 8083 → Angie:8080 → HTTP → `backend:9082` → Python → SQLite | Angie → файл внутри образа |

Порты 8082 и 8083 выбраны для сосуществования с уже занятыми 80, 8080 и 8081. У пакетного backend порт 9082 привязан к loopback, у контейнерного backend порт доступен в сети Compose.

## Выбор веб-приложения вместо WordPress

Задание допускает WordPress или аналогичное веб-приложение. В этой работе используем учебный сайт публикаций на Python и SQLite. Главная страница показывает список публикаций, а `/posts/<slug>` открывает выбранную запись. Через команду `publish` добавляем или обновляем публикацию. Маршрут `/health` проверяет доступность базы.

Приложение использует стандартную библиотеку Python и хранит публикации в файле SQLite. Для такого стенда достаточно одного процесса backend и файла базы, поэтому требуется меньше ресурсов и зависимостей. Один и тот же backend удобно запускать через systemd и Docker Compose. Такой стенд позволяет проверить основную задачу работы: настроить Angie как обратный прокси и разделить обработку запросов.

Angie передаёт запросы к страницам по HTTP в Python backend. Backend читает записи из SQLite и формирует HTML. Запрос к `/static/style.css` обрабатывает сам Angie, читая CSS из файловой системы.

Это учебное приложение с ограниченными возможностями. Полноценной заменой WordPress оно не является. В нём нет веб-интерфейса редактирования, учётных записей и плагинов.

## Пакетная установка

Команды выполняем на `ubuntu-angie` из каталога задания. Устанавливаем Angie из официального APT-репозитория Ubuntu и Python из репозитория системы. На стенде репозиторий Angie уже подключён, установлен Angie 1.12.6. [Пакетная установка Angie](https://en.angie.software/angie/docs/installation/oss_packages/)

```bash
cd /home/andrey/OTUS/otus_angie/homework_04
sudo apt-get update
sudo apt-get install angie python3 curl
```

Размещаем файлы. Конфигурация [package/otus-hw04.conf](package/otus-hw04.conf) подключается глобальным `include /etc/angie/http.d/*.conf` внутри `http`. Для backend устанавливаем отдельную [службу systemd](package/otus-hw04-backend.service), которая хранит БД в `/var/lib/otus-hw04`.

```bash
sudo install -d /opt/otus-homework-04/static
sudo install -m 0644 backend.py proxy-locations.conf /opt/otus-homework-04/
sudo install -m 0644 static/style.css /opt/otus-homework-04/static/
sudo install -m 0644 package/otus-hw04-backend.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now otus-hw04-backend
curl -fsS --retry 4 --retry-connrefused http://127.0.0.1:9082/health
sudo install -m 0644 package/otus-hw04.conf /etc/angie/http.d/
sudo angie -t && sudo systemctl reload angie
bash ./check.sh http://127.0.0.1:8082
sudo journalctl -u otus-hw04-backend -n 25 --no-pager
sudo tail -n 20 /var/log/angie/otus-hw04.access.log /var/log/angie/otus-hw04.error.log
```

Публикуем запись и проверяем её через прокси.

```bash
sudo -u www-data python3 /opt/otus-homework-04/backend.py \
  --database /var/lib/otus-hw04/posts.db publish demo 'Пример публикации' 'Запись из SQLite.'
curl -fsS http://127.0.0.1:8082/posts/demo
```

Для остановки отключаем только виртуальный сервер этой работы и службу backend. Для повторного запуска возвращаем конфигурацию из проекта. Данные в SQLite сохраняются.

```bash
# Останавливаем
sudo mv /etc/angie/http.d/otus-hw04.conf /etc/angie/http.d/otus-hw04.conf.disabled
sudo angie -t && sudo systemctl reload angie && sudo systemctl disable --now otus-hw04-backend

# Запускаем снова
sudo systemctl enable --now otus-hw04-backend
curl -fsS --retry 4 --retry-connrefused http://127.0.0.1:9082/health
sudo mv /etc/angie/http.d/otus-hw04.conf.disabled /etc/angie/http.d/otus-hw04.conf
sudo angie -t && sudo systemctl reload angie
```

## Docker Compose

Команды выполняем на `ubuntu-angie` из каталога задания. Нужны Docker Engine и Docker Compose. [Установка Docker Engine](https://docs.docker.com/engine/install/ubuntu/) · [Установка Docker Compose](https://docs.docker.com/compose/install/linux/)

В [compose.yaml](compose.yaml) у backend есть проверка готовности и отдельный том SQLite. Dockerfile для [Angie](docker/Dockerfile.angie) использует официальный образ 1.12.6, как пакет на стенде. Dockerfile для [backend](docker/Dockerfile.backend) использует Python 3.14, как на VM. [Конфигурация Angie для контейнера](docker/angie.conf) использует имя сервиса `backend`. [Образы Angie](https://en.angie.software/angie/docs/installation/docker/) · [Официальный образ Python](https://hub.docker.com/_/python)

```bash
cd /home/andrey/OTUS/otus_angie/homework_04
sudo docker compose config --quiet
sudo docker compose build
sudo docker compose run -T --rm --no-deps angie angie -t
sudo docker compose up -d --wait --wait-timeout 60
sudo docker compose exec -T angie angie -t
sudo docker compose exec -T angie wget -qO- http://backend:9082/health
bash ./check.sh http://127.0.0.1:8083
sudo docker compose logs --tail=25
```

Публикуем запись и проверяем её через прокси.

```bash
sudo docker compose exec -T backend python /app/backend.py \
  --database /data/posts.db publish demo 'Пример публикации' 'Запись из SQLite.'
curl -fsS http://127.0.0.1:8083/posts/demo
```

Останавливаем контейнеры с сохранением тома командой `sudo docker compose down`. Для повторного запуска выполняем `sudo docker compose up -d --wait --wait-timeout 60`. После изменений файлов повторяем сборку и проверку конфигурации перед запуском. HTTP-логи идут в stdout, ошибки Angie в stderr.

## Как разделены запросы

Обе конфигурации включают [proxy-locations.conf](proxy-locations.conf). Для `/static/` Angie проверяет файл через `try_files $uri =404` и возвращает заголовок `X-Served-By: angie-static`. Для `/` и `/posts/…` директива `proxy_pass` отправляет запрос в группу `upstream` с сохранением URI. `proxy_set_header` передаёт исходный Host, схему и IP клиента. Backend возвращает `X-Served-By: python-sqlite`. В Docker директива `resolver` использует DNS Compose, а `resolve` позволяет обновлять адрес backend после его пересоздания.

## Фактические результаты

На `ubuntu-angie` проверены Angie 1.12.6, Python 3.14.4 в пакетном варианте и Python 3.14.10 в Docker. Запросы к обоим внешним портам с `ubuntu-main` вернули 200.

| Проверка | Пакетный вариант | Docker |
|---|---|---|
| `angie -t` | Успешно перед reload | Успешно в проверочном и работающем контейнерах |
| Compose | — | `config --quiet`, сборка образов и запуск прошли, backend healthy |
| Backend напрямую | `127.0.0.1:9082/health` → `200 ok` | Из Angie по `backend:9082/health` → `200 ok` |
| Динамика через прокси | `/` и `/posts/angie` → 200, `X-Served-By: python-sqlite` | Те же коды и заголовок |
| Статика | CSS → 200, `text/css`, `X-Served-By: angie-static`, тело совпало с файлом | Те же коды, заголовок и содержимое |
| Отсутствующие ресурсы | Публикация → 404 от Python, CSS → 404 от Angie | Те же коды и соответствующие обработчики |
| Сохранность данных | Запись из CLI доступна после остановки и запуска службы | Запись из CLI доступна после `compose down` и `up` |

В журналах backend видны динамические запросы, запросы CSS есть в логах Angie. При первом пакетном перезапуске запрос до готовности backend дал 502. В инструкции добавлено ожидание `/health` перед подключением прокси, повторная проверка не добавила ошибок в лог Angie. Первоначальный Docker healthcheck не прошёл из-за экранирования перевода строки. После исправления Compose оба контейнера запустились, в финальных логах приложения и Angie ошибок не обнаружено. При сборке Compose предупредил об отсутствии Buildx, образы были собраны.

Пользователь вручную проверил оба адреса с ноутбука — пакетный вариант `http://192.168.50.20:8082/` и Docker-вариант `http://192.168.50.20:8083/`. В обоих случаях страницы открываются, CSS отображается корректно.
