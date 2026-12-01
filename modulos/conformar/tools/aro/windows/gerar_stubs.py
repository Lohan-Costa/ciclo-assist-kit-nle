"""Gera aro_stubs_win.h: uma função-escuta por slot de cada interface (srv 128, in 64, out 64).

Cada escuta repassa (índice, self, a1..a4) para srv_log/in_log/out_log, que decidem o que fazer. No x64 do MSVC
ler a4 além dos 4 registradores é seguro (espaço de sombra): vem lixo, que só aparece no log.
"""
import sys

saida = sys.argv[1] if len(sys.argv) > 1 else "aro_stubs_win.h"
linhas = ["/* gerado por gerar_stubs.py -- nao editar */"]
for nome, n in (("srv", 128), ("in", 64), ("out", 64)):
    for i in range(n):
        linhas.append(
            f"static INT_PTR {nome}_s{i}(void *s, INT_PTR a, INT_PTR b, INT_PTR c, INT_PTR d) "
            f"{{ return {nome}_log({i}, s, a, b, c, d); }}"
        )
    linhas.append(f"static void *{nome}_vtable[{n}] = {{")
    linhas.append(",".join(f"(void *){nome}_s{i}" for i in range(n)))
    linhas.append("};")
open(saida, "w", encoding="ascii").write("\n".join(linhas) + "\n")
