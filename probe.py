import json, urllib.request, os
os.makedirs("out", exist_ok=True)
URL="https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{season}/segments/0/leaguedefaults/3?scoringPeriodId={week}&view=kona_player_info"
def espn(season,week,limit,offset=0,slots=(0,2,4,6,23)):
    flt={"players":{"filterSlotIds":{"value":list(slots)},"filterStatsForSourceIds":{"value":[1]},"filterStatsForSplitTypeIds":{"value":[1]},
        "filterStatsForTopScoringPeriodIds":{"value":1,"additionalValue":[f"11{season}{week}"]},"sortPercOwned":{"sortPriority":1,"sortAsc":False},"limit":limit,"offset":offset}}
    req=urllib.request.Request(URL.format(season=season,week=week),headers={"User-Agent":"diamond-scout/3.0","X-Fantasy-Filter":json.dumps(flt),"Accept":"application/json"})
    return json.loads(urllib.request.urlopen(req,timeout=90).read().decode())
state=json.loads(urllib.request.urlopen(urllib.request.Request("https://api.sleeper.app/v1/state/nfl",headers={"User-Agent":"x"})).read())
season,week=int(state["season"]),int(state["week"])
res={"season":season,"week":week}
d=espn(season,week,500); pl=d.get("players",[])
def has(e):
    p=e.get("player") or e
    return any(s.get("statSourceId")==1 and s.get("scoringPeriodId")==week and s.get("seasonId")==season for s in p.get("stats") or [])
res["limit500_count"]=len(pl); res["limit500_with_week_proj"]=sum(map(has,pl))
d2=espn(season,week,50,500); res["offset500_count"]=len(d2.get("players",[]))
P=json.loads(urllib.request.urlopen(urllib.request.Request("https://api.sleeper.app/v1/players/nfl",headers={"User-Agent":"x"}),timeout=120).read())
by={str(v.get("espn_id")):k for k,v in P.items() if v.get("espn_id")}
res["sleeper_with_espn_id_skill"]=sum(1 for v in P.items() if v[1].get("position") in ("QB","RB","WR","TE") and v[1].get("team") and v[1].get("espn_id"))
res["sleeper_active_skill"]=sum(1 for v in P.items() if v[1].get("position") in ("QB","RB","WR","TE") and v[1].get("team"))
um=[];m=0
for e in pl:
    p=e.get("player") or e
    if not has(e): continue
    if str(p.get("id")) in by: m+=1
    else: um.append((p.get("fullName"),p.get("proTeamId"),p.get("defaultPositionId")))
res["matched"]=m; res["unmatched"]=um[:80]; res["n_unmatched"]=len(um)
res["sample_entry_keys"]=list((pl[0].get("player") or pl[0]).keys()) if pl else []
res["sample_stats"]=[{k:s.get(k) for k in ("statSourceId","scoringPeriodId","seasonId","statSplitTypeId")} for s in ((pl[0].get("player") or pl[0]).get("stats") or [])][:6] if pl else []
json.dump(res,open("out/espn_probe.json","w"),indent=1)
