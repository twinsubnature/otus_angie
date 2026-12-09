<?php
define('WP_INSTALLING', true);
require '/var/www/html/wp-load.php';
require_once ABSPATH . 'wp-admin/includes/upgrade.php';
if (!is_blog_installed()) {
    wp_install('Оптимизация производительности веб-сервисов', 'hw05admin', 'hw05@example.test', 0, '', getenv('WP_ADMIN_PASSWORD'));
}
// Repair installs created with the earlier incorrect wp_install argument order.
$user = get_user_by('login', 'hw05admin');
if (!$user) { throw new RuntimeException('Missing lab admin'); }
if (!wp_check_password(getenv('WP_ADMIN_PASSWORD'), $user->user_pass, $user->ID)) {
    wp_set_password(getenv('WP_ADMIN_PASSWORD'), $user->ID);
}
wp_update_user(['ID' => $user->ID, 'user_email' => 'hw05@example.test']);
switch_theme('hw05');
update_option('permalink_structure', '/%postname%/');
update_option('blog_public', 0);
$content = '<p>Учебная страница WordPress для проверки клиентских и серверных оптимизаций Angie.</p>';
$topics = [
    'Сжатие текста' => 'Gzip сокращает объём HTML и CSS при передаче по сети. Проверяем Content-Encoding и сравниваем число переданных байтов.',
    'Кэш браузера' => 'Версионированный CSS можно сохранять на длительное время. После изменения оформления меняем имя ресурса и ссылку на него.',
    'Условные запросы' => 'ETag и Last-Modified позволяют проверить актуальность ресурса. Ответ 304 не содержит повторного тела документа.',
    'Кэш страницы' => 'Публичный ответ сохраняется в Angie на ограниченное время. Повторный запрос обслуживается без выполнения PHP и SQL.',
    'Персонализация' => 'Запросы с cookie, авторизацией или параметрами направляются в приложение. Формы и административные страницы не входят в область кэширования.',
    'Время жизни' => 'Короткий TTL ограничивает задержку обновления страницы. После истечения срока следующий запрос получает новый ответ приложения.',
    'Проверка результата' => 'Сравниваем исходный и оптимизированный варианты на одной странице, с одинаковым числом запросов и параллельных соединений.',
    'Воспроизводимость' => 'Сохраняем конфигурации, версии компонентов, параметры нагрузки и результаты всех прогонов. Измерения относятся к этому учебному стенду.',
];
foreach ($topics as $title => $text) {
    $content .= '<h2>' . $title . '</h2><p>' . $text . '</p><p>' . $text . '</p>';
}
$page = get_page_by_path('performance');
$id = wp_insert_post(['ID' => $page ? $page->ID : 0, 'post_type' => 'page', 'post_status' => 'publish',
    'post_name' => 'performance', 'post_title' => 'Оптимизация производительности веб-сервисов', 'post_content' => $content]);
if (is_wp_error($id)) { throw new RuntimeException($id->get_error_message()); }
update_option('show_on_front', 'posts');
echo "WordPress ready; page=$id\n";
