//! FECHAR COM TRABALHO EM ANDAMENTO (autor, 2026-12-24: "avisar e deixar eu escolher ao fechar a janela" — IF-07).
//!
//! Antes, fechar a janela encerrava os motores na hora, e um sync ou um Importar no meio perdia o que já tinha feito.
//! Agora o pedido de fechar (o botão da janela, Cmd+Q no Mac, o `--encerrar` dos painéis) pergunta a cada motor se há
//! trabalho: sem trabalho, fecha como sempre; com trabalho, abre uma janelinha LOCAL com o que está rodando e as duas
//! escolhas. ⛔ Só contam os motores que ESTE app subiu: os adotados não morrem com a janela.
//! ⛔ Motor no ar que não responde a tempo conta como ocupado (a chamada ao Resolve segura o motor inteiro).

use std::sync::atomic::{AtomicBool, Ordering};

use tauri::window::Color;
use tauri::{Manager, WebviewUrl};

use crate::registro::registrar;
use crate::Modulo;

pub(crate) const JANELA: &str = "fechar";
const LARGURA: f64 = 440.0;
const ALTURA: f64 = 330.0;
const FUNDO: Color = Color(26, 26, 26, 255);

/// Uma verificação por vez: o segundo clique no botão de fechar não abre outra.
static VERIFICANDO: AtomicBool = AtomicBool::new(false);

/// O que o motor de `m` disse que está fazendo. `corpo` = `None` quando ele está no ar e não respondeu.
fn o_que_faz(m: Modulo, corpo: Option<&str>) -> Vec<String> {
    let sem_resposta = || vec![format!("{} não respondeu: pode estar no meio de um trabalho", maiuscula(m.nome_do_motor()))];
    let Some(v) = corpo.and_then(|c| serde_json::from_str::<serde_json::Value>(c).ok()) else { return sem_resposta() };
    match m {
        Modulo::Preparar => match v.get("busy").and_then(|b| b.as_bool()) {
            Some(true) => vec!["O Sincronizar está sincronizando".into()],
            Some(false) => vec![],
            None => sem_resposta(),
        },
        Modulo::Conformar => match v.get("trabalho").and_then(|t| t.as_str()) {
            Some("") => vec![],
            Some(t) => vec![maiuscula(t)],
            None => sem_resposta(),
        },
        Modulo::Assistir => match v.get("trabalhos").and_then(|t| t.as_array()) {
            Some(l) => l.iter().filter_map(|t| t.as_str()).map(maiuscula).collect(),
            None => sem_resposta(),
        },
        Modulo::Entregar => vec![],
    }
}

fn maiuscula(s: &str) -> String {
    let mut c = s.chars();
    c.next().map(|p| p.to_uppercase().collect::<String>() + c.as_str()).unwrap_or_default()
}

fn rota(m: Modulo) -> &'static str {
    match m {
        Modulo::Assistir => "/app/trabalhos",
        Modulo::Conformar => "/health?trabalho=1",
        _ => "/health",
    }
}

/// Ninguém escuta na porta. ⛔ Só a RECUSA conta: o motor travado enche a fila de conexões e o `connect` vence por tempo,
/// o que `porta_ocupada` lê como porta livre — a pergunta dizia "o trabalho terminou" com o Sincronizar preso (medido
/// na janela em 2026-12-24).
///
/// ⛔ No Windows a recusa não serve de sinal: numa porta VAZIA ela só chega depois de ~2 s (o sistema insiste), e o prazo de
/// 1 s lia "ocupado" num motor que já caiu (o teste daqui falhou lá em 2026-12-24). Quem diz é o `bind`: se a porta se
/// deixa abrir, ninguém escuta nela. Os motores abrem em 127.0.0.1, o mesmo endereço.
fn porta_recusa(porta: u16) -> bool {
    use std::net::{Ipv4Addr, SocketAddr, TcpStream};
    let alvo = SocketAddr::from((Ipv4Addr::LOCALHOST, porta));
    match TcpStream::connect_timeout(&alvo, std::time::Duration::from_secs(1)) {
        Ok(_) => false,
        Err(_) if cfg!(windows) => std::net::TcpListener::bind(alvo).is_ok(),
        Err(e) => e.kind() == std::io::ErrorKind::ConnectionRefused,
    }
}

