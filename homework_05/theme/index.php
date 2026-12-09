<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Оптимизация производительности веб-сервисов</title>
  <link rel="icon" type="image/png" sizes="80x80" href="/wp-includes/images/w-logo-blue-white-bg.png">
  <link rel="stylesheet" href="/assets/style.v2.css">
  <?php wp_head(); ?>
</head>
<body>
  <main>
    <header><span>OTUS · Angie · ДЗ №5</span><h1>Оптимизация производительности веб-сервисов</h1></header>
    <figure>
      <img id="responsive-image" src="/images/640/scene.v1.jpg"
           srcset="/images/320/scene.v1.jpg 320w, /images/640/scene.v1.jpg 640w, /images/960/scene.v1.jpg 960w, /images/1280/scene.v1.jpg 1280w"
           sizes="(max-width: 672px) calc(100vw - 32px), 640px"
           width="1600" height="1000" alt="Калибровочный рисунок: цветные фигуры и координатная сетка">
      <figcaption>Один исходник 1600 × 1000. Angie image_filter создаёт варианты 320, 640, 960 и 1280 пикселей с сохранением пропорций.</figcaption>
    </figure>
    <nav><a href="/performance/">Страница для проверки кэша</a></nav>
    <?php if (have_posts()) { while (have_posts()) { the_post(); the_content(); } } ?>
    <footer>WordPress + PHP-FPM + MariaDB · gzip · браузерный и серверный кэш</footer>
  </main>
  <?php wp_footer(); ?>
</body>
</html>
