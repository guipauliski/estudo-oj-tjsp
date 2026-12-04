"""Transforma texto de lei / flashcard em texto bom para leitura em voz alta (pt-BR)."""
import html
import re

ORD_M = ["", "primeiro", "segundo", "terceiro", "quarto", "quinto", "sexto", "sétimo", "oitavo", "nono", "décimo"]
ORD_F = ["", "primeira", "segunda", "terceira", "quarta", "quinta", "sexta", "sétima", "oitava", "nona", "décima"]
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}

SIGLAS = {
    "CPP": "Código de Processo Penal", "CPC": "Código de Processo Civil", "CP": "Código Penal",
    "CF": "Constituição Federal", "CC": "Código Civil", "CTB": "Código de Trânsito",
    "STJ": "S T J", "STF": "S T F", "CNJ": "C N J", "TJSP": "T J S P", "TJ": "T J",
    "MP": "Ministério Público", "NSCGJ": "Normas de Serviço da Corregedoria",
    "LINDB": "Lei de Introdução às Normas do Direito Brasileiro", "ECA": "E C A",
    "ANPP": "acordo de não persecução penal", "JECrim": "Juizado Especial Criminal",
    "VUNESP": "Vunesp", "OAB": "O A B", "IC": "inquérito civil", "SEM": "sociedade de economia mista",
    "VTD": "verbo transitivo direto", "VTI": "verbo transitivo indireto", "VI": "verbo intransitivo",
    "VL": "verbo de ligação", "OD": "objeto direto", "OI": "objeto indireto", "PcD": "pessoa com deficiência",
    "CADI": "cádi", "LUTA": "luta", "UF": "U F", "DF": "Distrito Federal", "CDA": "C D A",
}
FRAC = {"1/2": "metade", "1/3": "um terço", "2/3": "dois terços", "1/4": "um quarto", "3/4": "três quartos",
        "1/5": "um quinto", "1/6": "um sexto", "1/10": "um décimo"}


def roman(s):
    total, prev = 0, 0
    for ch in reversed(s):
        v = ROMAN[ch]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    return total


def ordinal(n, fem=False):
    words = ORD_F if fem else ORD_M
    return words[n] if 1 <= n <= 10 else str(n)


def strip_html(h):
    """HTML do artigo -> lista de parágrafos de texto (sem os exemplos)."""
    h = re.sub(r'<div class="ex">.*?</div>', " ", h, flags=re.S)
    parts = re.findall(r"<(p|div)([^>]*)>(.*?)</\1>", h, flags=re.S)
    out = []
    for tag, attrs, inner in parts:
        cls = re.search(r'class="([^"]+)"', attrs)
        cls = cls.group(1) if cls else ""
        t = html.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
        if t:
            out.append((cls, t))
    return out


def examples(h):
    return [html.unescape(re.sub(r"<[^>]+>", "", m)).strip()
            for m in re.findall(r'<div class="ex"><span>[^<]*</span>(.*?)</div>', h, flags=re.S)]


