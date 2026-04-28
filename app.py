"""
Guardian Shield — Aplicação Principal Flask
Interface web para análise de fraudes em marketplaces
"""

import logging
import traceback
from datetime import datetime
from typing import Dict, Any, Optional, List

from flask import (
    Flask, render_template, request, jsonify,
    send_file, flash, redirect, url_for,
)
from werkzeug.utils import secure_filename  # noqa: F401

import config

# ============================================================
# LOGGING
# ============================================================
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format=config.LOG_FORMAT,
    datefmt=config.LOG_DATE_FORMAT,
)
logger = logging.getLogger(__name__)

# ============================================================
# FLASK
# ============================================================
app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH

# ============================================================
# LAZY LOADING DE MÓDULOS
# ============================================================
_modules: Dict[str, Any] = {}


def get_module(name: str) -> Optional[Any]:
    """Carrega módulo sob demanda."""
    if name not in _modules:
        logger.info("Carregando módulo: %s", name)
        try:
            if name == "nlp":
                from modules.nlp_analyzer import NLPAnalyzer
                _modules[name] = NLPAnalyzer()

            elif name == "claude":
                from modules.claude_analyzer import ClaudeAnalyzer
                _modules[name] = ClaudeAnalyzer()

            elif name == "ocr":
                from modules.ocr_analyzer import OCRAnalyzer
                _modules[name] = OCRAnalyzer()

            elif name == "ml":
                from modules.ml_classifier import MLClassifier
                _modules[name] = MLClassifier()

            elif name == "trust":
                from modules.trust_checker import TrustChecker
                _modules[name] = TrustChecker()

            elif name == "scraper":
                from modules.scraper import MarketplaceScraper
                _modules[name] = MarketplaceScraper()

            elif name == "report":
                from modules.report_generator import ReportGenerator
                _modules[name] = ReportGenerator()

        except Exception as e:
            logger.error("Erro ao carregar módulo %s: %s", name, e)
            return None

    return _modules.get(name)

# ============================================================
# UTILITÁRIOS
# ============================================================

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "bmp"}


def allowed_file(filename: str) -> bool:
    """Verifica se extensão do arquivo é permitida."""
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def parse_price(price_str: str) -> float:
    """Converte string de preço para float."""
    if not price_str:
        return 0.0
    try:
        clean = (
            price_str
            .replace("R$", "")
            .replace(".", "")
            .replace(",", ".")
            .strip()
        )
        return float(clean)
    except (ValueError, AttributeError):
        return 0.0


