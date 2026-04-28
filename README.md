<div align="center">
🛡️ Guardian Shield

Sistema de detecção de golpes em marketplaces usando NLP, OCR, Machine Learning e IA

</div>
<div>
📌 Introdução

O Guardian Shield é uma ferramenta projetada para identificar possíveis golpes em anúncios de marketplaces.

Através da análise de texto, imagens e dados do vendedor, o sistema gera um score de risco que auxilia na tomada de decisão antes de realizar uma compra ou interação.

Ele combina múltiplas camadas de verificação:

NLP para detectar padrões suspeitos em descrições
OCR para analisar imagens e evidências visuais
Machine Learning para classificação de risco
Validação de dados como telefone e e-mail
IA para análise contextual mais profunda
</div>
<div>
🚀 Instalação
git clone https://github.com/CodeShinu/Guardian-Shield.git && \
cd Guardian-Shield && \
python -m venv venv && \
(
  venv\Scripts\activate || source venv/bin/activate
) && \
pip install -r requirements.txt && \
cp .env.example .env && \
python data/generate_spam_db.py && \
python app.py

Acesse: http://localhost:5000

</div>
<div>
⚙️ Como Usar
Insira os dados do anúncio ou cole a URL
(Opcional) Envie imagens para análise OCR
Clique em Analisar
Visualize o score de risco e os alertas gerados
</div>
<div>
⚠️ Aviso

Este sistema é uma ferramenta de apoio.

Um score alto indica suspeita, não confirmação de fraude.
Sempre valide as informações antes de tomar qualquer decisão.

</div>
