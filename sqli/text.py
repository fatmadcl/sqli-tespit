"""Metin normalleştirme ve kural tabanlı SQLi imzaları.

Hem eğitimde hem de arka uçta aynı normalleştirme kullanılır; böylece
model, veri setindeki biçimsel izlere (ör. parantez çevresindeki yapay
boşluklara) değil sorgunun içeriğine bakar.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_WS = re.compile(r"\s+")
_PUNCT_SPACE = re.compile(r"\s*([(),=;<>+*|])\s*")


def normalize(query: str) -> str:
    """Küçük harfe çevirir, boşlukları sadeleştirir, noktalama çevresindeki
    boşlukları kaldırır."""
    q = str(query).lower()
    q = _WS.sub(" ", q).strip()
    q = _PUNCT_SPACE.sub(r"\1", q)
    return q


@dataclass(frozen=True)
class Signature:
    name: str
    category: str
    severity: int  # 1 düşük … 4 kritik
    pattern: re.Pattern
    description: str


def _sig(name, category, severity, pattern, description):
    return Signature(name, category, severity, re.compile(pattern, re.I), description)


# Literatürde yaygın SQLi tekniklerine karşılık gelen imzalar (OWASP sınıflaması).
SIGNATURES: list[Signature] = [
    _sig("tautology", "Totoloji", 2,
         r"\b(or|and)\b\s*['\"]?\s*(\w+)\s*['\"]?\s*=\s*['\"]?\s*\2\b|\bor\b\s+['\"]?\s*\d+\s*['\"]?\s*=\s*['\"]?\s*\d+",
         "Her zaman doğru olan koşul (ör. OR 1=1)"),
    _sig("quote_break", "Tırnak kaçışı", 1, r"^[^']*'\s*(\)|or\b|and\b|;|--|#|union\b)",
         "Tırnak kapatılıp sorgu yapısı değiştiriliyor"),
    _sig("comment", "Yorum ile kesme", 2, r"(--|#|/\*)",
         "Sorgunun kalanını yorum satırına çevirme"),
    _sig("union", "UNION tabanlı", 3, r"\bunion\b(\s+all)?\s+select\b",
         "UNION SELECT ile başka tablodan veri çekme"),
    _sig("stacked", "Yığılmış sorgu", 4, r";\s*(drop|delete|insert|update|alter|create|truncate|exec|shutdown)\b",
         "Noktalı virgülle ikinci, yıkıcı bir sorgu ekleme"),
    _sig("time_based", "Zaman tabanlı kör", 3, r"\b(sleep|benchmark|pg_sleep|waitfor\s+delay|dbms_pipe\.receive_message)\b",
         "Yanıt süresini geciktirerek veri sızdırma"),
    _sig("error_based", "Hata tabanlı", 3, r"\b(extractvalue|updatexml|utl_inaddr|ctxsys\.drithsx|convert\s*\(\s*int|exp\s*\(\s*~)",
         "Veritabanı hata mesajı üzerinden veri sızdırma"),
    _sig("boolean_blind", "Mantıksal kör", 2, r"\b(and|or)\b\s*\(?\s*\d+\s*=\s*\d+|\bcase\s+when\b|\belt\s*\(|\bmake_set\s*\(",
         "Doğru/yanlış yanıt farkından veri çıkarma"),
    _sig("system_obj", "Sistem nesnesi", 2, r"\b(information_schema|sysobjects|syscolumns|all_users|all_tables|pg_catalog|sqlite_master|mysql\.user|dual)\b",
         "Veritabanı şema/sistem tablolarına erişim"),
    _sig("encoding", "Kodlama/gizleme", 1, r"0x[0-9a-f]{4,}|\bchar\s*\(\s*\d+|\bchr\s*\(\s*\d+|%27|%22|\bconcat\s*\(",
         "Hex/CHAR ile filtre atlatma"),
    _sig("dangerous_fn", "Tehlikeli fonksiyon", 4, r"\b(xp_cmdshell|load_file|into\s+(out|dump)file|exec\s+master)\b",
         "Dosya sistemi veya komut çalıştırma"),
]


def match_signatures(query: str) -> list[dict]:
    """Normalleştirilmiş sorguda eşleşen imzaları ve konumlarını döndürür."""
    q = normalize(query)
    hits = []
    for s in SIGNATURES:
        spans = [(m.start(), m.end()) for m in s.pattern.finditer(q)]
        if spans:
            hits.append({
                "name": s.name, "category": s.category, "severity": s.severity,
                "description": s.description,
                "matches": [q[a:b] for a, b in spans][:5], "spans": spans[:5],
            })
    return hits


SEVERITY_LABELS = {0: "Yok", 1: "Düşük", 2: "Orta", 3: "Yüksek", 4: "Kritik"}


def danger_level(probability: float, signature_hits: list[dict]) -> int:
    """Model olasılığı ve imza ciddiyetinden 0–4 arası tehlike seviyesi üretir.

    - Model SQLi demiyorsa (p < 0.5) en fazla 'Düşük' (imza varsa) döner.
    - SQLi ise taban seviye olasılıktan gelir, eşleşen en ciddi imza
      seviyeyi yükseltebilir.
    """
    max_sig = max((h["severity"] for h in signature_hits), default=0)
    if probability < 0.5:
        return 1 if (max_sig >= 2 and probability >= 0.2) else 0
    base = 2 if probability < 0.8 else 3
    return min(4, max(base, max_sig))
