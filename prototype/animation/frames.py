"""Frames for the climate animation page (TCL-1): python frames.py <prototype dir> <geo npz> <out json>."""
import sys, json, base64, numpy as np
sys.path.insert(0, sys.argv[1])
from scipy import ndimage
import climate_model as cm
from climate_maps import load
geo = load(sys.argv[2]); out = sys.argv[3]
m = cm.ClimateModel()
h = geo["h"].astype(np.float64); step = float(geo["step"]); km = step/1000
land = cm.fill_lakes(h > cm.SEA, km*km, m.lake_km2); ocean = ~land
rel = np.where(land, np.maximum(h-cm.SEA,0.0), 0.0); relief = ndimage.gaussian_filter(rel, 2.0)
lat = m.latitude(geo); a = np.clip(np.abs(lat),0,90); u,v = m.wind(lat)
t0 = m.t_equator - m.t_curve*a**2; belt = np.interp(a, m.belt_lat, m.belt_rain)
nz,nx = h.shape
zz,xx = np.meshgrid(np.arange(nz,dtype=float), np.arange(nx,dtype=float), indexing="ij")
up = np.array([zz-v, xx-u])
upw = lambda f: ndimage.map_coordinates(f, up, order=1, mode="nearest")
rise = (relief-upw(relief))/km; lift = np.clip(rise,0,None)/m.lift_blocks; sink = np.clip(-rise,0,None)/m.lift_blocks
cap = np.clip((t0+6)/30,0.25,1.0)
rate = np.clip((belt*km/m.rain_km + m.lift_gain*lift)*(1-m.sink_dry*np.clip(sink,0,1)),0,0.9)
rec = np.where(t0>16, m.recycle_warm, m.recycle_cool); pick = 1-(1-m.ocean_pickup)**km
q = np.where(ocean, cap, 0.0); rain = np.zeros_like(h); total = np.zeros_like(h)
iters = m.iterations or int(max(nz,nx)*1.2)
# 100 km round the origin (the spawn continent), one pixel per cell.
D = 1
R = 50000 // int(step)
cz0, cx0 = (0 - int(geo['z0'])) // int(step), (0 - int(geo['x0'])) // int(step)
Z0, Z1 = max(0, cz0 - R), min(nz, cz0 + R + 1)
X0, X1 = max(0, cx0 - R), min(nx, cx0 + R + 1)
def crop(f): return f[Z0:Z1, X0:X1]
def pack(f, lo, hi):
    g = crop(f)[::D, ::D]; b = np.clip((g-lo)/(hi-lo)*255, 0, 255).astype(np.uint8)
    return base64.b64encode(b.tobytes()).decode()
frames = []
every = max(1, iters//36)
for i in range(iters):
    qu = upw(q); rain = np.where(land, qu*rate, qu*0.02)
    q = np.where(ocean, qu+(cap-qu)*pick, qu-rain*(1-rec)); total += rain
    if i % every == 0 or i == iters-1:
        frames.append(pack(q, 0, 1.0))
ref = km/m.rain_km; wet = rain/ref
c = m.run(geo)
zones = sorted(set(np.unique(c["zone"]).tolist())) if "zone" in c else []
res = dict(n=[int((Z1-Z0+D-1)//D), int((X1-X0+D-1)//D)], cell=int(step*D), origin=[int(geo['x0']+X0*step), int(geo['z0']+Z0*step)], step=int(step*D), seed=str(geo["seed"]), iters=iters,
           land=pack(land.astype(float),0,1), height=pack(h, cm.SEA-200, cm.SEA+700),
           moisture=frames, wet=pack(c["wet"],0,1.6), temp=pack(c["temp"],-15,30),
           wind=[[round(float(x),3) for x in crop(u)[6::14, 6::14].ravel()],[round(float(x),3) for x in crop(v)[6::14, 6::14].ravel()]],
           windn=[int(x) for x in crop(u)[6::14, 6::14].shape])
if "zone" in c:
    res["zone"] = base64.b64encode(crop(c["zone"])[::D, ::D].astype(np.uint8).tobytes()).decode()
    res["zones"] = [[n, list(map(int, rgb))] for n, rgb in cm.ZONES]
json.dump(res, open(out, "w"))
print(res["n"], iters, len(frames), "zone" in c, type(c.get("zone")), list(c.keys())[:30])