/// O trabalho em andamento nos motores deste app, um pedido por motor e todos ao mesmo tempo (até ~3 s).
fn em_andamento(app: &tauri::AppHandle) -> Vec<String> {
    let nossos: Vec<Modulo> = app
        .state::<crate::Motores>().0.lock().unwrap().iter_mut()
        .filter_map(|(m, filho)| matches!(filho.try_wait(), Ok(None)).then_some(*m))
        .collect();
    let perguntas: Vec<_> = nossos
        .into_iter()
        .filter_map(|m| m.motor().map(|(porta, _)| (m, porta)))
        .map(|(m, porta)| std::thread::spawn(move || {
            if porta_recusa(porta) {
                return vec![];          // ainda ligando, ou já caiu: não há trabalho a perder
            }
            o_que_faz(m, crate::pedir_get(porta, rota(m)).as_deref())
        }))
        .collect();
    perguntas.into_iter().flat_map(|t| t.join().unwrap_or_default()).collect()
}

/// Alguém pediu para fechar o app. Responde na hora; a pergunta aos motores corre fora da thread da janela.
pub(crate) fn pedir(app: &tauri::AppHandle) {
    if VERIFICANDO.swap(true, Ordering::SeqCst) {
        return;
    }
    let app = app.clone();
    std::thread::spawn(move || {
        let fazendo = em_andamento(&app);
        if fazendo.is_empty() {
            registrar("fechar: nenhum trabalho em andamento");
            fechar_o_app(&app);
        } else {
            registrar(&format!("fechar: há trabalho em andamento, perguntando ({})", fazendo.join(" · ")));
            if let Err(e) = abrir(&app) {
                registrar(&e);          // ⛔ sem a pergunta, não se fecha por cima do trabalho
            }
        }
        VERIFICANDO.store(false, Ordering::SeqCst);
    });
}

fn fechar_o_app(app: &tauri::AppHandle) {
    if let Some(j) = app.get_window(JANELA) {
        let _ = j.destroy();
    }
    // `destroy` não passa pelo `CloseRequested`; o `Destroyed` da principal grava as preferências e encerra os motores
    match app.get_window(crate::JANELA) {
        Some(j) if j.destroy().is_ok() => {}
        _ => crate::sair(app),
    }
}

fn abrir(app: &tauri::AppHandle) -> Result<(), String> {
    use tauri::PhysicalPosition;
    if let Some(j) = app.get_webview_window(JANELA) {
        let _ = j.show();
        let _ = j.set_focus();
        return Ok(());
    }
    let janela = tauri::webview::WebviewWindowBuilder::new(app, JANELA, WebviewUrl::App("fechar.html".into()))
        .title("Fechar o Ciclo Assist?")
        .inner_size(LARGURA, ALTURA)
        .resizable(false)
        .minimizable(false)
        .maximizable(false)
        .always_on_top(true)
        .background_color(FUNDO)
        .visible(false)
        .build()
        .map_err(|e| format!("não consegui abrir a pergunta de fechar: {e}"))?;
    // por cima da janela do app, que pode estar minimizada: aí fica no centro que o sistema escolher
    if let Some(p) = app.get_window(crate::JANELA) {
        if !p.is_minimized().unwrap_or(false) {
            if let (Ok(pos), Ok(t), Ok(m)) = (p.outer_position(), p.outer_size(), janela.outer_size()) {
                let x = pos.x + (t.width as i32 - m.width as i32) / 2;
                let y = pos.y + (t.height as i32 - m.height as i32) / 3;
                let _ = janela.set_position(PhysicalPosition::new(x, y));
            }
        }
    }
    let _ = janela.show();
    let _ = janela.set_focus();
    Ok(())
}

