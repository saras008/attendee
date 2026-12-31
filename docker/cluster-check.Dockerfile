FROM python:3.12-alpine
RUN apk add --no-cache git
COPY cluster-check.py /check.py
