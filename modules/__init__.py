"""
Guardian Shield — Módulos
Pacote de análise de fraudes em marketplaces
"""

__version__ = "1.0.0"
__author__ = "Guardian Shield Team"
__description__ = "Sistema de detecção de golpes em marketplaces brasileiros"

# Importações lazy para evitar erros de dependências circulares
# Os módulos são importados sob demanda pelo app.py

__all__ = [
    "NLPAnalyzer",
    "OCRAnalyzer",
    "MLClassifier",
    "TrustChecker",
    "MarketplaceScraper",
    "ReportGenerator",
]