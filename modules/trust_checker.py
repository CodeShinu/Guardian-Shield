"""
Guardian Shield — Módulo Trust Checker
Verificação de confiabilidade de vendedores via telefone e email
"""

import re
import csv
import logging
from pathlib import Path
from typing import Dict, Any, Optional

import config
from data.generate_spam_db import generate_spam_database

logger = logging.getLogger(__name__)


class TrustChecker:
    """
    Verifica a confiabilidade de um vendedor através de:
    - Validação de telefone e email
    - Consulta em base de spam local
    - Detecção de emails temporários
    - Simulação de status WhatsApp
    """

    def __init__(self):
        self.phone_regex = re.compile(config.PHONE_REGEX)
        self.email_regex = re.compile(config.EMAIL_REGEX)
        self.spam_db = self._load_spam_database()
        logger.info(
            "TrustChecker inicializado | %d entradas na base de spam",
            len(self.spam_db)
        )

    # ----------------------------------------------------------
    # CARREGAMENTO DE DADOS
    # ----------------------------------------------------------

    def _load_spam_database(self) -> Dict[str, Dict]:
        """
        Carrega base de dados de spam do CSV.
        Gera o arquivo se não existir.
        """
        if not config.SPAM_DATABASE_FILE.exists():
            logger.warning("Base de spam não encontrada. Gerando...")
            try:
                generate_spam_database()
            except Exception as e:
                logger.error("Erro ao gerar base de spam: %s", e)
                return {}

        db = {}
        try:
            with open(config.SPAM_DATABASE_FILE, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    key = self._normalize_contact(row.get("value", ""))
                    if key:
                        db[key] = {
                            "type": row.get("type", ""),
                            "reports": int(row.get("reports", 0)),
                            "last_report": row.get("last_report", ""),
                            "category": row.get("category", ""),
                            "confirmed": row.get("confirmed", "False") == "True",
                        }
            logger.info("Base de spam carregada: %d entradas", len(db))
        except Exception as e:
            logger.error("Erro ao carregar base de spam: %s", e)

        return db

    def _normalize_contact(self, value: str) -> str:
        """Normaliza telefone/email para busca na base."""
        if not value:
            return ""
        # Remove espaços, traços, parênteses para telefones
        normalized = re.sub(r"[\s\-\$\$\+]", "", value.lower().strip())
        return normalized

    # ----------------------------------------------------------
    # VALIDAÇÃO DE TELEFONE
    # ----------------------------------------------------------

    def validate_phone(self, phone: str) -> Dict[str, Any]:
        """
        Valida número de telefone brasileiro.
        Verifica formato, DDD válido e tipo (fixo/celular).
        """
        if not phone or not phone.strip():
            return {
                "valid": False,
                "formatted": "",
                "type": "desconhecido",
                "ddd": "",
                "reason": "Telefone não informado",
            }

        # Remove formatação
        clean = re.sub(r"[\s\-\$\$\+]", "", phone)

        # Remove código do país se presente
        if clean.startswith("55") and len(clean) > 11:
            clean = clean[2:]

        # Valida comprimento (10 = fixo, 11 = celular)
        if len(clean) not in (10, 11):
            return {
                "valid": False,
                "formatted": phone,
                "type": "desconhecido",
                "ddd": "",
                "reason": f"Comprimento inválido: {len(clean)} dígitos",
            }

        # Valida DDD (11-99)
        ddd = clean[:2]
        valid_ddds = {
            "11", "12", "13", "14", "15", "16", "17", "18", "19",
            "21", "22", "24", "27", "28",
            "31", "32", "33", "34", "35", "37", "38",
            "41", "42", "43", "44", "45", "46", "47", "48", "49",
            "51", "53", "54", "55",
            "61", "62", "63", "64", "65", "66", "67", "68", "69",
            "71", "73", "74", "75", "77", "79",
            "81", "82", "83", "84", "85", "86", "87", "88", "89",
            "91", "92", "93", "94", "95", "96", "97", "98", "99",
        }

        if ddd not in valid_ddds:
            return {
                "valid": False,
                "formatted": phone,
                "type": "desconhecido",
                "ddd": ddd,
                "reason": f"DDD inválido: {ddd}",
            }

        # Determina tipo
        number_part = clean[2:]
        if len(clean) == 11:
            phone_type = "celular"
            if not number_part.startswith("9"):
                return {
                    "valid": False,
                    "formatted": phone,
                    "type": "celular",
                    "ddd": ddd,
                    "reason": "Celular deve começar com 9",
                }
        else:
            phone_type = "fixo"

        # Formata
        if phone_type == "celular":
            formatted = f"({ddd}) {number_part[:5]}-{number_part[5:]}"
        else:
            formatted = f"({ddd}) {number_part[:4]}-{number_part[4:]}"

        return {
            "valid": True,
            "formatted": formatted,
            "clean": clean,
            "type": phone_type,
            "ddd": ddd,
            "reason": "Válido",
        }

    # ----------------------------------------------------------
    # VALIDAÇÃO DE EMAIL
    # ----------------------------------------------------------

    def validate_email(self, email: str) -> Dict[str, Any]:
        """
        Valida endereço de email.
        Verifica formato e detecta domínios temporários.
        """
        if not email or not email.strip():
            return {
                "valid": False,
                "domain": "",
                "is_temporary": False,
                "reason": "Email não informado",
            }

        email = email.strip().lower()

        # Valida formato
        if not self.email_regex.match(email):
            return {
                "valid": False,
                "domain": "",
                "is_temporary": False,
                "reason": "Formato de email inválido",
            }

        # Extrai domínio
        domain = email.split("@")[-1]

        # Verifica domínio temporário
        is_temporary = domain in config.TEMP_EMAIL_DOMAINS

        # Verifica domínios suspeitos (muito curtos ou com padrões estranhos)
        is_suspicious_domain = (
            len(domain) < 4 or
            domain.count(".") > 3 or
            bool(re.search(r"\d{4,}", domain))
        )

        return {
            "valid": True,
            "email": email,
            "domain": domain,
            "is_temporary": is_temporary,
            "is_suspicious_domain": is_suspicious_domain,
            "reason": "Temporário" if is_temporary else "Válido",
        }

    # ----------------------------------------------------------
    # CONSULTA NA BASE DE SPAM
    # ----------------------------------------------------------

    def check_spam_database(self, value: str) -> Dict[str, Any]:
        """
        Consulta telefone ou email na base de dados de spam local.
        """
        if not value:
            return {
                "found": False,
                "reports": 0,
                "category": "",
                "confirmed": False,
                "last_report": "",
            }

        normalized = self._normalize_contact(value)
        entry = self.spam_db.get(normalized)

        if entry:
            return {
                "found": True,
                "reports": entry["reports"],
                "category": entry["category"],
                "confirmed": entry["confirmed"],
                "last_report": entry["last_report"],
            }

        return {
            "found": False,
            "reports": 0,
            "category": "",
            "confirmed": False,
            "last_report": "",
        }

    # ----------------------------------------------------------
    # SIMULAÇÃO WHATSAPP
    # ----------------------------------------------------------

    def check_whatsapp_status(self, phone: str) -> Dict[str, Any]:
        """
        Simula verificação de status do WhatsApp.
        Em produção, usaria a API oficial ou scraping autorizado.
        """
        if not phone:
            return {
                "status": "não_verificado",
                "has_whatsapp": False,
                "profile_photo": False,
                "about": "",
                "note": "Telefone não informado",
            }

        # Simulação baseada em heurísticas do número
        clean = re.sub(r"[\s\-\$\$\+]", "", phone)

        # Números na base de spam provavelmente têm WhatsApp ativo (golpistas usam)
        spam_check = self.check_spam_database(phone)

        if spam_check["found"] and spam_check["confirmed"]:
            return {
                "status": "suspeito",
                "has_whatsapp": True,
                "profile_photo": False,
                "about": "",
                "note": "Número reportado como suspeito na base de dados",
            }

        # Simula baseado no último dígito (heurística de demonstração)
        last_digit = int(clean[-1]) if clean else 5

        if last_digit in (0, 1, 2):
            status = "ativo"
            has_whatsapp = True
            profile_photo = True
        elif last_digit in (3, 4, 5, 6):
            status = "ativo"
            has_whatsapp = True
            profile_photo = False
        elif last_digit in (7, 8):
            status = "inativo"
            has_whatsapp = False
            profile_photo = False
        else:
            status = "não_verificado"
            has_whatsapp = None
            profile_photo = False

        return {
            "status": status,
            "has_whatsapp": has_whatsapp,
            "profile_photo": profile_photo,
            "about": "",
            "note": "Verificação simulada (modo offline)",
        }

    # ----------------------------------------------------------
    # CÁLCULO DE SCORE
    # ----------------------------------------------------------

    def _calculate_trust_score(
        self,
        phone_result: Dict,
        email_result: Dict,
        phone_spam: Dict,
        email_spam: Dict,
        whatsapp: Dict,
    ) -> int:
        """
        Calcula score de confiança (0-10).
        Score ALTO = SUSPEITO (contribui para score de fraude).
        """
        score = 0

        # Telefone inválido: 2 pontos
        if phone_result.get("valid") is False and phone_result.get("reason") != "Telefone não informado":
            score += 2

        # Email temporário: 3 pontos
        if email_result.get("is_temporary"):
            score += 3

        # Email com domínio suspeito: 1 ponto
        if email_result.get("is_suspicious_domain"):
            score += 1

        # Na base de spam: até 3 pontos
        if phone_spam.get("found"):
            spam_score = min(3, 1 + phone_spam.get("reports", 0) // 5)
            score += spam_score
        elif email_spam.get("found"):
            spam_score = min(3, 1 + email_spam.get("reports", 0) // 5)
            score += spam_score

        # WhatsApp suspeito: 1 ponto
        if whatsapp.get("status") == "suspeito":
            score += 1

        return min(score, config.TRUST_MAX_SCORE)

    # ----------------------------------------------------------
    # ANÁLISE PRINCIPAL
    # ----------------------------------------------------------

    def analyze(
        self,
        phone: str = "",
        email: str = "",
    ) -> Dict[str, Any]:
        """
        Executa verificação completa de confiabilidade do vendedor.

        Args:
            phone: Número de telefone do vendedor
            email: Email do vendedor

        Returns:
            Dict com resultados completos da verificação
        """
        logger.info(
            "Iniciando verificação de confiabilidade | phone: %s | email: %s",
            phone or "N/A", email or "N/A"
        )

        # Validações
        phone_result = self.validate_phone(phone)
        email_result = self.validate_email(email)

        # Consultas na base de spam
        phone_spam = self.check_spam_database(phone)
        email_spam = self.check_spam_database(email)

        # WhatsApp
        whatsapp = self.check_whatsapp_status(phone)

        # Score
        trust_score = self._calculate_trust_score(
            phone_result, email_result,
            phone_spam, email_spam, whatsapp
        )

        # Consolida spam reports
        spam_reports_count = max(
            phone_spam.get("reports", 0),
            email_spam.get("reports", 0)
        )

        result = {
            "phone_valid": phone_result.get("valid", False),
            "phone_formatted": phone_result.get("formatted", phone),
            "phone_type": phone_result.get("type", "desconhecido"),
            "phone_details": phone_result,
            "email_valid": email_result.get("valid", False),
            "email_domain": email_result.get("domain", ""),
            "email_details": email_result,
            "in_spam_database": phone_spam.get("found") or email_spam.get("found"),
            "spam_reports_count": spam_reports_count,
            "spam_category": phone_spam.get("category") or email_spam.get("category"),
            "spam_confirmed": phone_spam.get("confirmed") or email_spam.get("confirmed"),
            "whatsapp_status": whatsapp.get("status", "não_verificado"),
            "whatsapp_details": whatsapp,
            "suspicious_email_domain": email_result.get("is_temporary", False),
            "trust_score": trust_score,
            "trust_score_max": config.TRUST_MAX_SCORE,
        }

        logger.info(
            "Verificação concluída | score: %d/%d | spam: %s | email_temp: %s",
            trust_score, config.TRUST_MAX_SCORE,
            result["in_spam_database"], result["suspicious_email_domain"]
        )

        return result