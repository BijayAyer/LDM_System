# Security Deployment Guide for LDM System

**Date:** August 31, 2026  
**Version:** 1.0.0  
**Status:** Production Ready

---

## 🔐 Pre-Deployment Security Checklist

- [ ] API key generated and stored securely
- [ ] SSL/TLS certificates obtained
- [ ] Nginx reverse proxy configured
- [ ] Rate limiting configured
- [ ] Input validation enabled
- [ ] CORS properly restricted
- [ ] Secrets not in code/logs
- [ ] Environment variables set up
- [ ] Database backups configured
- [ ] Monitoring and alerting set up
- [ ] Load testing completed
- [ ] Security audit performed

---

## Step 1: Generate API Key

An API key is required to protect all destructive endpoints (DELETE, POST).

### Generate a Strong Key

```bash
# Generate 32-character URL-safe random key
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Example output:
```
K7x9P2mQ4wL8nR6vT1sJ3zB5cF0dH9yU
```

### Store the API Key

**Option A: Environment Variable (Development)**
```bash
export API_KEY="K7x9P2mQ4wL8nR6vT1sJ3zB5cF0dH9yU"
```

**Option B: .env File (Development Only)**
```bash
# .env
API_KEY=K7x9P2mQ4wL8nR6vT1sJ3zB5cF0dH9yU
```

**Option C: Secrets Manager (Production)**
```bash
# AWS Secrets Manager
aws secretsmanager create-secret \
  --name ldm-system/api-key \
  --secret-string "K7x9P2mQ4wL8nR6vT1sJ3zB5cF0dH9yU"

# Retrieve
api_key=$(aws secretsmanager get-secret-value \
  --secret-id ldm-system/api-key \
  --query SecretString \
  --output text)
```

---

## Step 2: Set Up HTTPS/TLS

### Option A: Self-Signed Certificate (Testing Only)

```bash
# Generate self-signed certificate (valid for 365 days)
openssl req -x509 -newkey rsa:4096 -nodes \
  -out cert.pem \
  -keyout key.pem \
  -days 365 \
  -subj "/C=US/ST=State/L=City/O=Organization/CN=localhost"

# Store securely
mkdir -p /etc/ldm-system/ssl
chmod 700 /etc/ldm-system/ssl
sudo cp cert.pem key.pem /etc/ldm-system/ssl/
sudo chmod 400 /etc/ldm-system/ssl/key.pem
```

### Option B: Let's Encrypt (Production - Recommended)

```bash
# Install Certbot
sudo apt-get install certbot python3-certbot-nginx

# Get certificate
sudo certbot certonly \
  --standalone \
  -d your-domain.com \
  -d www.your-domain.com

# Certificates stored at:
# /etc/letsencrypt/live/your-domain.com/fullchain.pem (public cert)
# /etc/letsencrypt/live/your-domain.com/privkey.pem (private key)

# Auto-renew (runs via cron)
sudo certbot renew --quiet
```

### Verify Certificates

```bash
# Check certificate validity
openssl x509 -in cert.pem -text -noout

# Check key
openssl rsa -in key.pem -check

# Verify certificate chain
openssl verify -CAfile /etc/letsencrypt/live/your-domain.com/fullchain.pem \
  /etc/letsencrypt/live/your-domain.com/cert.pem
```

---

## Step 3: Configure Nginx Reverse Proxy

### Create Nginx Configuration

**File:** `/etc/nginx/sites-available/ldm-system`

```nginx
# Redirect HTTP to HTTPS
server {
    listen 80;
    listen [::]:80;
    server_name your-domain.com www.your-domain.com;
    
    # ACME challenge for Let's Encrypt renewal
    location /.well-known/acme-challenge/ {
        root /var/www/certbot;
    }
    
    # Redirect all other traffic to HTTPS
    location / {
        return 301 https://$server_name$request_uri;
    }
}

# HTTPS server
server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name your-domain.com www.your-domain.com;

    # SSL Certificates
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    # SSL Configuration (Mozilla Intermediate)
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384:ECDHE-ECDSA-CHACHA20-POLY1305:ECDHE-RSA-CHACHA20-POLY1305:DHE-RSA-AES128-GCM-SHA256:DHE-RSA-AES256-GCM-SHA384;
    ssl_prefer_server_ciphers on;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 10m;
    ssl_session_tickets off;

    # Security Headers
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains; preload" always;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Referrer-Policy "no-referrer-when-downgrade" always;
    add_header Permissions-Policy "geolocation=(), microphone=(), camera=()" always;

    # Logging
    access_log /var/log/nginx/ldm-access.log combined buffer=32k;
    error_log /var/log/nginx/ldm-error.log warn;

    # Rate limiting (Nginx level)
    limit_req_zone $binary_remote_addr zone=api_limit:10m rate=100r/m;
    limit_req zone=api_limit burst=20 nodelay;

    # Gzip compression
    gzip on;
    gzip_vary on;
    gzip_min_length 1000;
    gzip_proxied any;
    gzip_types text/plain text/css text/xml text/javascript application/json application/javascript application/xml+rss;

    # Proxy settings
    proxy_connect_timeout 60s;
    proxy_send_timeout 60s;
    proxy_read_timeout 60s;

    # Proxy to FastAPI backend
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host $server_name;
        proxy_set_header Connection "";
        
        # Disable buffering for streaming
        proxy_buffering off;
        proxy_request_buffering off;
    }

    # Health check endpoint
    location /health {
        access_log off;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
    }
}
```

### Enable Nginx Configuration

```bash
# Create symbolic link
sudo ln -s /etc/nginx/sites-available/ldm-system /etc/nginx/sites-enabled/

