#!/usr/bin/env python3
import argparse
from pathlib import Path
parser = argparse.ArgumentParser()
parser.add_argument('mode', choices=['package', 'docker'])
parser.add_argument('output')
parser.add_argument('--profile', choices=['current', 'initial'], default='current')
a = parser.parse_args()
port, baseline, upstream = (8080, 18084, '127.0.0.1:9084') if a.mode == 'package' else (8085, 18085, 'wordpress:9000')
log = '/var/log/otus-hw05' if a.mode == 'package' else '/var/log/angie'
root = '/var/www/html' if a.mode == 'docker' else '/var/www/otus-hw05/wordpress'
config = f'''load_module /usr/lib/angie/modules/ngx_http_brotli_filter_module.so;
load_module /usr/lib/angie/modules/ngx_http_zstd_filter_module.so;
load_module /usr/lib/angie/modules/ngx_http_image_filter_module.so;
user {'www-data' if a.mode == 'package' else 'angie'};
worker_processes auto;
worker_rlimit_nofile 16384;
pcre_jit on;
pid /run/otus-hw05-angie.pid;
error_log {log}/error.log warn;
events {{ worker_connections 4096; }}
http {{
    include /etc/angie/mime.types;
    default_type application/octet-stream;
    log_format hw05 '$time_iso8601 port=$server_port "$request" status=$status bytes=$body_bytes_sent rt=$request_time cache=$upstream_cache_status urt=$upstream_response_time';
    access_log {log}/access.log hw05;
    sendfile on;
    tcp_nopush on;
    tcp_nodelay on;
    keepalive_timeout 30;
    keepalive_requests 1000;
    reset_timedout_connection on;
    client_header_timeout 10s;
    client_body_timeout 10s;
    send_timeout 10s;
    fastcgi_cache_path /var/cache/otus-hw05 levels=1:2 keys_zone=hw05:10m inactive=10m max_size=100m;
    map $upstream_cache_status $hw05_cache_status {{
        "" BYPASS;
        default $upstream_cache_status;
    }}
    map "$server_port|$request_method|$request_uri|$http_cookie|$http_authorization" $hw05_skip {{
        default 1;
        ~^{port}\\|(GET|HEAD)\\|/performance/\\|\\|$ 0;
    }}
'''
if a.mode == 'docker':
    config += '''    upstream hw05_php {
        zone hw05_php 64k;
        resolver 127.0.0.11 valid=10s ipv6=off;
        server wordpress:9000 resolve;
    }
'''
    upstream = 'hw05_php'
for current, optimized in [(port, True), (baseline, False)]:
    listen = str(current) if optimized or a.mode == 'docker' else f'127.0.0.1:{current}'
    config += f'''    server {{
        listen {listen}{' reuseport backlog=1024' if optimized else ''};
        server_name _;
        root {root};
        index index.php;
        gzip {'on' if optimized else 'off'};
        brotli {'on' if optimized else 'off'};
        zstd {'on' if optimized else 'off'};
'''
    if optimized:
        config += '''        open_file_cache max=512 inactive=30s;
        open_file_cache_valid 10s;
        open_file_cache_min_uses 2;
        open_file_cache_errors off;
        gzip_comp_level 5;
        gzip_min_length 512;
        gzip_types text/plain text/css application/javascript application/json image/svg+xml;
        gzip_vary on;
        gzip_proxied any;
        brotli_comp_level 5;
        brotli_min_length 512;
        brotli_types text/plain text/css application/javascript application/json image/svg+xml;
        zstd_comp_level 3;
        zstd_min_length 512;
        zstd_types text/plain text/css application/javascript application/json image/svg+xml;
'''
    if optimized:
        config += f'''        location ~ ^/images/(?<hw05_width>320|640|960|1280)/scene[.]v1[.]jpg$ {{
            alias {root}/assets/scene.v1.jpg;
            image_filter resize $hw05_width -;
            image_filter_buffer 1m;
            image_filter_jpeg_quality 85;
            add_header Cache-Control "public, max-age=3600";
        }}
        location = /image-test/not-image {{
            alias {root}/assets/not-image.txt;
            image_filter resize 320 -;
        }}
        location = /image-test/too-small-buffer {{
            alias {root}/assets/scene.v1.jpg;
            image_filter resize 320 -;
            image_filter_buffer 64;
        }}
'''
    if optimized and a.mode == 'package':
        config += '''        location = / {
            absolute_redirect off;
            add_header Cache-Control "no-store" always;
            return 302 /performance/;
        }
'''
    config += '''        location /images/ { return 404; }
        location ~ /\\. { deny all; }
        location = /wp-config.php { deny all; }
        location ~* ^/wp-content/(uploads|files)/.*\\.php$ { deny all; }
        location ~ ^/assets/style\\.v[0-9]+\\.css$ {
            try_files $uri =404;
'''
    if optimized:
        config += '''            add_header Cache-Control "public, max-age=31536000, immutable";
            etag on;
'''
    else:
        config += '''            add_header Cache-Control "no-cache";
'''
    config += '''        }
        location ~* \\.(css|js|png|jpg|jpeg|gif|svg|woff2?)$ {
            try_files $uri =404;
'''
    if optimized:
        config += '''            expires 1h;
            etag on;
'''
    config += f'''        }}
        location / {{ try_files $uri $uri/ /index.php?$args; }}
        location ~ \\.php$ {{
            try_files $uri =404;
            include /etc/angie/fastcgi_params;
            fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
            fastcgi_param HTTP_PROXY "";
            fastcgi_pass {upstream};
            fastcgi_connect_timeout 3s;
            fastcgi_read_timeout 30s;
            fastcgi_cache hw05;
            fastcgi_cache_key "$scheme|$http_host|$request_uri";
            fastcgi_cache_valid 200 60s;
            fastcgi_cache_methods GET HEAD;
            fastcgi_cache_lock on;
            fastcgi_cache_bypass $hw05_skip;
            fastcgi_no_cache $hw05_skip $upstream_http_set_cookie;
            add_header X-HW05-Cache $hw05_cache_status always;
            add_header Cache-Control "no-cache" always;
        }}
    }}
'''
config += '}\n'
if a.profile == 'initial':
    # Isolate resource/network/file changes; modules, content, compression and cache stay identical.
    config = config.replace('worker_rlimit_nofile 16384;', 'worker_rlimit_nofile 8192;')
    config = config.replace('worker_connections 4096;', 'worker_connections 2048;')
    config = config.replace('pcre_jit on;\n', '')
    config = config.replace(' reuseport backlog=1024', '')
    for directive in ['tcp_nopush on;', 'tcp_nodelay on;', 'keepalive_requests 1000;',
                      'reset_timedout_connection on;', 'client_header_timeout 10s;',
                      'client_body_timeout 10s;', 'send_timeout 10s;',
                      'open_file_cache max=512 inactive=30s;', 'open_file_cache_valid 10s;',
                      'open_file_cache_min_uses 2;', 'open_file_cache_errors off;']:
        config = config.replace(directive, '')
    config = config.replace('keepalive_timeout 30;', 'keepalive_timeout 65;')
Path(a.output).write_text(config)
