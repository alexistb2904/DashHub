#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod desktop;

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use serde_json::{json, Value};
use tauri::menu::{AboutMetadata, CheckMenuItem, Menu, MenuItem, PredefinedMenuItem, Submenu, HELP_SUBMENU_ID, WINDOW_SUBMENU_ID};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::webview::NewWindowResponse;
use tauri::window::Color;
use tauri::{AppHandle, LogicalPosition, LogicalSize, Manager, RunEvent, Url, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt};
use tauri_plugin_deep_link::DeepLinkExt;
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_updater::{Update, UpdaterExt};

const QUICK: Duration = Duration::from_secs(30);
const MAX_CRASHES: u32 = 3;
const SPLASH: &str = if cfg!(windows) { "http://tauri.localhost/index.html" } else { "tauri://localhost/index.html" };
const HIDDEN: &str = "--hidden";
const FIRST_CHECK: Duration = Duration::from_secs(20);
const CHECK_TIMEOUT: Duration = Duration::from_secs(15);
const CHECK_EVERY: Duration = Duration::from_secs(6 * 60 * 60);
const PROGRESS_EVERY: Duration = Duration::from_millis(250);
const UPDATE_FILE: &str = "update.bin";

#[derive(Default)]
struct Server {
    gen: u64,
    child: Option<Child>,
    stdin: Option<ChildStdin>,
    crashes: u32,
    last_exit: Option<String>,
}

struct Updates {
    reason: &'static str,
    bundle: String,
    status: &'static str,
    automatic: bool,
    latest: Option<String>,
    notes: String,
    downloaded: u64,
    total: u64,
    checked: Option<u64>,
    error: Option<String>,
    pending: Option<Update>,
    bytes: Option<Vec<u8>>,
}

struct CastScreen {
    ip: String,
    name: String,
    on: bool,
}

struct State {
    server: Mutex<Server>,
    data: PathBuf,
    splash: Url,
    page: Mutex<Option<Url>>,
    // The text of the tray menu and of the macOS menu bar in the user's language, sent by the server (`tray` in its DASHHUB lines). English until then.
    tray: Mutex<HashMap<String, String>>,
    casts: Mutex<Vec<CastScreen>>,
    updates: Mutex<Updates>,
    tray_status: Mutex<&'static str>,
    install: Mutex<Option<String>>,
}

fn main() {
    // NVIDIA's own driver can leave the window blank without this. It costs the desktop widgets: WebKit then only keeps what
    // changed last in a transparent window. The WebKit inside the AppImage may not fit the drivers of the computer either.
    #[cfg(target_os = "linux")]
    if std::env::var_os("WEBKIT_DISABLE_DMABUF_RENDERER").is_none()
        && (std::path::Path::new("/proc/driver/nvidia/version").exists() || std::env::var_os("APPIMAGE").is_some())
    {
        std::env::set_var("WEBKIT_DISABLE_DMABUF_RENDERER", "1");
    }
    #[cfg(target_os = "linux")]
    use_own_emoji();
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| show(app)))
        .plugin(tauri_plugin_deep_link::init())
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, Some(vec![HIDDEN])))
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .invoke_handler(tauri::generate_handler![retry])
        .on_window_event(|window, event| {
            // Closing the macOS editor must not terminate the managed server.
            // Keep the window alive so the tray and Dock can reopen it.
            // Do not handle other windows or other operating systems here.
            // Explicit tray Quit and application exit still use the managed shutdown path.
            if cfg!(target_os = "macos") && window.label() == "main" {
                if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close();
                    let _ = window.hide();
                }
            }
            // Alt+F4 in a widget that takes text must not close the desktop's window.
            if let (true, tauri::WindowEvent::CloseRequested { api, .. }) = (desktop::is_surface(window.label()), event) {
                api.prevent_close();
            }
            // WebView2 is not told that its window is minimised, so the page would go on drawing as if somebody looked at it.
            if cfg!(windows) && window.label() == "main" && matches!(event, tauri::WindowEvent::Resized(_)) {
                static AWAY: AtomicBool = AtomicBool::new(false);
                let away = window.is_minimized().unwrap_or(false);
                if AWAY.swap(away, Ordering::Relaxed) || away {
                    for page in window.webviews() {
                        let _ = if away { page.hide() } else { page.show() };
                    }
                }
            }
        })
        .setup(|app| {
            let data = match (std::env::var_os("DASHHUB_DATA"), package_family()) {
                (Some(dir), _) => PathBuf::from(dir),
                (None, Some(family)) => store_data(&app.path().local_data_dir()?.join("Packages").join(family), &app.path().app_data_dir()?),
                (None, None) => app.path().app_data_dir()?,
            };
            std::fs::create_dir_all(&data)?;

            let hidden = std::env::args().any(|a| a == HIDDEN);
            let updates = Updates {
                reason: update_reason(app.handle()),
                bundle: tauri::utils::platform::bundle_type().map(|b| format!("{b:?}").to_lowercase()).unwrap_or_default(),
                status: "idle",
                automatic: read_automatic(&data),
                latest: None,
                notes: String::new(),
                downloaded: 0,
                total: 0,
                checked: None,
                error: None,
                pending: None,
                bytes: None,
            };
            // No check runs by itself here, so nothing else would clear a download left by an earlier run.
            if !updates.reason.is_empty() || !updates.automatic {
                let _ = std::fs::remove_file(data.join(UPDATE_FILE));
            }
            app.manage(State {
                server: Mutex::new(Server::default()),
                data,
                splash: Url::parse(SPLASH)?,
                page: Mutex::new(None),
                tray: Mutex::new(HashMap::new()),
                casts: Mutex::new(Vec::new()),
                updates: Mutex::new(updates),
                tray_status: Mutex::new("idle"),
                install: Mutex::new(None),
            });

            #[cfg(any(windows, target_os = "linux"))]
            let _ = app.deep_link().register_all();
            let links = app.handle().clone();
            app.deep_link().on_open_url(move |event| event.urls().iter().for_each(|url| open_link(&links, url)));
            for url in app.deep_link().get_current().ok().flatten().unwrap_or_default() {
                open_link(app.handle(), &url);
            }

            TrayIconBuilder::with_id("main")
                .icon(app.default_window_icon().unwrap().clone())
                .tooltip("DashHub")
                .menu(&tray_menu(app.handle())?)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, event| on_menu(app, event.id().as_ref()))
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event {
                        show(tray.app_handle());
                    }
                })
                .build(app)?;

            start(app.handle());
            let handle = app.handle().clone();
            thread::spawn(move || {
                thread::sleep(FIRST_CHECK);
                loop {
                    check(&handle, false, false);
                    thread::sleep(CHECK_EVERY);
                }
            });
            if !hidden {
                show(app.handle());
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to start DashHub")
        .run(|app, event| match event {
            RunEvent::ExitRequested { api, code: None, .. } => api.prevent_exit(),
            RunEvent::Exit => stop(app),
            #[cfg(target_os = "macos")]
            RunEvent::Reopen { .. } => show(app),
            _ => {}
        });
}

