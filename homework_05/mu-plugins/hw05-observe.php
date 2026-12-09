<?php
/* Observe actual PHP execution; cached responses retain the origin id. */
add_action('send_headers', function () {
    header('X-HW05-Origin: ' . bin2hex(random_bytes(12)));
});
add_filter('the_content', function ($content) {
    if (is_page('performance') && is_user_logged_in()) {
        $content .= '<p id="hw05-personal">Персональный ответ: '
            . esc_html(wp_get_current_user()->display_name) . '</p>';
    }
    return $content;
});
