# Included inside the main "location /" of a managed app.
mirror /__idle_ping;
mirror_request_body off;
error_page 502 = @idle_wake;