// The package family name Windows gives a process started from an MSIX package (the Microsoft Store build), None anywhere else.
#[cfg(windows)]
fn package_family() -> Option<String> {
    #[link(name = "kernel32")]
    extern "system" {
        fn GetCurrentPackageFamilyName(length: *mut u32, name: *mut u16) -> i32;
    }
    let mut name = [0u16; 128];
    let mut length = name.len() as u32;
    let found = unsafe { GetCurrentPackageFamilyName(&mut length, name.as_mut_ptr()) } == 0;
    found.then(|| String::from_utf16_lossy(&name[..(length as usize).saturating_sub(1)]))
}
#[cfg(not(windows))]
fn package_family() -> Option<String> {
    None
}
// True while Windows shuts down or logs off. A program started then fails with 0xc0000142 and Windows shows
// its "Application Error" box on the shutdown screen, so the server is not started again at that point.
#[cfg(windows)]
fn session_ending() -> bool {
    #[link(name = "user32")]
    extern "system" {
        fn GetSystemMetrics(index: i32) -> i32;
    }
    const SM_SHUTTINGDOWN: i32 = 0x2000;
    unsafe { GetSystemMetrics(SM_SHUTTINGDOWN) != 0 }
}
#[cfg(not(windows))]
fn session_ending() -> bool {
    false
}
// Windows redirects what a packaged app writes under AppData, so the Store build keeps its data in its package folder, by its real path.
// On first start it copies the data of the installer build, then renames the copy in one step so a half copy is never used.
fn store_data(package: &std::path::Path, installer_data: &std::path::Path) -> PathBuf {
    let data = package.join("LocalState").join("data");
    let partial = data.with_extension("partial");
    if !data.exists() && installer_data.join("settings.json").exists() {
        let _ = std::fs::remove_dir_all(&partial);
        if copy_tree(installer_data, &partial).is_ok() {
            let _ = std::fs::rename(&partial, &data);
        }
    }
    data
}
fn copy_tree(from: &std::path::Path, to: &std::path::Path) -> std::io::Result<()> {
    std::fs::create_dir_all(to)?;
    for entry in std::fs::read_dir(from)? {
        let entry = entry?;
        let target = to.join(entry.file_name());
        if entry.file_type()?.is_dir() {
            copy_tree(&entry.path(), &target)?;
        } else {
            std::fs::copy(entry.path(), target)?;
        }
    }
    Ok(())
}

