//! The widgets on the computer's own desktop: one transparent window per monitor, drawn by the page the server names, and a
//! second one for the widgets that stay above the other windows.
//! The server decides what goes where. Each system has one file, and all of them answer to the same calls.

use std::collections::HashMap;
use std::sync::Mutex;
use std::thread;
use std::time::Duration;

use serde_json::Value;
use tauri::webview::NewWindowResponse;
use tauri::{AppHandle, Manager, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder};

#[cfg_attr(windows, path = "windows.rs")]
#[cfg_attr(target_os = "macos", path = "macos.rs")]
#[cfg_attr(target_os = "linux", path = "linux.rs")]
mod system;

/// Left, top, width and height.
pub type Rect = (i32, i32, i32, i32);

const PREFIX: &str = "desktop-";
const RETRY: Duration = Duration::from_secs(2);
const TRIES: u32 = 5;

#[derive(Clone, PartialEq)]
struct Surface {
    url: Url,
    area: Rect,
    /// Where the page has widgets, even the ones it hides for now.
    boxes: Vec<Rect>,
    /// Above the other windows, instead of right above the desktop.
    front: bool,
}

static WANTED: Mutex<Option<HashMap<String, Surface>>> = Mutex::new(None);
static SHOWN: Mutex<Option<HashMap<String, Surface>>> = Mutex::new(None);
static SETTLING: Mutex<()> = Mutex::new(());

pub fn is_surface(label: &str) -> bool {
    label.starts_with(PREFIX)
}

pub fn on_event(app: &AppHandle, event: &str, msg: &Value) {
    let window = || app.get_webview_window(&format!("{PREFIX}{}", msg["id"].as_str().unwrap_or_default()));
    match event {
        "desktop" => {
            let rows = msg["windows"].as_array().map(Vec::as_slice).unwrap_or_default();
            *WANTED.lock().unwrap() = Some(rows.iter().filter_map(surface).collect());
            if msg["on"].as_bool().unwrap_or(false) {
                let (watcher, game) = (app.clone(), msg["game"].as_bool().unwrap_or(false));
                on_main(app, move || system::watch(&watcher, game, |app| crate::send(app, "desktop changed")));
            }
            settle(app, 1);
        }
        "desktop-shape" => {
            let Some(window) = window() else { return };
            // The page counts in CSS pixels. Only Windows places its windows in the monitor's own.
            let ratio = if cfg!(windows) { msg["ratio"].as_f64().unwrap_or(1.0) } else { 1.0 };
            let rects = |key: &str| -> Vec<Rect> { msg[key].as_array().map(Vec::as_slice).unwrap_or_default().iter().filter_map(rect).map(|r| scaled(r, ratio)).collect() };
            let (rects, through) = (rects("rects"), rects("through"));
            let takes = clickable(&rects, &through);
            on_main(app, move || system::shape(&window, &rects, &takes));
        }
        "desktop-rest" => {
            if let Some(window) = window() {
                let covered = msg["on"].as_bool().unwrap_or(false);
                on_main(app, move || {
                    if covered {
                        system::rest(&window);
                    } else {
                        system::wake(&window);
                    }
                });
            }
        }
        "desktop-keyboard" => {
            if let Some(window) = window() {
                on_main(app, move || system::keyboard(&window));
            }
        }
        _ => {}
    }
}

/// Takes every widget off the desktop: the server is gone for good.
pub fn clear(app: &AppHandle) {
    *WANTED.lock().unwrap() = None;
    settle(app, 1);
}

fn on_main(app: &AppHandle, run: impl FnOnce() + Send + 'static) {
    let _ = app.run_on_main_thread(run);
}

