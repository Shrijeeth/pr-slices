# nginx asks Docker's DNS, which does not know host.docker.internal on Linux (it is only in
# /etc/hosts there). Put the address itself into every *_URL that points at your machine.
address=$(getent ahostsv4 host.docker.internal | awk 'NR == 1 { print $1 }')
for name in $(env | sed -n 's/^\([A-Z0-9_]*_URL\)=.*host\.docker\.internal.*/\1/p'); do
  eval "export $name=\$(printf %s \"\$$name\" | sed \"s/host[.]docker[.]internal/$address/\")"
done
