FROM postgis/postgis:16-3.4
COPY cluster-db.sh receipt.sh /opt/
ENTRYPOINT ["/bin/sh", "/opt/cluster-db.sh"]
