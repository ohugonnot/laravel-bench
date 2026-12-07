FROM php:8.6-fpm
# OPcache is built into PHP since 8.5: only pdo_pgsql needs installing.

RUN apt-get update \
 && apt-get install -y --no-install-recommends libpq-dev \
 && docker-php-ext-install pdo_pgsql \
 && rm -rf /var/lib/apt/lists/* \
 && cp "$PHP_INI_DIR/php.ini-production" "$PHP_INI_DIR/php.ini"

COPY opcache.ini /usr/local/etc/php/conf.d/zz-bench-opcache.ini
# zzz- sorts after the image's own zz-docker.conf, which sets listen = 9000
COPY fpm-pool.conf /usr/local/etc/php-fpm.d/zzz-bench.conf
