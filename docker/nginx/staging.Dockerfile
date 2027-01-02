FROM nginx:1.30-alpine
COPY common.inc /etc/attendance/common.inc
COPY staging.conf /etc/nginx/conf.d/default.conf