fn show(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
        return;
    }
    let state = app.state::<State>();
    let page = state.page.lock().unwrap().clone();
    let url = match page.clone().map(|page| landing(app, page)) {
        Some(url) => WebviewUrl::External(url),
        None => WebviewUrl::App("index.html".into()),
    };
    let (nav, popup) = (app.clone(), app.clone());
    let built = WebviewWindowBuilder::new(app, "main", url)
        .title("DashHub")
        .inner_size(1280.0, 820.0)
        .min_inner_size(1024.0, 700.0)
        .maximized(true)
        .background_color(Color(8, 7, 13, 255))
        .center()
        .focused(true)
        .disable_drag_drop_handler()
        .on_navigation(move |url| local(url) || external(&nav, url))
        .on_new_window(move |url, _| {
            external(&popup, &url);
            NewWindowResponse::Deny
        })
        .build();
    if let Ok(window) = built {
        // go() finds no window while this one is being built, and would leave it on the splash screen.
        let now = state.page.lock().unwrap().clone();
        if let Some(url) = now.filter(|now| page.as_ref() != Some(now)) {
            let _ = window.navigate(landing(app, url));
        }
        let _ = window.set_focus();
    }
}
fn valid_slug(slug: &str) -> bool {
    let mut chars = slug.chars();
    (2..=40).contains(&slug.len())
        && chars.next().is_some_and(|c| c.is_ascii_lowercase())
        && chars.all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_')
}
fn install_page(server: &Url, slug: &str) -> Url {
    let mut url = server.clone();
    url.set_path("/edit");
    url.set_query(Some(&format!("install={slug}")));
    url
}
fn open_link(app: &AppHandle, link: &Url) {
    let slug = link.path().trim_matches('/');
    if link.scheme() != "dashhub" || link.host_str() != Some("install") || !valid_slug(slug) {
        return;
    }
    let state = app.state::<State>();
    *state.install.lock().unwrap() = Some(slug.to_string());
    let page = state.page.lock().unwrap().clone().filter(|p| p.host_str() == Some("127.0.0.1"));
    if let (Some(page), Some(window)) = (page, app.get_webview_window("main")) {
        let _ = window.navigate(landing(app, page));
    }
    show(app);
}
// Where the window goes for a page: once to the extension asked for on the website, then to the page itself.
fn landing(app: &AppHandle, page: Url) -> Url {
    if page.host_str() != Some("127.0.0.1") {
        return page;
    }
    let slug = app.state::<State>().install.lock().unwrap().take();
    slug.map_or(page.clone(), |slug| install_page(&page, &slug))
}
fn open_feedback(app: &AppHandle) {
    let state = app.state::<State>();
    let page = state.page.lock().unwrap().clone().filter(|p| p.host_str() == Some("127.0.0.1"));
    if let Some(page) = page {
        let mut url = page.clone();
        url.set_path("/edit");
        url.set_query(None);
        url.set_fragment(Some("feedback"));
        go(app, url);
        show(app);
        // A window opened later starts on its usual page.
        *state.page.lock().unwrap() = Some(page);
    }
}
fn go(app: &AppHandle, url: Url) {
    *app.state::<State>().page.lock().unwrap() = Some(url.clone());
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.navigate(landing(app, url));
    }
}
fn local(url: &Url) -> bool {
    match url.scheme() {
        "http" => matches!(url.host_str(), Some("127.0.0.1" | "localhost" | "tauri.localhost")),
        "tauri" | "about" => true,
        _ => false,
    }
}
fn external(app: &AppHandle, url: &Url) -> bool {
    if matches!(url.scheme(), "http" | "https" | "mailto") {
        let _ = app.opener().open_url(url.as_str(), None::<&str>);
    }
    false
}
fn show_error(app: &AppHandle) {
    desktop::clear(app);
    let state = app.state::<State>();
    let mut url = state.splash.clone();
    url.query_pairs_mut()
        .append_pair("error", "1")
        .append_pair("log", &state.data.join("dashhub.log").to_string_lossy());
    go(app, url);
    show(app);
}

#[tauri::command]
fn retry(app: AppHandle) {
    let state = app.state::<State>();
    state.server.lock().unwrap().crashes = 0;
    go(&app, state.splash.clone());
    *state.page.lock().unwrap() = None;
    start(&app);
}