fn surface(row: &Value) -> Option<(String, Surface)> {
    let id = row["id"].as_str().filter(|id| !id.is_empty() && id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_'))?;
    let url = row["url"].as_str().and_then(|url| Url::parse(url).ok()).filter(crate::local)?;
    let boxes = row["boxes"].as_array().map(Vec::as_slice).unwrap_or_default().iter().filter_map(rect).collect();
    let side = |key: &str| row[key].as_i64().and_then(|n| i32::try_from(n).ok());
    Some((format!("{PREFIX}{id}"), Surface { url, area: (side("x")?, side("y")?, side("w")?, side("h")?), boxes, front: row["front"].as_bool().unwrap_or(false) }))
}

fn rect(row: &Value) -> Option<Rect> {
    let side = |i: usize| row[i].as_i64().and_then(|n| i32::try_from(n).ok());
    Some((side(0)?, side(1)?, side(2)?, side(3)?))
}

fn clickable(rects: &[Rect], through: &[Rect]) -> Vec<Rect> {
    rects.iter().filter(|r| !through.contains(r)).copied().collect()
}

/// Rounded outwards, so a widget never loses its last row of pixels.
fn scaled((x, y, w, h): Rect, ratio: f64) -> Rect {
    let (left, top) = ((x as f64 * ratio).floor() as i32, (y as f64 * ratio).floor() as i32);
    (left, top, ((x + w) as f64 * ratio).ceil() as i32 - left, ((y + h) as f64 * ratio).ceil() as i32 - top)
}

/// Brings the windows to what the server asked for last.
fn settle(app: &AppHandle, attempt: u32) {
    let _one = SETTLING.lock().unwrap();
    let wanted = WANTED.lock().unwrap().clone().unwrap_or_default();
    let mut shown = SHOWN.lock().unwrap().take().unwrap_or_default();
    shown.retain(|label, _| {
        let stays = wanted.contains_key(label);
        if let Some(window) = app.get_webview_window(label).filter(|_| !stays) {
            on_main(app, move || {
                system::forget(&window);
                let _ = window.destroy();
            });
        }
        stays
    });
    let mut error = None;
    for (label, surface) in &wanted {
        match (app.get_webview_window(label), shown.get(label)) {
            (Some(_), Some(now)) if now == surface => continue,
            (Some(window), Some(now)) => {
                let (moved, resized, Surface { url, area, boxes, .. }) = (now.url != surface.url, now.area != surface.area, surface.clone());
                on_main(app, move || {
                    if resized {
                        system::place(&window, area);
                    }
                    system::expect(&window, boxes);
                    if moved {
                        system::wake(&window);
                        let _ = window.navigate(url);
                    }
                });
            }
            _ => match open(app, label, surface) {
                Ok(window) => {
                    let Surface { area, boxes, front, .. } = surface.clone();
                    on_main(app, move || {
                        system::adopt(&window, area, front);
                        system::expect(&window, boxes);
                    });
                }
                Err(why) => {
                    error = Some(why.to_string());
                    continue;
                }
            },
        }
        shown.insert(label.clone(), surface.clone());
    }
    *SHOWN.lock().unwrap() = Some(shown);
    match error {
        // The page engine of the app that ran before can take a moment to let go of its files.
        Some(_) if attempt < TRIES => {
            let app = app.clone();
            thread::spawn(move || {
                thread::sleep(RETRY);
                settle(&app, attempt + 1);
            });
        }
        Some(why) => crate::send(app, &format!("desktop failed {}", why.replace(['\r', '\n'], " "))),
        None if !wanted.is_empty() => crate::send(app, "desktop ok"),
        None => {}
    }
}

fn open(app: &AppHandle, label: &str, surface: &Surface) -> tauri::Result<WebviewWindow> {
    let (nav, popup) = (app.clone(), app.clone());
    let (_, _, w, h) = surface.area;
    let window = WebviewWindowBuilder::new(app, label, WebviewUrl::External(surface.url.clone()));
    // Tauri only offers `transparent` on macOS along with every other private API.
    #[cfg(target_os = "macos")]
    let window = window.background_color(tauri::window::Color(0, 0, 0, 0));
    #[cfg(not(target_os = "macos"))]
    let window = window.transparent(true);
    window
        .title("DashHub")
        .inner_size(w as f64, h as f64)
        .decorations(false)
        .shadow(false)
        .resizable(false)
        .skip_taskbar(true)
        .focused(false)
        .visible(false)
        .accept_first_mouse(true)
        .disable_drag_drop_handler()
        .on_navigation(move |url| crate::local(url) || crate::external(&nav, url))
        .on_new_window(move |url, _| {
            crate::external(&popup, &url);
            NewWindowResponse::Deny
        })
        .build()
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn a_window_only_shows_this_server() {
        let row = |id: &str, url: &str| json!({"id": id, "url": url, "x": -1920, "y": 0, "w": 1920, "h": 1032, "boxes": [[4, 8, 100, 50]]});
        let (label, one) = surface(&row("a1", "http://127.0.0.1:47615/desktop?page=a1")).unwrap();
        assert_eq!((label.as_str(), one.area), ("desktop-a1", (-1920, 0, 1920, 1032)));
        assert_eq!(one.boxes, [(4, 8, 100, 50)]);
        assert!(!one.front);
        assert!(is_surface(&label) && !is_surface("main"));
        assert!(surface(&row("a1", "https://example.com/desktop")).is_none());
        assert!(surface(&row("../main", "http://127.0.0.1:1/")).is_none());
        assert!(surface(&json!({"id": "a1", "url": "http://127.0.0.1:1/"})).is_none());
    }

    #[test]
    fn clicks_go_through_the_widgets_that_let_them() {
        let (one, two) = ((0, 0, 10, 10), (20, 0, 10, 10));
        assert_eq!(clickable(&[one, two], &[two]), [one]);
        assert_eq!(clickable(&[one, two], &[]), [one, two]);
    }

    #[test]
    fn a_shape_covers_the_whole_widget() {
        assert_eq!(scaled((10, 20, 100, 50), 1.0), (10, 20, 100, 50));
        assert_eq!(scaled((11, 21, 101, 51), 1.25), (13, 26, 127, 64));
    }
}
