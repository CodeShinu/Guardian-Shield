"""
Guardian Shield — Módulo Scraper
Extração de dados de anúncios em marketplaces brasileiros
"""

import re
import time
import random
import logging
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

import config

logger = logging.getLogger(__name__)


class MarketplaceScraper:
    """
    Extrai dados de anúncios de marketplaces brasileiros.
    Suporta OLX e Mercado Livre com retry e user-agent rotativo.
    """

    def __init__(self):
        self.session = requests.Session()
        self.user_agents = config.USER_AGENTS
        self._update_headers()
        logger.info("MarketplaceScraper inicializado")

    # ----------------------------------------------------------
    # CONFIGURAÇÃO DE SESSÃO
    # ----------------------------------------------------------

    def _update_headers(self):
        """Atualiza headers com user-agent aleatório."""
        self.session.headers.update({
            "User-Agent": random.choice(self.user_agents),
            "Accept": (
                "text/html,application/xhtml+xml,"
                "application/xml;q=0.9,*/*;q=0.8"
            ),
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Cache-Control": "max-age=0",
        })

    def _detect_platform(self, url: str) -> Optional[str]:
        """
        Detecta a plataforma a partir da URL.
        Retorna chave da plataforma ou None.
        """
        try:
            parsed = urlparse(url)
            domain = parsed.netloc.lower().replace("www.", "")

            for platform_key, platform_data in config.SUPPORTED_PLATFORMS.items():
                for platform_domain in platform_data["domains"]:
                    if platform_domain in domain:
                        return platform_key

            return None
        except Exception:
            return None

    # ----------------------------------------------------------
    # REQUISIÇÃO HTTP COM RETRY
    # ----------------------------------------------------------

    def _fetch_url(self, url: str) -> Dict[str, Any]:
        """
        Faz requisição HTTP com retry e rotação de user-agent.
        """
        last_error = ""

        for attempt in range(1, config.SCRAPER_MAX_RETRIES + 1):
            try:
                logger.debug(
                    "Tentativa %d/%d: %s",
                    attempt, config.SCRAPER_MAX_RETRIES, url
                )

                self._update_headers()

                if attempt > 1:
                    delay = config.SCRAPER_RETRY_DELAY * attempt
                    logger.debug(
                        "Aguardando %ds antes da próxima tentativa", delay
                    )
                    time.sleep(delay)

                response = self.session.get(
                    url,
                    timeout=config.SCRAPER_TIMEOUT,
                    allow_redirects=True,
                )

                if response.status_code == 200:
                    return {
                        "success": True,
                        "content": response.text,
                        "status_code": response.status_code,
                        "final_url": response.url,
                        "error": None,
                    }
                elif response.status_code == 403:
                    last_error = (
                        "Acesso negado (403) — "
                        "Plataforma bloqueou o scraping"
                    )
                    logger.warning("Status 403 na tentativa %d", attempt)
                elif response.status_code == 404:
                    return {
                        "success": False,
                        "content": "",
                        "status_code": 404,
                        "final_url": url,
                        "error": "Anúncio não encontrado (404)",
                    }
                else:
                    last_error = f"Status HTTP {response.status_code}"
                    logger.warning(
                        "Status %d na tentativa %d",
                        response.status_code, attempt
                    )

            except requests.exceptions.Timeout:
                last_error = f"Timeout após {config.SCRAPER_TIMEOUT}s"
                logger.warning("Timeout na tentativa %d", attempt)

            except requests.exceptions.ConnectionError as e:
                last_error = f"Erro de conexão: {str(e)[:100]}"
                logger.warning(
                    "Erro de conexão na tentativa %d: %s", attempt, e
                )

            except Exception as e:
                last_error = f"Erro inesperado: {str(e)[:100]}"
                logger.error(
                    "Erro inesperado na tentativa %d: %s", attempt, e
                )

        return {
            "success": False,
            "content": "",
            "status_code": 0,
            "final_url": url,
            "error": (
                f"Falha após {config.SCRAPER_MAX_RETRIES} "
                f"tentativas: {last_error}"
            ),
        }

    # ----------------------------------------------------------
    # ESTRUTURA VAZIA
    # ----------------------------------------------------------

    def _empty_ad_data(self, source: str, url: str) -> Dict[str, Any]:
        """Retorna estrutura vazia de dados de anúncio."""
        return {
            "source": source,
            "source_name": config.SUPPORTED_PLATFORMS.get(
                source, {}
            ).get("name", source),
            "url": url,
            "title": "",
            "description": "",
            "price": 0.0,
            "seller_info": {
                "name": "",
                "location": "",
                "reputation": "",
                "account_age": "",
                "phone": "",
            },
            "images_urls": [],
            "extraction_success": False,
            "extraction_errors": [],
        }

    # ----------------------------------------------------------
    # PARSERS POR PLATAFORMA
    # ----------------------------------------------------------

    def _parse_olx(self, html: str, url: str) -> Dict[str, Any]:
        """Extrai dados de anúncio da OLX."""
        soup = BeautifulSoup(html, "html.parser")
        errors: List[str] = []
        result = self._empty_ad_data("olx", url)

        try:
            # Título
            title_selectors = [
                "h1.ad-title",
                "h1[class*='title']",
                "h1",
                "[data-testid='ad-title']",
            ]
            for selector in title_selectors:
                el = soup.select_one(selector)
                if el and el.get_text(strip=True):
                    result["title"] = el.get_text(strip=True)
                    break

            # Preço
            price_selectors = [
                "[data-testid='ad-price']",
                "h2.price-value",
                "[class*='price']",
                "span[class*='Price']",
            ]
            for selector in price_selectors:
                el = soup.select_one(selector)
                if el:
                    price_text = el.get_text(strip=True)
                    price_clean = re.sub(r"[^\d,.]", "", price_text)
                    price_clean = (
                        price_clean.replace(".", "").replace(",", ".")
                    )
                    try:
                        result["price"] = float(price_clean)
                        break
                    except ValueError:
                        pass

            # Descrição
            desc_selectors = [
                "[data-testid='ad-description']",
                "div.description",
                "[class*='description']",
                "section[class*='description']",
            ]
            for selector in desc_selectors:
                el = soup.select_one(selector)
                if el and el.get_text(strip=True):
                    result["description"] = el.get_text(strip=True)[:2000]
                    break

            # Imagens
            img_tags = soup.find_all("img", src=True)
            images: List[str] = []
            for img in img_tags:
                src = img.get("src", "") or img.get("data-src", "")
                if src and ("olx" in src or "img" in src.lower()):
                    if src not in images and len(images) < 10:
                        images.append(src)
            result["images_urls"] = images

            # Vendedor
            seller_selectors = [
                "[data-testid='seller-name']",
                "[class*='seller']",
                "[class*='Seller']",
            ]
            for selector in seller_selectors:
                el = soup.select_one(selector)
                if el:
                    result["seller_info"]["name"] = el.get_text(strip=True)
                    break

            # Localização
            location_el = (
                soup.select_one("[data-testid='ad-location']")
                or soup.select_one("[class*='location']")
            )
            if location_el:
                result["seller_info"]["location"] = (
                    location_el.get_text(strip=True)
                )

            result["extraction_success"] = bool(result["title"])

        except Exception as e:
            errors.append(f"Erro ao parsear OLX: {str(e)}")
            logger.error("Erro no parser OLX: %s", e)

        result["extraction_errors"] = errors
        return result

    def _parse_mercadolivre(self, html: str, url: str) -> Dict[str, Any]:
        """Extrai dados de anúncio do Mercado Livre."""
        soup = BeautifulSoup(html, "html.parser")
        errors: List[str] = []
        result = self._empty_ad_data("mercadolivre", url)

        try:
            # Título
            title_selectors = [
                "h1.ui-pdp-title",
                "h1[class*='title']",
                ".item-title__primary",
                "h1",
            ]
            for selector in title_selectors:
                el = soup.select_one(selector)
                if el and el.get_text(strip=True):
                    result["title"] = el.get_text(strip=True)
                    break

            # Preço
            price_selectors = [
                ".andes-money-amount__fraction",
                "[class*='price-tag-fraction']",
                ".price-tag-amount",
                "[class*='price']",
            ]
            for selector in price_selectors:
                el = soup.select_one(selector)
                if el:
                    price_text = el.get_text(strip=True)
                    price_clean = re.sub(r"[^\d]", "", price_text)
                    try:
                        result["price"] = float(price_clean)
                        break
                    except ValueError:
                        pass

            # Descrição
            desc_selectors = [
                ".ui-pdp-description__content",
                "[class*='description']",
                ".item-description",
            ]
            for selector in desc_selectors:
                el = soup.select_one(selector)
                if el and el.get_text(strip=True):
                    result["description"] = el.get_text(strip=True)[:2000]
                    break

            # Imagens
            img_tags = soup.find_all("img", src=True)
            images: List[str] = []
            for img in img_tags:
                src = img.get("src", "") or img.get("data-src", "")
                if src and (
                    "mlstatic" in src or "mercadolivre" in src
                ):
                    if src not in images and len(images) < 10:
                        images.append(src)
            result["images_urls"] = images

            # Vendedor
            seller_selectors = [
                ".ui-pdp-seller__header__title",
                "[class*='seller']",
                ".seller-info",
            ]
            for selector in seller_selectors:
                el = soup.select_one(selector)
                if el:
                    result["seller_info"]["name"] = el.get_text(strip=True)
                    break

            # Reputação
            rep_el = (
                soup.select_one("[class*='reputation']")
                or soup.select_one("[class*='thermometer']")
            )
            if rep_el:
                result["seller_info"]["reputation"] = (
                    rep_el.get_text(strip=True)
                )

            result["extraction_success"] = bool(result["title"])

        except Exception as e:
            errors.append(f"Erro ao parsear Mercado Livre: {str(e)}")
            logger.error("Erro no parser ML: %s", e)

        result["extraction_errors"] = errors
        return result

    def _parse_facebook(self, url: str) -> Dict[str, Any]:
        """Retorna erro amigável para Facebook Marketplace."""
        result = self._empty_ad_data("facebook", url)
        result["extraction_success"] = False
        result["extraction_errors"] = [
            config.SUPPORTED_PLATFORMS["facebook"]["error_msg"],
            "Solução: Copie e cole os dados manualmente no formulário.",
        ]
        logger.warning(
            "Tentativa de scraping do Facebook Marketplace bloqueada"
        )
        return result

    # ----------------------------------------------------------
    # SCRAPING PRINCIPAL
    # ----------------------------------------------------------

    def scrape(self, url: str) -> Dict[str, Any]:
        """
        Extrai dados de um anúncio a partir da URL.

        Args:
            url: URL do anúncio

        Returns:
            Dict com dados extraídos do anúncio
        """
        logger.info("Iniciando scraping: %s", url[:80])

        platform = self._detect_platform(url)

        if platform is None:
            return {
                **self._empty_ad_data("desconhecido", url),
                "extraction_errors": [
                    "URL não reconhecida. "
                    "Plataformas suportadas: OLX, Mercado Livre."
                ],
            }

        platform_data = config.SUPPORTED_PLATFORMS[platform]

        if not platform_data.get("supported", False):
            return self._parse_facebook(url)

        fetch_result = self._fetch_url(url)

        if not fetch_result["success"]:
            result = self._empty_ad_data(platform, url)
            result["extraction_errors"] = [fetch_result["error"]]
            return result

        html = fetch_result["content"]

        if platform == "olx":
            result = self._parse_olx(html, url)
        elif platform == "mercadolivre":
            result = self._parse_mercadolivre(html, url)
        else:
            result = self._empty_ad_data(platform, url)
            result["extraction_errors"] = [
                "Parser não implementado para esta plataforma"
            ]

        logger.info(
            "Scraping concluído | plataforma: %s | sucesso: %s | título: '%s'",
            platform,
            result["extraction_success"],
            (result.get("title") or "")[:40],
        )

        return result

    def scrape_multiple(self, urls: List[str]) -> List[Dict[str, Any]]:
        """Extrai dados de múltiplos anúncios."""
        results = []
        for url in urls:
            result = self.scrape(url)
            results.append(result)
            time.sleep(random.uniform(1, 3))
        return results