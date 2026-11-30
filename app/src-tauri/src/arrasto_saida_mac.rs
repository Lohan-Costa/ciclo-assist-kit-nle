//! ARRASTAR DA janela da Carta para FORA (a bin do Media Composer) no macOS — o AAF como ENVELOPE (decisão do autor,
//! 2026-11-27; plano `docs/plano/2026-11-27-carta-bilateral/`; serviço `cicloassist/carta/arrasto_saida.py`).
//!
//! ## Por que nativo (medido em 2026-11-27, MC 25.12, macOS 15.6.1 — banco `avid-panel-sdk/arrastar.md`)
//!
//! - O MC aceita na bin um ARQUIVO AAF solto (importa PARA DENTRO daquela bin); recusa o XML do MobID do arrasto
//!   interno vindo de outro processo, e ignora um `.avb`.
//! - O WebKit NÃO entrega `file://` como arquivo quando o arrasto sai de uma página http: o `text/uri-list` vira um
//!   tipo `dyn.…` e texto simples (a sonda viu). ⇒ a PÁGINA só arma; quem arrasta é a janela.
//!
//! ## Como
//!
//! A página (`carta.js`), no botão apertado sobre uma timeline, pede o envelope ao serviço e o guarda em
//! `window.cartaArrastoSaida`. Um MONITOR de eventos da janela vê o arrasto do mouse e lê essa variável
//! (`evaluateJavaScript`); com o caminho em mãos e o botão ainda apertado, inicia a sessão de arrasto do ARQUIVO
//! (`NSURL`) a partir da própria webview. Ao terminar, avisa a página: `cartaArrastoSoltou(operação)` (0 = recusado).
//! ⛔ A página continua sem IPC: a janela só LÊ uma variável e CHAMA uma função dela, como o `arrasto_mac` faz.

use std::cell::RefCell;

use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};

use block2::RcBlock;
use objc2::rc::Retained;
use objc2::runtime::{AnyClass, AnyObject, AnyProtocol, NSObject};
use objc2::{class, define_class, msg_send, AllocAnyThread, ClassType};
use objc2_foundation::{NSArray, NSPoint, NSRect, NSSize, NSString};

/// O WKWebView e o NSWindow da Carta (não retidos: vivem com a janela; zerados quando ela fecha — ver `instalar`).
static VISTA: AtomicUsize = AtomicUsize::new(0);
static JANELA: AtomicUsize = AtomicUsize::new(0);
static MONITOR_INSTALADO: AtomicBool = AtomicBool::new(false);
/// Uma pergunta à página por vez, e um arrasto por gesto.
static PERGUNTANDO: AtomicBool = AtomicBool::new(false);
static INICIADO: AtomicBool = AtomicBool::new(false);

const LEFT_MOUSE_DOWN: usize = 1;
const LEFT_MOUSE_UP: usize = 2;
const LEFT_MOUSE_DRAGGED: usize = 6;
const NS_DRAG_OPERATION_COPY: usize = 1;

thread_local! {
    /// O último evento de arrasto (a sessão precisa de um evento do mouse) e a fonte viva durante a sessão.
    static EVENTO: RefCell<Option<Retained<AnyObject>>> = const { RefCell::new(None) };
    static FONTE: RefCell<Option<Retained<Fonte>>> = const { RefCell::new(None) };
}

define_class!(
    #[unsafe(super(NSObject))]
    #[name = "CicloAssistCartaFonteDeArrasto"]
    struct Fonte;

    impl Fonte {
        #[unsafe(method(draggingSession:sourceOperationMaskForDraggingContext:))]
        fn mascara(&self, _sessao: *mut AnyObject, _contexto: isize) -> usize {
            NS_DRAG_OPERATION_COPY
        }

        #[unsafe(method(draggingSession:endedAtPoint:operation:))]
        fn terminou(&self, _sessao: *mut AnyObject, _ponto: NSPoint, operacao: usize) {
            crate::registro::registrar(&format!("carta: arrasto para fora terminou (operação {operacao})"));
            chamar_a_pagina(&format!("window.cartaArrastoSoltou && window.cartaArrastoSoltou({operacao})"));
            INICIADO.store(false, Ordering::SeqCst);
        }
    }
);

impl Fonte {
    fn nova() -> Retained<Self> {
        static PROTOCOLO: AtomicBool = AtomicBool::new(false);
        // o AppKit pede uma fonte que se diga `NSDraggingSource`: o protocolo entra na classe uma vez
        if !PROTOCOLO.swap(true, Ordering::SeqCst) {
            if let Some(p) = AnyProtocol::get(c"NSDraggingSource") {
                unsafe {
                    objc2::ffi::class_addProtocol(Self::class() as *const AnyClass as *mut AnyClass, p);
                }
            }
        }
        unsafe { msg_send![Self::alloc(), init] }
    }
}

fn chamar_a_pagina(js: &str) {
    let vista = VISTA.load(Ordering::SeqCst) as *mut AnyObject;
    if vista.is_null() {
        return;
    }
    let s = NSString::from_str(js);
    unsafe {
        let _: () = msg_send![vista, evaluateJavaScript: &*s, completionHandler: std::ptr::null_mut::<AnyObject>()];
    }
}

