//! A JANELA DE ESPERA por cima do NLE (2026-11-29, autor: "a espera do Premiere parece travada — uma janela por cima
//! com o progresso"). O serviço pede com `--espera` quando começa um passo que prende o programa (o `importSequences`
//! do Premiere: 26–60 s sem atender cliques) e `--espera-fim` quando ele volta.
//!
//! ⭐ Uma tira pequena, sem moldura, SEMPRE por cima e sem pegar o foco (o editor está no Premiere), no alto do monitor
//! da janela principal. A página (`/espera`) só LÊ o andamento; a fração vem de fora do Premiere
//! (`cicloassist/nle/premiere/headless.py`). ⛔ Página remota: sem IPC, como as outras.

use tauri::window::Color;
use tauri::{Manager, WebviewUrl};

use crate::registro::registrar;

pub(crate) const JANELA: &str = "espera";
const ENDERECO: &str = "http://127.0.0.1:7824/espera";
const LARGURA: f64 = 460.0;
const ALTURA: f64 = 104.0;
/// A distância do alto da área útil (abaixo da barra de menus).
const MARGEM: f64 = 48.0;
const FUNDO: Color = Color(255, 255, 255, 255);

/// Abre (ou mostra de novo) a janela de espera.
pub(crate) fn abrir(app: &tauri::AppHandle) -> Result<(), String> {
    registrar("espera: abrir");
    if crate::impostor_na_porta(7824) {
        // ⛔ P1 (vermelho × azul de 12/12): a janela não carrega (nem RECARREGA, 24/12) a página de quem não provou ser o serviço
        return Err("quem atende a porta 7824 não provou ser o Ciclo Assist desta versão: feche o app e abra de novo".into());
    }
    if let Some(j) = app.get_webview_window(JANELA) {
        // a página continua perguntando; recarregar zera o relógio da tela se a janela ficou de uma espera anterior
        let _ = j.eval("location.reload()");
        let _ = j.show();
        return Ok(());
    }
    let url: tauri::Url = ENDERECO.parse().map_err(|e| format!("{e}"))?;
    let janela = tauri::webview::WebviewWindowBuilder::new(app, JANELA, WebviewUrl::External(url))
        .title("Ciclo Assist — aguarde")
        .inner_size(LARGURA, ALTURA)
        .resizable(false)
        .decorations(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .focused(false)
        .shadow(true)
        .background_color(FUNDO)
        .disable_drag_drop_handler()
        .visible(false)
        .build()
        .map_err(|e| format!("não consegui abrir a janela de espera: {e}"))?;
    posicionar(app, &janela);
    let _ = janela.show();
    Ok(())
}

/// No alto e no meio da área útil do monitor da janela principal (onde o editor está trabalhando).
fn posicionar(app: &tauri::AppHandle, janela: &tauri::WebviewWindow) {
    use tauri::PhysicalPosition;
    let monitor = app.get_window(crate::JANELA).and_then(|p| p.current_monitor().ok().flatten());
    let Some(m) = monitor.or_else(|| janela.primary_monitor().ok().flatten()) else { return };
    let a = *m.work_area();
    let esc = m.scale_factor();
    let w = (LARGURA * esc) as i32;
    let x = a.position.x + (a.size.width as i32 - w) / 2;
    let y = a.position.y + (MARGEM * esc) as i32;
    let _ = janela.set_position(PhysicalPosition::new(x, y));
}

pub(crate) fn fechar(app: &tauri::AppHandle) {
    if let Some(j) = app.get_webview_window(JANELA) {
        registrar("espera: fechar");
        let _ = j.destroy();
    }
}