fn tray_menu(app: &AppHandle) -> tauri::Result<Menu<tauri::Wry>> {
    let state = app.state::<State>();
    let text = state.tray.lock().unwrap().clone();
    let (supported, status) = {
        let updates = state.updates.lock().unwrap();
        (updates.reason.is_empty(), updates.status)
    };
    let item = |id: &str, en_text: &str, enabled: bool| {
        let label = text.get(id).filter(|t| !t.is_empty()).map(String::as_str).unwrap_or(en_text);
        MenuItem::with_id(app, id, label, enabled, None::<&str>)
    };
    let menu = Menu::with_items(app, &[
        &item("open", "Open DashHub", true)?,
        &PredefinedMenuItem::separator(app)?,
        &item("recast", "Show on the Cast device", true)?,
        &item("uncast", "Remove from the Cast device", true)?,
    ])?;
    // One line per screen, ticked while DashHub casts to it. A single screen has the two lines above.
    let casts = state.casts.lock().unwrap();
    if casts.len() > 1 {
        for cast in casts.iter() {
            let id = format!("{} {}", if cast.on { "uncast" } else { "recast" }, cast.ip);
            menu.append(&CheckMenuItem::with_id(app, id, cast.name.replace('&', "&&"), true, cast.on, None::<&str>)?)?;
        }
    }
    menu.append_items(&[
        &PredefinedMenuItem::separator(app)?,
        &item("restart", "Restart the server", true)?,
        &item("log", "Open the log", true)?,
        &PredefinedMenuItem::separator(app)?,
    ])?;
    if supported {
        if status == "ready" {
            menu.append(&item("update_install", "Restart to update", true)?)?;
        } else {
            menu.append(&item("update_check", "Check for updates", !busy(status))?)?;
        }
        menu.append(&item("update_force", "Force update", !busy(status))?)?;
        menu.append(&PredefinedMenuItem::separator(app)?)?;
    }
    menu.append(&item("quit", "Quit", true)?)?;
    Ok(menu)
}
// Tauri's default macOS menu bar, which has no translations. Windows and Linux windows have no menu bar.
fn menu_bar(app: &AppHandle, texts: &HashMap<String, String>) -> tauri::Result<Menu<tauri::Wry>> {
    let text = |id: &str| texts.get(id).map(String::as_str);
    let title = |id: &str, en_text: &'static str| text(id).unwrap_or(en_text).to_string();
    let separator = || PredefinedMenuItem::separator(app);
    let info = app.package_info();
    let about = AboutMetadata {
        name: Some(info.name.clone()),
        version: Some(info.version.to_string()),
        copyright: app.config().bundle.copyright.clone(),
        ..Default::default()
    };
    Menu::with_items(app, &[
        &Submenu::with_items(app, &info.name, true, &[
            &PredefinedMenuItem::about(app, text("menu_about"), Some(about))?,
            &separator()?,
            &PredefinedMenuItem::services(app, text("menu_services"))?,
            &separator()?,
            &PredefinedMenuItem::hide(app, text("menu_hide"))?,
            &PredefinedMenuItem::hide_others(app, text("menu_hide_others"))?,
            &separator()?,
            &PredefinedMenuItem::quit(app, text("menu_quit"))?,
        ])?,
        &Submenu::with_items(app, title("menu_file", "File"), true, &[
            &PredefinedMenuItem::close_window(app, text("menu_close"))?,
        ])?,
        &Submenu::with_items(app, title("menu_edit", "Edit"), true, &[
            &PredefinedMenuItem::undo(app, text("menu_undo"))?,
            &PredefinedMenuItem::redo(app, text("menu_redo"))?,
            &separator()?,
            &PredefinedMenuItem::cut(app, text("menu_cut"))?,
            &PredefinedMenuItem::copy(app, text("menu_copy"))?,
            &PredefinedMenuItem::paste(app, text("menu_paste"))?,
            &PredefinedMenuItem::select_all(app, text("menu_select_all"))?,
        ])?,
        &Submenu::with_items(app, title("menu_view", "View"), true, &[
            &PredefinedMenuItem::fullscreen(app, text("menu_fullscreen"))?,
        ])?,
        &Submenu::with_id_and_items(app, WINDOW_SUBMENU_ID, title("menu_window", "Window"), true, &[
            &PredefinedMenuItem::minimize(app, text("menu_minimize"))?,
            &PredefinedMenuItem::maximize(app, text("menu_zoom"))?,
            &separator()?,
            &PredefinedMenuItem::close_window(app, text("menu_close"))?,
        ])?,
        &Submenu::with_id(app, HELP_SUBMENU_ID, title("menu_help", "Help"), true)?,
    ])
}
fn refresh_tray(app: &AppHandle) {
    if let Some(tray) = app.tray_by_id("main") {
        let _ = tray.set_menu(tray_menu(app).ok());
    }
}

fn on_menu(app: &AppHandle, id: &str) {
    match id {
        "open" => show(app),
        "recast" | "uncast" => send(app, id),
        id if id.starts_with("recast ") || id.starts_with("uncast ") => send(app, id),
        "update_check" => {
            let app = app.clone();
            thread::spawn(move || check(&app, true, false));
        }
        "update_force" => {
            let app = app.clone();
            thread::spawn(move || {
                check(&app, true, true);
                install(&app);
            });
        }
        "update_install" => {
            let app = app.clone();
            thread::spawn(move || install(&app));
        }
        "log" => {
            let log = app.state::<State>().data.join("dashhub.log");
            let _ = app.opener().open_path(log.to_string_lossy(), None::<&str>);
        }
        "restart" => {
            let app = app.clone();
            thread::spawn(move || {
                stop(&app);
                start(&app);
            });
        }
        "quit" => {
            let app = app.clone();
            thread::spawn(move || {
                stop(&app);
                app.exit(0);
            });
        }
        _ => {}
    }
}
fn autostart(app: &AppHandle, wanted: bool) {
    if cfg!(debug_assertions) {
        return;
    }
    let launcher = app.autolaunch();
    // Explorer starts Run entries one at a time and waits up to 30 s on each, a logon task skips that queue.
    #[cfg(windows)]
    let wanted = {
        static LAST: Mutex<Option<bool>> = Mutex::new(None);
        let mut last = LAST.lock().unwrap();
        if *last != Some(wanted) && logon_task(wanted) {
            *last = Some(wanted);
        }
        false
    };
    if launcher.is_enabled().unwrap_or(!wanted) != wanted {
        let _ = if wanted { launcher.enable() } else { launcher.disable() };
    }
}
#[cfg(windows)]
fn logon_task(wanted: bool) -> bool {
    use std::os::windows::process::CommandExt;
    let schtasks = |args: &[&str]| {
        Command::new("schtasks").args(args).creation_flags(0x0800_0000)
            .stdout(Stdio::null()).stderr(Stdio::null()).status().is_ok_and(|status| status.success())
    };
    if !wanted {
        // Deleting fails when there is no task, which is what was asked for.
        schtasks(&["/Delete", "/TN", "DashHub", "/F"]);
        return true;
    }
    // The Store build lives in a folder that changes with every update, its execution alias does not.
    // shortcut: the task outlives an uninstall of the Store build, move to a manifest StartupTask if certification asks for it.
    let alias = package_family().and_then(|_| std::env::var_os("LOCALAPPDATA")).map(|local| PathBuf::from(local).join(r"Microsoft\WindowsApps\dashhub.exe"));
    let Some(exe) = alias.or_else(|| std::env::current_exe().ok()) else { return false };
    let escape = |s: &str| s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;");
    let user = [std::env::var("USERDOMAIN"), std::env::var("USERNAME")].into_iter().flatten().collect::<Vec<_>>().join("\\");
    let xml = format!(include_str!("../windows/logon-task.xml"), user = escape(&user), exe = escape(&exe.to_string_lossy()));
    let bytes: Vec<u8> = [0xFF, 0xFE].into_iter().chain(xml.encode_utf16().flat_map(u16::to_le_bytes)).collect();
    let path = std::env::temp_dir().join("dashhub-logon-task.xml");
    let done = std::fs::write(&path, bytes).is_ok() && schtasks(&["/Create", "/TN", "DashHub", "/XML", &path.to_string_lossy(), "/F"]);
    let _ = std::fs::remove_file(&path);
    done
}