/// Liga o arrasto para fora na janela da Carta. Chamar depois de criada (pode ser chamada de novo: troca a janela).
pub fn instalar(webview: &tauri::Webview) {
    let _ = webview.with_webview(|w| unsafe {
        let vista = w.inner() as *mut AnyObject;
        if vista.is_null() {
            return;
        }
        let janela: *mut AnyObject = msg_send![vista, window];
        VISTA.store(vista as usize, Ordering::SeqCst);
        JANELA.store(janela as usize, Ordering::SeqCst);
        if MONITOR_INSTALADO.swap(true, Ordering::SeqCst) {
            return;
        }
        let bloco = RcBlock::new(|evento: *mut AnyObject| -> *mut AnyObject {
            tratar(evento);
            evento
        });
        let mascara: u64 = (1 << LEFT_MOUSE_DOWN) | (1 << LEFT_MOUSE_UP) | (1 << LEFT_MOUSE_DRAGGED);
        let monitor: *mut AnyObject =
            msg_send![class!(NSEvent), addLocalMonitorForEventsMatchingMask: mascara, handler: &*bloco];
        // o monitor e o bloco vivem enquanto o app viver (uma janela da Carta por vez, reaproveitada)
        std::mem::forget(bloco);
        let _ = monitor;
        crate::registro::registrar("carta: arrasto para fora (mac) ligado");
    });
}

/// Esquece a janela (ela fechou): o monitor fica, mas não age sem janela.
pub fn esquecer() {
    VISTA.store(0, Ordering::SeqCst);
    JANELA.store(0, Ordering::SeqCst);
}

fn tratar(evento: *mut AnyObject) {
    if evento.is_null() {
        return;
    }
    unsafe {
        let janela: *mut AnyObject = msg_send![evento, window];
        if janela.is_null() || janela as usize != JANELA.load(Ordering::SeqCst) {
            return;
        }
        let tipo: usize = msg_send![evento, type];
        match tipo {
            LEFT_MOUSE_DOWN | LEFT_MOUSE_UP => {
                INICIADO.store(false, Ordering::SeqCst);
            }
            LEFT_MOUSE_DRAGGED => {
                if INICIADO.load(Ordering::SeqCst) || PERGUNTANDO.swap(true, Ordering::SeqCst) {
                    return;
                }
                let retido: Option<Retained<AnyObject>> = Retained::retain(evento);
                EVENTO.with(|e| *e.borrow_mut() = retido);
                perguntar_a_pagina();
            }
            _ => {}
        }
    }
}

/// Lê `window.cartaArrastoSaida`; com um caminho e o botão ainda apertado, inicia o arrasto.
fn perguntar_a_pagina() {
    let vista = VISTA.load(Ordering::SeqCst) as *mut AnyObject;
    if vista.is_null() {
        PERGUNTANDO.store(false, Ordering::SeqCst);
        return;
    }
    let pronto = RcBlock::new(|resultado: *mut AnyObject, _erro: *mut AnyObject| {
        PERGUNTANDO.store(false, Ordering::SeqCst);
        if resultado.is_null() || INICIADO.load(Ordering::SeqCst) {
            return;
        }
        unsafe {
            let e_texto: bool = msg_send![resultado, isKindOfClass: class!(NSString)];
            if !e_texto {
                return;
            }
            let caminho = (*(resultado as *const NSString)).to_string();
            let botoes: usize = msg_send![class!(NSEvent), pressedMouseButtons];
            if caminho.is_empty() || botoes & 1 == 0 {
                return;
            }
            INICIADO.store(true, Ordering::SeqCst);
            iniciar(&caminho);
        }
    });
    let js = NSString::from_str("window.cartaArrastoSaida || ''");
    unsafe {
        let _: () = msg_send![vista, evaluateJavaScript: &*js, completionHandler: &*pronto];
    }
}

unsafe fn iniciar(caminho: &str) {
    let vista = VISTA.load(Ordering::SeqCst) as *mut AnyObject;
    let Some(evento) = EVENTO.with(|e| e.borrow().clone()) else {
        INICIADO.store(false, Ordering::SeqCst);
        return;
    };
    let ns_caminho = NSString::from_str(caminho);
    let url: *mut AnyObject = msg_send![class!(NSURL), fileURLWithPath: &*ns_caminho];
    let item: *mut AnyObject = msg_send![class!(NSDraggingItem), alloc];
    let item: Option<Retained<AnyObject>> = Retained::from_raw(msg_send![item, initWithPasteboardWriter: url]);
    let Some(item) = item else {
        INICIADO.store(false, Ordering::SeqCst);
        return;
    };
    let local: NSPoint = msg_send![&*evento, locationInWindow];
    let p: NSPoint = msg_send![vista, convertPoint: local, fromView: std::ptr::null_mut::<AnyObject>()];
    let espaco: *mut AnyObject = msg_send![class!(NSWorkspace), sharedWorkspace];
    let icone: *mut AnyObject = msg_send![espaco, iconForFile: &*ns_caminho];
    let quadro = NSRect::new(NSPoint::new(p.x - 24.0, p.y - 24.0), NSSize::new(48.0, 48.0));
    let _: () = msg_send![&*item, setDraggingFrame: quadro, contents: icone];
    let itens = NSArray::from_retained_slice(&[item]);
    let fonte = Fonte::nova();
    let _: *mut AnyObject = msg_send![vista, beginDraggingSessionWithItems: &*itens, event: &*evento, source: &*fonte];
    FONTE.with(|f| *f.borrow_mut() = Some(fonte));
    crate::registro::registrar(&format!("carta: arrasto para fora começou ({caminho})"));
}

