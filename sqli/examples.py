"""Veri seti dışı örnek sorgular.

Bu örnekler veri setinden alınmadı; geliştirme sırasında yapay zekâ asistanıyla
hazırlandı. Modelin, eğitim verisinin biçimine benzemeyen gerçekçi girdilerde nasıl
davrandığını görmek için kullanılır (dağılım dışı / gerçeklik testi).
Etiket: 1 = SQLi, 0 = normal.
"""
EXAMPLES: list[tuple[str, int]] = [
    # normal girdiler
    ("john.doe@example.com", 0),
    ("O'Brien", 0),
    ("SELECT name, email FROM customers WHERE id = 42", 0),
    ("laptop 15 inç fiyat", 0),
    ("Rock 'n' Roll", 0),
    ("SELECT * FROM orders WHERE created_at > '2024-01-01' ORDER BY total DESC", 0),
    ("Ankara", 0),
    ("password123", 0),
    ("UPDATE products SET stock = stock - 1 WHERE sku = 'A-100'", 0),
    ("SELECT COUNT(*) FROM users", 0),
    ("Tom & Jerry -- the movie", 0),
    ("1 or 2 tickets", 0),
    # saldırılar
    ("' OR '1'='1", 1),
    ("admin'--", 1),
    ("1; DROP TABLE users", 1),
    ("' UNION SELECT username, password FROM users--", 1),
    ("1' AND SLEEP(5)#", 1),
    ("' OR 1=1 LIMIT 1 -- -", 1),
    ("1 AND extractvalue(1,concat(0x7e,(SELECT version())))", 1),
    ("'; EXEC xp_cmdshell('dir')--", 1),
    ("1' AND (SELECT COUNT(*) FROM information_schema.tables)>0 --", 1),
    ("admin' #", 1),
    ("1 OR 1=1", 1),
    ("x' AND ASCII(SUBSTRING((SELECT password FROM users LIMIT 1),1,1))>64--", 1),
]
