"""
Guardian Shield — Módulo Report Generator
Geração de relatórios em JSON e PDF
"""

import json
import logging
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

import config

logger = logging.getLogger(__name__)

# Tenta importar ReportLab para PDF
try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table,
        TableStyle, HRFlowable, KeepTogether,
    )
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False
    logger.warning("ReportLab não disponível. Geração de PDF desabilitada.")


class ReportGenerator:
    """
    Gera relatórios completos de análise de fraude em JSON e PDF.
    """

    def __init__(self):
        config.REPORT_DIR.mkdir(parents=True, exist_ok=True)
        self.pdf_available = REPORTLAB_AVAILABLE
        logger.info(
            "ReportGenerator inicializado | PDF: %s",
            "disponível" if self.pdf_available else "indisponível"
        )

    # ----------------------------------------------------------
    # SCORE FINAL E CLASSIFICAÇÃO
    # ----------------------------------------------------------

    def calculate_final_score(self, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calcula score final ponderado e determina nível de risco.
        """
        nlp_score = int(analysis_results.get("nlp", {}).get("nlp_score", 0))
        ocr_score = int(analysis_results.get("ocr", {}).get("ocr_score", 0))
        ml_score = int(analysis_results.get("ml", {}).get("ml_score", 0))
        trust_score = int(analysis_results.get("trust", {}).get("trust_score", 0))

        # Garante limites
        nlp_score = min(nlp_score, config.SCORE_WEIGHTS["nlp"])
        ocr_score = min(ocr_score, config.SCORE_WEIGHTS["ocr"])
        ml_score = min(ml_score, config.SCORE_WEIGHTS["ml"])
        trust_score = min(trust_score, config.SCORE_WEIGHTS["trust"])

        total_score = nlp_score + ocr_score + ml_score + trust_score

        # Determina nível de risco
        risk_level = "BAIXO"
        for level, data in config.RISK_LEVELS.items():
            if data["min"] <= total_score <= data["max"]:
                risk_level = level
                break

        risk_data = config.RISK_LEVELS[risk_level]

        return {
            "total_score": total_score,
            "max_score": config.SCORE_TOTAL_MAX,
            "score_percentage": round((total_score / config.SCORE_TOTAL_MAX) * 100, 1),
            "risk_level": risk_level,
            "risk_color": risk_data["color"],
            "recommended_action": risk_data["action"],
            "breakdown": {
                "nlp": {"score": nlp_score, "max": config.SCORE_WEIGHTS["nlp"]},
                "ocr": {"score": ocr_score, "max": config.SCORE_WEIGHTS["ocr"]},
                "ml": {"score": ml_score, "max": config.SCORE_WEIGHTS["ml"]},
                "trust": {"score": trust_score, "max": config.SCORE_WEIGHTS["trust"]},
            },
        }

    def extract_red_flags(self, analysis_results: Dict[str, Any]) -> List[str]:
        """
        Extrai lista de bandeiras vermelhas dos resultados de análise.
        """
        from typing import List
        flags = []

        nlp = analysis_results.get("nlp", {})
        ocr = analysis_results.get("ocr", {})
        ml = analysis_results.get("ml", {})
        trust = analysis_results.get("trust", {})

        # Flags NLP
        if nlp.get("urgency_detected"):
            matches = nlp.get("urgency_matches", [])
            flags.append(f"🚨 Urgência artificial detectada: {', '.join(matches[:3])}")

        if nlp.get("off_platform_payment"):
            matches = nlp.get("off_platform_matches", [])
            flags.append(f"💸 Pagamento fora da plataforma: {', '.join(matches[:3])}")

        if nlp.get("price_suspicious"):
            flags.append(f"💰 {nlp.get('price_reason', 'Preço suspeito')}")

        kw_count = len(nlp.get("keywords_found", []))
        if kw_count > 0:
            flags.append(f"⚠️ {kw_count} palavra(s) de risco encontrada(s)")

        # Flags OCR
        if ocr.get("is_screenshot"):
            flags.append("📸 Imagem é um screenshot (possível fraude de foto)")

        if ocr.get("watermarks_found"):
            wm = ocr["watermarks_found"]
            flags.append(f"🔍 Marca d'água detectada: {', '.join(wm[:3])}")

        if ocr.get("inconsistencies"):
            flags.append(f"❌ {len(ocr['inconsistencies'])} inconsistência(s) de preço na imagem")

        # Flags ML
        fraud_prob = ml.get("fraud_probability", 0)
        if fraud_prob > 0.7:
            flags.append(f"🤖 ML: Alta probabilidade de fraude ({fraud_prob:.1%})")
        elif fraud_prob > 0.5:
            flags.append(f"🤖 ML: Probabilidade moderada de fraude ({fraud_prob:.1%})")

        # Flags Trust
        if trust.get("in_spam_database"):
            reports = trust.get("spam_reports_count", 0)
            flags.append(f"📵 Contato na base de spam ({reports} denúncias)")

        if trust.get("suspicious_email_domain"):
            flags.append("📧 Email temporário/descartável detectado")

        if not trust.get("phone_valid") and trust.get("phone_details", {}).get("reason") != "Telefone não informado":
            flags.append("📞 Número de telefone inválido")

        if trust.get("whatsapp_status") == "suspeito":
            flags.append("💬 WhatsApp marcado como suspeito")

        return flags

    # ----------------------------------------------------------
    # GERAÇÃO DE JSON
    # ----------------------------------------------------------

    def generate_json_report(
        self,
        analysis_results: Dict[str, Any],
        ad_data: Dict[str, Any],
        report_id: str,
    ) -> Dict[str, Any]:
        """
        Gera relatório completo em formato JSON.
        """
        score_data = self.calculate_final_score(analysis_results)
        red_flags = self.extract_red_flags(analysis_results)

        report = {
            "report_id": report_id,
            "generated_at": datetime.now().isoformat(),
            "system": "Guardian Shield v1.0",
            "ad_data": {
                "title": ad_data.get("title", ""),
                "description": (ad_data.get("description", "") or "")[:500],
                "price": ad_data.get("price", 0),
                "source": ad_data.get("source", "manual"),
                "url": ad_data.get("url", ""),
                "seller_phone": ad_data.get("seller_phone", ""),
                "seller_email": ad_data.get("seller_email", ""),
            },
            "final_score": score_data,
            "red_flags": red_flags,
            "red_flags_count": len(red_flags),
            "analysis": {
                "nlp": analysis_results.get("nlp", {}),
                "ocr": analysis_results.get("ocr", {}),
                "ml": analysis_results.get("ml", {}),
                "trust": analysis_results.get("trust", {}),
            },
            "recommendation": score_data["recommended_action"],
        }

        # Salva arquivo JSON
        json_path = config.REPORT_DIR / f"report_{report_id}.json"
        try:
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2, default=str)
            report["json_file"] = str(json_path)
            logger.info("Relatório JSON salvo: %s", json_path)
        except Exception as e:
            logger.error("Erro ao salvar JSON: %s", e)
            report["json_file"] = None

        return report

    # ----------------------------------------------------------
    # GERAÇÃO DE PDF
    # ----------------------------------------------------------

    def generate_pdf_report(
        self,
        report_data: Dict[str, Any],
        report_id: str,
    ) -> Optional[str]:
        """
        Gera relatório visual em PDF usando ReportLab.
        """
        if not self.pdf_available:
            logger.warning("ReportLab não disponível. PDF não gerado.")
            return None

        pdf_path = config.REPORT_DIR / f"report_{report_id}.pdf"

        try:
            doc = SimpleDocTemplate(
                str(pdf_path),
                pagesize=A4,
                rightMargin=2*cm,
                leftMargin=2*cm,
                topMargin=2*cm,
                bottomMargin=2*cm,
            )

            styles = getSampleStyleSheet()
            story = []

            # ---- Estilos customizados ----
            title_style = ParagraphStyle(
                "CustomTitle",
                parent=styles["Title"],
                fontSize=20,
                textColor=colors.HexColor("#1a1a2e"),
                spaceAfter=6,
                alignment=TA_CENTER,
            )

            subtitle_style = ParagraphStyle(
                "CustomSubtitle",
                parent=styles["Normal"],
                fontSize=10,
                textColor=colors.HexColor("#666666"),
                spaceAfter=20,
                alignment=TA_CENTER,
            )

            section_style = ParagraphStyle(
                "SectionHeader",
                parent=styles["Heading2"],
                fontSize=13,
                textColor=colors.HexColor("#1a1a2e"),
                spaceBefore=15,
                spaceAfter=8,
                borderPad=4,
            )

            body_style = ParagraphStyle(
                "CustomBody",
                parent=styles["Normal"],
                fontSize=9,
                textColor=colors.HexColor("#333333"),
                spaceAfter=4,
                leading=14,
            )

            flag_style = ParagraphStyle(
                "FlagStyle",
                parent=styles["Normal"],
                fontSize=9,
                textColor=colors.HexColor("#dc3545"),
                spaceAfter=3,
                leftIndent=10,
            )

            # ---- Cabeçalho ----
            story.append(Paragraph("🛡️ Guardian Shield", title_style))
            story.append(Paragraph("Relatório de Análise de Fraude em Marketplace", subtitle_style))
            story.append(HRFlowable(width="100%", thickness=2,
                                    color=colors.HexColor("#1a1a2e")))
            story.append(Spacer(1, 0.3*cm))

            # Metadados
            meta_data = [
                ["ID do Relatório:", report_data.get("report_id", "")],
                ["Gerado em:", report_data.get("generated_at", "")],
                ["Sistema:", report_data.get("system", "Guardian Shield v1.0")],
            ]
            meta_table = Table(meta_data, colWidths=[4*cm, 13*cm])
            meta_table.setStyle(TableStyle([
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#666666")),
                ("TEXTCOLOR", (1, 0), (1, -1), colors.HexColor("#333333")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            story.append(meta_table)
            story.append(Spacer(1, 0.5*cm))

            # ---- Score Final ----
            score_data = report_data.get("final_score", {})
            total_score = score_data.get("total_score", 0)
            risk_level = score_data.get("risk_level", "BAIXO")
            risk_color_hex = score_data.get("risk_color", "#28a745")
            risk_color = colors.HexColor(risk_color_hex)

            story.append(Paragraph("📊 Score Final de Risco", section_style))

            # Tabela de score principal
            score_table_data = [
                ["SCORE TOTAL", "NÍVEL DE RISCO", "PERCENTUAL"],
                [
                    f"{total_score}/100",
                    risk_level,
                    f"{score_data.get('score_percentage', 0)}%",
                ],
            ]
            score_table = Table(score_table_data, colWidths=[5.5*cm, 5.5*cm, 5.5*cm])
            score_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 10),
                ("BACKGROUND", (0, 1), (-1, 1), risk_color),
                ("TEXTCOLOR", (0, 1), (-1, 1), colors.white),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 1), (-1, 1), 16),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, 1), [risk_color]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.white),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("ROUNDEDCORNERS", [4, 4, 4, 4]),
            ]))
            story.append(score_table)
            story.append(Spacer(1, 0.3*cm))

            # Breakdown de scores
            breakdown = score_data.get("breakdown", {})
            breakdown_data = [
                ["Módulo", "Score", "Máximo", "Barra de Progresso"],
                ["🔍 NLP (Texto)",
                 str(breakdown.get("nlp", {}).get("score", 0)),
                 str(breakdown.get("nlp", {}).get("max", 40)),
                 ""],
                ["🖼️ OCR (Imagens)",
                 str(breakdown.get("ocr", {}).get("score", 0)),
                 str(breakdown.get("ocr", {}).get("max", 20)),
                 ""],
                ["🤖 ML (Machine Learning)",
                 str(breakdown.get("ml", {}).get("score", 0)),
                 str(breakdown.get("ml", {}).get("max", 30)),
                 ""],
                ["📞 Trust (Confiabilidade)",
                 str(breakdown.get("trust", {}).get("score", 0)),
                 str(breakdown.get("trust", {}).get("max", 10)),
                 ""],
            ]

            breakdown_table = Table(
                breakdown_data,
                colWidths=[6*cm, 2*cm, 2*cm, 6.5*cm]
            )
            breakdown_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f8f9fa")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (2, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dee2e6")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                 [colors.white, colors.HexColor("#f8f9fa")]),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(breakdown_table)
            story.append(Spacer(1, 0.3*cm))

            # Recomendação
            rec_style = ParagraphStyle(
                "Recommendation",
                parent=styles["Normal"],
                fontSize=10,
                textColor=colors.white,
                backColor=risk_color,
                borderPad=8,
                spaceAfter=10,
                alignment=TA_CENTER,
            )
            story.append(Paragraph(
                f"<b>Recomendação:</b> {score_data.get('recommended_action', '')}",
                rec_style
            ))

            # ---- Dados do Anúncio ----
            story.append(Paragraph("📋 Dados do Anúncio", section_style))
            ad_data = report_data.get("ad_data", {})

            ad_table_data = [
                ["Título:", str(ad_data.get("title", "N/A"))[:80]],
                ["Preço:", f"R$ {ad_data.get('price', 0):,.2f}"],
                ["Fonte:", str(ad_data.get("source", "Manual"))],
                ["URL:", str(ad_data.get("url", "N/A"))[:60]],
                ["Telefone:", str(ad_data.get("seller_phone", "N/A"))],
                ["Email:", str(ad_data.get("seller_email", "N/A"))],
            ]

            ad_table = Table(ad_table_data, colWidths=[3.5*cm, 13*cm])
            ad_table.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#666666")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dee2e6")),
                ("ROWBACKGROUNDS", (0, 0), (-1, -1),
                 [colors.white, colors.HexColor("#f8f9fa")]),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(ad_table)

            # ---- Bandeiras Vermelhas ----
            red_flags = report_data.get("red_flags", [])
            story.append(Paragraph(
                f"🚩 Bandeiras Vermelhas ({len(red_flags)} encontradas)",
                section_style
            ))

            if red_flags:
                for flag in red_flags:
                    story.append(Paragraph(f"• {flag}", flag_style))
            else:
                story.append(Paragraph(
                    "✅ Nenhuma bandeira vermelha detectada.",
                    body_style
                ))

            story.append(Spacer(1, 0.3*cm))

            # ---- Detalhes por Módulo ----
            story.append(Paragraph("🔬 Detalhes da Análise", section_style))

            analysis = report_data.get("analysis", {})

            # NLP
            nlp = analysis.get("nlp", {})
            nlp_details = [
                ["Módulo NLP", f"Score: {nlp.get('nlp_score', 0)}/40"],
                ["Urgência detectada:", "SIM" if nlp.get("urgency_detected") else "NÃO"],
                ["Pagamento externo:", "SIM" if nlp.get("off_platform_payment") else "NÃO"],
                ["Keywords de risco:", str(len(nlp.get("keywords_found", [])))],
                ["Preço suspeito:", "SIM" if nlp.get("price_suspicious") else "NÃO"],
            ]

            # ML
            ml = analysis.get("ml", {})
            ml_details = [
                ["Módulo ML", f"Score: {ml.get('ml_score', 0)}/30"],
                ["Probabilidade fraude:", f"{ml.get('fraud_probability', 0):.1%}"],
                ["Classificação:", ml.get("prediction_label", "N/A")],
            ]

            # Trust
            trust = analysis.get("trust", {})
            trust_details = [
                ["Módulo Trust", f"Score: {trust.get('trust_score', 0)}/10"],
                ["Telefone válido:", "SIM" if trust.get("phone_valid") else "NÃO"],
                ["Email válido:", "SIM" if trust.get("email_valid") else "NÃO"],
                ["Na base de spam:", "SIM" if trust.get("in_spam_database") else "NÃO"],
                ["Email temporário:", "SIM" if trust.get("suspicious_email_domain") else "NÃO"],
                ["Status WhatsApp:", str(trust.get("whatsapp_status", "N/A"))],
            ]

            for details, title in [
                (nlp_details, "Análise NLP"),
                (ml_details, "Machine Learning"),
                                (trust_details, "Verificação de Confiabilidade"),
            ]:
                detail_table = Table(details, colWidths=[6*cm, 10.5*cm])
                detail_table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("TEXTCOLOR", (0, 1), (0, -1), colors.HexColor("#555555")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dee2e6")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                     [colors.white, colors.HexColor("#f8f9fa")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("SPAN", (0, 0), (-1, 0)),
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                ]))
                story.append(detail_table)
                story.append(Spacer(1, 0.3*cm))

            # ---- Rodapé ----
            story.append(HRFlowable(
                width="100%", thickness=1,
                color=colors.HexColor("#dee2e6")
            ))
            story.append(Spacer(1, 0.2*cm))

            footer_style = ParagraphStyle(
                "Footer",
                parent=styles["Normal"],
                fontSize=7,
                textColor=colors.HexColor("#999999"),
                alignment=TA_CENTER,
            )
            story.append(Paragraph(
                "Guardian Shield v1.0 — Sistema de Detecção de Golpes em Marketplaces | "
                "Este relatório é gerado automaticamente e não substitui análise humana especializada.",
                footer_style
            ))

            # Constrói PDF
            doc.build(story)
            logger.info("Relatório PDF gerado: %s", pdf_path)
            return str(pdf_path)

        except Exception as e:
            logger.error("Erro ao gerar PDF: %s", e)
            return None

    # ----------------------------------------------------------
    # GERAÇÃO COMPLETA
    # ----------------------------------------------------------

    def generate(
        self,
        analysis_results: Dict[str, Any],
        ad_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Gera relatório completo (JSON + PDF) de uma análise.

        Args:
            analysis_results: Resultados dos módulos NLP, OCR, ML e Trust
            ad_data: Dados brutos do anúncio analisado

        Returns:
            Dict com caminhos dos arquivos gerados e dados do relatório
        """
        # Gera ID único para o relatório
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        content_hash = hashlib.md5(
            f"{ad_data.get('title', '')}{timestamp}".encode()
        ).hexdigest()[:8]
        report_id = f"{timestamp}_{content_hash}"

        logger.info("Gerando relatório completo | ID: %s", report_id)

        # Gera JSON
        json_report = self.generate_json_report(
            analysis_results, ad_data, report_id
        )

        # Gera PDF
        pdf_path = None
        if self.pdf_available:
            pdf_path = self.generate_pdf_report(json_report, report_id)

        return {
            "report_id": report_id,
            "json_report": json_report,
            "json_file": json_report.get("json_file"),
            "pdf_file": pdf_path,
            "pdf_available": self.pdf_available,
            "final_score": json_report.get("final_score", {}),
            "red_flags": json_report.get("red_flags", []),
            "generated_at": json_report.get("generated_at"),
        }


# Importação necessária para extract_red_flags
from typing import List