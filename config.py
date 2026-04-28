"""
Guardian Shield - Configurações Centrais
Todas as constantes e configurações do sistema
"""

import os
from pathlib import Path

# ============================================================
# DIRETÓRIOS BASE
# ============================================================
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
MODELS_DIR = BASE_DIR / "models"
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
REPORTS_DIR = BASE_DIR / "reports"

# Criar diretórios se não existirem
for directory in [DATA_DIR, MODELS_DIR, STATIC_DIR, REPORTS_DIR,
                  STATIC_DIR / "css", STATIC_DIR / "js"]:
    directory.mkdir(parents=True, exist_ok=True)

# ============================================================
# FLASK
# ============================================================
FLASK_HOST = os.getenv("FLASK_HOST", "0.0.0.0")
FLASK_PORT = int(os.getenv("FLASK_PORT", 5000))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "False").lower() == "true"
SECRET_KEY = os.getenv("SECRET_KEY", "guardian-shield-secret-2024")
MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB upload máximo

# ============================================================
# ARQUIVOS DE DADOS
# ============================================================
RISK_KEYWORDS_FILE = DATA_DIR / "risk_keywords.json"
SPAM_DATABASE_FILE = DATA_DIR / "spam_database.csv"
ML_MODEL_FILE = MODELS_DIR / "fraud_classifier.pkl"
ML_SCALER_FILE = MODELS_DIR / "scaler.pkl"
ML_FEATURES_FILE = MODELS_DIR / "feature_names.pkl"

# ============================================================
# SCORING — PESOS E LIMITES
# ============================================================
SCORE_WEIGHTS = {
    "nlp": 40,      # Máximo NLP
    "ocr": 20,      # Máximo OCR
    "ml": 30,       # Máximo ML
    "trust": 10,    # Máximo Trust
}

SCORE_TOTAL_MAX = sum(SCORE_WEIGHTS.values())  # 100

RISK_LEVELS = {
    "BAIXO":   {"min": 0,  "max": 25, "color": "#28a745", "action": "Anúncio aparentemente seguro. Prossiga com cautela normal."},
    "MÉDIO":   {"min": 26, "max": 50, "color": "#ffc107", "action": "Sinais de alerta detectados. Verifique o vendedor antes de pagar."},
    "ALTO":    {"min": 51, "max": 75, "color": "#fd7e14", "action": "Múltiplos indicadores suspeitos. Evite pagamentos antecipados."},
    "CRÍTICO": {"min": 76, "max": 100,"color": "#dc3545", "action": "Alta probabilidade de golpe. NÃO realize esta transação."},
}

# ============================================================
# NLP — CONFIGURAÇÕES
# ============================================================
NLP_MAX_SCORE = SCORE_WEIGHTS["nlp"]

# Padrões de urgência (regex)
URGENCY_PATTERNS = [
    r'\burgente\b', r'\búltima\s+chance\b', r'\bsomente\s+hoje\b',
    r'\bpromoção\s+relâmpago\b', r'\boferta\s+imperdível\b',
    r'\bvendo\s+rápido\b', r'\bpreciso\s+vender\b', r'\bviagem\b',
    r'\bmudan[çc]a\b', r'\bdívida\b', r'\bemergência\b',
    r'\bpor\s+pouco\s+tempo\b', r'\bagora\s+ou\s+nunca\b',
    r'\bnão\s+perca\b', r'\bcorra\b', r'\baproveit[ae]\b',
]

# Padrões de pagamento fora da plataforma (regex)
OFF_PLATFORM_PATTERNS = [
    r'\bpix\b', r'\btransferência\b', r'\bdeposit[oa]\b',
    r'\bboleto\b', r'\bdinheiro\s+na\s+mão\b', r'\bwhatsapp\b',
    r'\bzap\b', r'\btelegram\b', r'\binstagram\b',
    r'\bpague\s+antes\b', r'\bpagamento\s+adiantado\b',
    r'\bsinal\b', r'\bentrada\b', r'\bfora\s+da\s+plataforma\b',
    r'\bnão\s+use\s+o\s+site\b', r'\bme\s+chama\b',
    r'\bme\s+liga\b', r'\bcontato\s+direto\b',
]

