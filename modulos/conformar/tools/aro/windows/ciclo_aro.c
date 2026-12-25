/*
 * O ARO do Media Composer no WINDOWS — a nossa AvidRemoteObjects364.dll (Ciclo Assist, 2026-11-30, laboratório).
 *
 * O MC tem um servidor interno de automação de testes, o ARO (AvidRemoteObjects, "AvidSatin"). O transporte é uma DLL
 * que a Avid não distribui. No MC 2021.12.10 (Windows) o carregador (exe +0x9c0030, medido):
 *     SHGetFolderPathW(CSIDL_PROGRAM_FILES_COMMON) + L"\Avid\ARO\AvidRemoteObjects364.dll" -> LoadLibraryW
 *     ARO_VersionNumber() >= 2014  ->  ARO_Init(&servidor) == 0  ->  ARO_Release guardado
 *     servidor->vtable[1](porta=12345, 0) == 0  ->  RegisterClasses (as ~740 funções, por tabelas {nome, função})
 * e só roda com -arotcpport / C:\AvidSatin\params\AROStartupOptions.txt, ou pelo comando de console "AROstart <porta>".
 *
 * Esta DLL serve dos dois jeitos:
 *   - INSTALADA no caminho acima (precisa de administrador uma vez): o MC a carrega quando o ARO sobe;
 *   - INJETADA no MC aberto (mesmo usuário, sem administrador — aro_win.py): ela desvia o LoadLibraryW do exe para si
 *     mesma e chama o MC_AROstart(porta) na thread principal (só no build medido, com o prólogo conferido).
 *
 * O contrato (MC 2021.12.10 Windows; = o do Mac 25.12 com o índice -1, a ABI do MSVC tem um destrutor só):
 *   função ARO:  f(AROincoming *in, AROserver *srv, AROoutgoing *out)
 *   in:   [1]=NumArgs  [18]=IntArg(nome)  [30]=StringArg(nome)  [34]=AlvoID  [37]=FimDaLeitura
 *   srv:  [1]=Start(porta,flag)  [13]=RegisterObject(classe,obj,&id)  [14]=LookupObject(id,&obj)  [31]=Pending
 *   out:  [1]=AddBool [2]=AddInt [10]=AddString [12]=AddObjectID [16]=Finish [19]=AddError  (valor, nome)
 * Tudo o que não está acima é ESCUTA: registra no log e devolve 0 — o próprio MC mostra o resto do contrato.
 *
 * Transporte: TCP 127.0.0.1:17890 (ARO_PORTA), uma linha por comando, resposta terminada em "END":
 *   PING | CLASSES | METODOS <classe> | CALL <classe> <metodo> <alvo> [nome=valor ...] | LOG <n> | RESET
 * O trabalho roda na THREAD PRINCIPAL: a janela principal do MC é subclassificada e recebe uma mensagem registrada
 * (o equivalente do dispatch_async para a main do Mac). Falha dentro de uma função do MC vira dado (SEH).
 *
 * Log: %LOCALAPPDATA%\CicloAssist\aro\aro.log.  Compilar: compilar.bat.
 */

#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <shlobj.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <share.h>

#pragma comment(lib, "ws2_32.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "version.lib")
#pragma comment(lib, "shell32.lib")

#define ARO_VERSAO 2021
#define ARO_PORTA 17890
#define BUILD_MEDIDO L"21.12.10.56256"
#define RVA_AROSTART 0x9be8b4u /* MC_AROstart(int porta) no build medido */
static const unsigned char PROLOGO_AROSTART[] = {0x48, 0x89, 0x5c, 0x24, 0x08, 0x57, 0x48, 0x83, 0xec, 0x20};

/* ---------------------------------------------------------------- log ------ */

static CRITICAL_SECTION g_log_cs;
static FILE *g_log = NULL;
static HMODULE g_eu = NULL;
static UINT_PTR g_exe_ini = 0, g_exe_fim = 0;

static void registrar(const char *fmt, ...) {
    EnterCriticalSection(&g_log_cs);
    if (!g_log) {
        wchar_t pasta[MAX_PATH], arq[MAX_PATH];
        DWORD n = GetEnvironmentVariableW(L"LOCALAPPDATA", pasta, MAX_PATH);
        if (n && n < MAX_PATH) {
            _snwprintf_s(arq, MAX_PATH, _TRUNCATE, L"%s\\CicloAssist", pasta);
            CreateDirectoryW(arq, NULL);
            _snwprintf_s(arq, MAX_PATH, _TRUNCATE, L"%s\\CicloAssist\\aro", pasta);
            CreateDirectoryW(arq, NULL);
            _snwprintf_s(arq, MAX_PATH, _TRUNCATE, L"%s\\CicloAssist\\aro\\aro.log", pasta);
            g_log = _wfsopen(arq, L"a", _SH_DENYNO);
        }
    }
    if (g_log) {
        SYSTEMTIME st;
        GetLocalTime(&st);
        fprintf(g_log, "%02d:%02d:%02d.%03d [%lu] ", st.wHour, st.wMinute, st.wSecond, st.wMilliseconds,
                GetCurrentThreadId());
        va_list ap;
        va_start(ap, fmt);
        vfprintf(g_log, fmt, ap);
        va_end(ap);
        fputc('\n', g_log);
        fflush(g_log);
    }
    LeaveCriticalSection(&g_log_cs);
}

