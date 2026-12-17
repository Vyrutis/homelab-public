# Included inside a managed server block, after:  set $idle_app "<registry name>";
# (idle manager: host/nuc/nuc-idle/nuc-idle; activity ping + wake page, both on 127.0.0.1:8100)
location = /__idle_ping {
  auth_basic off;
  internal;
  proxy_pass http://127.0.0.1:8100/ping/$idle_app;
  proxy_pass_request_body off;
  proxy_set_header Content-Length "";
  proxy_set_header X-Orig-URI $request_uri;
  proxy_set_header X-Orig-UA $http_user_agent;
  proxy_connect_timeout 1s;
  proxy_read_timeout 2s;
}
location @idle_wake {
  auth_basic off;
  proxy_pass http://127.0.0.1:8100/wake/$idle_app;
  proxy_pass_request_body off;
  proxy_set_header Content-Length "";
  proxy_set_header X-Orig-URI $request_uri;
  proxy_set_header X-Orig-UA $http_user_agent;
  proxy_set_header X-Orig-Accept $http_accept;
  proxy_connect_timeout 2s;
}
