//! ARRASTAR DA janela da Carta para FORA (a bin do Media Composer, o painel Project do Premiere) no WINDOWS — o AAF
//! como ENVELOPE, o mesmo do Mac (`arrasto_saida_mac.rs`; serviço `cicloassist/carta/arrasto_saida.py`).
//!
//! ## Por que nativo (2026-11-30)
//!
//! O WebView2 (como o WebKit) não entrega um ARQUIVO a outro programa a partir de uma página http, e a página da Carta
//! não tem IPC. ⇒ a PÁGINA só arma (`window.cartaArrastoSaida`, no botão apertado sobre uma timeline); quem arrasta é a
//! janela. Pilotado antes deste módulo: o gesto ficava preso na Carta (o fantasma interno parado na borda) e o envelope
//! nunca saía.
//!
//! ## Como
//!
//! - O WebView2 é OUTRO processo: o mouse dentro dele não passa pela nossa janela. Um gancho de mouse de BAIXO NÍVEL
//!   (`WH_MOUSE_LL`, instalado na thread da interface, que tem o laço de mensagens) vê o botão apertado com a JANELA DA
//!   CARTA sob o ponteiro e o gesto passar do limiar de arrasto do sistema (`SM_CXDRAG`/`SM_CYDRAG`).
//! - Aí lê `window.cartaArrastoSaida` (`ExecuteScript`); com um caminho e o botão AINDA apertado, `SHDoDragDrop` do
//!   arquivo, com o objeto de dados do próprio shell (`IShellItem` → `BHID_DataObject`): o mesmo que o Explorer arrasta
//!   (`CF_HDROP` + a lista do shell), com a imagem do arquivo no cursor. Só COPIAR: o envelope nunca é movido.
//! - Ao terminar, `cartaArrastoSoltou(operação)` (0 = recusado), como no Mac. A página continua sem IPC: a janela só LÊ
//!   uma variável e CHAMA uma função dela.
//! - ⛔ A Carta é também ALVO de arrasto (`arrasto_win`, o "mandar"): durante o nosso arrasto ela recusa tudo
//!   (`saindo()`), senão o envelope cairia de volta nela.
//! - O gancho nasce com a primeira janela da Carta e fica; sem janela (`esquecer`) ele não age. O custo é um teste de
//!   flag por evento de mouse.

use std::sync::atomic::{AtomicBool, AtomicI32, AtomicIsize, Ordering};
use std::sync::{Mutex, OnceLock};

use webview2_com::ExecuteScriptCompletedHandler;
use windows::core::{HSTRING, PCWSTR};
use windows::Win32::Foundation::{HWND, LPARAM, LRESULT, WPARAM};
use windows::Win32::System::Com::IDataObject;
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::Ole::{DROPEFFECT, DROPEFFECT_COPY};
use windows::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, VK_LBUTTON};
use windows::Win32::UI::Shell::{IShellItem, SHCreateItemFromParsingName, BHID_DataObject};
use windows::Win32::UI::WindowsAndMessaging::{
    CallNextHookEx, GetAncestor, GetSystemMetrics, SetWindowsHookExW, WindowFromPoint, GA_ROOT, MSLLHOOKSTRUCT,
    SM_CXDRAG, SM_CYDRAG, WH_MOUSE_LL, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEMOVE,
};

use crate::registro::registrar;

static APP: OnceLock<tauri::AppHandle> = OnceLock::new();
static WEBVIEW: Mutex<Option<tauri::Webview>> = Mutex::new(None);
/// A janela de topo da Carta (0 = sem janela: o gancho não age).
static TOPO: AtomicIsize = AtomicIsize::new(0);
static GANCHO: AtomicIsize = AtomicIsize::new(0);
/// O botão foi apertado COM a Carta sob o ponteiro, e onde.
static APERTADO: AtomicBool = AtomicBool::new(false);
static X0: AtomicI32 = AtomicI32::new(0);
static Y0: AtomicI32 = AtomicI32::new(0);
/// Uma pergunta à página por vez, e um arrasto por gesto.
static PERGUNTANDO: AtomicBool = AtomicBool::new(false);
static INICIADO: AtomicBool = AtomicBool::new(false);
/// O nosso arrasto está no ar: a Carta, como ALVO, recusa (`arrasto_win`).
static SAINDO: AtomicBool = AtomicBool::new(false);