/* Descreve um valor de argumento: string ASCII legível entre aspas; senão número (decimal se pequeno). */
static void descrever(INT_PTR v, char *buf, size_t n) {
    if (v > 0x10000 && v < 0x7fffffffffffLL) {
        __try {
            const unsigned char *p = (const unsigned char *)v;
            size_t k = 0;
            while (k < 200 && p[k] >= 32 && p[k] < 127) k++;
            if (k >= 2 && p[k] == 0) { _snprintf_s(buf, n, _TRUNCATE, "\"%.*s\"", (int)k, (const char *)p); return; }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
    }
    if (v > -100000 && v < 100000) _snprintf_s(buf, n, _TRUNCATE, "%lld", (long long)v);
    else if (v >= (INT_PTR)g_exe_ini && v < (INT_PTR)g_exe_fim)
        _snprintf_s(buf, n, _TRUNCATE, "exe+%#llx", (unsigned long long)(v - (INT_PTR)g_exe_ini));
    else _snprintf_s(buf, n, _TRUNCATE, "%#llx", (unsigned long long)v);
}

static int e_string(INT_PTR v) {
    if (v <= 0x10000 || v >= 0x7fffffffffffLL) return 0;
    __try {
        const unsigned char *p = (const unsigned char *)v;
        size_t k = 0;
        while (k < 128 && p[k] >= 32 && p[k] < 127) k++;
        return k >= 1 && p[k] == 0;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}
static int e_codigo_do_exe(INT_PTR v) { return v >= (INT_PTR)g_exe_ini && v < (INT_PTR)g_exe_fim; }

/* ----------------------------------------------- objetos id <-> ponteiro --- */
/* Só a thread principal mexe (dentro das chamadas). id é 1-based e estável enquanto não houver RESET. */

#define MAX_OBJ 16384
static void *g_obj[MAX_OBJ];
static int g_nobj = 0;

static int obj_registrar(void *p) {
    for (int i = 1; i <= g_nobj; i++)
        if (g_obj[i] == p) return i;
    if (g_nobj + 1 >= MAX_OBJ) return 0;
    g_obj[++g_nobj] = p;
    return g_nobj;
}
static void *obj_achar(int id) { return (id > 0 && id <= g_nobj) ? g_obj[id] : NULL; }

/* ----------------------------------------------- classes registradas ------ */

typedef struct {
    char nome[96];
    void **tabela;  /* pares {const char* nome, função} terminados em {0,0}; ou NULL se vieram um a um */
    int slot;       /* o slot do srv pelo qual chegou */
} Classe;
#define MAX_CLASSES 256
static Classe g_classes[MAX_CLASSES];
static int g_nclasses = 0;

typedef struct { char classe[96]; char nome[96]; void *fn; } Metodo1; /* registrado um a um (ex.: srv[9]) */
#define MAX_M1 512
static Metodo1 g_m1[MAX_M1];
static int g_nm1 = 0;

static int e_tabela(INT_PTR v) {
    if (v <= 0x10000 || v >= 0x7fffffffffffLL) return 0;
    __try {
        void **t = (void **)v;
        return e_string((INT_PTR)t[0]) && e_codigo_do_exe((INT_PTR)t[1]);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}

static void *buscar(const char *classe, const char *metodo) {
    for (int c = 0; c < g_nclasses; c++) {
        if (classe && strcmp(g_classes[c].nome, classe) != 0) continue;
        void **t = g_classes[c].tabela;
        if (!t) continue;
        for (int k = 0; k < 2048 && t[2 * k]; k++)
            if (strcmp((const char *)t[2 * k], metodo) == 0) return t[2 * k + 1];
    }
    for (int i = 0; i < g_nm1; i++)
        if ((!classe || strcmp(g_m1[i].classe, classe) == 0) && strcmp(g_m1[i].nome, metodo) == 0) return g_m1[i].fn;
    return NULL;
}

/* -------------------------------------------------------- o servidor ------- */

static struct {
    void *vtable;
    INT_PTR campos[0x100]; /* o MC grava em +8/+0x10 os ponteiros de log/depuração */
} g_srv;
static volatile LONG g_iniciado = 0; /* ARO_Init aceito */
static volatile LONG g_started = 0;  /* srv[1] Start chamado */
static int g_porta_mc = 0;

static INT_PTR srv_log(int i, void *s, INT_PTR a, INT_PTR b, INT_PTR c, INT_PTR d);
static INT_PTR in_log(int i, void *s, INT_PTR a, INT_PTR b, INT_PTR c, INT_PTR d);
static INT_PTR out_log(int i, void *s, INT_PTR a, INT_PTR b, INT_PTR c, INT_PTR d);
#include "aro_stubs_win.h"

static int g_cont_srv[128];

static INT_PTR srv_log(int i, void *s, INT_PTR a, INT_PTR b, INT_PTR c, INT_PTR d) {
    (void)s;
    if (i == 1) { /* Start(porta, flag) */
        g_porta_mc = (int)a;
        InterlockedExchange(&g_started, 1);
        registrar("srv[1] Start(porta=%d, flag=%lld) -> 0", (int)a, (long long)b);
        return 0;
    }
    if (i == 13) { /* RegisterObject(classe, obj, int *id) */
        int id = obj_registrar((void *)b);
        if (c) __try { *(int *)c = id; } __except (EXCEPTION_EXECUTE_HANDLER) {}
        return 0;
    }
    if (i == 14) { /* LookupObject(id, void **obj) */
        void *o = obj_achar((int)a);
        if (b) __try { *(void **)b = o; } __except (EXCEPTION_EXECUTE_HANDLER) {}
        return 0;
    }
    /* o registro (medido no 21.12.10, 2026-11-30):
     *   srv[6](classe, mãe, tabela)   srv[7](classe, tabela)   srv[12](tabela) = funções GLOBAIS (sem classe)
     *   srv[9](classe, nome, função)  srv[11](nome, função) = um método / uma global avulsos
     * a tabela = pares {const char* nome, função} terminados em {0,0}. */
    int capturou = 0;
    const char *nome_cl = NULL;
    INT_PTR tab = 0;
    if (i == 6 && e_string(a) && e_tabela(c)) { nome_cl = (const char *)a; tab = c; }
    else if (i == 7 && e_string(a) && e_tabela(b)) { nome_cl = (const char *)a; tab = b; }
    else if (i == 12 && e_tabela(a)) { nome_cl = "global"; tab = a; }
    if (tab && g_nclasses < MAX_CLASSES) {
        Classe *cl = &g_classes[g_nclasses++];
        _snprintf_s(cl->nome, sizeof cl->nome, _TRUNCATE, "%s", nome_cl);
        cl->tabela = (void **)tab;
        cl->slot = i;
        capturou = 1;
    }
    if (!capturou && i == 9 && e_string(a) && e_string(b) && e_codigo_do_exe(c) && g_nm1 < MAX_M1) {
        Metodo1 *m = &g_m1[g_nm1++];
        _snprintf_s(m->classe, sizeof m->classe, _TRUNCATE, "%s", (const char *)a);
        _snprintf_s(m->nome, sizeof m->nome, _TRUNCATE, "%s", (const char *)b);
        m->fn = (void *)c;
        capturou = 2;
    }
    if (!capturou && i == 11 && e_string(a) && e_codigo_do_exe(b) && g_nm1 < MAX_M1) {
        Metodo1 *m = &g_m1[g_nm1++];
        _snprintf_s(m->classe, sizeof m->classe, _TRUNCATE, "global");
        _snprintf_s(m->nome, sizeof m->nome, _TRUNCATE, "%s", (const char *)a);
        m->fn = (void *)b;
        capturou = 2;
    }
    int n = g_cont_srv[i]++;
    if (i == 3 && n >= 5) return 0; /* o log do MC a cada ~16 ms */
    if (n < 400 || capturou) {
        char da[256], db[256], dc[256], dd[256];
        descrever(a, da, sizeof da); descrever(b, db, sizeof db);
        descrever(c, dc, sizeof dc); descrever(d, dd, sizeof dd);
        if (i != 31 || n < 3)
            registrar("srv[%d](%s, %s, %s, %s)%s", i, da, db, dc, dd,
                      capturou == 1 ? "  <- CLASSE" : capturou == 2 ? "  <- METODO" : "");
    }
    return 0;
}

/* ------------------------------------ as interfaces de UMA chamada --------- */

typedef struct { char nome[64]; long long inteiro; char texto[1024]; int e_texto; } Arg;
typedef struct {
    char *buf; size_t len, cap;  /* a resposta, em texto */
    Arg args[32]; int nargs;
    int alvo;
    int objids[512]; int nobj;
    long long ints[64]; int nints; /* AddBool/AddInt/AddEnum, na ordem */
} Chamada;

static Chamada *g_ch = NULL; /* a chamada em curso (main thread) */
static int g_build_ok;

static void anexar(Chamada *ch, const char *fmt, ...) {
    if (!ch || !ch->buf) return;
    if (ch->len + 1 >= ch->cap) return;
    va_list ap;
    va_start(ap, fmt);
    int n = _vsnprintf_s(ch->buf + ch->len, ch->cap - ch->len, _TRUNCATE, fmt, ap);
    va_end(ap);
    if (n > 0) ch->len += (size_t)n;
    else ch->len = strlen(ch->buf);
}

static Arg *arg_achar(const char *nome) {
    if (!g_ch || !e_string((INT_PTR)nome)) return NULL;
    for (int i = 0; i < g_ch->nargs; i++)
        if (_stricmp(g_ch->args[i].nome, nome) == 0) return &g_ch->args[i];
    return NULL;
}

static INT_PTR in_log(int i, void *s, INT_PTR a, INT_PTR b, INT_PTR c, INT_PTR d) {
    (void)s; (void)b; (void)c; (void)d;
    char da[256];
    descrever(a, da, sizeof da);
    if (i == 34) return g_ch ? g_ch->alvo : 0;  /* o objeto alvo */
    if (i == 37) return 0;                       /* fim da leitura */
    if (i == 1) {                                /* quantos argumentos */
        anexar(g_ch, "IN[1] nargs -> %d\n", g_ch ? g_ch->nargs : 0);
        return g_ch ? g_ch->nargs : 0;
    }
    Arg *ar = arg_achar((const char *)a);
    if (i == 30) { /* argumento texto */
        const char *v = ar ? (ar->e_texto ? ar->texto : ar->texto) : "";
        anexar(g_ch, "IN[30] texto %s -> \"%s\"\n", da, v);
        return (INT_PTR)v;
    }
    long long v = ar ? ar->inteiro : 0;
    anexar(g_ch, "IN[%d] %s -> %lld%s\n", i, da, v, ar ? "" : " (padrao)");
    if (!ar) registrar("in[%d](%s) sem argumento -> 0", i, da);
    return (INT_PTR)v;
}

static INT_PTR out_log(int i, void *s, INT_PTR a, INT_PTR b, INT_PTR c, INT_PTR d) {
    (void)s;
    char da[512], db[256], dc[256], dd[256];
    if (i == 16) { anexar(g_ch, "OUT[16] FIM\n"); return 0; }
    if (i == 12) { /* AddObjectID(id, nome) */
        descrever(b, db, sizeof db);
        if (g_ch && g_ch->nobj < 512) g_ch->objids[g_ch->nobj++] = (int)a;
        anexar(g_ch, "OUT[12] obj %s = %d\n", db, (int)a);
        return 0;
    }
    if (i == 10) { /* AddString(str, nome) */
        descrever(b, db, sizeof db);
        const char *sv = "";
        if (a) __try { sv = (const char *)a; (void)strlen(sv); } __except (EXCEPTION_EXECUTE_HANDLER) { sv = "?"; }
        anexar(g_ch, "OUT[10] str %s = \"%s\"\n", db, sv);
        return 0;
    }
    if (i == 13) { /* AddEnum(tabela, valor, nome) */
        if (g_ch && g_ch->nints < 64) g_ch->ints[g_ch->nints++] = (long long)b;
    }
    if (i == 1 || i == 2) {
        if (g_ch && g_ch->nints < 64) g_ch->ints[g_ch->nints++] = (long long)(int)a;
        descrever(b, db, sizeof db);
        anexar(g_ch, "OUT[%d] %s %s = %lld\n", i, i == 1 ? "bool" : "int", db, (long long)(int)a);
        return 0;
    }
    descrever(a, da, sizeof da); descrever(b, db, sizeof db);
    descrever(c, dc, sizeof dc); descrever(d, dd, sizeof dd);
    anexar(g_ch, "OUT[%d] (%s, %s, %s, %s)\n", i, da, db, dc, dd);
    return 0;
}

typedef INT_PTR (*aro_fn)(void *in, void *srv, void *out);

static int chamar(aro_fn fn, Chamada *ch, const char *rotulo) {
    struct { void *vtable; } in = {in_vtable}, out = {out_vtable};
    g_ch = ch;
    int rc = 0;
    DWORD codigo = 0;
    __try {
        fn(&in, &g_srv, &out);
    } __except (codigo = GetExceptionCode(), EXCEPTION_EXECUTE_HANDLER) {
        rc = -2;
    }
    g_ch = NULL;
    if (rc) {
        anexar(ch, "ERR FALHA %#lx em %s\n", codigo, rotulo);
        registrar("!! FALHA %#lx em %s", codigo, rotulo);
    }
    return rc;
}

/* ------------------------------------------- a tarefa na thread principal - */

typedef struct {
    char linha[4096];
    char *resp; size_t cap;
    HANDLE feito;
} Tarefa;

static void separar_args(Chamada *ch, char *resto) {
    char *ctx = NULL;
    for (char *tok = strtok_s(resto, " ", &ctx); tok && ch->nargs < 32; tok = strtok_s(NULL, " ", &ctx)) {
        char *eq = strchr(tok, '=');
        if (!eq) continue;
        *eq = 0;
        Arg *ar = &ch->args[ch->nargs++];
        _snprintf_s(ar->nome, sizeof ar->nome, _TRUNCATE, "%s", tok);
        const char *v = eq + 1;
        /* %20 vira espaço; "s:" força texto */
        char tmp[1024]; size_t k = 0;
        for (const char *p = v; *p && k < sizeof tmp - 1; p++) {
            if (p[0] == '%' && p[1] == '2' && p[2] == '0') { tmp[k++] = ' '; p += 2; }
            else tmp[k++] = *p;
        }
        tmp[k] = 0;
        if (tmp[0] == 's' && tmp[1] == ':') { _snprintf_s(ar->texto, sizeof ar->texto, _TRUNCATE, "%s", tmp + 2); ar->e_texto = 1; }
        else {
            _snprintf_s(ar->texto, sizeof ar->texto, _TRUNCATE, "%s", tmp);
            char *fim = NULL;
            ar->inteiro = _strtoi64(tmp, &fim, 0);
            ar->e_texto = !(fim && *fim == 0 && tmp[0]);
        }
    }
}

/* o callback do VisitLinks: cb(ctx, nível, ASourceClip*); devolver 0 CONTINUA (o VisitComps1 do Mac) */
static void *g_links[256];
static int g_nlinks = 0;
static unsigned char coletar_link(void *ctxp, unsigned char nivel, void *sc) {
    (void)ctxp; (void)nivel;
    if (sc && g_nlinks < 256) g_links[g_nlinks++] = sc;
    return 0;
}

/* Uma chamada ARO "silenciosa" (para uso interno): devolve 0 ok; preenche objids/ints. */
static int chamar_interno(const char *classe, const char *metodo, int alvo, Chamada *ch) {
    static char lixo[65536];
    memset(ch, 0, sizeof *ch);
    ch->buf = lixo; ch->cap = sizeof lixo; lixo[0] = 0;
    ch->alvo = alvo;
    aro_fn fn = (aro_fn)buscar(classe, metodo);
    if (!fn) return -1;
    return chamar(fn, ch, metodo);
}

static void hex_mob(Chamada *ch, const char *rot, const unsigned char *m) {
    anexar(ch, "%s ", rot);
    for (int k = 0; k < 32; k++) anexar(ch, "%02x", m[k]);
    anexar(ch, "\n");
}

/* SELMOB — o MESMO protocolo da dylib do Mac (aro_servidor.c), para o mesmo cliente (servico/aro.py) servir aos dois
 * sistemas: SEQ <MobID cru da sequência>, MOB <MobID cru> por master de segmento selecionado (sem repetir), COUNT n. */
static void fazer_selmob(Chamada *out) {
    if (!g_build_ok) { anexar(out, "ERR build nao medido\nEND\n"); return; }
    HMODULE ame = GetModuleHandleW(L"ameLibrary.dll");
    typedef void *(*mobid_t)(void *, unsigned char *);
    typedef void (*visit_t)(void *, unsigned char (*)(void *, unsigned char, void *), void *);
    mobid_t srcid = ame ? (mobid_t)GetProcAddress(ame, "?GetSrcMobID@ASourceClip@@UEAA?AU_aafMCMobID_t@@XZ") : NULL;
    mobid_t compid = ame ? (mobid_t)GetProcAddress(ame, "?GetMobID@AComposition@@QEBA?AU_aafMCMobID_t@@XZ") : NULL;
    visit_t visit = ame ? (visit_t)GetProcAddress(ame, "?VisitLinks@AComponent@@UEAAXP6AEPEAXEPEAVASourceClip@@@Z0@Z") : NULL;
    if (!srcid || !compid || !visit) { anexar(out, "ERR ameLibrary sem GetSrcMobID/GetMobID/VisitLinks\nEND\n"); return; }
    Chamada c;
    if (chamar_interno("MediaComposerApp", "TimelineWindow", 0, &c) != 0 || c.nobj < 1) {
        anexar(out, "ERR sem timeline\nEND\n"); return;
    }
    void *tl = obj_achar(c.objids[0]);
    void *comps[512]; int ncomp = 0;
    __try {
        void **vt = *(void ***)tl;
        short n = ((short (*)(void *))vt[139])(tl);
        for (int i = 1; i <= n && ncomp < 512; i++) {           /* 1-based (i=0 só vale com 1 selecionado) */
            void *p = ((void *(*)(void *, short, int *))vt[138])(tl, (short)i, NULL);
            if (p) comps[ncomp++] = p;
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) { anexar(out, "ERR FALHA na selecao %#lx\nEND\n", GetExceptionCode()); return; }
    unsigned char vistos[512][32]; int nv = 0, seq_ok = 0;
    for (int i = 0; i < ncomp; i++) {
        /* a sequência: subir até o grupo de trilhas de TIPO 0 (o efeito também é grupo de trilhas) */
        if (!seq_ok) {
            int atual = obj_registrar(comps[i]);
            for (int k = 0; k < 16; k++) {
                if (chamar_interno("AComponent", "GetParent", atual, &c) != 0 || c.nobj < 1 || !c.objids[0]) break;
                atual = c.objids[0];
                int tg = (chamar_interno("AComponent", "IsTrackGroup", atual, &c) == 0 && c.nints > 0) ? (int)c.ints[0] : 0;
                int tp = (chamar_interno("AComponent", "GetType", atual, &c) == 0 && c.nints > 0) ? (int)c.ints[0] : -1;
                if (tg == 1 && tp == 0) {
                    unsigned char m[64] = {0};
                    __try { compid(obj_achar(atual), m); hex_mob(out, "SEQ", m); seq_ok = 1; }
                    __except (EXCEPTION_EXECUTE_HANDLER) {}
                    break;
                }
            }
        }
        g_nlinks = 0;
        __try { visit(comps[i], coletar_link, NULL); } __except (EXCEPTION_EXECUTE_HANDLER) { continue; }
        for (int j = 0; j < g_nlinks; j++) {
            unsigned char m[64] = {0};
            __try { srcid(g_links[j], m); } __except (EXCEPTION_EXECUTE_HANDLER) { continue; }
            if (m[0] != 0x06 || m[1] != 0x0a || m[2] != 0x2b || m[3] != 0x34) continue; /* só MobID SMPTE */
            int ja = 0;
            for (int v = 0; v < nv; v++) if (memcmp(vistos[v], m, 32) == 0) { ja = 1; break; }
            if (ja || nv >= 512) continue;
            memcpy(vistos[nv++], m, 32);
            hex_mob(out, "MOB", m);
        }
    }
    anexar(out, "COUNT %d\nEND\n", nv);
}

static void executar(Tarefa *t) {
    Chamada ch;
    memset(&ch, 0, sizeof ch);
    ch.buf = t->resp; ch.cap = t->cap; ch.buf[0] = 0;
    char linha[4096];
    _snprintf_s(linha, sizeof linha, _TRUNCATE, "%s", t->linha);
    char *ctx = NULL;
    char *cmd = strtok_s(linha, " ", &ctx);
    if (!cmd) { anexar(&ch, "ERR vazio\nEND\n"); return; }

    if (_stricmp(cmd, "PING") == 0) {
        int nm = 0;
        for (int c = 0; c < g_nclasses; c++)
            for (int k = 0; g_classes[c].tabela && g_classes[c].tabela[2 * k]; k++) nm++;
        anexar(&ch, "PONG OK main=%d iniciado=%ld started=%ld porta_mc=%d classes=%d metodos=%d um_a_um=%d objetos=%d\nEND\n",
               1, g_iniciado, g_started, g_porta_mc, g_nclasses, nm, g_nm1, g_nobj);
    } else if (_stricmp(cmd, "CLASSES") == 0) {
        for (int c = 0; c < g_nclasses; c++) {
            int nm = 0;
            for (int k = 0; g_classes[c].tabela && g_classes[c].tabela[2 * k]; k++) nm++;
            anexar(&ch, "%s %d slot=%d\n", g_classes[c].nome, nm, g_classes[c].slot);
        }
        for (int i = 0; i < g_nm1; i++) anexar(&ch, "%s.%s (um a um)\n", g_m1[i].classe, g_m1[i].nome);
        anexar(&ch, "END\n");
    } else if (_stricmp(cmd, "METODOS") == 0) {
        char *cl = strtok_s(NULL, " ", &ctx);
        for (int c = 0; c < g_nclasses; c++) {
            if (cl && strcmp(g_classes[c].nome, cl) != 0) continue;
            for (int k = 0; g_classes[c].tabela && g_classes[c].tabela[2 * k]; k++)
                anexar(&ch, "%s.%s exe+%#llx\n", g_classes[c].nome, (const char *)g_classes[c].tabela[2 * k],
                       (unsigned long long)((UINT_PTR)g_classes[c].tabela[2 * k + 1] - g_exe_ini));
        }
        anexar(&ch, "END\n");
    } else if (_stricmp(cmd, "CALL") == 0) {
        char *cl = strtok_s(NULL, " ", &ctx);
        char *me = strtok_s(NULL, " ", &ctx);
        char *al = strtok_s(NULL, " ", &ctx);
        if (!cl || !me) { anexar(&ch, "ERR uso: CALL <classe|*> <metodo> <alvo> [nome=valor ...]\nEND\n"); return; }
        ch.alvo = al ? atoi(al) : 0;
        if (ctx && *ctx) separar_args(&ch, ctx);
        aro_fn fn = (aro_fn)buscar(strcmp(cl, "*") == 0 ? NULL : cl, me);
        if (!fn) { anexar(&ch, "ERR %s.%s nao registrado\nEND\n", cl, me); return; }
        if (ch.alvo && !obj_achar(ch.alvo)) anexar(&ch, "AVISO alvo %d desconhecido\n", ch.alvo);
        registrar("CALL %s.%s alvo=%d nargs=%d", cl, me, ch.alvo, ch.nargs);
        chamar(fn, &ch, me);
        anexar(&ch, "END\n");
    } else if (_stricmp(cmd, "CALLRVA") == 0) {
        /* CALLRVA <rva hex> <alvo> [nome=valor ...] — uma função ARO pelo endereço (as que nenhuma tabela nomeia) */
        char *rv = strtok_s(NULL, " ", &ctx);
        char *al = strtok_s(NULL, " ", &ctx);
        if (!rv) { anexar(&ch, "ERR uso: CALLRVA <rva> <alvo> [nome=valor ...]\nEND\n"); return; }
        UINT_PTR rva = (UINT_PTR)_strtoui64(rv, NULL, 16);
        if (!rva || g_exe_ini + rva >= g_exe_fim) { anexar(&ch, "ERR rva fora do exe\nEND\n"); return; }
        ch.alvo = al ? atoi(al) : 0;
        if (ctx && *ctx) separar_args(&ch, ctx);
        registrar("CALLRVA %#llx alvo=%d nargs=%d", (unsigned long long)rva, ch.alvo, ch.nargs);
        chamar((aro_fn)(g_exe_ini + rva), &ch, rv);
        anexar(&ch, "END\n");
    } else if (_stricmp(cmd, "PEEK") == 0) {
        /* PEEK <endereço hex | obj:N | exe:rva> <n bytes> */
        char *ad = strtok_s(NULL, " ", &ctx);
        char *nb = strtok_s(NULL, " ", &ctx);
        UINT_PTR p = 0;
        if (ad && _strnicmp(ad, "obj:", 4) == 0) p = (UINT_PTR)obj_achar(atoi(ad + 4));
        else if (ad && _strnicmp(ad, "exe:", 4) == 0) p = g_exe_ini + (UINT_PTR)_strtoui64(ad + 4, NULL, 16);
        else if (ad) p = (UINT_PTR)_strtoui64(ad, NULL, 16);
        int n = nb ? atoi(nb) : 64;
        if (n < 1 || n > 65536) n = 64;
        anexar(&ch, "ADDR %#llx\n", (unsigned long long)p);
        __try {
            const unsigned char *q = (const unsigned char *)p;
            for (int i = 0; i < n; i++) anexar(&ch, "%02x%s", q[i], (i % 32 == 31) ? "\n" : "");
            anexar(&ch, "\n");
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            anexar(&ch, "\nERR leitura falhou\n");
        }
        anexar(&ch, "END\n");
    } else if (_stricmp(cmd, "OBJ") == 0) {
        /* OBJ <id> -> o ponteiro e a vtable (rva no exe) ; OBJ new <hex> -> registra um ponteiro, devolve o id */
        char *a1 = strtok_s(NULL, " ", &ctx);
        char *a2 = strtok_s(NULL, " ", &ctx);
        if (a1 && _stricmp(a1, "new") == 0 && a2) {
            anexar(&ch, "ID %d\nEND\n", obj_registrar((void *)(UINT_PTR)_strtoui64(a2, NULL, 16)));
            return;
        }
        int id = a1 ? atoi(a1) : 0;
        void *o = obj_achar(id);
        UINT_PTR vt = 0;
        if (o) __try { vt = *(UINT_PTR *)o; } __except (EXCEPTION_EXECUTE_HANDLER) {}
        anexar(&ch, "OBJ %d ptr=%p vtable=%#llx%s\nEND\n", id, o,
               (unsigned long long)(vt >= g_exe_ini && vt < g_exe_fim ? vt - g_exe_ini : vt),
               vt >= g_exe_ini && vt < g_exe_fim ? " (rva)" : "");
    } else if (_stricmp(cmd, "SELMOB") == 0) {
        fazer_selmob(&ch);
    } else if (_stricmp(cmd, "SEL") == 0) {
        /* SEL <id da TimelineWindow>: a seleção lida DIRETO (o laço do TLW_GetSelComponents perde o último na
         * multi-seleção — Mac 25.12). vt[139]() = quantos; vt[138](i, NULL) = o i-ésimo (medido no 21.12.10). */
        char *a1 = strtok_s(NULL, " ", &ctx);
        if (!g_build_ok) { anexar(&ch, "ERR build nao medido (vtable da TimelineWindow)\nEND\n"); return; }
        void *tl = obj_achar(a1 ? atoi(a1) : 0);
        if (!tl) { anexar(&ch, "ERR alvo\nEND\n"); return; }
        __try {
            void **vt = *(void ***)tl;
            short n = ((short (*)(void *))vt[139])(tl);
            anexar(&ch, "NUMSEL %d\n", (int)n);
            for (int i = 0; i <= n && i < 2000; i++) {
                void *c = ((void *(*)(void *, short, int *))vt[138])(tl, (short)i, NULL);
                anexar(&ch, "COMP %d %d\n", i, c ? obj_registrar(c) : 0);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            anexar(&ch, "ERR FALHA %#lx\n", GetExceptionCode());
        }
        anexar(&ch, "END\n");
    } else if (_stricmp(cmd, "LINKS") == 0 || _stricmp(cmd, "MOBID") == 0) {
        /* LINKS <id>: AComponent::VisitLinks -> cada ASourceClip -> GetSrcMobID (o master da fonte, também dentro de
         * efeitos e collapse).  MOBID <id>: AComposition::GetMobID (a sequência). MobID CRU, 32 bytes = bytes_le. */
        int links = _stricmp(cmd, "LINKS") == 0;
        char *a1 = strtok_s(NULL, " ", &ctx);
        void *o = obj_achar(a1 ? atoi(a1) : 0);
        HMODULE ame = GetModuleHandleW(L"ameLibrary.dll");
        if (!o || !ame) { anexar(&ch, "ERR alvo/ameLibrary\nEND\n"); return; }
        typedef void *(*mobid_t)(void *, unsigned char *);
        mobid_t srcid = (mobid_t)GetProcAddress(ame, "?GetSrcMobID@ASourceClip@@UEAA?AU_aafMCMobID_t@@XZ");
        mobid_t compid = (mobid_t)GetProcAddress(ame, "?GetMobID@AComposition@@QEBA?AU_aafMCMobID_t@@XZ");
        typedef void (*visit_t)(void *, unsigned char (*)(void *, unsigned char, void *), void *);
        visit_t visit = (visit_t)GetProcAddress(ame, "?VisitLinks@AComponent@@UEAAXP6AEPEAXEPEAVASourceClip@@@Z0@Z");
        __try {
            if (!links) {
                unsigned char m[64] = {0};
                compid(o, m);
                anexar(&ch, "MOB ");
                for (int k = 0; k < 32; k++) anexar(&ch, "%02x", m[k]);
                anexar(&ch, "\n");
            } else {
                g_nlinks = 0;
                visit(o, coletar_link, NULL);
                for (int i = 0; i < g_nlinks; i++) {
                    unsigned char m[64] = {0};
                    srcid(g_links[i], m);
                    anexar(&ch, "MOB ");
                    for (int k = 0; k < 32; k++) anexar(&ch, "%02x", m[k]);
                    anexar(&ch, " clip=%d\n", obj_registrar(g_links[i]));
                }
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            anexar(&ch, "ERR FALHA %#lx\n", GetExceptionCode());
        }
        anexar(&ch, "END\n");
    } else if (_stricmp(cmd, "BASE") == 0) {
        anexar(&ch, "EXE %#llx %#llx\nEND\n", (unsigned long long)g_exe_ini, (unsigned long long)g_exe_fim);
    } else if (_stricmp(cmd, "RESET") == 0) {
        g_nobj = 0;
        anexar(&ch, "OK\nEND\n");
    } else {
        anexar(&ch, "ERR comando desconhecido: %s\nEND\n", cmd);
    }
}

static void ligar_aro_do_mc(void);

/* a janela principal subclassificada: a mensagem registrada roda a tarefa NA THREAD PRINCIPAL */
static UINT g_msg = 0;
static HWND g_hwnd = NULL;
static WNDPROC g_proc_velho = NULL;

static LRESULT CALLBACK nossa_proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    if (m == g_msg && g_msg) {
        if (w == 1) { ligar_aro_do_mc(); return 1; } /* o pedido de ligar o ARO */
        if (l) executar((Tarefa *)l);
        return 1;
    }
    return CallWindowProcW(g_proc_velho, h, m, w, l);
}

static BOOL CALLBACK achar_principal(HWND h, LPARAM l) {
    DWORD pid = 0;
    GetWindowThreadProcessId(h, &pid);
    if (pid != GetCurrentProcessId() || !IsWindowVisible(h) || GetWindow(h, GW_OWNER)) return TRUE;
    wchar_t titulo[256];
    GetWindowTextW(h, titulo, 256);
    /* ⛔ (2026-12-01) só a principal COM PROJETO ("Avid Media Composer … - <projeto>"): a tela de abertura também se
       chama "Avid Media Composer", e a DLL injetada durante a abertura se prendia a ela — que morre; dali em diante
       todo pedido dava "a thread principal nao respondeu". */
    if (wcsncmp(titulo, L"Avid Media Composer", 19) == 0 && wcsstr(titulo, L"Select Project") == NULL
        && wcsstr(titulo, L" - ") != NULL) {
        *(HWND *)l = h;
        return FALSE;
    }
    return TRUE;
}

static void reachar_principal(void) {
    /* a principal morreu (o MC trocou de projeto, ou era outra janela): achar a de agora e subclassificá-la */
    HWND h = NULL;
    EnumWindows(achar_principal, (LPARAM)&h);
    if (h && h != g_hwnd) {
        g_proc_velho = (WNDPROC)GetWindowLongPtrW(h, GWLP_WNDPROC);
        SetWindowLongPtrW(h, GWLP_WNDPROC, (LONG_PTR)nossa_proc);
        g_hwnd = h;
        registrar("janela principal %p subclassificada (de novo)", (void *)h);
    }
}

static int na_principal(Tarefa *t, DWORD prazo_ms) {
    if (!g_hwnd || !IsWindow(g_hwnd)) reachar_principal();
    if (!g_hwnd || !g_proc_velho) return 0;
    DWORD_PTR r = 0;
    if (!SendMessageTimeoutW(g_hwnd, g_msg, 0, (LPARAM)t, SMTO_NORMAL, prazo_ms, &r)) return 0;
    return (int)r;
}

/* -------------------------------------------------------- o socket -------- */

static DWORD WINAPI servir(LPVOID p) {
    (void)p;
    WSADATA wd;
    WSAStartup(MAKEWORD(2, 2), &wd);
    SOCKET esc = INVALID_SOCKET;
    for (int tent = 0; tent < 30; tent++) {
        esc = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
        BOOL excl = TRUE; /* ninguém mais binda a porta por cima (o allow_reuse do Windows) */
        setsockopt(esc, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, (const char *)&excl, sizeof excl);
        SetHandleInformation((HANDLE)esc, HANDLE_FLAG_INHERIT, 0); /* não vaza para os filhos do MC */
        struct sockaddr_in sa;
        memset(&sa, 0, sizeof sa);
        sa.sin_family = AF_INET;
        sa.sin_port = htons(ARO_PORTA);
        sa.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        if (bind(esc, (struct sockaddr *)&sa, sizeof sa) == 0 && listen(esc, 4) == 0) break;
        registrar("bind %d falhou (%d), tentativa %d", ARO_PORTA, WSAGetLastError(), tent);
        closesocket(esc);
        esc = INVALID_SOCKET;
        Sleep(1000);
    }
    if (esc == INVALID_SOCKET) { registrar("sem socket: desisti"); return 1; }
    registrar("escutando 127.0.0.1:%d", ARO_PORTA);

    size_t cap = 4 * 1024 * 1024;
    char *resp = (char *)malloc(cap);
    for (;;) {
        SOCKET c = accept(esc, NULL, NULL);
        if (c == INVALID_SOCKET) { Sleep(100); continue; }
        SetHandleInformation((HANDLE)c, HANDLE_FLAG_INHERIT, 0);
        char linha[4096];
        size_t n = 0;
        for (;;) {
            char ch;
            int r = recv(c, &ch, 1, 0);
            if (r <= 0) { n = (size_t)-1; break; }
            if (ch == '\n') break;
            if (ch != '\r' && n < sizeof linha - 1) linha[n++] = ch;
        }
        if (n != (size_t)-1) {
            linha[n] = 0;
            Tarefa t;
            memset(&t, 0, sizeof t);
            _snprintf_s(t.linha, sizeof t.linha, _TRUNCATE, "%s", linha);
            t.resp = resp; t.cap = cap; resp[0] = 0;
            if (_strnicmp(linha, "LOG", 3) == 0) {
                _snprintf_s(resp, cap, _TRUNCATE, "OK veja %%LOCALAPPDATA%%\\CicloAssist\\aro\\aro.log\nEND\n");
            } else if (!na_principal(&t, 20000)) {
                _snprintf_s(resp, cap, _TRUNCATE, "ERR a thread principal nao respondeu (janela=%p)\nEND\n", (void *)g_hwnd);
            }
            send(c, resp, (int)strlen(resp), 0);
        }
        closesocket(c);
    }
}

/* ---------------------------------------- o desvio do LoadLibraryW -------- */

typedef HMODULE(WINAPI *LoadLibraryW_t)(LPCWSTR);
static LoadLibraryW_t g_LoadLibraryW_real = NULL;

static HMODULE WINAPI nosso_LoadLibraryW(LPCWSTR nome) {
    if (nome) {
        size_t n = wcslen(nome);
        const wchar_t *alvo = L"AvidRemoteObjects364.dll";
        size_t na = wcslen(alvo);
        if (n >= na && _wcsicmp(nome + n - na, alvo) == 0) {
            registrar("LoadLibraryW(\"%ls\") -> esta DLL", nome);
            wchar_t eu[MAX_PATH];
            GetModuleFileNameW(g_eu, eu, MAX_PATH);
            return g_LoadLibraryW_real(eu); /* +1 na contagem; o MC acha os ARO_* em nós */
        }
    }
    return g_LoadLibraryW_real(nome);
}

static int desviar_iat(void) {
    HMODULE exe = GetModuleHandleW(NULL);
    BYTE *b = (BYTE *)exe;
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(b + ((IMAGE_DOS_HEADER *)b)->e_lfanew);
    IMAGE_DATA_DIRECTORY dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    IMAGE_IMPORT_DESCRIPTOR *imp = (IMAGE_IMPORT_DESCRIPTOR *)(b + dir.VirtualAddress);
    for (; imp->Name; imp++) {
        IMAGE_THUNK_DATA *nomes = (IMAGE_THUNK_DATA *)(b + imp->OriginalFirstThunk);
        IMAGE_THUNK_DATA *iat = (IMAGE_THUNK_DATA *)(b + imp->FirstThunk);
        for (; nomes->u1.AddressOfData; nomes++, iat++) {
            if (IMAGE_SNAP_BY_ORDINAL(nomes->u1.Ordinal)) continue;
            IMAGE_IMPORT_BY_NAME *ibn = (IMAGE_IMPORT_BY_NAME *)(b + nomes->u1.AddressOfData);
            if (strcmp((char *)ibn->Name, "LoadLibraryW") != 0) continue;
            DWORD velho;
            if (!VirtualProtect(&iat->u1.Function, sizeof(void *), PAGE_READWRITE, &velho)) return 0;
            g_LoadLibraryW_real = (LoadLibraryW_t)iat->u1.Function;
            iat->u1.Function = (ULONG_PTR)nosso_LoadLibraryW;
            VirtualProtect(&iat->u1.Function, sizeof(void *), velho, &velho);
            registrar("IAT: LoadLibraryW do exe desviado (%p)", (void *)&iat->u1.Function);
            return 1;
        }
    }
    return 0;
}

static void desfazer_iat(void) {
    if (!g_LoadLibraryW_real) return;
    HMODULE exe = GetModuleHandleW(NULL);
    BYTE *b = (BYTE *)exe;
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(b + ((IMAGE_DOS_HEADER *)b)->e_lfanew);
    IMAGE_DATA_DIRECTORY dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    IMAGE_IMPORT_DESCRIPTOR *imp = (IMAGE_IMPORT_DESCRIPTOR *)(b + dir.VirtualAddress);
    for (; imp->Name; imp++) {
        IMAGE_THUNK_DATA *iat = (IMAGE_THUNK_DATA *)(b + imp->FirstThunk);
        for (; iat->u1.Function; iat++)
            if (iat->u1.Function == (ULONG_PTR)nosso_LoadLibraryW) {
                DWORD velho;
                VirtualProtect(&iat->u1.Function, sizeof(void *), PAGE_READWRITE, &velho);
                iat->u1.Function = (ULONG_PTR)g_LoadLibraryW_real;
                VirtualProtect(&iat->u1.Function, sizeof(void *), velho, &velho);
                registrar("IAT: LoadLibraryW devolvido");
            }
    }
}

/* ---------------------------------------- o build medido e o AROstart ----- */

static int build_medido(void) {
    wchar_t exe[MAX_PATH];
    GetModuleFileNameW(NULL, exe, MAX_PATH);
    DWORD lixo = 0, n = GetFileVersionInfoSizeW(exe, &lixo);
    if (!n) return 0;
    void *buf = malloc(n);
    int ok = 0;
    VS_FIXEDFILEINFO *fi = NULL;
    UINT tam = 0;
    if (GetFileVersionInfoW(exe, 0, n, buf) && VerQueryValueW(buf, L"\\", (void **)&fi, &tam) && fi) {
        wchar_t v[64];
        _snwprintf_s(v, 64, _TRUNCATE, L"%u.%u.%u.%u", HIWORD(fi->dwFileVersionMS), LOWORD(fi->dwFileVersionMS),
                     HIWORD(fi->dwFileVersionLS), LOWORD(fi->dwFileVersionLS));
        ok = wcscmp(v, BUILD_MEDIDO) == 0;
        g_build_ok = ok;
        registrar("build do MC %ls %s o medido (%ls)", v, ok ? "==" : "!=", BUILD_MEDIDO);
    }
    free(buf);
    return ok;
}

typedef int (*arostart_t)(int porta);

/* Roda na thread principal (pela mensagem): liga o ARO do MC, que carrega "a DLL do caminho fixo" = nós. */
static void ligar_aro_do_mc(void) {
    if (g_iniciado) { registrar("ARO ja iniciado"); return; }
    BYTE *f = (BYTE *)GetModuleHandleW(NULL) + RVA_AROSTART;
    if (memcmp(f, PROLOGO_AROSTART, sizeof PROLOGO_AROSTART) != 0) { registrar("MC_AROstart: prologo nao confere"); return; }
    registrar("chamando MC_AROstart(12345) na principal...");
    int r = -1;
    __try { r = ((arostart_t)f)(12345); } __except (EXCEPTION_EXECUTE_HANDLER) { registrar("!! FALHA no MC_AROstart %#lx", GetExceptionCode()); }
    registrar("MC_AROstart -> %d (iniciado=%ld started=%ld classes=%d)", r, g_iniciado, g_started, g_nclasses);
}

static DWORD WINAPI iniciar(LPVOID p) {
    int injetada = (int)(INT_PTR)p;
    registrar("=== ciclo_aro carregada (%s), pid %lu", injetada ? "INJETADA" : "pelo MC", GetCurrentProcessId());
    HMODULE exe = GetModuleHandleW(NULL);
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)((BYTE *)exe + ((IMAGE_DOS_HEADER *)exe)->e_lfanew);
    g_exe_ini = (UINT_PTR)exe;
    g_exe_fim = g_exe_ini + nt->OptionalHeader.SizeOfImage;
    g_msg = RegisterWindowMessageW(L"CicloAssist.ARO.Tarefa");

    CreateThread(NULL, 0, servir, NULL, 0, NULL);

    /* a janela principal (espera até 120 s: o MC pode estar abrindo) */
    for (int i = 0; i < 1200 && !g_hwnd; i++) {
        HWND h = NULL;
        EnumWindows(achar_principal, (LPARAM)&h);
        if (h) {
            g_proc_velho = (WNDPROC)GetWindowLongPtrW(h, GWLP_WNDPROC);
            SetWindowLongPtrW(h, GWLP_WNDPROC, (LONG_PTR)nossa_proc);
            g_hwnd = h;
            registrar("janela principal %p subclassificada", (void *)h);
            break;
        }
        Sleep(100);
    }
    if (!g_hwnd) { registrar("sem janela principal"); return 1; }
    build_medido();

    if (injetada && !g_iniciado) {
        if (!build_medido()) { registrar("build nao medido: nao ligo o ARO (so o PING responde)"); return 0; }
        if (!desviar_iat()) { registrar("IAT: LoadLibraryW nao achado"); return 0; }
        DWORD_PTR r = 0;
        SendMessageTimeoutW(g_hwnd, g_msg, 1, 0, SMTO_NORMAL, 60000, &r);
        desfazer_iat();
    }
    return 0;
}

/* ------------------------------------------------ as exportações do ARO --- */

__declspec(dllexport) int ARO_VersionNumber(void) {
    registrar("ARO_VersionNumber -> %d", ARO_VERSAO);
    return ARO_VERSAO;
}

__declspec(dllexport) int ARO_Init(void **servidor) {
    registrar("ARO_Init(%p) -> aceito", (void *)servidor);
    memset(&g_srv, 0, sizeof g_srv);
    g_srv.vtable = srv_vtable;
    if (servidor) *servidor = &g_srv;
    InterlockedExchange(&g_iniciado, 1);
    return 0;
}

__declspec(dllexport) int ARO_Release(void *x) {
    registrar("ARO_Release(%p)", x);
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD motivo, LPVOID reservado) {
    (void)reservado;
    if (motivo == DLL_PROCESS_ATTACH) {
        static int uma_vez = 0;
        if (uma_vez++) return TRUE;
        g_eu = h;
        InitializeCriticalSection(&g_log_cs);
        DisableThreadLibraryCalls(h);
        /* injetada = carregada por alguém que não é o carregador do ARO; a env CICLO_ARO_PELO_MC não existe no MC,
         * então decidimos pelo caminho: no caminho fixo da Avid, é o MC quem carrega. */
        wchar_t eu[MAX_PATH];
        GetModuleFileNameW(h, eu, MAX_PATH);
        int pelo_mc = wcsstr(eu, L"\\Avid\\ARO\\") != NULL;
        CreateThread(NULL, 0, iniciar, (LPVOID)(INT_PTR)(!pelo_mc), 0, NULL);
    }
    return TRUE;
}