fn server_command(app: &AppHandle) -> Command {
    #[cfg(debug_assertions)]
    if let Ok(line) = std::env::var("DASHHUB_SERVER_CMD") {
        let mut parts = line.split_whitespace();
        let mut cmd = Command::new(parts.next().unwrap_or("python"));
        cmd.args(parts).current_dir(concat!(env!("CARGO_MANIFEST_DIR"), "/../../server"));
        return cmd;
    }
    let exe = if cfg!(windows) { "dashhub-server.exe" } else { "dashhub-server" };
    Command::new(app.path().resource_dir().unwrap_or_default().join("server").join(exe))
}

fn start(app: &AppHandle) {
    let state = app.state::<State>();
    let mut server = state.server.lock().unwrap();
    if server.child.is_some() || session_ending() {
        return;
    }
    let mut cmd = server_command(app);
    cmd.arg("--managed").arg("--data").arg(&state.data);
    cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    #[cfg(target_os = "linux")]
    if own_fonts() {
        cmd.env_remove(FONTS);
    }
    if let Some(exit) = server.last_exit.take() {
        cmd.env("DASHHUB_LAST_EXIT", exit);
    }
    server.gen += 1;
    let gen = server.gen;
    match cmd.spawn() {
        Ok(mut child) => {
            let stdout = child.stdout.take().unwrap();
            server.stdin = child.stdin.take();
            server.child = Some(child);
            let app = app.clone();
            thread::spawn(move || read(&app, stdout));
        }
        Err(error) => server.last_exit = Some(format!("it could not start ({error})")),
    }
    let app = app.clone();
    thread::spawn(move || watch(&app, gen, Instant::now()));
}
fn read(app: &AppHandle, stdout: ChildStdout) {
    for line in BufReader::new(stdout).lines().map_while(Result::ok) {
        let Some(msg) = line.strip_prefix("DASHHUB ").and_then(|json| serde_json::from_str::<Value>(json).ok()) else {
            continue;
        };
        let event = msg["event"].as_str().unwrap_or_default();
        if event == "ready" {
            if let Some(url) = msg["url"].as_str().and_then(|u| Url::parse(u).ok()) {
                go(app, url);
            }
        }
        if event == "ready" || event == "settings" {
            if let Some(tray) = msg["tray"].as_object() {
                let texts: HashMap<_, _> = tray.iter().filter_map(|(k, v)| v.as_str().map(|t| (k.clone(), t.to_string()))).collect();
                let changed = std::mem::replace(&mut *app.state::<State>().tray.lock().unwrap(), texts.clone()) != texts;
                if cfg!(target_os = "macos") && changed {
                    let _ = menu_bar(app, &texts).and_then(|menu| app.set_menu(menu));
                }
            }
            *app.state::<State>().casts.lock().unwrap() = casts(&msg);
            refresh_tray(app);
            autostart(app, msg["autostart"].as_bool().unwrap_or(false));
        }
        if event == "ready" {
            publish(app);
        }
        if event == "update" {
            on_update(app, &msg);
        }
        if event == "feedback" {
            open_feedback(app);
        }
        if event == "overlay" {
            overlay(app, &msg);
        }
        if event == "overlay_close" {
            close_overlays(app);
        }
        desktop::on_event(app, event, &msg);
    }
}
fn casts(msg: &Value) -> Vec<CastScreen> {
    let text = |v: &Value| v.as_str().unwrap_or_default().to_string();
    let rows = msg["casts"].as_array().map(Vec::as_slice).unwrap_or_default();
    rows.iter().map(|c| CastScreen { ip: text(&c["ip"]), name: text(&c["name"]), on: c["on"].as_bool().unwrap_or(true) }).collect()
}
fn close_overlays(app: &AppHandle) {
    for (label, window) in app.webview_windows() {
        if label.starts_with("overlay-") {
            let _ = window.close();
        }
    }
}
fn overlay(app: &AppHandle, msg: &Value) {
    let Some(url) = msg["url"].as_str().and_then(|u| Url::parse(u).ok()).filter(local) else {
        return;
    };
    close_overlays(app);
    // A message with buttons takes clicks and stays until it is answered or its time is up.
    let buttons = msg["buttons"].as_bool().unwrap_or(false);
    let (width, height, margin) = (380.0, 96.0, 24.0);
    let spot = msg["position"].as_str().unwrap_or_default().to_string();
    let area = app.primary_monitor().ok().flatten().map(|monitor| {
        let (scale, area) = (monitor.scale_factor(), *monitor.work_area());
        (area.position.x as f64 / scale, area.position.y as f64 / scale, area.size.width as f64 / scale, area.size.height as f64 / scale)
    });
    let place = move |height: f64| {
        area.map(|(left, top, wide, high)| {
            let (right, bottom) = (left + wide - width, top + high - height);
            match spot.as_str() {
                "top-left" => (left + margin, top + margin),
                "center" => ((left + right) / 2.0, (top + bottom) / 2.0),
                "bottom-right" => (right - margin, bottom - margin),
                "bottom-left" => (left + margin, bottom - margin),
                _ => (right - margin, top + margin),
            }
        })
    };
    let tallest = area.map_or(900.0, |area| area.3 - 2.0 * margin);
    let fit = place.clone();
    let mut builder = WebviewWindowBuilder::new(app, format!("overlay-{}", SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis()).unwrap_or_default()), WebviewUrl::External(url))
        .title("DashHub")
        .inner_size(width, height)
        .decorations(false)
        .resizable(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .focused(false)
        .accept_first_mouse(buttons)
        .shadow(true)
        .background_color(Color(20, 16, 17, 255))
        .on_navigation(local)
        // The page reports its own height in its title, so the window fits a short or a long message.
        .on_document_title_changed(move |window, title| {
            let Some(tall) = title.strip_prefix('h').and_then(|tall| tall.parse::<f64>().ok()) else {
                return;
            };
            let tall = tall.clamp(40.0, tallest);
            let _ = window.set_size(LogicalSize::new(width, tall));
            if let Some((x, y)) = fit(tall) {
                let _ = window.set_position(LogicalPosition::new(x, y));
            }
        });
    if let Some((x, y)) = place(height) {
        builder = builder.position(x, y);
    }
    let Ok(window) = builder.build() else {
        return;
    };
    if !buttons {
        let _ = window.set_ignore_cursor_events(true);
    }
    let shown = Duration::from_secs_f64(msg["seconds"].as_f64().unwrap_or(5.0).clamp(1.0, if buttons { 86_400.0 } else { 60.0 }));
    thread::spawn(move || {
        thread::sleep(shown);
        let _ = window.close();
    });
}
fn watch(app: &AppHandle, gen: u64, started: Instant) {
    let state = app.state::<State>();
    loop {
        thread::sleep(Duration::from_millis(500));
        let mut server = state.server.lock().unwrap();
        if server.gen != gen {
            return;
        }
        match server.child.as_mut().map(Child::try_wait) {
            Some(Ok(None)) => continue,
            Some(Ok(Some(status))) => {
                server.last_exit = Some(status.code().map_or(status.to_string(), |c| format!("exit code {c} ({:#x})", c as u32)));
            }
            Some(Err(error)) => server.last_exit = Some(error.to_string()),
            None => {}
        }
        server.child = None;
        server.stdin = None;
        if session_ending() {
            // The server stopped because Windows ends the session: that is no crash, and it stays stopped.
            return;
        }
        server.crashes = if started.elapsed() < QUICK { server.crashes + 1 } else { 1 };
        if server.crashes >= MAX_CRASHES {
            drop(server);
            return show_error(app);
        }
        break;
    }
    thread::sleep(Duration::from_secs(2));
    if state.server.lock().unwrap().gen == gen {
        start(app);
    }
}

