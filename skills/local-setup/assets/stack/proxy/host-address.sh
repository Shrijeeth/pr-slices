# Prepares the addresses nginx is given (every *_URL).
# - nginx asks Docker's DNS, which does not know host.docker.internal on Linux (it is only in
#   /etc/hosts there), so put the address itself in its place.
# - With a slash at the end, nginx would send every request to /, so take it off.
address=$(getent ahostsv4 host.docker.internal | awk 'NR == 1 { print $1 }')
for name in $(env | sed -n 's/^\([A-Z0-9_]*_URL\)=.*/\1/p'); do
  eval "export $name=\$(printf %s \"\$$name\" | sed \"s/host[.]docker[.]internal/$address/; s|/*\$||\")"
done