/// O que a janelinha mostra (ela pergunta de novo enquanto está aberta: o trabalho pode terminar ali).
#[tauri::command]
pub(crate) async fn fechar_trabalhos(app: tauri::AppHandle) -> Vec<String> {
    tauri::async_runtime::spawn_blocking(move || em_andamento(&app)).await.unwrap_or_default()
}

#[tauri::command]
pub(crate) async fn fechar_escolha(app: tauri::AppHandle, fechar: bool) {
    registrar(&format!("fechar: o editor escolheu {}", if fechar { "fechar" } else { "continuar" }));
    if fechar {
        fechar_o_app(&app);
    } else if let Some(j) = app.get_window(JANELA) {
        let _ = j.destroy();
    }
}

/// O menu do Mac com o NOSSO "Encerrar": o do sistema (Cmd+Q) mata o app sem passar por `CloseRequested`.
#[cfg(target_os = "macos")]
pub(crate) fn menu(app: &tauri::AppHandle) -> tauri::Result<tauri::menu::Menu<tauri::Wry>> {
    use tauri::menu::{Menu, MenuItem};
    let menu = Menu::default(app)?;
    if let Some(sub) = menu.items()?.first().and_then(|i| i.as_submenu().cloned()) {
        let n = sub.items()?.len();
        if n > 0 {
            sub.remove_at(n - 1)?;      // o Quit do sistema é o último do menu do app
        }
        sub.append(&MenuItem::with_id(app, "encerrar", "Encerrar o Ciclo Assist", true, Some("CmdOrCtrl+Q"))?)?;
    }
    Ok(menu)
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn motor_parado_nao_segura_o_fechamento() {
        assert!(o_que_faz(Modulo::Preparar, Some(r#"{"ok":true,"busy":false}"#)).is_empty());
        assert!(o_que_faz(Modulo::Conformar, Some(r#"{"ok":true,"trabalho":""}"#)).is_empty());
        assert!(o_que_faz(Modulo::Assistir, Some(r#"{"trabalhos":[]}"#)).is_empty());
    }

    #[test]
    fn motor_trabalhando_aparece_na_pergunta() {
        assert_eq!(o_que_faz(Modulo::Preparar, Some(r#"{"busy":true}"#)), ["O Sincronizar está sincronizando"]);
        assert_eq!(o_que_faz(Modulo::Conformar, Some(r#"{"trabalho":"há uma conferência em curso"}"#)),
                   ["Há uma conferência em curso"]);
        assert_eq!(o_que_faz(Modulo::Assistir, Some(r#"{"trabalhos":["a","b"]}"#)), ["A", "B"]);
    }

    #[test]
    fn so_a_recusa_diz_que_nao_ha_motor() {
        let ouvinte = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let porta = ouvinte.local_addr().unwrap().port();
        assert!(!porta_recusa(porta));
        // a fila cheia de quem não atende: o connect vence por tempo, e isso NÃO é porta livre
        let _presas: Vec<_> = (0..300).map_while(|_| std::net::TcpStream::connect_timeout(
            &std::net::SocketAddr::from(([127, 0, 0, 1], porta)), std::time::Duration::from_millis(50)).ok()).collect();
        assert!(!porta_recusa(porta));
        drop(ouvinte);
        assert!(porta_recusa(porta));
    }

    #[test]
    fn motor_que_nao_responde_conta_como_ocupado() {
        for m in [Modulo::Preparar, Modulo::Assistir, Modulo::Conformar] {
            assert_eq!(o_que_faz(m, None).len(), 1);
            assert_eq!(o_que_faz(m, Some("{}")).len(), 1, "resposta sem o campo não é 'parado'");
        }
    }
}
