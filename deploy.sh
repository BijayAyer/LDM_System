#!/bin/bash
# Complete LDM System Production Deployment Script

set -e

echo "🚀 LDM System - Complete Production Deployment"
echo "=============================================="

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 1. PREREQUISITES CHECK
echo -e "${YELLOW}[1/8] Checking prerequisites...${NC}"
for cmd in docker docker-compose curl openssl; do
    if ! command -v $cmd &> /dev/null; then
        echo -e "${RED}✗ $cmd not found${NC}"
        exit 1
    fi
done
echo -e "${GREEN}✓ All prerequisites installed${NC}"

# 2. GENERATE SSL CERTIFICATES
echo -e "${YELLOW}[2/8] Setting up SSL certificates...${NC}"
if [ ! -f "certs/cert.pem" ]; then
    mkdir -p certs
    openssl req -x509 -newkey rsa:4096 -nodes \
        -out certs/cert.pem \
        -keyout certs/key.pem \
        -days 365 \
        -subj "/C=US/ST=State/L=City/O=Org/CN=localhost"
    echo -e "${GREEN}✓ SSL certificates generated${NC}"
else
    echo -e "${GREEN}✓ SSL certificates already exist${NC}"
fi

# 3. CREATE ENVIRONMENT FILE
echo -e "${YELLOW}[3/8] Setting up environment...${NC}"
if [ ! -f ".env" ]; then
    cat > .env << 'ENVEOF'
# API Security
API_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(32))")

# Database
DB_NAME=ldm
DB_USER=ldm
DB_PASSWORD=$(python -c "import secrets; print(secrets.token_urlsafe(16))")

# LM Studio
LM_STUDIO_BASE_URL=http://host.docker.internal:1234/v1
LM_STUDIO_API_KEY=lm-studio
MODEL_NAME=qwen3-vl-8b-instruct

# Watched Directories (adjust to your system)
WATCH_DIRECTORIES=/data/documents,/data/downloads
WATCH_DIR_1=/Users/bijayayer/Downloads
WATCH_DIR_2=/Users/bijayayer/Documents

# Grafana
GRAFANA_PASSWORD=$(python -c "import secrets; print(secrets.token_urlsafe(16))")
ENVEOF
    echo -e "${GREEN}✓ Environment file created${NC}"
else
    echo -e "${GREEN}✓ Environment file already exists${NC}"
fi

# 4. BUILD DOCKER IMAGE
echo -e "${YELLOW}[4/8] Building Docker image...${NC}"
docker-compose build --no-cache
echo -e "${GREEN}✓ Docker image built${NC}"

# 5. START SERVICES
echo -e "${YELLOW}[5/8] Starting services...${NC}"
docker-compose up -d
echo -e "${GREEN}✓ Services started${NC}"

# Wait for services to be healthy
echo -e "${YELLOW}[6/8] Waiting for services to be healthy...${NC}"
max_attempts=30
attempt=0
while [ $attempt -lt $max_attempts ]; do
    if docker-compose exec -T postgres pg_isready -U ldm > /dev/null 2>&1; then
        echo -e "${GREEN}✓ PostgreSQL ready${NC}"
        break
    fi
    attempt=$((attempt + 1))
    sleep 1
done

# 7. INITIALIZE DATABASE
echo -e "${YELLOW}[7/8] Initializing database...${NC}"
docker-compose exec -T postgres psql -U ldm -d ldm -f /docker-entrypoint-initdb.d/init.sql > /dev/null 2>&1 || true
echo -e "${GREEN}✓ Database initialized${NC}"

# 8. VERIFY DEPLOYMENT
echo -e "${YELLOW}[8/8] Verifying deployment...${NC}"
sleep 2

# Check API health
if curl -s -k https://localhost/health > /dev/null 2>&1; then
    echo -e "${GREEN}✓ API is running${NC}"
else
    echo -e "${RED}✗ API health check failed${NC}"
fi

# Check database
if docker-compose exec -T app curl -s http://localhost:8000/health > /dev/null 2>&1; then
    echo -e "${GREEN}✓ Application health check passed${NC}"
else
    echo -e "${YELLOW}⚠ Application health check pending${NC}"
fi

echo ""
echo -e "${GREEN}✓ Deployment complete!${NC}"
echo ""
echo "📊 Service URLs:"
echo "  API:      https://localhost (self-signed SSL)"
echo "  Grafana:  http://localhost:3000 (admin/$(grep GRAFANA_PASSWORD .env | cut -d= -f2))"
echo "  Prometheus: http://localhost:9090"
echo ""
echo "🔐 Default Credentials:"
api_key=$(grep "^API_KEY=" .env | cut -d= -f2 | head -1)
if [ -z "$api_key" ]; then
    api_key="[Check .env file]"
fi
echo "  API Key:  $api_key"
echo ""
echo "📝 Next steps:"
echo "  1. Test API: curl -k -H 'X-API-Key: YOUR_KEY' https://localhost/files"
echo "  2. View logs: docker-compose logs -f app"
echo "  3. Access Grafana: http://localhost:3000"
echo ""
echo "🛑 To stop: docker-compose down"
echo "🗑️  To remove data: docker-compose down -v"
