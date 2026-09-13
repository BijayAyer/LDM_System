#!/bin/bash
# Production monitoring setup for LDM System

# Install and enable monitoring
setup_monitoring() {
    echo "📊 Setting up monitoring..."

    # Create log directory
    mkdir -p /var/log/ldm-system
    chmod 755 /var/log/ldm-system

    # Create logrotate configuration
    sudo tee /etc/logrotate.d/ldm-system > /dev/null << 'EOF'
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
EOF

    # Create systemd service file
    sudo tee /etc/systemd/system/ldm-system.service > /dev/null << 'EOF'
[Unit]
Description=LDM System - Local Directory Management
After=network.target docker.service
Requires=docker.service

[Service]
Type=simple
User=ldm
WorkingDirectory=/opt/ldm-system
ExecStart=/usr/bin/docker-compose up
ExecStop=/usr/bin/docker-compose down
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

    sudo systemctl daemon-reload
    sudo systemctl enable ldm-system.service

    echo "✓ Monitoring configured"
}

# Setup alerts
setup_alerts() {
    echo "🔔 Setting up alerts..."

    # Create alert rules for Prometheus
    cat > alert-rules.yml << 'EOF'
groups:
  - name: ldm_alerts
    rules:
      - alert: HighErrorRate
        expr: rate(ldm_requests_total{status=~"5.."}[5m]) > 0.05
        for: 5m
        annotations:
          summary: "High error rate detected"

      - alert: HighLatency
        expr: histogram_quantile(0.95, ldm_request_duration_seconds) > 2
        for: 5m
        annotations:
          summary: "High request latency detected"

      - alert: RateLimitingActive
        expr: rate(ldm_rate_limit_exceeded[5m]) > 0.1
        for: 5m
        annotations:
          summary: "Rate limiting actively blocking requests"

      - alert: DatabaseDown
        expr: up{job="postgres"} == 0
        for: 1m
        annotations:
          summary: "PostgreSQL database is down"

      - alert: DiskSpaceRunningOut
        expr: node_filesystem_avail_bytes / node_filesystem_size_bytes < 0.1
        for: 5m
        annotations:
          summary: "Disk space running out"
EOF

    echo "✓ Alert rules configured"
}

# Setup backup automation
setup_backups() {
    echo "💾 Setting up automated backups..."

    mkdir -p /var/backups/ldm-system

    # Create backup script
    sudo tee /usr/local/bin/ldm-backup.sh > /dev/null << 'EOF'
#!/bin/bash
BACKUP_DIR="/var/backups/ldm-system"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
mkdir -p "$BACKUP_DIR"

# Backup SQLite database using sqlite3 safe online backup
if docker-compose ps app | grep -q "Up"; then
    echo "Backing up LDM SQLite database..."
    docker-compose exec -T app python -c "
import sqlite3, shutil
src = sqlite3.connect('/app/backend/database/ldm.db')
dst = sqlite3.connect('/tmp/ldm_backup.db')
src.backup(dst)
dst.close()
src.close()
"
    docker-compose cp app:/tmp/ldm_backup.db "$BACKUP_DIR/ldm_db_$TIMESTAMP.sqlite"
    gzip "$BACKUP_DIR/ldm_db_$TIMESTAMP.sqlite"

    # Backup RAG vector index and metadata
    echo "Backing up FAISS vector store and metadata..."
    docker-compose exec -T app tar -czf /tmp/rag_backup.tar.gz -C /app/backend/rag data
    docker-compose cp app:/tmp/rag_backup.tar.gz "$BACKUP_DIR/ldm_rag_$TIMESTAMP.tar.gz"
fi

# Keep only last 30 days
find "$BACKUP_DIR" -name "ldm_*" -mtime +30 -delete

echo "Backup completed: ldm_db_$TIMESTAMP.sqlite.gz & ldm_rag_$TIMESTAMP.tar.gz"
EOF

    sudo chmod +x /usr/local/bin/ldm-backup.sh

    # Add to crontab (run daily at 2 AM)
    (crontab -l 2>/dev/null; echo "0 2 * * * /usr/local/bin/ldm-backup.sh") | crontab -

    echo "✓ Backups configured (daily at 2 AM)"
}

# Setup health checks
setup_health_checks() {
    echo "❤️  Setting up health checks..."

    # Create health check script
    cat > health-check.sh << 'EOF'
#!/bin/bash

echo "🏥 Health Check Report"
echo "===================="
echo ""

# API Health
echo "API Health:"
curl -s -k http://localhost:8000/health | jq . 2>/dev/null || curl -s -k http://localhost:8000/health
echo ""

# Application Stats
echo "Dashboard Stats:"
curl -s -k http://localhost:8000/dashboard/stats -H "X-API-Key: $API_KEY" | jq . 2>/dev/null || curl -s -k http://localhost:8000/dashboard/stats -H "X-API-Key: $API_KEY"
echo ""

# Redis Health
echo "Redis Cache & Limiter:"
docker-compose exec -T redis redis-cli ping 2>/dev/null || echo "Redis container not active"
echo ""

# Services Status
echo "Docker Services:"
docker-compose ps
EOF


    chmod +x health-check.sh
    echo "✓ Health checks configured"
}

# Run all setup
echo "🚀 Production Monitoring Setup"
echo "=============================="
setup_monitoring
setup_alerts
setup_backups
setup_health_checks
echo ""
echo "✅ All monitoring configured successfully!"
echo ""
echo "Next steps:"
echo "1. Run backups: ./ldm-backup.sh"
echo "2. Check health: ./health-check.sh"
echo "3. View monitoring: docker-compose logs -f"
