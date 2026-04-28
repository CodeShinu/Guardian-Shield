"""
Guardian Shield — Módulo NLP
Análise de texto de anúncios para detecção de padrões suspeitos
"""

import re
import json
import logging
import unicodedata
from pathlib import Path
from typing import Dict, List, Any

import config

logger = logging.getLogger(__name__)


class NLPAnalyzer:
    """
    Analisa texto de anúncios usando NLP básico e regex
    para identificar padrões de fraude.
    """

    def __init__(self):
        self.risk_keywords = self._load_risk_keywords()
        self.urgency_patterns = [
            re.compile(p, re.IGNORECASE | re.UNICODE)
            for p in config.URGENCY_PATTERNS
        ]
        self.off_platform_patterns = [
            re.compile(p, re.IGNORECASE | re.UNICODE)
            for p in config.OFF_PLATFORM_PATTERNS
        ]
        logger.info("NLPAnalyzer inicializado com %d categorias de risco",
                    len(self.risk_keywords))

    # ----------------------------------------------------------
    # CARREGAMENTO DE DADOS
    # ----------------------------------------------------------

    def _load_risk_keywords(self) -> Dict[str, Any]:
        """Carrega palavras-chave de risco do arquivo JSON."""
        try:
            with open(config.RISK_KEYWORDS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Remove metadados
            return {k: v for k, v in data.items() if not k.startswith("_")}
        except FileNotFoundError:
            logger.error("Arquivo risk_keywords.json não encontrado: %s",
                         config.RISK_KEYWORDS_FILE)
            return {}
        except json.JSONDecodeError as e:
            logger.error("Erro ao parsear risk_keywords.json: %s", e)
            return {}

    # ----------------------------------------------------------
    # PRÉ-PROCESSAMENTO
    # ----------------------------------------------------------

    def normalize_text(self, text: str) -> str:
        """
        Normaliza texto para análise:
        - Converte para minúsculas
        - Remove acentos
        - Remove caracteres especiais desnecessários
        - Colapsa espaços múltiplos
        """
        if not text:
            return ""

        # Minúsculas
        text = text.lower()

        # Remove acentos (mantém estrutura)
        nfkd = unicodedata.normalize("NFKD", text)
        text_no_accent = "".join(
            c for c in nfkd if not unicodedata.combining(c)
        )

        # Remove caracteres especiais mas mantém espaços e pontuação básica
        text_clean = re.sub(r"[^\w\s\-.,!?@]", " ", text_no_accent)

        # Colapsa espaços múltiplos
        text_clean = re.sub(r"\s+", " ", text_clean).strip()

        return text_clean

    def _build_full_text(self, title: str, description: str) -> str:
        """Combina título e descrição para análise."""
        parts = []
        if title:
            parts.append(title)
        if description:
            parts.append(description)
        return " ".join(parts)

    # ----------------------------------------------------------
    # DETECÇÃO DE PADRÕES
    # ----------------------------------------------------------

    def detect_urgency(self, text: str) -> Dict[str, Any]:
        """
        Detecta padrões de urgência artificial no texto.
        Retorna bool e lista de matches encontrados.
        """
        normalized = self.normalize_text(text)
        matches = []

        for pattern in self.urgency_patterns:
            found = pattern.findall(normalized)
            if found:
                matches.extend(found)

        return {
            "detected": len(matches) > 0,
            "matches": list(set(matches)),
            "count": len(matches),
        }

    def detect_off_platform_payment(self, text: str) -> Dict[str, Any]:
        """
        Detecta tentativas de pagamento fora da plataforma.
        """
        normalized = self.normalize_text(text)
        matches = []

        for pattern in self.off_platform_patterns:
            found = pattern.findall(normalized)
            if found:
                matches.extend(found)

        return {
            "detected": len(matches) > 0,
            "matches": list(set(matches)),
            "count": len(matches),
        }

    def detect_risk_keywords(self, text: str) -> Dict[str, Any]:
        """
        Detecta palavras-chave de risco por categoria.
        Retorna categorias encontradas, keywords e score parcial.
        """
        normalized = self.normalize_text(text)
        results = {}
        total_weight = 0
        all_keywords_found = []

        for category, data in self.risk_keywords.items():
            if not isinstance(data, dict):
                continue

            keywords = data.get("keywords", [])
            weight = data.get("weight", 1)
            found_in_category = []

            for keyword in keywords:
                # Usa regex com word boundary para evitar falsos positivos
                kw_normalized = self.normalize_text(keyword)
                pattern = re.compile(
                    r'\b' + re.escape(kw_normalized) + r'\b',
                    re.IGNORECASE
                )
                if pattern.search(normalized):
                    found_in_category.append(keyword)

            if found_in_category:
                results[category] = {
                    "keywords_found": found_in_category,
                    "weight": weight,
                    "count": len(found_in_category),
                }
                total_weight += weight * len(found_in_category)
                all_keywords_found.extend(found_in_category)

        return {
            "categories": results,
            "all_keywords_found": list(set(all_keywords_found)),
            "total_weight": total_weight,
            "categories_hit": len(results),
        }

    def analyze_price_text(self, price: float, title: str) -> Dict[str, Any]:
        """
        Analisa se o preço parece suspeito baseado no contexto do título.
        Usa heurísticas simples de faixas de preço por categoria.
        """
        suspicious = False
        reason = ""

        # Heurísticas básicas de preço suspeito
        price_heuristics = [
            # (produto_keyword, preco_min_suspeito, preco_max_suspeito, razao)
            (["iphone", "samsung galaxy", "xiaomi"], 50, 500,
             "Smartphone com preço muito abaixo do mercado"),
            (["notebook", "laptop", "macbook"], 100, 800,
             "Notebook com preço muito abaixo do mercado"),
            (["tv", "televisão", "televisor"], 50, 300,
             "TV com preço muito abaixo do mercado"),
            (["carro", "veículo", "automóvel"], 1000, 15000,
             "Veículo com preço muito abaixo do mercado"),
            (["moto", "motocicleta"], 500, 5000,
             "Moto com preço muito abaixo do mercado"),
        ]

        title_lower = title.lower() if title else ""

        for keywords, min_price, max_price, reason_text in price_heuristics:
            if any(kw in title_lower for kw in keywords):
                if price and min_price <= price <= max_price:
                    suspicious = True
                    reason = reason_text
                    break

        return {
            "suspicious": suspicious,
            "reason": reason,
            "price_analyzed": price,
        }

    # ----------------------------------------------------------
    # CÁLCULO DE SCORE
    # ----------------------------------------------------------

    def _calculate_nlp_score(
        self,
        urgency: Dict,
        off_platform: Dict,
        keywords: Dict,
        price_analysis: Dict,
    ) -> int:
        """
        Calcula score NLP (0-40) baseado nos indicadores encontrados.
        """
        score = 0
        max_score = config.NLP_MAX_SCORE  # 40

        # Urgência: até 10 pontos
        if urgency["detected"]:
            urgency_score = min(10, urgency["count"] * 3)
            score += urgency_score

        # Pagamento fora da plataforma: até 15 pontos
        if off_platform["detected"]:
            off_score = min(15, off_platform["count"] * 5)
            score += off_score

        # Keywords de risco: até 10 pontos
        if keywords["categories_hit"] > 0:
            # Normaliza o peso total para 0-10
            kw_score = min(10, keywords["total_weight"])
            score += kw_score

        # Preço suspeito: 5 pontos
        if price_analysis.get("suspicious"):
            score += 5

        return min(score, max_score)

    # ----------------------------------------------------------
    # ANÁLISE PRINCIPAL
    # ----------------------------------------------------------

    def analyze(
        self,
        title: str = "",
        description: str = "",
        price: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Executa análise NLP completa de um anúncio.

        Args:
            title: Título do anúncio
            description: Descrição do anúncio
            price: Preço do produto

        Returns:
            Dict com resultados completos da análise NLP
        """
        logger.info("Iniciando análise NLP | título: '%s...'",
                    (title or "")[:50])

        full_text = self._build_full_text(title, description)

        if not full_text.strip():
            logger.warning("Texto vazio recebido para análise NLP")
            return self._empty_result()

        # Executa todas as análises
        urgency = self.detect_urgency(full_text)
        off_platform = self.detect_off_platform_payment(full_text)
        keywords = self.detect_risk_keywords(full_text)
        price_analysis = self.analyze_price_text(price or 0.0, title or "")

        # Calcula score
        nlp_score = self._calculate_nlp_score(
            urgency, off_platform, keywords, price_analysis
        )

        # Monta resultado
        result = {
            "keywords_found": keywords["all_keywords_found"],
            "keywords_by_category": keywords["categories"],
            "urgency_detected": urgency["detected"],
            "urgency_matches": urgency["matches"],
            "off_platform_payment": off_platform["detected"],
            "off_platform_matches": off_platform["matches"],
            "price_suspicious": price_analysis["suspicious"],
            "price_reason": price_analysis["reason"],
            "categories_hit": keywords["categories_hit"],
            "nlp_score": nlp_score,
            "nlp_score_max": config.NLP_MAX_SCORE,
            "risk_breakdown": {
                "urgency_contribution": min(10, urgency["count"] * 3) if urgency["detected"] else 0,
                "off_platform_contribution": min(15, off_platform["count"] * 5) if off_platform["detected"] else 0,
                "keywords_contribution": min(10, keywords["total_weight"]),
                "price_contribution": 5 if price_analysis.get("suspicious") else 0,
            },
            "text_analyzed_length": len(full_text),
            "normalized_text_preview": self.normalize_text(full_text)[:200],
        }

        logger.info("Análise NLP concluída | score: %d/%d | keywords: %d",
                    nlp_score, config.NLP_MAX_SCORE,
                    len(keywords["all_keywords_found"]))

        return result

    def _empty_result(self) -> Dict[str, Any]:
        """Retorna resultado vazio quando não há texto para analisar."""
        return {
            "keywords_found": [],
            "keywords_by_category": {},
            "urgency_detected": False,
            "urgency_matches": [],
            "off_platform_payment": False,
            "off_platform_matches": [],
            "price_suspicious": False,
            "price_reason": "",
            "categories_hit": 0,
            "nlp_score": 0,
            "nlp_score_max": config.NLP_MAX_SCORE,
            "risk_breakdown": {},
            "text_analyzed_length": 0,
            "normalized_text_preview": "",
            "error": "Nenhum texto fornecido para análise",
        }