/// `SHDoDragDrop` devolve este SUCESSO quando o alvo aceitou o soltar (o `windows` o engole no `Ok`).
const DRAGDROP_S_DROP: i32 = 0x0004_0100;

pub(crate) fn saindo() -> bool {
    SAINDO.load(Ordering::SeqCst)
}

/// Liga o arrasto para fora na janela da Carta (chamar a cada janela nova: ela troca a anterior).
pub fn instalar(app: &tauri::AppHandle, janela: &tauri::WebviewWindow) {
    let _ = APP.set(app.clone());
    *WEBVIEW.lock().unwrap() = Some(janela.as_ref().clone());
    if let Ok(h) = janela.hwnd() {
        TOPO.store(h.0 as isize, Ordering::SeqCst);
    }
    if GANCHO.load(Ordering::SeqCst) != 0 {
        return;
    }
    // ⚠️ o gancho é da thread que o instala, e ela precisa de um laço de mensagens: a da interface
    let _ = app.run_on_main_thread(|| unsafe {
        if GANCHO.load(Ordering::SeqCst) != 0 {
            return;
        }
        let modulo = GetModuleHandleW(PCWSTR::null()).ok().map(|m| m.into());
        match SetWindowsHookExW(WH_MOUSE_LL, Some(gancho), modulo, 0) {
            Ok(h) => {
                GANCHO.store(h.0 as isize, Ordering::SeqCst);
                registrar("carta: arrasto para fora (windows) ligado");
            }
            Err(e) => registrar(&format!("carta: arrasto para fora (windows) sem gancho: {e}")),
        }
    });
}

/// Esquece a janela (ela fechou): o gancho fica, mas não age sem janela.
pub fn esquecer() {
    TOPO.store(0, Ordering::SeqCst);
    APERTADO.store(false, Ordering::SeqCst);
    *WEBVIEW.lock().unwrap() = None;
}

unsafe extern "system" fn gancho(codigo: i32, w: WPARAM, l: LPARAM) -> LRESULT {
    if codigo >= 0 && TOPO.load(Ordering::SeqCst) != 0 && !SAINDO.load(Ordering::SeqCst) {
        let m = &*(l.0 as *const MSLLHOOKSTRUCT);
        match w.0 as u32 {
            WM_LBUTTONDOWN => {
                let sob = GetAncestor(WindowFromPoint(m.pt), GA_ROOT);
                let na_carta = sob.0 as isize == TOPO.load(Ordering::SeqCst);
                APERTADO.store(na_carta, Ordering::SeqCst);
                INICIADO.store(false, Ordering::SeqCst);
                X0.store(m.pt.x, Ordering::SeqCst);
                Y0.store(m.pt.y, Ordering::SeqCst);
            }
            WM_LBUTTONUP => {
                APERTADO.store(false, Ordering::SeqCst);
            }
            WM_MOUSEMOVE => {
                if APERTADO.load(Ordering::SeqCst) && !INICIADO.load(Ordering::SeqCst) {
                    let dx = (m.pt.x - X0.load(Ordering::SeqCst)).abs();
                    let dy = (m.pt.y - Y0.load(Ordering::SeqCst)).abs();
                    if (dx > GetSystemMetrics(SM_CXDRAG) || dy > GetSystemMetrics(SM_CYDRAG))
                        && !PERGUNTANDO.swap(true, Ordering::SeqCst)
                    {
                        // ⛔ nada demorado DENTRO do gancho (o Windows o desliga se passar do prazo): só agenda
                        match APP.get() {
                            Some(app) => {
                                if app.run_on_main_thread(perguntar_a_pagina).is_err() {
                                    PERGUNTANDO.store(false, Ordering::SeqCst);
                                }
                            }
                            None => PERGUNTANDO.store(false, Ordering::SeqCst),
                        }
                    }
                }
            }
            _ => {}
        }
    }
    CallNextHookEx(None, codigo, w, l)
}

fn botao_apertado() -> bool {
    unsafe { (GetAsyncKeyState(VK_LBUTTON.0 as i32) as u16 & 0x8000) != 0 }
}