fn send(app: &AppHandle, command: &str) {
    if let Some(stdin) = app.state::<State>().server.lock().unwrap().stdin.as_mut() {
        let _ = writeln!(stdin, "{command}");
    }
}
fn stop(app: &AppHandle) {
    let state = app.state::<State>();
    let (child, stdin) = {
        let mut server = state.server.lock().unwrap();
        server.gen += 1;
        (server.child.take(), server.stdin.take())
    };
    if let Some(mut stdin) = stdin {
        let _ = stdin.write_all(b"quit\n");
    }
    if let Some(mut child) = child {
        let deadline = Instant::now() + Duration::from_secs(3);
        while matches!(child.try_wait(), Ok(None)) && Instant::now() < deadline {
            thread::sleep(Duration::from_millis(100));
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}

fn update_reason(app: &AppHandle) -> &'static str {
    if package_family().is_some() {
        "store"
    } else if cfg!(debug_assertions) {
        "development"
    } else if tauri::utils::platform::bundle_type().is_none() {
        "sources"
    } else if app.updater().is_err() {
        "config"
    } else {
        ""
    }
}
fn read_automatic(data: &std::path::Path) -> bool {
    std::fs::read_to_string(data.join("updates.json"))
        .ok()
        .and_then(|text| serde_json::from_str::<Value>(&text).ok())
        .and_then(|prefs| prefs["automatic"].as_bool())
        .unwrap_or(true)
}
fn busy(status: &str) -> bool {
    matches!(status, "checking" | "downloading" | "installing")
}
fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or_default()
}

fn publish(app: &AppHandle) {
    let state = app.state::<State>();
    let view = {
        let u = state.updates.lock().unwrap();
        json!({
            "supported": u.reason.is_empty(), "reason": u.reason, "bundle": u.bundle, "status": u.status,
            "automatic": u.automatic, "current": app.package_info().version.to_string(), "latest": u.latest,
            "notes": u.notes, "downloaded": u.downloaded, "total": u.total, "checked": u.checked, "error": u.error,
        })
    };
    send(app, &format!("update {view}"));
    let status = view["status"].as_str().unwrap_or_default();
    let bucket = if status == "ready" { "ready" } else if busy(status) { "busy" } else { "idle" };
    let changed = std::mem::replace(&mut *state.tray_status.lock().unwrap(), bucket) != bucket;
    if changed {
        refresh_tray(app);
    }
}

