"""
Guardian Shield — Gerador de Base de Dados de Spam
Execute: python data/generate_spam_db.py
"""

import csv
import random
from pathlib import Path


def generate_spam_database():
    """Gera base de dados de spam simulada para o TrustChecker."""

    output_file = Path(__file__).parent / "spam_database.csv"

    suspicious_phones = [
        "11999990001", "11999990002", "21988880001", "21988880002",
        "31977770001", "31977770002", "41966660001", "41966660002",
        "51955550001", "51955550002", "61944440001", "61944440002",
        "71933330001", "71933330002", "81922220001", "81922220002",
        "91911110001", "91911110002", "85900000001", "85900000002",
        "11988887777", "21977776666", "31966665555", "41955554444",
        "51944443333", "61933332222", "71922221111", "81911110000",
    ]

    suspicious_emails = [
        "vendedor.golpe@tempmail.com",
        "oferta.imperdivel@yopmail.com",
        "preco.baixo@mailinator.com",
        "venda.rapida@guerrillamail.com",
        "produto.novo@throwam.com",
        "entrega.garantida@spam4.me",
        "negocio.seguro@trashmail.com",
        "compra.facil@dispostable.com",
        "frete.gratis@maildrop.cc",
        "desconto.especial@fakeinbox.com",
        "super.oferta@10minutemail.com",
        "vendo.barato@minutemail.com",
        "produto.original@discard.email",
        "entrego.rapido@spamgourmet.com",
        "preco.custo@trashmail.me",
    ]

    categories = [
        "golpe_produto", "golpe_frete", "golpe_romance",
        "phishing", "spam", "golpe_pix"
    ]

    rows = []

    # Entradas suspeitas confirmadas — telefones
    for phone in suspicious_phones:
        rows.append({
                        "type": "phone",
            "value": phone,
            "reports": random.randint(3, 47),
            "last_report": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "category": random.choice(categories),
            "confirmed": True,
        })

    # Entradas suspeitas confirmadas — emails
    for email in suspicious_emails:
        rows.append({
            "type": "email",
            "value": email,
            "reports": random.randint(2, 30),
            "last_report": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "category": random.choice(categories),
            "confirmed": True,
        })

    # Entradas legítimas — telefones
    rng = random.Random(42)
    legit_phones = [
        f"{rng.choice(['11','21','31','41','51','61','71','81','91'])}"
        f"9{rng.randint(10000000, 99999999)}"
        for _ in range(40)
    ]
    for phone in legit_phones:
        rows.append({
            "type": "phone",
            "value": phone,
            "reports": 0,
            "last_report": "",
            "category": "legitimo",
            "confirmed": False,
        })

    # Entradas legítimas — emails
    legit_domains = ["gmail.com", "hotmail.com", "outlook.com",
                     "yahoo.com.br", "uol.com.br", "bol.com.br"]
    legit_emails = [
        f"usuario{i}@{rng.choice(legit_domains)}"
        for i in range(40)
    ]
    for email in legit_emails:
        rows.append({
            "type": "email",
            "value": email,
            "reports": 0,
            "last_report": "",
            "category": "legitimo",
            "confirmed": False,
        })

    # Embaralha
    random.shuffle(rows)

    # Salva CSV
    fieldnames = ["type", "value", "reports", "last_report", "category", "confirmed"]
    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"✅ Base de spam gerada: {output_file}")
    print(f"   Total de entradas: {len(rows)}")
    print(f"   Suspeitas: {sum(1 for r in rows if r['confirmed'])}")
    print(f"   Legítimas: {sum(1 for r in rows if not r['confirmed'])}")
    return output_file


if __name__ == "__main__":
    generate_spam_database()