# Test configuration
sudo nginx -t

# Restart Nginx
sudo systemctl restart nginx

# Enable on boot
sudo systemctl enable nginx
```

### Verify HTTPS

```bash
# Test HTTPS connection
curl -I https://your-domain.com/

# Test with API key
curl -I -H "X-API-Key: your-api-key" https://your-domain.com/

# Check SSL certificate
openssl s_client -connect your-domain.com:443

# Test with nmap
nmap --script ssl-enum-ciphers -p 443 your-domain.com
```

---

## Step 4: Configure FastAPI Backend

### Update .env

```bash
# Copy production template
cp .env.production.template .env.production

# Edit with your values
nano .env.production
```

Required settings:
```bash
API_KEY=your-generated-key
LM_STUDIO_BASE_URL=http://lm-studio:1234/v1
WATCH_DIRECTORIES=/data/documents,/data/downloads
```

### Start Backend

```bash
# Load production environment
export $(cat .env.production | xargs)

# Run with Uvicorn
uvicorn backend.main:app \
  --host 127.0.0.1 \
  --port 8000 \
  --workers 4 \
  --log-level info
```

### Run as Systemd Service

**File:** `/etc/systemd/system/ldm-system.service`

```ini
[Unit]
Description=LDM System - Local Directory Management
After=network.target

[Service]
Type=notify
User=ldm
WorkingDirectory=/opt/ldm-system
Environment="PATH=/opt/ldm-system/.venv/bin"
EnvironmentFile=/etc/ldm-system/.env.production
ExecStart=/opt/ldm-system/.venv/bin/uvicorn backend.main:app \
    --host 127.0.0.1 \
    --port 8000 \
    --workers 4

Restart=on-failure
RestartSec=10

# Security
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/opt/ldm-system /var/log/ldm-system

[Install]
WantedBy=multi-user.target
```

Enable the service:
```bash
sudo systemctl daemon-reload
sudo systemctl enable ldm-system
sudo systemctl start ldm-system
sudo systemctl status ldm-system
```

---

## Step 5: Configure Rate Limiting

### In-Memory Rate Limiting (Single Server)

Already configured in `backend/security/rate_limiting.py`:
- Default: 60 requests/minute per IP
- Configurable via `RATE_LIMIT_PER_MINUTE` env var

### Redis Rate Limiting (Distributed)

For production with multiple servers:

```bash
# Install Redis
sudo apt-get install redis-server

# Start Redis
sudo systemctl start redis-server
sudo systemctl enable redis-server

# Verify
redis-cli ping
```

Update `backend/security/rate_limiting.py`:
```python
from slowapi.stores import RedisStore

