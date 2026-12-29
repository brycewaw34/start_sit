# rerun 2026-12-29 weekly review (injury tag test)
import json, urllib.request, os
import datasrc as ds
os.makedirs("out", exist_ok=True)
st=json.loads(urllib.request.urlopen(urllib.request.Request("https://api.sleeper.app/v1/state/nfl",headers={"User-Agent":"x"})).read())
season=int(st["season"]); cur=int(st["week"])
db=ds.fetch_json("https://api.sleeper.app/v1/players/nfl")
res={"season":season,"cur":cur,"espn":{},"actual":{}}
for w in range(5,cur+1):
    try: res["espn"][w]={pid:v.get("ppr") for pid,v in ds.espn_projections(season,w,db).items()}
    except Exception as e: res["espn"][w]={"error":str(e)}
    try:
        rows=ds.sleeper_rows(season,w) if hasattr(ds,"sleeper_rows") else []
    except Exception as e:
        rows=[]; res.setdefault("err",[]).append(str(e))
    res["actual"][w]={r["pid"]:{k:r.get(k) for k in ("pts_ppr","pts_lg","snaps","off_snp","tm_off_snp","rec_tgt","rush_att","pass_att","team","opp","gp")} for r in rows}
res["db"]={pid:{k:p.get(k) for k in ("full_name","position","team","age","years_exp","depth_chart_order","espn_id","gsis_id")} for pid,p in db.items() if p.get("position") in ("QB","RB","WR","TE")}
json.dump(res,open("out/miss_data.json","w"))
print({w:len(v) for w,v in res["espn"].items()},{w:len(v) for w,v in res["actual"].items()})
