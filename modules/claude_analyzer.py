"""
Guardian Shield — Módulo Claude AI
Análise de anúncios usando Claude da Anthropic
"""

import os
import logging
from typing import Dict, Any

import anthropic
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class ClaudeAnalyzer:
    """
    Usa o Claude para analisar anúncios e detectar fraudes
    com linguagem natural.
    """

    def __init__(self):
        api_key = os.getenv("ANTHROPIC_API_KEY")

        if not api_key:
            logger.warning("ANTHROPIC_API_KEY não encontrada no .env")
            self.client = None
            self.available = False
        else:
            self.client = anthropic.Anthropic(api_key=api_key)
            self.available = True
            logger.info("Claude AI inicializado com sucesso")

    def analyze(
        self,
        title: str = "",
        description: str = "",
        price: float = 0.0,
        seller_phone: str = "",
        seller_email: str = "",
    ) -> Dict[str, Any]:
        """
        Envia o anúncio para o Claude analisar e retorna
        uma análise detalhada em linguagem natural.
        """

        if not self.available or self.client is None:
            return {
                "available": False,
                "error": "API do Claude não configurada",
                "analysis": "",
                "risk_assessment": "",
                "red_flags": [],
                "claude_score": 0,
            }

        # Monta o prompt
        prompt = f"""Você é um especialista em detectar golpes e fraudes 
em marketplaces brasileiros como OLX, Mercado Livre e Facebook Marketplace.

Analise o seguinte anúncio e identifique se é suspeito ou legítimo:

---
TÍTULO: {title or 'Não informado'}
DESCRIÇÃO: {description or 'Não informada'}
PREÇO: R$ {price:.2f}
TELEFONE: {seller_phone or 'Não informado'}
EMAIL: {seller_email or 'Não informado'}
---

Por favor, responda em português brasileiro com:

1. **VEREDICTO**: (LEGÍTIMO / SUSPEITO / GOLPE)
2. **SCORE DE RISCO**: (0 a 100, onde 100 é certeza de golpe)
3. **BANDEIRAS VERMELHAS**: Liste os pontos suspeitos encontrados
4. **ANÁLISE DETALHADA**: Explique o motivo da sua avaliação
5. **RECOMENDAÇÃO**: O que o comprador deve fazer

Seja direto e objetivo. Use linguagem simples que qualquer pessoa entenda."""

        try:
            logger.info("Enviando anúncio para análise do Claude...")

            message = self.client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=1024,
                messages=[
                    {
                        "role": "user",
                        "content": prompt,
                    }
                ],
            )

            response_text = message.content[0].text

            # Extrai score do texto (procura por número após "SCORE")
            claude_score = self._extract_score(response_text)

            # Extrai bandeiras vermelhas
            red_flags = self._extract_red_flags(response_text)

            logger.info(
                "Claude respondeu | score extraído: %d", claude_score
            )

            return {
                "available": True,
                "error": None,
                "analysis": response_text,
                "claude_score": claude_score,
                "red_flags": red_flags,
                "model_used": message.model,
                "tokens_used": message.usage.input_tokens + message.usage.output_tokens,
            }

        except anthropic.AuthenticationError:
            logger.error("Chave da API do Claude inválida")
            return {
                "available": False,
                "error": "Chave da API inválida. Verifique o .env",
                "analysis": "",
                "claude_score": 0,
                "red_flags": [],
            }

        except anthropic.RateLimitError:
            logger.error("Limite de requisições do Claude atingido")
            return {
                "available": False,
                "error": "Limite de uso atingido. Tente novamente em instantes.",
                "analysis": "",
                "claude_score": 0,
                "red_flags": [],
            }

        except Exception as e:
            logger.error("Erro ao chamar Claude: %s", e)
            return {
                "available": False,
                "error": str(e),
                "analysis": "",
                "claude_score": 0,
                "red_flags": [],
            }

    def _extract_score(self, text: str) -> int:
        """Extrai o score numérico da resposta do Claude."""
        import re
        # Procura padrões como "SCORE DE RISCO: 85" ou "Score: 85/100"
        patterns = [
            r"score de risco[:\s]+(\d+)",
            r"score[:\s]+(\d+)",
            r"risco[:\s]+(\d+)",
            r"(\d+)\s*/\s*100",
        ]
        for pattern in patterns:
            match = re.search(pattern, text.lower())
            if match:
                score = int(match.group(1))
                return min(score, 100)
        return 0

    def _extract_red_flags(self, text: str) -> list:
        """Extrai lista de bandeiras vermelhas da resposta."""
        import re
        flags = []
        lines = text.split('\n')

        in_flags_section = False
        for line in lines:
            line = line.strip()

            # Detecta início da seção de bandeiras
            if 'bandeira' in line.lower() or 'red flag' in line.lower():
                in_flags_section = True
                continue

            # Detecta fim da seção
            if in_flags_section and line.startswith('**') and 'bandeira' not in line.lower():
                in_flags_section = False

            # Extrai itens da lista
            if in_flags_section and line:
                # Remove marcadores de lista
                clean = re.sub(r'^[-•*\d+\.]\s*', '', line).strip()
                if clean and len(clean) > 5:
                    flags.append(clean)

        return flags[:10]  # Máximo 10 flags