store = RedisStore("redis://localhost:6379")
limiter = Limiter(
    key_func=get_remote_address,
    storage_uri="redis://localhost:6379/0",
    default_limits=["60/minute"],
)
```

---

## Step 6: Set Up Logging

### Configure Log Rotation

**File:** `/etc/logrotate.d/ldm-system`

```
/var/log/ldm-system/*.log {
    daily
    rotate 30
    compress
    delaycompress
    notifempty
    create 0640 ldm ldm
    sharedscripts
    postrotate
        systemctl reload ldm-system > /dev/null 2>&1 || true
    endscript
}
```

Enable:
```bash
sudo logrotate -f /etc/logrotate.d/ldm-system
```

---

## Step 7: Set Up Backups

### Automated Database Backups

**File:** `/opt/ldm-system/backup.sh`

```bash
#!/bin/bash

BACKUP_DIR="/var/backups/ldm-system"
DB_FILE="/opt/ldm-system/backend/database/ldm.db"
DAYS_TO_KEEP=30

# Create backup
mkdir -p "$BACKUP_DIR"
timestamp=$(date +%Y%m%d_%H%M%S)
cp "$DB_FILE" "$BACKUP_DIR/ldm_$timestamp.db.bak"

# Compress
gzip "$BACKUP_DIR/ldm_$timestamp.db.bak"

# Remove old backups
find "$BACKUP_DIR" -name "ldm_*.db.bak.gz" -mtime +$DAYS_TO_KEEP -delete

echo "Backup completed: ldm_$timestamp.db.bak.gz"
```

Schedule with cron:
```bash
# Run daily at 2 AM
0 2 * * * /opt/ldm-system/backup.sh >> /var/log/ldm-system/backup.log 2>&1
```

---

## Step 8: Set Up Monitoring

### Health Check Endpoint

```bash
# Check system health
curl -H "X-API-Key: your-key" https://your-domain.com/health

# Check RAG health
curl -H "X-API-Key: your-key" https://your-domain.com/rag/health
```

### Monitoring with Uptime Kuma

```bash
# Monitor every 60 seconds
curl https://uptime.example.com/api/push/key

# Alert on failure
# Configure in Uptime Kuma dashboard
```

### Log Monitoring

```bash
# Watch logs in real-time
tail -f /var/log/ldm-system/ldm_system.log

# Search for errors
grep ERROR /var/log/ldm-system/ldm_system.log

# Count errors by hour
grep ERROR /var/log/ldm-system/ldm_system.log | \
  awk '{print $1, $2}' | sort | uniq -c
```

---

## Step 9: Security Hardening

### System Security

```bash
# Update system
sudo apt-get update && sudo apt-get upgrade -y

# Configure firewall
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable

# SSH hardening
# Edit /etc/ssh/sshd_config
# Set: PermitRootLogin no
# Set: PasswordAuthentication no
# Set: PubkeyAuthentication yes
sudo systemctl restart sshd
```

### File Permissions

```bash
# Secure directories
sudo chown -R ldm:ldm /opt/ldm-system
sudo chmod 750 /opt/ldm-system
sudo chmod 600 /etc/ldm-system/.env.production

# Secure certificates
sudo chmod 600 /etc/letsencrypt/live/your-domain.com/privkey.pem
```

---

## Step 10: Testing & Validation

### Test Authentication

```bash
# Without API key (should fail)
curl https://your-domain.com/files
# Response: 401 Unauthorized

# With API key (should succeed)
curl -H "X-API-Key: your-key" https://your-domain.com/files
# Response: 200 OK
```

### Test Rate Limiting

```bash
# Rapid requests (should be rate limited)
for i in {1..100}; do
  curl -H "X-API-Key: your-key" https://your-domain.com/files
done
```

### Test Input Validation

```bash
# Path traversal attempt (should fail)
curl -H "X-API-Key: your-key" \
  -X POST https://your-domain.com/files/open \
  -H "Content-Type: application/json" \
  -d '{"file_path": "../../etc/passwd"}'
# Response: 400 Bad Request
```

### Load Testing

```bash
# Install Apache Bench
sudo apt-get install apache2-utils

# Run load test (100 requests, 10 concurrent)
ab -n 100 -c 10 \
  -H "X-API-Key: your-key" \
  https://your-domain.com/files
```

---

## Deployment Checklist

- [ ] API key generated and stored
- [ ] SSL certificates installed
- [ ] Nginx reverse proxy configured
- [ ] FastAPI backend configured
- [ ] Rate limiting enabled
- [ ] Logging set up
- [ ] Backups configured
- [ ] Monitoring set up
- [ ] Security hardening applied
- [ ] All tests passing
- [ ] Load tests successful
- [ ] Documentation updated

---

## Post-Deployment

### Monitor First 24 Hours

- Watch error logs for issues
- Monitor rate limiting behavior
- Check performance metrics
- Verify backups working

### Regular Maintenance

- Certificate renewal (Let's Encrypt handles automatically)
- Log rotation (logrotate handles automatically)
- Database backups (cron handles automatically)
- Security updates (monthly)
- Performance review (quarterly)

### Incident Response

1. Check logs: `tail -f /var/log/ldm-system/ldm_system.log`
2. Check Nginx: `sudo systemctl status nginx`
3. Check backend: `sudo systemctl status ldm-system`
4. Verify connectivity: `curl https://your-domain.com/health`
5. Check rate limiting: Review Nginx error log for 429 errors

---

## Security Best Practices

1. **API Keys**
   - Rotate quarterly
   - Use different keys per environment
   - Never commit to version control

2. **TLS/SSL**
   - Use TLSv1.2+
   - Keep certificates updated
   - Enable HSTS

3. **Rate Limiting**
   - Monitor for abuse patterns
   - Adjust limits based on usage
   - Use Redis for distributed systems

4. **Logging**
   - Never log API keys or sensitive data
   - Keep logs for 30 days minimum
   - Set up alerts for errors

5. **Updates**
   - Keep dependencies updated
   - Apply security patches immediately
   - Test updates in staging first

---

**Ready to deploy? Follow the steps above and you'll have a production-ready LDM System!** 🚀