def build_ad_data(
    form_data: Dict[str, Any],
    scraped_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Constrói dicionário padronizado de dados do anúncio
    a partir do formulário ou dados raspados.
    """
    if scraped_data and scraped_data.get("extraction_success"):
        return {
            "title": scraped_data.get("title", ""),
            "description": scraped_data.get("description", ""),
            "price": scraped_data.get("price", 0.0),
            "source": scraped_data.get("source", "scraper"),
            "url": scraped_data.get("url", ""),
            "seller_phone": (
                scraped_data.get("seller_info", {}).get("phone", "")
            ),
            "seller_email": form_data.get("seller_email", ""),
            "account_age_days": int(
                form_data.get("account_age_days", 365) or 365
            ),
            "image_count": len(scraped_data.get("images_urls", [])),
            "images_urls": scraped_data.get("images_urls", []),
        }

    return {
        "title": form_data.get("title", ""),
        "description": form_data.get("description", ""),
        "price": parse_price(str(form_data.get("price", "0"))),
        "source": "manual",
        "url": form_data.get("url", ""),
        "seller_phone": form_data.get("seller_phone", ""),
        "seller_email": form_data.get("seller_email", ""),
        "account_age_days": int(
            form_data.get("account_age_days", 365) or 365
        ),
        "image_count": 0,
        "images_urls": [],
    }


def run_full_analysis(
    ad_data: Dict[str, Any],
    image_files: Optional[List[bytes]] = None,
) -> Dict[str, Any]:
    """
    Executa pipeline completo de análise de fraude.
    ✅ BUG CORRIGIDO: Claude AI agora é executado antes do return.
    """
    results: Dict[str, Any] = {}
    errors: List[str] = []

    # ---- 1. NLP ----
    try:
        nlp = get_module("nlp")
        if nlp:
            results["nlp"] = nlp.analyze(
                title=ad_data.get("title", ""),
                description=ad_data.get("description", ""),
                price=ad_data.get("price", 0.0),
            )
            logger.info(
                "NLP concluído | score: %d",
                results["nlp"].get("nlp_score", 0),
            )
        else:
            results["nlp"] = {
                "nlp_score": 0,
                "error": "Módulo NLP indisponível",
            }
    except Exception as e:
        logger.error("Erro no NLP: %s", e)
        results["nlp"] = {"nlp_score": 0, "error": str(e)}
        errors.append(f"NLP: {e}")

    # ---- 2. OCR ----
    try:
        ocr = get_module("ocr")
        if ocr and image_files:
            results["ocr"] = ocr.analyze(
                image_inputs=image_files,
                declared_price=ad_data.get("price", 0.0),
            )
            logger.info(
                "OCR concluído | score: %d",
                results["ocr"].get("ocr_score", 0),
            )
        else:
            results["ocr"] = {
                "ocr_score": 0,
                "texts_extracted": [],
                "inconsistencies": [],
                "watermarks_found": [],
                "is_screenshot": False,
                "images_analyzed": 0,
                "note": "Nenhuma imagem fornecida para análise OCR",
            }
    except Exception as e:
        logger.error("Erro no OCR: %s", e)
        results["ocr"] = {"ocr_score": 0, "error": str(e)}
        errors.append(f"OCR: {e}")

    # ---- 3. ML ----
    try:
        ml = get_module("ml")
        if ml:
            ml_input: Dict[str, Any] = {
                **ad_data,
                "nlp_score": results.get("nlp", {}).get("nlp_score", 0),
                "urgency_detected": results.get("nlp", {}).get(
                    "urgency_detected", False
                ),
                "off_platform_payment": results.get("nlp", {}).get(
                    "off_platform_payment", False
                ),
                "has_phone": bool(ad_data.get("seller_phone")),
                "avg_market_price": (ad_data.get("price", 0) or 0) * 1.5,
                "duplicate_count": 0,
                "response_time_hours": 24,
            }
            results["ml"] = ml.predict(ml_input)
            logger.info(
                "ML concluído | score: %d | prob: %.4f",
                results["ml"].get("ml_score", 0),
                results["ml"].get("fraud_probability", 0),
            )
        else:
            results["ml"] = {
                "ml_score": 0,
                "error": "Módulo ML indisponível",
            }
    except Exception as e:
        logger.error("Erro no ML: %s", e)
        results["ml"] = {"ml_score": 0, "error": str(e)}
        errors.append(f"ML: {e}")

    # ---- 4. Trust ----
    try:
        trust = get_module("trust")
        if trust:
            results["trust"] = trust.analyze(
                phone=ad_data.get("seller_phone", ""),
                email=ad_data.get("seller_email", ""),
            )
            logger.info(
                "Trust concluído | score: %d",
                results["trust"].get("trust_score", 0),
            )
        else:
            results["trust"] = {
                "trust_score": 0,
                "error": "Módulo Trust indisponível",
            }
    except Exception as e:
        logger.error("Erro no Trust: %s", e)
        results["trust"] = {"trust_score": 0, "error": str(e)}
        errors.append(f"Trust: {e}")

    # ---- 5. Claude AI ----
    # ✅ BUG CORRIGIDO: estava após o return, nunca era executado
    try:
        claude = get_module("claude")
        if claude and claude.available:
            results["claude"] = claude.analyze(
                title=ad_data.get("title", ""),
                description=ad_data.get("description", ""),
                price=ad_data.get("price", 0.0),
                seller_phone=ad_data.get("seller_phone", ""),
                seller_email=ad_data.get("seller_email", ""),
            )
            logger.info(
                "Claude concluído | score: %d",
                results["claude"].get("claude_score", 0),
            )
        else:
            results["claude"] = {
                "available": False,
                "error": "Claude não configurado",
                "analysis": "",
                "claude_score": 0,
                "red_flags": [],
            }
    except Exception as e:
        logger.error("Erro no Claude: %s", e)
        results["claude"] = {
            "available": False,
            "error": str(e),
            "claude_score": 0,
            "red_flags": [],
        }

    results["pipeline_errors"] = errors
    return results


# ============================================================
# ROTAS
# ============================================================

@app.route("/")
def index():
    """Página principal."""
    return render_template("index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    """Endpoint principal de análise."""
    try:
        form_data = request.form.to_dict()
        url = form_data.get("url", "").strip()

        scraped_data: Optional[Dict[str, Any]] = None
        scrape_errors: List[str] = []

        # Scraping
        if url:
            logger.info("URL fornecida, iniciando scraping: %s", url[:60])
            scraper = get_module("scraper")
            if scraper:
                scraped_data = scraper.scrape(url)
                if not scraped_data.get("extraction_success"):
                    scrape_errors = scraped_data.get(
                        "extraction_errors", []
                    )
                    flash(
                        f"⚠️ Scraping parcial: "
                        f"{'; '.join(scrape_errors[:2])}. "
                        "Use os dados manuais abaixo.",
                        "warning",
                    )

        # Dados do anúncio
        ad_data = build_ad_data(form_data, scraped_data)

        if not ad_data.get("title") and not ad_data.get("description"):
            flash(
                "❌ Informe pelo menos o título ou descrição do anúncio.",
                "error",
            )
            return redirect(url_for("index"))

        # Imagens
        image_files: List[bytes] = []
        uploaded_files = request.files.getlist("images")

        for file in uploaded_files:
            if file and file.filename and allowed_file(file.filename):
                try:
                    image_bytes = file.read()
                    if image_bytes:
                        image_files.append(image_bytes)
                except Exception as e:
                    logger.warning(
                        "Erro ao ler imagem %s: %s", file.filename, e
                    )

        logger.info(
            "Iniciando análise | título: '%s' | imagens: %d",
            (ad_data.get("title") or "")[:40],
            len(image_files),
        )

        # Pipeline
        analysis_results = run_full_analysis(ad_data, image_files)

        # Relatório
        from modules.report_generator import ReportGenerator
        rg = ReportGenerator()

        report_gen = get_module("report")
        if report_gen:
            report_data = report_gen.generate(analysis_results, ad_data)
        else:
            report_data = {
                "final_score": rg.calculate_final_score(analysis_results),
                "red_flags": rg.extract_red_flags(analysis_results),
                "report_id": datetime.now().strftime("%Y%m%d_%H%M%S"),
                "json_file": None,
                "pdf_file": None,
            }

        context: Dict[str, Any] = {
            "ad_data": ad_data,
            "analysis": analysis_results,
            "report": report_data,
            "final_score": report_data.get("final_score", {}),
            "red_flags": report_data.get("red_flags", []),
            "report_id": report_data.get("report_id", ""),
            "json_file": report_data.get("json_file"),
            "pdf_file": report_data.get("pdf_file"),
            "scrape_errors": scrape_errors,
            "images_analyzed": len(image_files),
            "risk_levels": config.RISK_LEVELS,
            "score_weights": config.SCORE_WEIGHTS,
        }

        logger.info(
            "Análise concluída | score: %d | nível: %s | flags: %d",
            report_data.get("final_score", {}).get("total_score", 0),
            report_data.get("final_score", {}).get("risk_level", "N/A"),
            len(report_data.get("red_flags", [])),
        )

        return render_template("result.html", **context)

    except Exception as e:
        logger.error(
            "Erro crítico na análise: %s\n%s", e, traceback.format_exc()
        )
        flash(f"❌ Erro interno: {str(e)}", "error")
        return redirect(url_for("index"))


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    """API REST para análise programática."""
    try:
        data = request.get_json(force=True)
        if not data:
            return jsonify({"error": "JSON inválido ou vazio"}), 400

        ad_data: Dict[str, Any] = {
            "title": data.get("title", ""),
            "description": data.get("description", ""),
            "price": float(data.get("price", 0) or 0),
            "source": "api",
            "url": data.get("url", ""),
            "seller_phone": data.get("seller_phone", ""),
            "seller_email": data.get("seller_email", ""),
            "account_age_days": int(
                data.get("account_age_days", 365) or 365
            ),
            "image_count": int(data.get("image_count", 0) or 0),
            "has_phone": bool(data.get("seller_phone")),
            "duplicate_count": int(data.get("duplicate_count", 0) or 0),
            "response_time_hours": float(
                data.get("response_time_hours", 24) or 24
            ),
        }

        if not ad_data["title"] and not ad_data["description"]:
            return jsonify(
                {"error": "Título ou descrição obrigatório"}
            ), 400

        analysis_results = run_full_analysis(ad_data)

        from modules.report_generator import ReportGenerator
        rg = ReportGenerator()

        report_gen = get_module("report")
        if report_gen:
            report_data = report_gen.generate(analysis_results, ad_data)
        else:
            report_data = {
                "final_score": rg.calculate_final_score(analysis_results),
                "red_flags": rg.extract_red_flags(analysis_results),
                "report_id": None,
            }

        return jsonify({
            "success": True,
            "report_id": report_data.get("report_id"),
            "final_score": report_data.get("final_score"),
            "red_flags": report_data.get("red_flags"),
            "analysis": {
                "nlp_score": analysis_results.get(
                    "nlp", {}
                ).get("nlp_score", 0),
                "ocr_score": analysis_results.get(
                    "ocr", {}
                ).get("ocr_score", 0),
                "ml_score": analysis_results.get(
                    "ml", {}
                ).get("ml_score", 0),
                "trust_score": analysis_results.get(
                    "trust", {}
                ).get("trust_score", 0),
                "fraud_probability": analysis_results.get(
                    "ml", {}
                ).get("fraud_probability", 0),
            },
        }), 200

    except Exception as e:
        logger.error("Erro na API: %s", e)
        return jsonify({"error": str(e)}), 500


@app.route("/download/json/<report_id>")
def download_json(report_id: str):
    """Download do relatório JSON."""
    json_path = config.REPORT_DIR / f"report_{report_id}.json"
    if json_path.exists():
        return send_file(
            str(json_path),
            as_attachment=True,
            download_name=f"guardian_shield_{report_id}.json",
            mimetype="application/json",
        )
    flash("❌ Relatório JSON não encontrado.", "error")
    return redirect(url_for("index"))


@app.route("/download/pdf/<report_id>")
def download_pdf(report_id: str):
    """Download do relatório PDF."""
    pdf_path = config.REPORT_DIR / f"report_{report_id}.pdf"
    if pdf_path.exists():
        return send_file(
            str(pdf_path),
            as_attachment=True,
            download_name=f"guardian_shield_{report_id}.pdf",
            mimetype="application/pdf",
        )
    flash("❌ Relatório PDF não encontrado.", "error")
    return redirect(url_for("index"))


@app.route("/api/model/info")
def model_info():
    """Informações sobre o modelo ML."""
    ml = get_module("ml")
    if ml:
        return jsonify(ml.get_model_info())
    return jsonify({"error": "Módulo ML indisponível"}), 503


@app.route("/api/model/retrain", methods=["POST"])
def retrain_model():
    """Força re-treinamento do modelo ML."""
    try:
        ml = get_module("ml")
        if ml:
            if config.ML_MODEL_FILE.exists():
                config.ML_MODEL_FILE.unlink()
            metrics = ml.train()
            return jsonify({"success": True, "metrics": metrics})
        return jsonify({"error": "Módulo ML indisponível"}), 503
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/health")
def health():
    """Health check."""
    return jsonify({
        "status": "ok",
        "system": "Guardian Shield v1.0",
        "timestamp": datetime.now().isoformat(),
        "modules": {
            name: (_modules.get(name) is not None)
            for name in [
                "nlp", "ocr", "ml", "trust", "scraper", "report"
            ]
        },
    })


@app.errorhandler(404)
def not_found(e):
    """Handler 404."""
    return render_template(
        "base.html", error="Página não encontrada (404)"
    ), 404


@app.errorhandler(413)
def too_large(e):
    """Handler 413."""
    flash("❌ Arquivo muito grande. Máximo: 16MB.", "error")
    return redirect(url_for("index"))


@app.errorhandler(500)
def server_error(e):
    """Handler 500."""
    logger.error("Erro 500: %s", e)
    return render_template(
        "base.html", error="Erro interno do servidor (500)"
    ), 500


# ============================================================
# INICIALIZAÇÃO
# ============================================================

def initialize_system() -> None:
    """Inicializa todos os módulos e verifica dependências."""
    logger.info("=" * 60)
    logger.info("🛡️  Guardian Shield v1.0 — Iniciando...")
    logger.info("=" * 60)

    # Gera base de spam se não existir
    if not config.SPAM_DATABASE_FILE.exists():
        logger.info("Gerando base de dados de spam...")
        try:
            from data.generate_spam_db import generate_spam_database
            generate_spam_database()
        except Exception as e:
            logger.warning(
                "Não foi possível gerar base de spam: %s", e
            )

    # Pré-carrega módulos críticos
    for module_name in ["nlp", "ml", "trust", "report"]:
        mod = get_module(module_name)
        status = "✅" if mod else "❌"
        logger.info("%s Módulo %s", status, module_name.upper())

    logger.info("=" * 60)
    logger.info(
        "🌐 Servidor: http://%s:%d",
        config.FLASK_HOST,
        config.FLASK_PORT,
    )
    logger.info("=" * 60)


if __name__ == "__main__":
    initialize_system()
    app.run(
        host=config.FLASK_HOST,
        port=config.FLASK_PORT,
        debug=config.FLASK_DEBUG,
    )