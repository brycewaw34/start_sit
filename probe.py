import json, urllib.request, os, time
os.makedirs("out", exist_ok=True)
def get(u):
    for i in range(4):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"diamond-scout"}),timeout=60).read().decode())
        except Exception as e: time.sleep(2)
    return []
out={}
keep=("pts_ppr","pts_allow","fgm_yds","xpm","fga","sack","int","fum_rec","def_td","ff","safe","blk_kick")
for season,last in ((2024,18),(2025,18),(2026,13)):
    for wk in range(1,last+1):
        for pos in ("K","DEF"):
            d=get(f"https://api.sleeper.app/projections/nfl/{season}/{wk}?season_type=regular&position[]={pos}")
            for r in d or []:
                s=r.get("stats") or {}
                if not s.get("pts_ppr"): continue
                out.setdefault(f"{season}-{wk}-{pos}",[]).append({"id":r.get("player_id"),"team":r.get("team"),**{k:s[k] for k in keep if k in s}})
json.dump(out,open("out/kdef_proj_hist.json","w"))