# ============================================================
# OCR — CONFIGURAÇÕES
# ============================================================
OCR_MAX_SCORE = SCORE_WEIGHTS["ocr"]
TESSERACT_LANG = "por+eng"
TESSERACT_CONFIG = "--oem 3 --psm 6"

# Padrões suspeitos em texto de imagem
OCR_SUSPICIOUS_PATTERNS = [
    r'\bscreenshot\b', r'\bprintscreen\b', r'\bprint\b',
    r'\bwhatsapp\b', r'\btelegram\b', r'\binstagram\b',
]

WATERMARK_KEYWORDS = [
    "olx", "mercadolivre", "facebook", "marketplace",
    "screenshot", "print", "captura"
]

# ============================================================
# ML — CONFIGURAÇÕES
# ============================================================
ML_MAX_SCORE = SCORE_WEIGHTS["ml"]
ML_N_ESTIMATORS = 100
ML_RANDOM_STATE = 42
ML_TEST_SIZE = 0.2
ML_DATASET_SIZE = 2000

# Features do modelo
ML_FEATURES = [
    "price_deviation",      # Desvio do preço médio (%)
    "account_age_days",     # Idade da conta em dias
    "duplicate_count",      # Número de anúncios duplicados
    "response_time_hours",  # Tempo médio de resposta
    "has_phone",            # Tem telefone no anúncio (0/1)
    "image_count",          # Quantidade de imagens
    "description_length",   # Tamanho da descrição
    "nlp_score_norm",       # Score NLP normalizado (0-1)
    "off_platform",         # Pagamento fora da plataforma (0/1)
    "urgency_flag",         # Urgência detectada (0/1)
]

# ============================================================
# TRUST CHECKER — CONFIGURAÇÕES
# ============================================================
TRUST_MAX_SCORE = SCORE_WEIGHTS["trust"]

# Domínios de email temporário
TEMP_EMAIL_DOMAINS = [
    "tempmail.com", "guerrillamail.com", "mailinator.com",
    "throwam.com", "yopmail.com", "sharklasers.com",
    "guerrillamailblock.com", "grr.la", "guerrillamail.info",
    "spam4.me", "trashmail.com", "dispostable.com",
    "maildrop.cc", "fakeinbox.com", "tempinbox.com",
    "10minutemail.com", "minutemail.com", "discard.email",
    "spamgourmet.com", "trashmail.me",
]

# Regex para validação
PHONE_REGEX = r'^(\+55\s?)?(\$?\d{2}\$?\s?)(\d{4,5}[-\s]?\d{4})$'
EMAIL_REGEX = r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$'

# ============================================================
# SCRAPER — CONFIGURAÇÕES
# ============================================================
SCRAPER_TIMEOUT = 15
SCRAPER_MAX_RETRIES = 3
SCRAPER_RETRY_DELAY = 2  # segundos

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) "
    "Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_1) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.1 Safari/605.1.15",
]

SUPPORTED_PLATFORMS = {
    "olx": {
        "domains": ["olx.com.br"],
        "name": "OLX",
        "supported": True,
    },
    "mercadolivre": {
        "domains": ["mercadolivre.com.br", "produto.mercadolivre.com.br"],
        "name": "Mercado Livre",
        "supported": True,
    },
    "facebook": {
        "domains": ["facebook.com", "fb.com"],
        "name": "Facebook Marketplace",
        "supported": False,
        "error_msg": "Facebook Marketplace requer autenticação. Use análise manual.",
    },
}

# ============================================================
# RELATÓRIOS
# ============================================================
REPORT_DIR = REPORTS_DIR
PDF_FONT = "Helvetica"
PDF_TITLE = "Guardian Shield — Relatório de Análise de Fraude"
PDF_AUTHOR = "Guardian Shield v1.0"

# ============================================================
# LOGGING
# ============================================================
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"