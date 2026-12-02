import json, urllib.request, os
os.makedirs("out", exist_ok=True)
def get(u): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"diamond-scout"}),timeout=30).read().decode()
for L,tag in (("1313346517351809024","dy"),("1389704120419495936","lg")):
    open(f"out/{tag}_rosters.json","w").write(get(f"https://api.sleeper.app/v1/league/{L}/rosters"))
    open(f"out/{tag}_matchups13.json","w").write(get(f"https://api.sleeper.app/v1/league/{L}/matchups/13"))