fn on_update(app: &AppHandle, msg: &Value) {
    let app = app.clone();
    match msg["action"].as_str() {
        Some("check") => {
            thread::spawn(move || check(&app, true, false));
        }
        Some("install") => {
            thread::spawn(move || install(&app));
        }
        Some("automatic") => {
            let on = msg["value"].as_bool().unwrap_or(true);
            let state = app.state::<State>();
            state.updates.lock().unwrap().automatic = on;
            let _ = std::fs::write(state.data.join("updates.json"), json!({ "automatic": on }).to_string());
            publish(&app);
            if on {
                thread::spawn(move || check(&app, false, false));
            }
        }
        _ => {}
    }
}

// force: takes the latest release even when it is the installed version, to repair a broken install.
fn check(app: &AppHandle, manual: bool, force: bool) {
    {
        let state = app.state::<State>();
        let mut u = state.updates.lock().unwrap();
        if !u.reason.is_empty() || busy(u.status) || u.status == "ready" || !(manual || u.automatic) {
            return;
        }
        u.status = "checking";
        u.error = None;
    }
    publish(app);
    let result = tauri::async_runtime::block_on(async {
        let endpoints: Vec<tauri::Url> = app
            .config()
            .plugins
            .0
            .get("updater")
            .and_then(|updater| serde_json::from_value(updater["endpoints"].clone()).ok())
            .unwrap_or_default();
        let mut found = Err(tauri_plugin_updater::Error::EmptyEndpoints);
        // One at a time: given the whole list, the plugin stops at a site that stalls or answers something else than JSON.
        for endpoint in endpoints {
            let mut updater = app.updater_builder().endpoints(vec![endpoint])?.timeout(CHECK_TIMEOUT);
            if force {
                updater = updater.version_comparator(|_, _| true);
            }
            found = updater.build()?.check().await;
            if found.is_ok() {
                break;
            }
        }
        found
    });
    let download_now = {
        let state = app.state::<State>();
        let mut u = state.updates.lock().unwrap();
        u.checked = Some(now());
        u.downloaded = 0;
        u.total = 0;
        match result {
            Ok(Some(update)) => {
                u.latest = Some(update.version.clone());
                u.notes = update.body.clone().unwrap_or_default();
                u.pending = Some(update);
                u.status = "available";
                u.automatic
            }
            Ok(None) => {
                let _ = std::fs::remove_file(state.data.join(UPDATE_FILE));
                u.latest = None;
                u.notes.clear();
                u.pending = None;
                u.status = "up_to_date";
                false
            }
            Err(error) => {
                u.error = Some(error.to_string());
                u.status = "error";
                false
            }
        }
    };
    publish(app);
    if download_now {
        download(app);
    }
}

// Anything can change a file that waits on disk, so it only counts with the signature of this release.
fn kept(app: &AppHandle, update: &Update) -> tauri_plugin_updater::Result<Vec<u8>> {
    let file = app.state::<State>().data.join(UPDATE_FILE);
    let bytes = std::fs::read(&file)?;
    if let Err(error) = update.verify(&bytes) {
        let _ = std::fs::remove_file(&file);
        return Err(error);
    }
    Ok(bytes)
}

fn download(app: &AppHandle) -> bool {
    let update = {
        let state = app.state::<State>();
        let mut u = state.updates.lock().unwrap();
        if u.status == "ready" {
            return true;
        }
        let Some(update) = u.pending.clone().filter(|_| u.status == "available" || u.status == "error") else {
            return false;
        };
        u.status = "downloading";
        u.error = None;
        u.downloaded = 0;
        u.total = 0;
        update
    };
    publish(app);
    let mut shown = Instant::now();
    let saved = kept(app, &update);
    let fresh = saved.is_err();
    let result = saved.or_else(|_| tauri::async_runtime::block_on(update.download(
        |chunk, total| {
            {
                let state = app.state::<State>();
                let mut u = state.updates.lock().unwrap();
                u.downloaded += chunk as u64;
                u.total = total.unwrap_or(u.total);
            }
            if shown.elapsed() >= PROGRESS_EVERY {
                shown = Instant::now();
                publish(app);
            }
        },
        || {},
    )));
    let ok = {
        let state = app.state::<State>();
        let mut u = state.updates.lock().unwrap();
        match result {
            Ok(bytes) => {
                u.downloaded = bytes.len() as u64;
                u.total = u.total.max(u.downloaded);
                let file = state.data.join(UPDATE_FILE);
                if fresh && std::fs::write(&file, &bytes).is_err() {
                    let _ = std::fs::remove_file(&file);
                    u.bytes = Some(bytes);
                }
                u.status = "ready";
                true
            }
            Err(error) => {
                u.error = Some(error.to_string());
                u.status = "error";
                false
            }
        }
    };
    publish(app);
    ok
}

