"""Usage: bench/profile_cat.py <profile.json.gz> <pattern>...
CPU seconds of the samples whose stack holds a frame matching any pattern (substring of the symbol)."""
import gzip, json, sys
path, pats = sys.argv[1], sys.argv[2:]
prof = json.load(gzip.open(path)); syms = json.load(open(path.replace(".json.gz", ".json.syms.json")))
st = syms["string_table"]
by_lib = {l["debug_name"]: {a: st[l["symbol_table"][i]["symbol"]] for a, i in l["known_addresses"]} for l in syms["data"]}
hit = total = 0.0
for t in prof["threads"]:
    fr, fu, rs, sk = t["frameTable"], t["funcTable"], t["resourceTable"], t["stackTable"]
    match = {}
    def m(f):
        if f not in match:
            r = fu["resource"][fr["func"][f]]
            lib = prof["libs"][rs["lib"][r]]["debugName"] if r is not None and r >= 0 else "?"
            name = by_lib.get(lib, {}).get(fr["address"][f], "")
            match[f] = any(p in name for p in pats)
        return match[f]
    s = t["samples"]
    for stack, w in zip(s["stack"], s.get("threadCPUDelta") or [1] * s["length"]):
        if stack is None or not w: continue
        total += w; x = stack
        while x is not None:
            if m(sk["frame"][x]): hit += w; break
            x = sk["prefix"][x]
print(f"{hit/1e6:.2f} s of {total/1e6:.2f} s ({100*hit/total:.1f} %)")
