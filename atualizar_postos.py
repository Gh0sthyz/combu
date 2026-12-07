#!/usr/bin/env python3
"""Gera os JSON de preços de combustível por UF a partir dos dados abertos da ANP.
Só biblioteca padrão. Uso:
  python3 atualizar_postos.py --csv gasolina-etanol.csv --csv diesel-gnv.csv --coords revendedores.json
  python3 atualizar_postos.py --mes 2026-07            (tenta baixar da ANP)
Opcional: --geocode  (busca no Nominatim os postos sem coordenada; 1 consulta/s, usa cache)
Saída: out/<UF>.json e out/index.json
"""
import argparse, csv, io, json, os, re, sys, time, unicodedata, urllib.parse, urllib.request
from datetime import datetime, timezone

BASE = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/dsan/{ano}/{mes}-dados-abertos-precos-{grupo}.csv"
API = "https://revendedoresapi.anp.gov.br/v1/combustivel"
UA = {"User-Agent": "Ride-app-fuel-updater/1.0"}

def norm(s): return unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower().strip()
def digits(s): return re.sub(r"\D", "", str(s or ""))
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r: return r.read()
def decode(b):
    try: return b.decode("utf-8-sig")
    except UnicodeDecodeError: return b.decode("cp1252")
def produto(p):
    n = norm(p)
    if "gasolina" in n: return "Gasolina aditivada" if "aditiv" in n else "Gasolina"
    if "etanol" in n: return "Etanol"
    if "diesel" in n: return "Diesel S10" if "s10" in n else "Diesel"
    if "gnv" in n: return "GNV"
    return None
def data_iso(s):
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s) or None
    if m: return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    return m[0] if m else ""

def ler_precos(texts):
    postos = {}
    for t in texts:
        head = t.split("\n", 1)[0]
        rd = csv.reader(io.StringIO(t), delimiter=";" if head.count(";") >= head.count(",") else ",")
        h = [norm(x) for x in next(rd)]
        ix = lambda pre: next((i for i, x in enumerate(h) if x.startswith(pre)), -1)
        c = {k: ix(v) for k, v in dict(uf="estado", cidade="municipio", nome="revenda", cnpj="cnpj", rua="nome da rua", num="numero", bairro="bairro", cep="cep", prod="produto", data="data", preco="valor de venda", flag="bandeira").items()}
        if min(c["cnpj"], c["prod"], c["preco"]) < 0: sys.exit("Colunas esperadas não encontradas. Cabeçalho: " + ", ".join(h))
        for r in rd:
            if len(r) <= c["preco"]: continue
            try: v = float(r[c["preco"]].replace(".", "").replace(",", "."))
            except ValueError: continue
            p = produto(r[c["prod"]]); cn = digits(r[c["cnpj"]])
            if not p or v <= 0 or not cn: continue
            g = lambda k: r[c[k]].strip() if c[k] >= 0 and len(r) > c[k] else ""
            s = postos.setdefault(cn, dict(cnpj=cn, nome=g("nome"), bandeira=g("flag") or "BRANCA", uf=g("uf"), cidade=g("cidade"), bairro=g("bairro"), cep=g("cep"), end=", ".join(x for x in [g("rua"), g("num")] if x), precos={}))
            d = data_iso(g("data")); old = s["precos"].get(p)
            if not old or d >= old["d"]: s["precos"][p] = {"v": v, "d": d}
    return postos

def ler_coords(path_or_none):
    raw = decode(open(path_or_none, "rb").read()) if path_or_none else decode(get(API))
    j = json.loads(raw); arr = j if isinstance(j, list) else next((j[k] for k in ("data", "dados", "items", "resultado") if k in j), [])
    out = {}
    for o in arr:
        k = {norm(a): a for a in o}
        kc = next((k[x] for x in k if "cnpj" in x), None); la = next((k[x] for x in k if x.startswith("lat")), None); lo = next((k[x] for x in k if x.startswith(("lon", "lng"))), None)
        if kc and la and lo:
            try: out[digits(o[kc])] = (float(str(o[la]).replace(",", ".")), float(str(o[lo]).replace(",", ".")))
            except ValueError: pass
    return out

def geocode(p, cache):
    q = ", ".join(x for x in [p["end"], p["bairro"], p["cidade"], p["uf"], "Brasil"] if x)
    if q in cache: return cache[q]
    url = "https://nominatim.openstreetmap.org/search?format=json&limit=1&q=" + urllib.parse.quote(q)
    try: j = json.loads(get(url)); r = (float(j[0]["lat"]), float(j[0]["lon"])) if j else None
    except Exception: r = None
    cache[q] = r; time.sleep(1.1); return r

def main():
    a = argparse.ArgumentParser(); a.add_argument("--csv", action="append", default=[]); a.add_argument("--mes"); a.add_argument("--coords"); a.add_argument("--geocode", action="store_true"); a.add_argument("--out", default="out"); a.add_argument("--max-geocode", type=int, default=300)
    o = a.parse_args(); texts = [decode(open(p, "rb").read()) for p in o.csv]
    if not texts:
        ano, mes = map(int, (o.mes or datetime.now().strftime("%Y-%m")).split("-"))
        for g in ("gasolina-etanol", "diesel-gnv"):
            for _ in range(14):  # volta mês a mês até achar um arquivo publicado
                achou = False
                for suf in ("", "/@@download/file"):
                    url = BASE.format(ano=ano, mes=f"{mes:02d}", grupo=g) + suf
                    try: texts.append(decode(get(url))); print("Baixado:", url); achou = True; break
                    except Exception as e: print("Sem arquivo em", url, "-", e, file=sys.stderr)
                if achou: break
                mes -= 1
                if mes == 0: mes, ano = 12, ano - 1
    if not texts: sys.exit("Sem CSV. Baixe os arquivos no portal da ANP e use --csv.")
    postos = ler_precos(texts); print(len(postos), "postos com preço")
    try: co = ler_coords(o.coords)
    except Exception as e: print("Sem coordenadas da API/arquivo:", e, file=sys.stderr); co = {}
    cache_path = "geocode-cache.json"; cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}; feitos = 0
    for cn, p in postos.items():
        ll = co.get(cn)
        if not ll and o.geocode and feitos < o.max_geocode: ll = geocode(p, cache); feitos += 1
        p["lat"], p["lng"] = (round(ll[0], 6), round(ll[1], 6)) if ll else (None, None)
    if o.geocode: json.dump(cache, open(cache_path, "w"), ensure_ascii=False)
    os.makedirs(o.out, exist_ok=True); por_uf = {}
    for p in postos.values(): por_uf.setdefault(p["uf"] or "BR", []).append(p)
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds"); idx = {"atualizado": agora, "fonte": "ANP - Levantamento de Preços de Combustíveis", "ufs": {}}
    for uf, lst in por_uf.items():
        datas = [v["d"] for p in lst for v in p["precos"].values() if v["d"]]
        json.dump({"atualizado": agora, "coleta_mais_recente": max(datas) if datas else "", "fonte": idx["fonte"], "postos": lst}, open(f"{o.out}/{uf}.json", "w"), ensure_ascii=False, separators=(",", ":"))
        idx["ufs"][uf] = {"postos": len(lst), "com_coordenadas": sum(1 for p in lst if p["lat"] is not None)}
    json.dump(idx, open(f"{o.out}/index.json", "w"), ensure_ascii=False, indent=1); print(json.dumps(idx["ufs"], ensure_ascii=False))
main()
