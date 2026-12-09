<?php
function hw05_env($key) {
    $value = getenv($key);
    if ($value === false || $value === '') { throw new RuntimeException("Missing $key"); }
    return $value;
}
define('DB_NAME', hw05_env('WP_DB_NAME'));
define('DB_USER', hw05_env('WP_DB_USER'));
define('DB_PASSWORD', hw05_env('WP_DB_PASSWORD'));
define('DB_HOST', hw05_env('WP_DB_HOST'));
define('DB_CHARSET', 'utf8mb4');
define('DB_COLLATE', '');
$table_prefix = 'hw05_';
foreach (['AUTH_KEY','SECURE_AUTH_KEY','LOGGED_IN_KEY','NONCE_KEY','AUTH_SALT','SECURE_AUTH_SALT','LOGGED_IN_SALT','NONCE_SALT'] as $name) {
    define($name, hash('sha256', hw05_env('WP_SALT') . $name));
}
define('WP_HOME', hw05_env('WP_URL'));
define('WP_SITEURL', WP_HOME);
define('DISABLE_WP_CRON', true);
define('DISALLOW_FILE_MODS', true);
define('WP_DEBUG', false);
if (!defined('ABSPATH')) { define('ABSPATH', __DIR__ . '/'); }
require_once ABSPATH . 'wp-settings.php';
