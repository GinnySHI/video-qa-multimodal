$env:DB_HOST="localhost"
$env:DB_PORT="5432"
$env:DB_NAME="video_qa_db"
$env:DB_USER="postgres"
$env:DB_PASSWORD="postgres"
$env:REDIS_HOST="localhost"
$env:REDIS_PORT="6379"
$env:REDIS_PASSWORD=""
$env:LLM_SERVICE_TYPE="glm"
$env:LLM_MODEL_NAME="glm-4v-flash"
$env:GLM_API_KEY="965814ae245146aa81e3b47449826715.Mn8kh13SQiutPIaX"
$env:LLM_API_KEY="965814ae245146aa81e3b47449826715.Mn8kh13SQiutPIaX"
$env:MODEL_DEVICE="cpu"
$env:SECRET_KEY="dev-secret-key"

Write-Host "Starting Celery worker ..." -ForegroundColor Green
celery -A src.celery_app worker --loglevel=info --pool=solo -Q celery,video_processing,feature_extraction
