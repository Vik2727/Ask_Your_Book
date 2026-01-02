# Docker Deployment Guide - AskYourBook

Complete guide for deploying AskYourBook application using Docker and Docker Compose.

## Prerequisites

- Docker Engine 20.10+ ([Install Docker](https://docs.docker.com/get-docker/))
- Docker Compose 2.0+ (included with Docker Desktop)
- OpenAI API key ([Get API key](https://platform.openai.com/api-keys))

## Quick Start

### 1. Clone and Configure

```bash
cd AskYourBook

# Copy environment template
cp .env.example .env

# Edit .env file with your settings
nano .env
```

**Required environment variables:**
- `SECRET_KEY` - Django secret key (generate new one)
- `OPENAI_API_KEY` - Your OpenAI API key
- `DEBUG` - Set to `False` for production
- `ALLOWED_HOSTS` - Add your domain for production

### 2. Generate Django Secret Key

```bash
docker run --rm python:3.13-slim python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())'
```

Copy the output and set it as `SECRET_KEY` in `.env` file.

### 3. Build and Run

```bash
# Build images and start all services
docker-compose up -d --build

# View logs
docker-compose logs -f
```

### 4. Run Database Migrations

```bash
# Run migrations
docker-compose exec web python manage.py migrate

# Create superuser (optional)
docker-compose exec web python manage.py createsuperuser
```

### 5. Access Application

- **Main Application**: http://localhost:8000
- **Admin Panel**: http://localhost:8000/admin

## Docker Architecture

### Services

The application consists of 3 services:

1. **redis** - Redis server for Celery message broker
   - Port: 6379
   - Image: redis:7-alpine
   - Persistent volume: `redis_data`

2. **web** - Django application
   - Port: 8000
   - Built from Dockerfile
   - Volumes: application code, media files, static files
   - Environment: from `.env` file

3. **celery** - Celery worker for background tasks
   - No exposed ports
   - Built from Dockerfile
   - Volumes: application code, media files
   - Environment: from `.env` file

### Volumes

- `redis_data` - Redis persistent storage
- `media_data` - Uploaded files and FAISS indices
- `static_data` - Static files (CSS, JS)

## Environment Configuration

### .env File Structure

```env
# Django Configuration
SECRET_KEY=your-generated-secret-key
DEBUG=False
ALLOWED_HOSTS=localhost,127.0.0.1,yourdomain.com

# OpenAI Configuration
OPENAI_API_KEY=sk-your-openai-api-key
OPENAI_EMBEDDING_MODEL=text-embedding-3-small

# Celery Configuration (automatically set in docker-compose)
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0
```

**Note**: `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` are automatically configured in `docker-compose.yml` to use the Redis service.

## Docker Commands

### Basic Operations

```bash
# Start all services
docker-compose up -d

# Start and rebuild images
docker-compose up -d --build

# Stop all services
docker-compose down

# Stop and remove volumes (WARNING: deletes data)
docker-compose down -v

# Restart all services
docker-compose restart

# Restart specific service
docker-compose restart web
docker-compose restart celery
```

### Viewing Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f web
docker-compose logs -f celery
docker-compose logs -f redis

# Last 100 lines
docker-compose logs --tail=100 web
```

### Executing Commands

```bash
# Django management commands
docker-compose exec web python manage.py migrate
docker-compose exec web python manage.py createsuperuser
docker-compose exec web python manage.py collectstatic

# Django shell
docker-compose exec web python manage.py shell

# Bash shell in container
docker-compose exec web bash
docker-compose exec celery bash

# Check Redis connection
docker-compose exec redis redis-cli ping
```

### Monitoring

```bash
# View running containers
docker-compose ps

# View resource usage
docker stats

# Celery worker status
docker-compose exec celery celery -A AskYourBook inspect active
docker-compose exec celery celery -A AskYourBook inspect stats
```

## Production Deployment

### 1. Security Configuration

Update `.env` for production:

```env
DEBUG=False
ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
SECRET_KEY=generate-a-strong-secret-key-here
```

### 2. Use Gunicorn (Recommended)

Update `docker-compose.yml` web service command:

```yaml
services:
  web:
    command: gunicorn AskYourBook.wsgi:application --bind 0.0.0.0:8000 --workers 4
```

Install gunicorn:

```bash
# Add to requirements.txt
echo "gunicorn==21.2.0" >> requirements.txt

# Rebuild
docker-compose up -d --build
```

### 3. Nginx Reverse Proxy (Optional)

Create `nginx.conf`:

```nginx
server {
    listen 80;
    server_name yourdomain.com;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /static/ {
        alias /path/to/static/;
    }

    location /media/ {
        alias /path/to/media/;
    }
}
```

### 4. SSL/HTTPS with Let's Encrypt

```bash
# Install certbot
sudo apt-get install certbot python3-certbot-nginx

# Obtain certificate
sudo certbot --nginx -d yourdomain.com
```

### 5. Database Migration to PostgreSQL

For production, consider PostgreSQL instead of SQLite.

Update `docker-compose.yml`:

```yaml
services:
  db:
    image: postgres:15-alpine
    environment:
      POSTGRES_DB: askyourbook
      POSTGRES_USER: askyourbook
      POSTGRES_PASSWORD: your-password
    volumes:
      - postgres_data:/var/lib/postgresql/data

  web:
    depends_on:
      - db
      - redis
    environment:
      - DATABASE_URL=postgresql://askyourbook:your-password@db:5432/askyourbook

volumes:
  postgres_data:
```

Update `settings.py`:

```python
import dj_database_url

DATABASES = {
    'default': dj_database_url.config(
        default='sqlite:///db.sqlite3',
        conn_max_age=600
    )
}
```

## Backup and Restore

### Backup

```bash
# Backup database
docker-compose exec web python manage.py dumpdata > backup.json

# Backup media files
docker cp askyourbook_web:/app/media ./media_backup

# Backup volumes
docker run --rm -v askyourbook_media_data:/data -v $(pwd):/backup \
  alpine tar czf /backup/media_backup.tar.gz -C /data .
```

### Restore

```bash
# Restore database
docker-compose exec -T web python manage.py loaddata < backup.json

# Restore media files
docker cp ./media_backup askyourbook_web:/app/media

# Restore volumes
docker run --rm -v askyourbook_media_data:/data -v $(pwd):/backup \
  alpine tar xzf /backup/media_backup.tar.gz -C /data
```

## Troubleshooting

### Service Won't Start

```bash
# Check logs
docker-compose logs web

# Check if port is already in use
lsof -i :8000

# Remove containers and rebuild
docker-compose down
docker-compose up -d --build
```

### Celery Not Processing Tasks

```bash
# Check Celery logs
docker-compose logs celery

# Verify Redis connection
docker-compose exec celery python -c "from celery import Celery; app = Celery('test', broker='redis://redis:6379/0'); print(app.connection().ensure_connection())"

# Restart Celery
docker-compose restart celery
```

### Database Errors

```bash
# Run migrations
docker-compose exec web python manage.py migrate

# Check database integrity
docker-compose exec web python manage.py check

# Reset database (WARNING: deletes all data)
docker-compose down -v
docker-compose up -d
docker-compose exec web python manage.py migrate
```

### OpenAI API Errors

```bash
# Verify API key in container
docker-compose exec web python -c "import os; print(os.getenv('OPENAI_API_KEY'))"

# Test OpenAI connection
docker-compose exec web python -c "from openai import OpenAI; client = OpenAI(); print(client.models.list())"
```

### Permission Errors

```bash
# Fix media folder permissions
docker-compose exec web chown -R root:root /app/media
docker-compose exec web chmod -R 755 /app/media
```

### Out of Memory

```bash
# Limit memory in docker-compose.yml
services:
  web:
    mem_limit: 1g
  celery:
    mem_limit: 2g
```

### FAISS Index Errors

```bash
# Check FAISS indices
docker-compose exec web ls -la /app/media/faiss_indices/

# Rebuild index for a book
docker-compose exec web python manage.py shell
>>> from books.tasks import add_embeddings_to_book
>>> add_embeddings_to_book(book_id=1)
```

## Performance Optimization

### 1. Increase Celery Workers

```yaml
services:
  celery:
    command: celery -A AskYourBook worker --loglevel=warning --concurrency=4
```

### 2. Enable Redis Persistence

```yaml
services:
  redis:
    command: redis-server --appendonly yes
```

### 3. Resource Limits

```yaml
services:
  web:
    deploy:
      resources:
        limits:
          cpus: '1'
          memory: 1G
        reservations:
          cpus: '0.5'
          memory: 512M
```

### 4. Docker Build Cache

```bash
# Use BuildKit for faster builds
DOCKER_BUILDKIT=1 docker-compose build
```

## Updating the Application

```bash
# Pull latest code
git pull origin main

# Rebuild and restart
docker-compose down
docker-compose up -d --build

# Run new migrations
docker-compose exec web python manage.py migrate
```

## Monitoring and Logs

### Centralized Logging

```yaml
services:
  web:
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
```

### Health Checks

```yaml
services:
  web:
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/"]
      interval: 30s
      timeout: 10s
      retries: 3
```

## Development vs Production

### Development

```bash
# Use docker-compose.yml with live code mounting
docker-compose up -d
```

### Production

Create `docker-compose.prod.yml`:

```yaml
version: '3.8'

services:
  web:
    command: gunicorn AskYourBook.wsgi:application --bind 0.0.0.0:8000 --workers 4
    restart: always
    environment:
      - DEBUG=False

  celery:
    restart: always

  redis:
    restart: always
```

Run with:

```bash
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

## Cost Estimation

Running on cloud (e.g., AWS, DigitalOcean):

- **Small instance** (2 CPU, 4GB RAM): ~$20-40/month
- **Medium instance** (4 CPU, 8GB RAM): ~$40-80/month
- **OpenAI API costs**: Variable based on usage
  - Embeddings: ~$0.02 per 1M tokens
  - GPT-4: ~$0.01-0.03 per 1K tokens

## Support

For issues:
- Check logs: `docker-compose logs -f`
- Verify environment: `docker-compose exec web env`
- Test OpenAI API: https://platform.openai.com/playground

## License

MIT

## Author

AskYourBook Team - 2025