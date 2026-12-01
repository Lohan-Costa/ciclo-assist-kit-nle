"""Lê do MC (pelo ARO) todos os menus, itens e o nicknum de cada um. Saída: JSON em stdout."""
import json, re, sys
from aro_win import falar

def campos(resp):
    d = {}
    for m in re.finditer(r'OUT\[\d+\] (?:int|bool|str|obj) "(\w+)" = (".*"|-?\d+)', resp):
        v = m.group(2)
        d[m.group(1)] = v[1:-1] if v.startswith('"') else int(v)
    return d

def esc(s): return s.replace(" ", "%20")

bt = campos(falar("CALL global GetBartender 0"))["ABartender"]
n = campos(falar(f"CALL ABartender GetMenuCount {bt}"))["count"]
menus = []
for i in range(1, n + 1):
    nome = campos(falar(f"CALL ABartender GetMenuName {bt} menuIndex={i}")).get("menuName", "")
    c = campos(falar(f"CALL ABartender GetMenuItemCount {bt} menuName=s:{esc(nome)}")).get("count", 0)
    itens = []
    for j in range(1, c + 1):
        it = campos(falar(f"CALL ABartender GetMenuItemName {bt} menuName=s:{esc(nome)} menuItemIndex={j}")).get("menuItemName", "")
        if not it or it == "-":
            itens.append({"i": j, "nome": it}); continue
        st = campos(falar(f"CALL ABartender GetMenuItemState {bt} menuName=s:{esc(nome)} itemName=s:{esc(it)}"))
        itens.append({"i": j, "nome": it, **{k: st.get(k) for k in ("found", "enabled", "checked", "submenu", "nicknum")}})
    menus.append({"menu": nome, "itens": itens})
sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps(menus, ensure_ascii=False, indent=1))
