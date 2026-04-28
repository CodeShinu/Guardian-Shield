"""
Guardian Shield — Módulo OCR
Análise de imagens de anúncios para detecção de fraudes visuais
 
Detecta:
- Screenshots de outros anúncios
- Marcas d'água de plataformas concorrentes
- Inconsistências de preço entre imagem e anúncio
- Imagens com baixa qualidade ou editadas
- Texto suspeito extraído das imagens
"""
 
import io
import re
import logging
from typing import Dict, Any, List, Optional, Tuple
 
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance
 
import config
 
logger = logging.getLogger(__name__)
 
# Tenta importar pytesseract (OCR)
try:
    import pytesseract
    TESSERACT_AVAILABLE = True
    logger.info("Tesseract OCR disponível")
except ImportError:
    TESSERACT_AVAILABLE = False
    logger.warning("pytesseract não instalado. OCR de texto desabilitado.")
 
# Tenta importar OpenCV
try:
    import cv2
    CV2_AVAILABLE = True
    logger.info("OpenCV disponível")
except ImportError:
    CV2_AVAILABLE = False
    logger.warning("OpenCV não instalado. Análise avançada de imagem desabilitada.")
 
 
class OCRAnalyzer:
    """
    Analisa imagens de anúncios para detectar indicadores de fraude.
 
    Funciona mesmo sem Tesseract/OpenCV instalados,
    usando análise básica via Pillow como fallback.
    """
 
    def __init__(self):
        self.tesseract_available = TESSERACT_AVAILABLE
        self.cv2_available = CV2_AVAILABLE
 
        # Padrões suspeitos de texto em imagens
        self.suspicious_text_patterns = [
            re.compile(p, re.IGNORECASE)
            for p in config.OCR_SUSPICIOUS_PATTERNS
        ]
 
        # Palavras de marca d'água
        self.watermark_keywords = config.WATERMARK_KEYWORDS
 
        logger.info(
            "OCRAnalyzer inicializado | Tesseract: %s | OpenCV: %s",
            "✅" if self.tesseract_available else "❌",
            "✅" if self.cv2_available else "❌",
        )
 
    # ----------------------------------------------------------
    # CARREGAMENTO DE IMAGEM
    # ----------------------------------------------------------
 
    def _load_image(self, image_input: bytes) -> Optional[Image.Image]:
        """
        Carrega imagem a partir de bytes.
        Retorna objeto PIL Image ou None em caso de erro.
        """
        try:
            img = Image.open(io.BytesIO(image_input))
            # Converte para RGB se necessário (ex: PNG com alpha)
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            return img
        except Exception as e:
            logger.warning("Erro ao carregar imagem: %s", e)
            return None
 
    def _pil_to_cv2(self, pil_img: Image.Image) -> Optional[np.ndarray]:
        """Converte PIL Image para array OpenCV (BGR)."""
        if not self.cv2_available:
            return None
        try:
            img_array = np.array(pil_img.convert("RGB"))
            return cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
        except Exception as e:
            logger.warning("Erro ao converter para OpenCV: %s", e)
            return None
 
    # ----------------------------------------------------------
    # EXTRAÇÃO DE TEXTO (OCR)
    # ----------------------------------------------------------
 
    def _extract_text(self, pil_img: Image.Image) -> str:
        """
        Extrai texto da imagem usando Tesseract.
        Retorna string vazia se Tesseract não estiver disponível.
        """
        if not self.tesseract_available:
            return ""
 
        try:
            # Pré-processa para melhorar OCR
            processed = self._preprocess_for_ocr(pil_img)
 
            text = pytesseract.image_to_string(
                processed,
                lang=config.TESSERACT_LANG,
                config=config.TESSERACT_CONFIG,
            )
            return text.strip()
 
        except Exception as e:
            logger.warning("Erro no OCR: %s", e)
            return ""
 
    def _preprocess_for_ocr(self, img: Image.Image) -> Image.Image:
        """
        Pré-processa imagem para melhorar qualidade do OCR.
        - Escala para tamanho adequado
        - Aumenta contraste
        - Converte para escala de cinza
        """
        try:
            # Redimensiona se muito pequena
            w, h = img.size
            if w < 300 or h < 300:
                scale = max(300 / w, 300 / h)
                new_w = int(w * scale)
                new_h = int(h * scale)
                img = img.resize((new_w, new_h), Image.LANCZOS)
 
            # Converte para escala de cinza
            gray = img.convert("L")
 
            # Aumenta contraste
            enhancer = ImageEnhance.Contrast(gray)
            enhanced = enhancer.enhance(2.0)
 
            # Aumenta nitidez
            sharpened = enhanced.filter(ImageFilter.SHARPEN)
 
            return sharpened
 
        except Exception:
            return img
 
    # ----------------------------------------------------------
    # DETECÇÃO DE SCREENSHOT
    # ----------------------------------------------------------
 
    def _detect_screenshot(
        self,
        pil_img: Image.Image,
        extracted_text: str,
    ) -> Dict[str, Any]:
        """
        Detecta se a imagem é um screenshot de outro anúncio/aplicativo.
 
        Indicadores:
        - Interface de app (barras de status, ícones)
        - Texto de UI de plataformas (OLX, Mercado Livre, etc.)
        - Proporção típica de tela (9:16, 16:9)
        - Bordas com cor uniforme (barra de status)
        """
        is_screenshot = False
        indicators: List[str] = []
        confidence = 0.0
 
        try:
            w, h = pil_img.size
 
            # Verifica proporção de tela mobile (9:16 ± 10%)
            ratio = w / h if h > 0 else 1
            mobile_ratio = 9 / 16
            if abs(ratio - mobile_ratio) < 0.1 or abs(ratio - (16 / 9)) < 0.1:
                indicators.append("Proporção de tela detectada")
                confidence += 0.2
 
            # Verifica barra de status (parte superior com cor uniforme)
            if h > 50:
                top_strip = pil_img.crop((0, 0, w, min(30, h // 10)))
                top_array = np.array(top_strip)
                if top_array.std() < 15:  # Muito uniforme = barra de status
                    indicators.append("Barra de status detectada")
                    confidence += 0.3
 
            # Verifica texto de UI de plataformas no OCR
            platform_ui_terms = [
                "whatsapp", "telegram", "messenger", "instagram",
                "olx", "mercadolivre", "mercado livre", "facebook",
                "anunciar", "mensagem", "ligar", "ver telefone",
                "comprar agora", "adicionar ao carrinho",
                "fazer oferta", "negociar",
            ]
            text_lower = extracted_text.lower()
            found_ui_terms = [
                term for term in platform_ui_terms
                if term in text_lower
            ]
            if found_ui_terms:
                indicators.append(
                    f"Termos de interface detectados: {', '.join(found_ui_terms[:3])}"
                )
                confidence += 0.3 * min(len(found_ui_terms), 3) / 3
 
            # Verifica via OpenCV: bordas e elementos de UI
            if self.cv2_available:
                cv_img = self._pil_to_cv2(pil_img)
                if cv_img is not None:
                    # Detecta linhas horizontais típicas de UI
                    gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
                    edges = cv2.Canny(gray, 50, 150)
                    lines = cv2.HoughLinesP(
                        edges, 1, np.pi / 180,
                        threshold=100,
                        minLineLength=w * 0.8,
                        maxLineGap=10,
                    )
                    if lines is not None and len(lines) > 3:
                        indicators.append("Múltiplas linhas horizontais de UI")
                        confidence += 0.2
 
            # Padrões suspeitos no texto
            for pattern in self.suspicious_text_patterns:
                if pattern.search(text_lower):
                    is_screenshot = True
                    indicators.append(f"Padrão suspeito no texto: {pattern.pattern}")
                    break
 
            # Threshold de confiança
            if confidence >= 0.5:
                is_screenshot = True
 
        except Exception as e:
            logger.warning("Erro na detecção de screenshot: %s", e)
 
        return {
            "is_screenshot": is_screenshot,
            "confidence": round(confidence, 2),
            "indicators": indicators,
        }
 
    # ----------------------------------------------------------
    # DETECÇÃO DE MARCAS D'ÁGUA
    # ----------------------------------------------------------
 
    def _detect_watermarks(
        self,
        pil_img: Image.Image,
        extracted_text: str,
    ) -> List[str]:
        """
        Detecta marcas d'água de plataformas na imagem.
        Verifica tanto via OCR quanto via análise de padrões visuais.
        """
        found_watermarks: List[str] = []
        text_lower = extracted_text.lower()
 
        # Verifica palavras-chave no texto extraído
        for keyword in self.watermark_keywords:
            if keyword.lower() in text_lower:
                if keyword not in found_watermarks:
                    found_watermarks.append(keyword)
 
        # Verifica cantos da imagem (onde marcas d'água costumam ficar)
        if self.cv2_available:
            try:
                cv_img = self._pil_to_cv2(pil_img)
                if cv_img is not None:
                    h, w = cv_img.shape[:2]
                    # Recorta os 4 cantos (15% de cada lado)
                    corner_size_h = max(int(h * 0.15), 30)
                    corner_size_w = max(int(w * 0.15), 30)
 
                    corners = [
                        cv_img[0:corner_size_h, 0:corner_size_w],                     # sup-esq
                        cv_img[0:corner_size_h, w-corner_size_w:w],                   # sup-dir
                        cv_img[h-corner_size_h:h, 0:corner_size_w],                   # inf-esq
                        cv_img[h-corner_size_h:h, w-corner_size_w:w],                 # inf-dir
                    ]
 
                    for i, corner in enumerate(corners):
                        if corner.size == 0:
                            continue
                        # Verifica variância (marca d'água = pouca variância sobre fundo)
                        if corner.std() < 20 and corner.mean() > 200:
                            # Faz OCR no canto
                            if self.tesseract_available:
                                corner_pil = Image.fromarray(
                                    cv2.cvtColor(corner, cv2.COLOR_BGR2RGB)
                                )
                                corner_text = pytesseract.image_to_string(
                                    corner_pil,
                                    lang="por+eng",
                                    config="--psm 6",
                                ).lower()
                                for keyword in self.watermark_keywords:
                                    if keyword.lower() in corner_text:
                                        if keyword not in found_watermarks:
                                            found_watermarks.append(keyword)
 
            except Exception as e:
                logger.warning("Erro na detecção de marcas d'água: %s", e)
 
        return found_watermarks
 
    # ----------------------------------------------------------
    # DETECÇÃO DE INCONSISTÊNCIAS DE PREÇO
    # ----------------------------------------------------------
 
    def _detect_price_inconsistencies(
        self,
        extracted_text: str,
        declared_price: float,
    ) -> List[str]:
        """
        Verifica se preços encontrados na imagem batem com o declarado no anúncio.
        """
        inconsistencies: List[str] = []
 
        if not extracted_text or declared_price <= 0:
            return inconsistencies
 
        # Padrões de preço no texto (R$ 1.500,00 ou R$1500)
        price_patterns = [
            r"R\$\s*[\d.,]+",
            r"[\d]{1,3}(?:\.[\d]{3})*(?:,[\d]{2})?(?=\s*reais|\s*R\$|\b)",
        ]
 
        found_prices: List[float] = []
 
        for pattern in price_patterns:
            matches = re.findall(pattern, extracted_text, re.IGNORECASE)
            for match in matches:
                # Normaliza para float
                clean = re.sub(r"[R$\s]", "", match)
                clean = clean.replace(".", "").replace(",", ".")
                try:
                    price = float(clean)
                    if price > 1:  # Ignora valores muito pequenos
                        found_prices.append(price)
                except ValueError:
                    continue
 
        # Compara com o preço declarado
        for img_price in found_prices:
            # Tolerância de 5%
            tolerance = declared_price * 0.05
            if abs(img_price - declared_price) > tolerance:
                pct_diff = abs(img_price - declared_price) / declared_price * 100
                inconsistencies.append(
                    f"Preço na imagem (R${img_price:,.2f}) difere "
                    f"{pct_diff:.0f}% do anúncio (R${declared_price:,.2f})"
                )
 
        return inconsistencies
 
    # ----------------------------------------------------------
    # ANÁLISE DE QUALIDADE DA IMAGEM
    # ----------------------------------------------------------
 
    def _analyze_image_quality(self, pil_img: Image.Image) -> Dict[str, Any]:
        """
        Analisa a qualidade e autenticidade da imagem.
 
        Verifica:
        - Resolução muito baixa (imagem roubada/comprimida)
        - Nível de compressão JPEG excessivo
        - Dimensões suspeitas (muito pequena)
        """
        w, h = pil_img.size
        total_pixels = w * h
        quality_flags: List[str] = []
        quality_score = 100  # Começa em 100, perde pontos
 
        # Verifica resolução mínima
        if total_pixels < 10_000:  # Menor que ~100x100
            quality_flags.append("Imagem muito pequena (possível ícone ou thumbnail)")
            quality_score -= 30
        elif total_pixels < 50_000:  # Menor que ~224x224
            quality_flags.append("Resolução baixa")
            quality_score -= 15
 
        # Verifica proporção muito incomum
        if w > 0 and h > 0:
            ratio = max(w, h) / min(w, h)
            if ratio > 10:
                quality_flags.append("Proporção de imagem muito incomum")
                quality_score -= 20
 
        # Verifica via análise estatística de pixels
        try:
            img_array = np.array(pil_img.convert("L"))
            std_dev = float(img_array.std())
 
            # Imagem com variação muito baixa = sólida / editada
            if std_dev < 5:
                quality_flags.append("Imagem com variação de cor muito baixa (possível imagem editada)")
                quality_score -= 25
 
            # Verifica se é completamente branca ou preta
            mean_val = float(img_array.mean())
            if mean_val > 250 or mean_val < 5:
                quality_flags.append("Imagem em branco ou totalmente escura")
                quality_score -= 40
 
        except Exception:
            pass
 
        return {
            "width": w,
            "height": h,
            "total_pixels": total_pixels,
            "quality_score": max(0, quality_score),
            "quality_flags": quality_flags,
            "is_low_quality": quality_score < 60,
        }
 
    # ----------------------------------------------------------
    # ANÁLISE DE UMA IMAGEM
    # ----------------------------------------------------------
 
    def _analyze_single_image(
        self,
        image_bytes: bytes,
        declared_price: float,
        image_index: int,
    ) -> Dict[str, Any]:
        """
        Executa análise completa em uma única imagem.
        """
        result: Dict[str, Any] = {
            "index": image_index,
            "text_extracted": "",
            "is_screenshot": False,
            "screenshot_confidence": 0.0,
            "watermarks": [],
            "price_inconsistencies": [],
            "quality": {},
            "error": None,
        }
 
        # Carrega imagem
        pil_img = self._load_image(image_bytes)
        if pil_img is None:
            result["error"] = f"Imagem {image_index + 1}: não foi possível carregar"
            return result
 
        try:
            # 1. Extrai texto via OCR
            extracted_text = self._extract_text(pil_img)
            result["text_extracted"] = extracted_text[:500]  # Limita tamanho
 
            # 2. Detecta screenshot
            screenshot_result = self._detect_screenshot(pil_img, extracted_text)
            result["is_screenshot"] = screenshot_result["is_screenshot"]
            result["screenshot_confidence"] = screenshot_result["confidence"]
            result["screenshot_indicators"] = screenshot_result["indicators"]
 
            # 3. Detecta marcas d'água
            result["watermarks"] = self._detect_watermarks(pil_img, extracted_text)
 
            # 4. Verifica inconsistências de preço
            result["price_inconsistencies"] = self._detect_price_inconsistencies(
                extracted_text, declared_price
            )
 
            # 5. Analisa qualidade
            result["quality"] = self._analyze_image_quality(pil_img)
 
        except Exception as e:
            logger.error("Erro na análise da imagem %d: %s", image_index, e)
            result["error"] = str(e)
 
        return result
 
    # ----------------------------------------------------------
    # CÁLCULO DE SCORE OCR
    # ----------------------------------------------------------
 
    def _calculate_ocr_score(
        self,
        image_results: List[Dict[str, Any]],
    ) -> int:
        """
        Calcula score OCR (0-20) baseado nos resultados das imagens.
        Score ALTO = SUSPEITO.
        """
        if not image_results:
            return 0
 
        score = 0
        max_score = config.OCR_MAX_SCORE  # 20
 
        # Verifica cada imagem
        any_screenshot = any(r.get("is_screenshot") for r in image_results)
        all_watermarks = []
        all_inconsistencies = []
        low_quality_count = 0
 
        for r in image_results:
            all_watermarks.extend(r.get("watermarks", []))
            all_inconsistencies.extend(r.get("price_inconsistencies", []))
            quality = r.get("quality", {})
            if quality.get("is_low_quality"):
                low_quality_count += 1
 
        # Screenshot detectado: até 8 pontos
        if any_screenshot:
            screenshot_scores = [
                r.get("screenshot_confidence", 0)
                for r in image_results
                if r.get("is_screenshot")
            ]
            max_conf = max(screenshot_scores) if screenshot_scores else 0
            score += int(max_conf * 8)
 
        # Marcas d'água: até 6 pontos
        unique_watermarks = list(set(all_watermarks))
        if unique_watermarks:
            score += min(6, len(unique_watermarks) * 3)
 
        # Inconsistências de preço: até 4 pontos
        if all_inconsistencies:
            score += min(4, len(all_inconsistencies) * 2)
 
        # Imagens de baixa qualidade: até 2 pontos
        if low_quality_count > 0:
            pct = low_quality_count / len(image_results)
            score += int(pct * 2)
 
        return min(score, max_score)
 
    # ----------------------------------------------------------
    # ANÁLISE PRINCIPAL
    # ----------------------------------------------------------
 
    def analyze(
        self,
        image_inputs: List[bytes],
        declared_price: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Executa análise OCR completa em lista de imagens.
 
        Args:
            image_inputs: Lista de bytes das imagens
            declared_price: Preço declarado no anúncio (para verificação)
 
        Returns:
            Dict com resultados completos da análise OCR
        """
        if not image_inputs:
            return self._empty_result("Nenhuma imagem fornecida")
 
        logger.info(
            "Iniciando análise OCR | %d imagem(ns) | preço declarado: R$%.2f",
            len(image_inputs), declared_price or 0
        )
 
        # Analisa cada imagem
        image_results: List[Dict[str, Any]] = []
        for i, img_bytes in enumerate(image_inputs):
            logger.debug("Analisando imagem %d/%d", i + 1, len(image_inputs))
            result = self._analyze_single_image(img_bytes, declared_price, i)
            image_results.append(result)
 
        # Consolida resultados
        all_texts = [
            r["text_extracted"]
            for r in image_results
            if r.get("text_extracted")
        ]
        all_watermarks = list(set(
            wm
            for r in image_results
            for wm in r.get("watermarks", [])
        ))
        all_inconsistencies = [
            inc
            for r in image_results
            for inc in r.get("price_inconsistencies", [])
        ]
        any_screenshot = any(r.get("is_screenshot") for r in image_results)
 
        # Calcula score
        ocr_score = self._calculate_ocr_score(image_results)
 
        result = {
            "images_analyzed": len(image_inputs),
            "ocr_score": ocr_score,
            "ocr_score_max": config.OCR_MAX_SCORE,
            "texts_extracted": all_texts,
            "is_screenshot": any_screenshot,
            "watermarks_found": all_watermarks,
            "inconsistencies": all_inconsistencies,
            "image_details": image_results,
            "tesseract_available": self.tesseract_available,
            "cv2_available": self.cv2_available,
            "errors": [
                r["error"]
                for r in image_results
                if r.get("error")
            ],
        }
 
        if not self.tesseract_available:
            result["note"] = (
                "Tesseract não instalado. Análise OCR limitada à detecção visual. "
                "Instale com: sudo apt-get install tesseract-ocr tesseract-ocr-por"
            )
 
        logger.info(
            "OCR concluído | score: %d/%d | screenshots: %s | "
            "watermarks: %d | inconsistências: %d",
            ocr_score,
            config.OCR_MAX_SCORE,
            "SIM" if any_screenshot else "NÃO",
            len(all_watermarks),
            len(all_inconsistencies),
        )
 
        return result
 
    def _empty_result(self, note: str = "") -> Dict[str, Any]:
        """Retorna resultado vazio padronizado."""
        return {
            "images_analyzed": 0,
            "ocr_score": 0,
            "ocr_score_max": config.OCR_MAX_SCORE,
            "texts_extracted": [],
            "is_screenshot": False,
            "watermarks_found": [],
            "inconsistencies": [],
            "image_details": [],
            "tesseract_available": self.tesseract_available,
            "cv2_available": self.cv2_available,
            "errors": [],
            "note": note,
        }