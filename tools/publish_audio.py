"""Gera os capítulos (JSON) de cada MP3 e o feed de podcast (feed.xml).

uso: python3 publish_audio.py <pasta_audio> <url_base_do_site>
"""
import email.utils
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape


def main():
    d, base = sys.argv[1], sys.argv[2].rstrip("/") + "/"
    eps = json.load(open(os.path.join(d, "episodes.json"), encoding="utf-8"))
    eps.sort(key=lambda e: (0 if e["kind"] == "fc" else 1, e["id"]))
    for e in eps:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_chapters", "-of", "json", os.path.join(d, e["file"])],
                             capture_output=True, text=True, check=True).stdout
        ch = [[round(float(c["start_time"]), 2), c["tags"].get("title", "")] for c in json.loads(out)["chapters"]]
        json.dump(ch, open(os.path.join(d, e["id"] + ".chapters.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    # feed: datas em ordem para os apps mostrarem na sequência certa
    t0 = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    items = []
    for n, e in enumerate(eps):
        when = email.utils.format_datetime(t0 + timedelta(minutes=n))
        desc = (e.get("sub") or "") + (" · " if e.get("sub") else "") + ("Pergunta, pausa para pensar e resposta." if e["kind"] == "fc" else "Texto literal da lei, com exemplos práticos.")
        items.append(f"""<item><title>{escape(e['title'])}</title><description>{escape(desc)}</description>
<enclosure url="{base}audio/{e['file']}" length="{e['size']}" type="audio/mpeg"/>
<guid isPermaLink="false">estudo-oj-{e['id']}</guid><pubDate>{when}</pubDate>
<itunes:duration>{e['dur']}</itunes:duration><itunes:episode>{n + 1}</itunes:episode></item>""")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
<channel><title>Estudo OJ TJSP</title><link>{base}</link><language>pt-br</language>
<description>Flashcards e lei seca para o concurso de Oficial de Justiça do TJSP, em áudio.</description>
<itunes:author>Estudo OJ TJSP</itunes:author><itunes:type>serial</itunes:type><itunes:explicit>false</itunes:explicit>
<itunes:image href="{base}icon-512.png"/><itunes:block>Yes</itunes:block>
{chr(10).join(items)}
</channel></rss>
"""
    open(os.path.join(d, "feed.xml"), "w", encoding="utf-8").write(feed)
    print(len(eps), "episódios;", round(sum(e["dur"] for e in eps) / 3600, 1), "h;", round(sum(e["size"] for e in eps) / 1e6), "MB")


if __name__ == "__main__":
    main()
