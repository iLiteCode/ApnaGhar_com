# Shared by the :80 (plain HTTP) and :443 public servers. Each server sets $ag_secure_ok (0 = plain HTTP, 1 = HTTPS).

location = /gateway/health { access_log off; default_type application/json; return 200 '{"status":"ok"}'; }

# private: Django admin, admin console, DRF admin routers, internal endpoints, gateway internals
location ~* ^/(admin|customer|geo|internal|nginx-health)(/|$) { return 404; }

# Media: only the public upload folders. An allow-list, because the media folder is a Windows bind mount where names are
# case-insensitive, so blocking "feedback_private" by name is not enough. Add new public upload folders below.
# What customers upload (listing and project files, profile pictures): HTTPS only, like the listings themselves.
location ~ ^/media/(offer_imgs|profile_images|profile_photos|project_docs|project_images|project_properties_images|property_images|property_videos|propject_videos)/ {
    if ($ag_secure_ok = 0) { return 403; }
    root /var/www;
    expires 7d;
    access_log off;
    add_header X-Content-Type-Options nosniff always;
}
# The website's own artwork, uploaded from Admin.
location ~ ^/media/(adv_large_image|adv_mobile_image|amenities|amenity_icons|brand_imgs|branding|plan_images)/ {
    root /var/www;
    expires 7d;
    access_log off;
    add_header X-Content-Type-Options nosniff always;
}
location /media/ { return 404; }

# API: forwarded to the gateway on :8000 (same per-service routing and fallbacks), but only the routes in routes.conf
location ~ ^/(cust_api|api)/ {
    default_type application/json;
    # the path that is checked must be the path that is forwarded: no encoding, "//" or dot segments
    if ($request_uri ~ "^[^?]*(%|//|/\.)") { return 400 '{"status":0,"message":"Bad request."}'; }
    if ($ag_route = "") { return 404 '{"status":0,"message":"Not found."}'; }
    set $ag_gate "$ag_route:$ag_secure_ok";
    if ($ag_gate = "secure:0") { return 403 '{"status":0,"code":"https_required","message":"Listings, sign-in and payments need a secure (HTTPS) connection.","msg":"Listings, sign-in and payments need a secure (HTTPS) connection."}'; }

    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header Host              $http_host;
    proxy_set_header X-Real-IP         $remote_addr;
    proxy_set_header X-Forwarded-For   $remote_addr;
    proxy_set_header X-Forwarded-Host  "";                 # Django would otherwise trust a client-supplied host name
    proxy_set_header Authorization     $ag_authorization;
    proxy_set_header Cookie            "";
    proxy_set_header Accept-Encoding   "";                 # compressed here instead (the :443 server rewrites media links)
    proxy_send_timeout 120s;
    proxy_read_timeout 120s;
}

location / {
    proxy_pass http://customer_fe;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-For $remote_addr;
    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options SAMEORIGIN always;
    add_header Referrer-Policy strict-origin-when-cross-origin always;
}