def speak(t, kind=""):
    """Normaliza uma frase. kind: 'inc' (inciso), 'ali' (alínea) para ler o rótulo do começo."""
    t = t.replace(" ", " ").replace("“", "").replace("”", "").replace("\"", "").replace("📖", "")
    t = t.replace("…", "...")
    if kind == "inc":
        t = re.sub(r"^([IVXLC]+)\s*[-–—]\s*", lambda m: f"Inciso {roman(m[1])}. ", t)
    if kind == "ali":
        t = re.sub(r"^([a-z])\)\s*", lambda m: f"Alínea {m[1]}. ", t)
    # rótulos numerados no meio do texto (flashcards): "I – ...", "a) ..."
    t = re.sub(r"(^|\n)\s*([IVX]+)\s*[–-]\s+", lambda m: f"{m[1]}{roman(m[2])}: ", t)
    t = re.sub(r"(^|\n)\s*([a-h])\)\s+", lambda m: f"{m[1]}letra {m[2]}: ", t)
    t = re.sub(r"(^|\n)\s*(\d+)\)\s+", lambda m: f"{m[1]}{m[2]}: ", t)

    # parágrafos e artigos
    t = re.sub(r"§§", "parágrafos", t)
    t = re.sub(r"§\s*(\d+)\s*[ºo°]-([A-Z])\b", lambda m: "parágrafo " + ordinal(int(m[1])) + "-" + m[2], t)
    t = re.sub(r"§\s*(\d+)\s*[ºo°]", lambda m: "parágrafo " + ordinal(int(m[1])), t)
    t = re.sub(r"§\s*(\d+)", lambda m: "parágrafo " + m[1], t)
    t = re.sub(r"§", "parágrafo", t)
    t = re.sub(r"\b[Aa]rts?\.\s*(?=\d)", lambda m: ("Artigos " if m[0].lower().startswith("arts") else "Artigo "), t)
    t = re.sub(r"\b[Aa]rts\.", "artigos", t)
    t = re.sub(r"\b[Aa]rt\.", "artigo", t)
    t = re.sub(r"\b[Ii]ncs?\.", "inciso", t)
    t = re.sub(r"\bp\. ?ún\.?", "parágrafo único", t)
    t = re.sub(r"\bc/c\b", "combinado com", t)
    t = re.sub(r"\bEx\.:|\bex\.:", "Exemplo:", t)
    t = re.sub(r"\bn\.?\s?[º°o]\.?\s*(?=\d)", "número ", t)
    # incisos romanos citados: "inciso II", "incisos I e II", ", LXVIII"
    t = re.sub(r"(?i:\b(incisos?))\s+([IVXLC]+)\b", lambda m: f"{m[1]} {roman(m[2])}", t)
    t = re.sub(r"\b(?<=e )([IVXLC]{1,6})\b(?= do (caput|artigo))", lambda m: str(roman(m[1])), t)
    t = re.sub(r"(?<=\d[º°], )([IVXLC]{1,7})\b", lambda m: "inciso " + str(roman(m[1])), t)

    # números
    t = re.sub(r"\b(\d)\.(\d{3})\.(\d{3})\b", r"\1\2\3", t)
    t = re.sub(r"\b(\d{1,3})\.(\d{3})\b", r"\1\2", t)
    t = re.sub(r"\b(\d+)/(\d{2,4})\b(?!\s*(?:dias|anos))", lambda m: FRAC.get(m[0], f"{m[1]}, de {m[2]}"), t)
    for k, v in FRAC.items():
        t = re.sub(r"(?<![\d/])" + re.escape(k) + r"(?![\d/])", v, t)
    t = re.sub(r"(\d+)\s*[ºo°](?=\W|$)", lambda m: ordinal(int(m[1])), t)
    t = re.sub(r"(\d+)\s*ª", lambda m: ordinal(int(m[1]), True), t)
    t = re.sub(r"(\d+)-([A-Z])\b", r"\1 \2", t)          # 28-A -> 28 A
    t = re.sub(r"\b(\d+)h(\d{2})?\b", lambda m: ("uma hora" if m[1] == "1" else f"{m[1]} horas") + (f" e {m[2]}" if m[2] else ""), t)
    t = re.sub(r"\bR\$\s*([\d.,]+)", r"\1 reais", t)
    t = re.sub(r"(\d+)%", r"\1 por cento", t)

    # siglas
    for k in sorted(SIGLAS, key=len, reverse=True):
        t = re.sub(r"(?<![\wÀ-ú])" + re.escape(k) + r"(?![\wÀ-ú])", SIGLAS[k], t)

    # rótulo no começo do parágrafo: "Artigo sétimo -", "parágrafo primeiro", "Parágrafo único -"
    t = re.sub(r"^((?:Artigo|parágrafo) (?:\d+(?: [A-Z](?![a-zà-ú]))?|[a-zéí]+(?:-[A-Z]\b)?)|Parágrafo único)\s*[-–—.]?\s*", lambda m: m[1][0].upper() + m[1][1:] + ". ", t)
    t = re.sub(r"\b([a-zéí]+)-([A-Z])\b", r"\1 \2", t)
    # palavras em caixa alta viram minúsculas (senão a voz pode soletrar)
    t = re.sub(r"\b[A-ZÀ-Ú]{2,}\b", lambda m: m[0].lower(), t)
    t = re.sub(r"(?<=[a-zà-ú])/(?=[a-zà-ú])", " ou ", t)
    # símbolos
    t = t.replace("→", ", então, ").replace("×", " versus ").replace("≥", " maior ou igual a ").replace("≤", " menor ou igual a ")
    t = t.replace(">", " maior que ").replace("<", " menor que ").replace("=", " igual a ").replace("+", " mais ")
    t = re.sub(r"\s[–—-]\s", ", ", t)
    t = t.replace("–", ", ").replace("—", ", ")
    t = re.sub(r"[()\[\]]", ", ", t)
    t = t.replace(";", ";")
    t = re.sub(r"\s*,\s*,+", ",", t)
    t = re.sub(r",\s*([.:;!?])", r"\1", t)
    t = re.sub(r"\s+([,.;:])", r"\1", t)
    t = re.sub(r"[ \t]+", " ", t).strip()
    t = re.sub(r"\.{2,}$", ".", t)
    t = re.sub(r"\.\s*,", ".", t)
    t = re.sub(r"[,\s]+$", "", t)
    if t and t[-1] not in ".!?:;":
        t += "."
    return t


def lines(t):
    """Quebra um texto de flashcard (com \\n) em frases faladas."""
    return [speak(x) for x in t.split("\n") if x.strip()]
