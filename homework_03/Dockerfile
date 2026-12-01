FROM docker.angie.software/angie:1.12.6-minimal

COPY docker/angie.conf /etc/angie/angie.conf
COPY otus-static.conf /etc/angie/otus-static.conf
COPY site/ /var/www/otus-static/

EXPOSE 8080
CMD ["angie", "-g", "daemon off;"]
