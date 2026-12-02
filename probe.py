import json, urllib.request, os
os.makedirs("out", exist_ok=True)
L="1313346517351809024"
for name,url in [("league",f"https://api.sleeper.app/v1/league/{L}"),("users",f"https://api.sleeper.app/v1/league/{L}/users"),("rosters",f"https://api.sleeper.app/v1/league/{L}/rosters"),("state","https://api.sleeper.app/v1/state/nfl")]:
    req=urllib.request.Request(url,headers={"User-Agent":"diamond-scout"})
    open(f"out/{name}.json","w").write(urllib.request.urlopen(req,timeout=30).read().decode())