fn install(app: &AppHandle) {
    if !download(app) {
        return;
    }
    let (update, bytes) = {
        let state = app.state::<State>();
        let mut u = state.updates.lock().unwrap();
        if u.status != "ready" {
            return;
        }
        u.status = "installing";
        (u.pending.clone(), u.bytes.take())
    };
    let Some(update) = update else {
        return;
    };
    publish(app);
    let state = app.state::<State>();
    let bytes = match bytes.map_or_else(|| kept(app, &update), Ok) {
        Ok(bytes) => bytes,
        Err(error) => {
            {
                let mut u = state.updates.lock().unwrap();
                u.error = Some(error.to_string());
                u.status = "error";
            }
            return publish(app);
        }
    };
    // On Windows a successful install ends the process, so the file goes first.
    let _ = std::fs::remove_file(state.data.join(UPDATE_FILE));
    stop(app);
    match update.install(&bytes) {
        Ok(()) => {
            #[cfg(target_os = "linux")]
            if relaunch_appimage() {
                app.cleanup_before_exit();
                std::process::exit(0);
            }
            app.restart()
        }
        Err(error) => {
            {
                let state = app.state::<State>();
                let mut u = state.updates.lock().unwrap();
                u.bytes = Some(bytes);
                u.error = Some(error.to_string());
                u.status = "ready";
            }
            start(app);
        }
    }
}

#[cfg(target_os = "linux")]
const FONTS: &str = "FONTCONFIG_FILE";
#[cfg(target_os = "linux")]
fn fonts_file() -> Option<PathBuf> {
    let absolute = |key: &str| std::env::var_os(key).map(PathBuf::from).filter(|path| path.is_absolute());
    let cache = absolute("XDG_CACHE_HOME").or_else(|| Some(absolute("HOME")?.join(".cache")))?;
    Some(cache.join("com.dashhub.desktop").join("fonts.conf"))
}
#[cfg(target_os = "linux")]
fn own_fonts() -> bool {
    std::env::var_os(FONTS).is_some_and(|set| fonts_file().is_some_and(|own| own.as_os_str() == set))
}
/// The WebKit inside the AppImage crashes when it draws an emoji of a COLRv1 font, the one Fedora ships, and leaves a window
/// that no longer answers. The AppImage brings the same emoji as pictures, and WebKit only sees those.
#[cfg(target_os = "linux")]
fn use_own_emoji() {
    let (Some(appdir), Some(file)) = (std::env::var_os("APPDIR").filter(|_| std::env::var_os("APPIMAGE").is_some()), fonts_file()) else { return };
    if std::env::var_os(FONTS).is_some() && !own_fonts() {
        return;
    }
    // Copied out of the AppImage: its folder changes at every start, and a second start ends at once while the first one runs.
    let (shipped, fonts) = (PathBuf::from(appdir).join("usr/share/dashhub/fonts/emoji.ttf"), file.with_file_name("fonts"));
    let size = |path: &std::path::Path| std::fs::metadata(path).map(|found| found.len()).ok();
    let (copy, partial) = (fonts.join("emoji.ttf"), fonts.join(format!("emoji.{}", std::process::id())));
    if size(&shipped).is_none() || std::fs::create_dir_all(&fonts).is_err() {
        return;
    }
    if size(&copy) != size(&shipped) && std::fs::copy(&shipped, &partial).and_then(|_| std::fs::rename(&partial, &copy)).is_err() {
        let _ = std::fs::remove_file(&partial);
        return;
    }
    let config = format!(include_str!("../linux/fonts.conf"), fonts = fonts.to_string_lossy().replace('&', "&amp;").replace('<', "&lt;"));
    if std::fs::read_to_string(&file).is_ok_and(|now| now == config) || std::fs::write(&file, config).is_ok() {
        std::env::set_var(FONTS, file);
    }
}

#[cfg(target_os = "linux")]
fn relaunch_appimage() -> bool {
    use std::os::unix::process::CommandExt;
    let (Some(image), Some(appdir)) = (std::env::var_os("APPIMAGE"), std::env::var("APPDIR").ok()) else {
        return false;
    };
    let mut cmd = Command::new(image);
    cmd.args(std::env::args_os().skip(1));
    let home = std::env::var_os("OWD").or_else(|| std::env::var_os("HOME")).unwrap_or_else(|| "/".into());
    cmd.current_dir(&home).env("PWD", &home);
    if own_fonts() {
        cmd.env_remove(FONTS);
    }
    for (key, value) in std::env::vars_os() {
        let name = key.to_string_lossy();
        if name == "PWD" {
            continue;
        }
        if matches!(name.as_ref(), "APPDIR" | "APPIMAGE" | "ARGV0" | "OWD") || name.starts_with("APPIMAGE_") {
            cmd.env_remove(&key);
        } else if let Some(text) = value.to_str().filter(|v| v.contains(&appdir)) {
            let kept: Vec<&str> = text.split(':').filter(|part| !part.starts_with(&appdir)).collect();
            if kept.iter().all(|part| part.is_empty()) {
                cmd.env_remove(&key);
            } else {
                cmd.env(&key, kept.join(":"));
            }
        }
    }
    unsafe {
        cmd.pre_exec(|| {
            if libc::syscall(libc::SYS_close_range, 3u32, u32::MAX, 4u32) != 0 {
                for fd in 3..1024 {
                    libc::fcntl(fd, libc::F_SETFD, libc::FD_CLOEXEC);
                }
            }
            Ok(())
        });
    }
    cmd.spawn().is_ok()
}