/// Lê `window.cartaArrastoSaida`; com um caminho e o botão ainda apertado, inicia o arrasto. Sem caminho (a página
/// ainda armando — leva até ~1 s), o próximo movimento pergunta de novo, como no Mac.
fn perguntar_a_pagina() {
    let Some(wv) = WEBVIEW.lock().unwrap().clone() else {
        PERGUNTANDO.store(false, Ordering::SeqCst);
        return;
    };
    let pediu = wv.with_webview(|pw| unsafe {
        let pronto = ExecuteScriptCompletedHandler::create(Box::new(|_erro, resultado: String| {
            PERGUNTANDO.store(false, Ordering::SeqCst);
            let caminho: String = serde_json::from_str(&resultado).unwrap_or_default();
            if caminho.is_empty() || !botao_apertado() || !APERTADO.load(Ordering::SeqCst) {
                return Ok(());
            }
            if INICIADO.swap(true, Ordering::SeqCst) {
                return Ok(());
            }
            // ⛔ fora do tratador do WebView2: o `SHDoDragDrop` roda um laço modal até o soltar
            if let Some(app) = APP.get() {
                if app.run_on_main_thread(move || iniciar(&caminho)).is_err() {
                    INICIADO.store(false, Ordering::SeqCst);
                }
            }
            Ok(())
        }));
        let feito = pw
            .controller()
            .CoreWebView2()
            .and_then(|c| c.ExecuteScript(&HSTRING::from("window.cartaArrastoSaida || ''"), &pronto));
        if feito.is_err() {
            PERGUNTANDO.store(false, Ordering::SeqCst);
        }
    });
    if pediu.is_err() {
        PERGUNTANDO.store(false, Ordering::SeqCst);
    }
}

fn iniciar(caminho: &str) {
    if !botao_apertado() {
        INICIADO.store(false, Ordering::SeqCst);
        return;
    }
    let topo = HWND(TOPO.load(Ordering::SeqCst) as _);
    SAINDO.store(true, Ordering::SeqCst);
    registrar(&format!("carta: arrasto para fora começou ({caminho})"));
    let (hr, efeito) = unsafe { arrastar_arquivo(topo, caminho) };
    SAINDO.store(false, Ordering::SeqCst);
    APERTADO.store(false, Ordering::SeqCst);
    INICIADO.store(false, Ordering::SeqCst);
    // o alvo ACEITOU (`DRAGDROP_S_DROP`): a operação dele, ou 1 se ele não disse (o serviço confere se um NLE pegou o
    // envelope e diz "nenhum NLE pegou" depois de 30 s — o falso positivo não engana ninguém)
    let operacao = if hr == DRAGDROP_S_DROP { efeito.0.max(1) } else { 0 };
    registrar(&format!(
        "carta: arrasto para fora terminou (hr {hr:#x}, efeito {}, operação {operacao})",
        efeito.0
    ));
    if let Some(wv) = WEBVIEW.lock().unwrap().clone() {
        let _ = wv.eval(format!("window.cartaArrastoSoltou && window.cartaArrastoSoltou({operacao})"));
    }
}

/// O `SHDoDragDrop` do arquivo `caminho`; (HRESULT, efeito). Erro antes do gesto = (código do erro, nenhum).
unsafe fn arrastar_arquivo(dono: HWND, caminho: &str) -> (i32, DROPEFFECT) {
    windows_core::link!("shell32.dll" "system" fn SHDoDragDrop(hwnd : HWND, pdata : * mut core::ffi::c_void,
        pdsrc : * mut core::ffi::c_void, dweffect : DROPEFFECT, pdweffect : *mut DROPEFFECT) -> windows_core::HRESULT);
    use windows::core::Interface;
    let item: IShellItem = match SHCreateItemFromParsingName(&HSTRING::from(caminho), None) {
        Ok(i) => i,
        Err(e) => {
            registrar(&format!("carta: o envelope não virou item do shell: {e}"));
            return (e.code().0, DROPEFFECT(0));
        }
    };
    let dados: IDataObject = match item.BindToHandler(None, &BHID_DataObject) {
        Ok(d) => d,
        Err(e) => {
            registrar(&format!("carta: o envelope sem objeto de dados: {e}"));
            return (e.code().0, DROPEFFECT(0));
        }
    };
    let mut efeito = DROPEFFECT(0);
    let hr = SHDoDragDrop(dono, dados.as_raw(), std::ptr::null_mut(), DROPEFFECT_COPY, &mut efeito);
    (hr.0, efeito)
}
