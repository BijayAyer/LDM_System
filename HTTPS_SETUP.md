"""
HTTPS/TLS Configuration Guide for LDM System
=============================================

This guide walks you through setting up HTTPS for the LDM System.

## Option 1: Using Self-Signed Certificate (Development/Testing)

### 1. Generate Self-Signed Certificate
```bash
openssl req -x509 -newkey rsa:4096 -nodes -out cert.pem -keyout key.pem -days 365
```

When prompted, you can use these values:
- Country: US
- State: Your State
- Locality: Your City
- Organization: Your Org
- Common Name: localhost (or your domain)

### 2. Run Uvicorn with SSL
```bash
uvicorn backend.main:app \
  --ssl-keyfile=key.pem \
  --ssl-certfile=cert.pem \
  --host 0.0.0.0 \
  --port 8443
```

### 3. Test HTTPS Connection
```bash
# Ignore self-signed certificate warning
curl -k https://localhost:8443/

# With API key authentication
curl -k -H "X-API-Key: your-secret-key" https://localhost:8443/
```

---

## Option 2: Using Let's Encrypt (Production)

### 1. Install Certbot
```bash
# macOS
brew install certbot

# Linux (Ubuntu/Debian)
sudo apt-get install certbot python3-certbot-nginx
```

### 2. Generate Certificate
```bash
# Standalone mode (no web server required)
certbot certonly --standalone -d your-domain.com

# With nginx
sudo certbot --nginx -d your-domain.com
```

### 3. Run Uvicorn with Let's Encrypt Certificate
```bash
uvicorn backend.main:app \
  --ssl-keyfile=/etc/letsencrypt/live/your-domain.com/privkey.pem \
  --ssl-certfile=/etc/letsencrypt/live/your-domain.com/fullchain.pem \
  --host 0.0.0.0 \
  --port 8443
```

### 4. Auto-Renew Certificate
```bash
# Set up cron job for renewal
sudo certbot renew --quiet
```

---

## Option 3: Using Nginx Reverse Proxy (Recommended for Production)

### 1. Install Nginx
```bash
# macOS
brew install nginx

# Linux
sudo apt-get install nginx
```

### 2. Create Nginx Configuration

Create `/usr/local/etc/nginx/servers/ldm-ssl.conf` (or `/etc/nginx/sites-available/ldm-ssl`):

```nginx
# Redirect HTTP to HTTPS
server {
    listen 80;
    server_name your-domain.com;
    return 301 https://$server_name$request_uri;
}

# HTTPS server
server {
    listen 443 ssl http2;
    server_name your-domain.com;

    # SSL certificates
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    # SSL security headers
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 10m;

    # Security headers
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;

    # Proxy to FastAPI backend
    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 60s;
        proxy_connect_timeout 60s;
    }

    # WebSocket support
    location /ws {
        proxy_pass http://localhost:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### 3. Enable Nginx Configuration
```bash
# macOS
# The config is already included in /usr/local/etc/nginx/nginx.conf

# Linux
sudo ln -s /etc/nginx/sites-available/ldm-ssl /etc/nginx/sites-enabled/
sudo nginx -t  # Test configuration
sudo systemctl restart nginx
```

### 4. Run FastAPI Backend on Port 8000
```bash
# No need for SSL in FastAPI, Nginx handles it
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

---

## Environment Variables for Production

Add to `.env.production`:

```bash
# API Authentication
API_KEY=your-very-secure-random-key-here

# HTTPS/TLS Settings
HTTPS_ENABLED=true
SSL_KEYFILE=/etc/letsencrypt/live/your-domain.com/privkey.pem
SSL_CERTFILE=/etc/letsencrypt/live/your-domain.com/fullchain.pem

# Server Settings
SERVER_HOST=0.0.0.0
SERVER_PORT=8443
API_BASE_URL=https://your-domain.com

# Rate Limiting
RATE_LIMIT_PER_MINUTE=60

# Watched Directories
WATCH_DIRECTORIES=/data/documents,/data/downloads

# LM Studio
LM_STUDIO_BASE_URL=http://lm-studio:1234/v1
LM_STUDIO_API_KEY=lm-studio
MODEL_NAME=qwen3-vl-8b-instruct
```

---

## Security Best Practices

### 1. API Key Management
- Generate a strong random key (min 32 characters)
- Use environment variables, NOT hardcoded
- Rotate keys regularly (quarterly)
- Store securely (encrypted secrets manager)

```bash
# Generate secure API key
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

### 2. TLS/SSL Settings
- Use TLSv1.2 or higher only
- Enable HSTS (HTTP Strict Transport Security)
- Use strong cipher suites
- Keep certificates updated

### 3. Rate Limiting
- Default: 60 requests/minute per IP
- Use Redis for distributed rate limiting
- Monitor for abuse patterns
- Adjust limits based on usage

### 4. CORS Configuration
- Restrict origins to known domains
- Don't use "*" in production
- Use HTTPS URLs only
- Require explicit credentials

### 5. Input Validation
- All file paths validated
- Query length limited to 10KB
- Pagination limits enforced
- File sizes checked

---

## Deployment Checklist

- [ ] Generate SSL certificate (Let's Encrypt recommended)
- [ ] Configure Nginx reverse proxy
- [ ] Generate strong API key
- [ ] Set API_KEY in environment
- [ ] Enable HTTPS in client config
- [ ] Test HTTPS connection
- [ ] Enable HSTS header
- [ ] Configure rate limiting
- [ ] Set up log rotation
- [ ] Enable monitoring/alerts
- [ ] Test authentication on all endpoints
- [ ] Verify no secrets in logs

---

## Troubleshooting

### Certificate Errors
```bash
# Check certificate validity
openssl x509 -in /path/to/cert.pem -text -noout

# Verify certificate chain
openssl verify -CAfile /path/to/fullchain.pem /path/to/cert.pem
```

### Rate Limiting Issues
```bash
# Check if Redis is running (if using Redis)
redis-cli ping

# Monitor rate limiter in-memory usage
# (Only available with debug logging)
```

### Authentication Failures
```bash
# Test with curl
curl -i -H "X-API-Key: your-key" https://your-domain.com/

# Check API key in environment
echo $API_KEY
```

### Nginx Issues
```bash
# Test Nginx configuration
sudo nginx -t

# View Nginx logs
sudo tail -f /var/log/nginx/error.log
sudo tail -f /var/log/nginx/access.log
```

---

## Performance Optimization

### 1. Enable HTTP/2
Already configured in nginx.conf above

### 2. Enable Compression
```nginx
gzip on;
gzip_types text/plain text/css application/json application/javascript;
gzip_min_length 1000;
```

### 3. Enable Caching
```nginx
proxy_cache_path /var/cache/nginx levels=1:2 keys_zone=ldm_cache:10m;

location / {
    proxy_cache ldm_cache;
    proxy_cache_valid 200 1m;
    proxy_cache_bypass $http_pragma $http_authorization;
}
```

### 4. Connection Pooling
```nginx
upstream fastapi_backend {
    least_conn;
    server 127.0.0.1:8000 max_fails=3 fail_timeout=30s;
    server 127.0.0.1:8001 max_fails=3 fail_timeout=30s;
}

location / {
    proxy_pass http://fastapi_backend;
}
```

---

## References

- [Let's Encrypt](https://letsencrypt.org/)
- [Certbot](https://certbot.eff.org/)
- [Nginx SSL/TLS](https://nginx.org/en/docs/http/ngx_http_ssl_module.html)
- [OWASP Security Headers](https://owasp.org/www-project-secure-headers/)
- [Mozilla SSL Configuration](https://ssl-config.mozilla.org/)
