import json, urllib.request, os
os.makedirs("out", exist_ok=True)
def get(u): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"diamond-scout"}),timeout=60).read().decode()
for kind in ("projections","stats"):
    for wk in (12,13):
        for pos in ("K","DEF"):
            d=json.loads(get(f"https://api.sleeper.app/{kind}/nfl/2026/{wk}?season_type=regular&position[]={pos}"))
            d=[r for r in d if (r.get("stats") or {}).get("pts_ppr")]
            d.sort(key=lambda r:-(r["stats"].get("pts_ppr") or 0))
            json.dump(d[:12],open(f"out/{kind}_{wk}_{pos}.json","w"))
L=json.loads(get("https://api.sleeper.app/v1/league/1389704120419495936"))
json.dump(L["scoring_settings"],open("out/gunit_scoring.json","w"))
P=json.loads(get("https://api.sleeper.app/v1/players/nfl"))
json.dump({k:v for k,v in P.items() if v.get("position") in ("K","DEF") and v.get("team")},open("out/kdef_players.json","w"))
