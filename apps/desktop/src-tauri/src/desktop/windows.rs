use std::ptr::{null, null_mut};
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

use tauri::{AppHandle, Manager, WebviewWindow};
use webview2_com::Microsoft::Web::WebView2::Win32::{ICoreWebView2Controller, ICoreWebView2_3};
use webview2_com::TrySuspendCompletedHandler;
use windows_core::Interface;
use windows_sys::Win32::Foundation::{HWND, LPARAM, LRESULT, POINT, RECT, WPARAM};
use windows_sys::Win32::Graphics::Dwm::{DwmGetWindowAttribute, DWMWA_CLOAKED, DWMWA_EXTENDED_FRAME_BOUNDS};
use windows_sys::Win32::Graphics::Gdi::{CombineRgn, CreateRectRgn, DeleteObject, GetWindowRgn, OffsetRgn, SetWindowRgn, HRGN, NULLREGION, RGN_DIFF, RGN_ERROR, RGN_OR};
use windows_sys::Win32::System::RemoteDesktop::{WTSRegisterSessionNotification, NOTIFY_FOR_THIS_SESSION};
use windows_sys::Win32::UI::Accessibility::{SetWinEventHook, HWINEVENTHOOK};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, VK_LBUTTON, VK_RBUTTON};
use windows_sys::Win32::UI::Shell::{DefSubclassProc, SHQueryUserNotificationState, SetWindowSubclass, QUNS_BUSY, QUNS_PRESENTATION_MODE, QUNS_RUNNING_D3D_FULL_SCREEN};
use windows_sys::Win32::UI::WindowsAndMessaging::*;

use super::Rect;

const SUBCLASS: usize = 0xDA5;
const TICK: u32 = 1000;
const POINTER: usize = 0xDA6;
const POINTER_TICK: u32 = 30;
// A surface stays drawn a moment after it is covered, so switching windows does not blink.
const HIDE_AFTER: Duration = Duration::from_millis(2500);
// Its page then has the time to say that it is hidden and to hang up.
const SLEEP_AFTER: Duration = Duration::from_millis(5000);

#[derive(Clone, Copy, PartialEq)]
enum Rest {
    Awake,
    Hidden,
    Asleep,
}

struct Surface {
    label: String,
    hwnd: isize,
    front: bool,
    area: Rect,
    shape: Vec<Rect>,
    takes: Vec<Rect>,
    boxes: Vec<Rect>,
    covered: Option<Instant>,
    rest: Rest,
}

static SURFACES: Mutex<Vec<Surface>> = Mutex::new(Vec::new());
static APP: OnceLock<(AppHandle, fn(&AppHandle))> = OnceLock::new();
static GAME: AtomicBool = AtomicBool::new(false);
static LOCKED: AtomicBool = AtomicBool::new(false);
static TASKBAR_CREATED: AtomicU32 = AtomicU32::new(0);

fn handle(window: &WebviewWindow) -> Option<HWND> {
    window.hwnd().ok().map(|hwnd| hwnd.0 as HWND)
}

/// Whether one of the surfaces stays above the other windows. None for any other window.
fn front(hwnd: HWND) -> Option<bool> {
    SURFACES.lock().unwrap().iter().find(|s| s.hwnd == hwnd as isize).map(|s| s.front)
}

fn level(hwnd: HWND) -> HWND {
    if front(hwnd) == Some(true) {
        HWND_TOPMOST
    } else {
        above_desktop(hwnd)
    }
}

/// Runs on the main thread, before the window is first shown.
pub fn adopt(window: &WebviewWindow, area: Rect, front: bool) {
    let Some(hwnd) = handle(window) else { return };
    unsafe {
        SetWindowLongPtrW(hwnd, GWL_STYLE, (WS_POPUP | WS_CLIPCHILDREN | WS_CLIPSIBLINGS) as isize);
        SetWindowLongPtrW(hwnd, GWL_EXSTYLE, (WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE) as isize);
        // Documented with ITaskbarList2::MarkFullscreenWindow: a window as big as the monitor is not a full screen app.
        SetPropW(hwnd, windows_sys::core::w!("NonRudeHWND"), 1 as _);
        SetWindowSubclass(hwnd, Some(surface_proc), SUBCLASS, 0);
        SetWindowRgn(hwnd, CreateRectRgn(0, 0, 0, 0), 1);
    }
    SURFACES.lock().unwrap().push(Surface { label: window.label().to_string(), hwnd: hwnd as isize, front, area, shape: Vec::new(), takes: Vec::new(), boxes: Vec::new(), covered: None, rest: Rest::Awake });
    place(window, area);
    unsafe { ShowWindow(hwnd, SW_SHOWNOACTIVATE) };
}

pub fn place(window: &WebviewWindow, area: Rect) {
    let Some(hwnd) = handle(window) else { return };
    if let Some(s) = SURFACES.lock().unwrap().iter_mut().find(|s| s.hwnd == hwnd as isize) {
        s.area = area;
    }
    // Twice: the first call can land on a monitor with another scale, and the window then answers to a new DPI.
    for _ in 0..2 {
        unsafe { SetWindowPos(hwnd, level(hwnd), area.0, area.1, area.2, area.3, SWP_NOACTIVATE | SWP_FRAMECHANGED) };
    }
}

pub fn shape(window: &WebviewWindow, rects: &[Rect], takes: &[Rect]) {
    let Some(hwnd) = handle(window) else { return };
    if let Some(s) = SURFACES.lock().unwrap().iter_mut().find(|s| s.hwnd == hwnd as isize) {
        (s.shape, s.takes) = (rects.to_vec(), takes.to_vec());
    }
    unsafe {
        // The window owns the region from here on.
        SetWindowRgn(hwnd, region(rects, (0, 0)), 1);
        if !takes.is_empty() && takes.len() < rects.len() {
            SetTimer(hwnd, POINTER, POINTER_TICK, None);
        } else {
            KillTimer(hwnd, POINTER);
        }
        follow(hwnd);
    }
}

/// A window takes the mouse everywhere or nowhere, so when only some of its widgets do, that follows the pointer.
unsafe fn follow(hwnd: HWND) {
    let mut at = POINT { x: 0, y: 0 };
    GetCursorPos(&mut at);
    let takes = {
        let surfaces = SURFACES.lock().unwrap();
        let Some(s) = surfaces.iter().find(|s| s.hwnd == hwnd as isize) else { return };
        if s.takes.len() == s.shape.len() || s.takes.is_empty() {
            !s.takes.is_empty() || s.shape.is_empty()
        } else if GetAsyncKeyState(VK_LBUTTON as i32) < 0 || GetAsyncKeyState(VK_RBUTTON as i32) < 0 {
            return;
        } else {
            let (x, y) = (at.x - s.area.0, at.y - s.area.1);
            s.takes.iter().any(|&(left, top, w, h)| x >= left && x < left + w && y >= top && y < top + h)
        }
    };
    let was = GetWindowLongPtrW(hwnd, GWL_EXSTYLE) as u32;
    // Windows only looks under a transparent window when it is a layered one.
    let style = if takes { was & !WS_EX_TRANSPARENT } else { was | WS_EX_TRANSPARENT | WS_EX_LAYERED };
    if style != was {
        SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style as isize);
        if style & !was & WS_EX_LAYERED != 0 {
            SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA);
        }
    }
}

unsafe fn full_screen() -> bool {
    let mut state = 0;
    SHQueryUserNotificationState(&mut state) == 0 && matches!(state, QUNS_BUSY | QUNS_RUNNING_D3D_FULL_SCREEN | QUNS_PRESENTATION_MODE)
}

/// A click never activates a surface. A text field that was clicked still needs the keyboard.
pub fn keyboard(window: &WebviewWindow) {
    if let Some(hwnd) = handle(window) {
        unsafe { SetForegroundWindow(hwnd) };
    }
}

/// Only Linux is told by the server.
pub fn rest(_: &WebviewWindow) {}

/// A page at rest does not say that a widget appears where nothing covers it, so its place counts before it shows.
pub fn expect(window: &WebviewWindow, boxes: Vec<Rect>) {
    if let Some(s) = SURFACES.lock().unwrap().iter_mut().find(|s| s.label == window.label()) {
        s.boxes = boxes;
    }
}

/// Before the page is sent elsewhere. It goes back to rest by itself.
pub fn wake(window: &WebviewWindow) {
    if let Some(s) = SURFACES.lock().unwrap().iter_mut().find(|s| s.label == window.label()) {
        (s.covered, s.rest) = (None, Rest::Awake);
    }
    let _ = window.as_ref().show();
}

pub fn forget(window: &WebviewWindow) {
    SURFACES.lock().unwrap().retain(|s| s.label != window.label());
}

unsafe fn region(rects: &[Rect], at: (i32, i32)) -> HRGN {
    let whole = CreateRectRgn(0, 0, 0, 0);
    for &(x, y, w, h) in rects {
        let one = CreateRectRgn(x + at.0, y + at.1, x + at.0 + w, y + at.1 + h);
        CombineRgn(whole, whole, one, RGN_OR);
        DeleteObject(one);
    }
    whole
}

unsafe extern "system" fn surface_proc(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM, _: usize, _: usize) -> LRESULT {
    match msg {
        // Another window that stays on top may still come over a surface that does.
        WM_WINDOWPOSCHANGING if front(hwnd) != Some(true) => {
            let pos = &mut *(lp as *mut WINDOWPOS);
            pos.hwndInsertAfter = above_desktop(hwnd);
            pos.flags &= !SWP_NOZORDER;
        }
        WM_TIMER if wp == POINTER => {
            follow(hwnd);
            return 0;
        }
        WM_MOUSEACTIVATE => return MA_NOACTIVATE as LRESULT,
        // Windows paints a title bar when the focus comes or goes, even on a window without one. -1 asks it not to.
        WM_NCACTIVATE => return DefSubclassProc(hwnd, msg, wp, -1),
        WM_NCPAINT => return 0,
        // The size comes from the server for each monitor: the one Windows suggests here would be scaled twice.
        WM_DPICHANGED => {
            let result = DefSubclassProc(hwnd, msg, wp, lp);
            let area = SURFACES.lock().unwrap().iter().find(|s| s.hwnd == hwnd as isize).map(|s| s.area);
            if let Some((x, y, w, h)) = area {
                SetWindowPos(hwnd, null_mut(), x, y, w, h, SWP_NOACTIVATE);
            }
            return result;
        }
        WM_SYSCOMMAND if wp & 0xFFF0 == SC_MINIMIZE as usize => return 0,
        _ => {}
    }
    DefSubclassProc(hwnd, msg, wp, lp)
}

/// Explorer opens each folder in a hidden window that holds the same view for a moment, above everything.
unsafe fn holds_icons(hwnd: HWND) -> bool {
    if IsWindowVisible(hwnd) == 0 {
        return false;
    }
    let mut name = [0u16; 16];
    let length = GetClassNameW(hwnd, name.as_mut_ptr(), name.len() as i32) as usize;
    matches!(String::from_utf16_lossy(&name[..length]).as_str(), "Progman" | "WorkerW") && !FindWindowExW(hwnd, null_mut(), windows_sys::core::w!("SHELLDLL_DefView"), null()).is_null()
}

/// Where a surface goes in the z-order: right above the desktop, wherever Windows puts it. That is the very bottom, or
/// over every other window while "Show desktop" is on.
fn above_desktop(me: HWND) -> HWND {
    struct Walk {
        me: HWND,
        before: HWND,
        desktop: HWND,
        under: bool,
    }
    unsafe extern "system" fn visit(hwnd: HWND, data: LPARAM) -> i32 {
        let walk = &mut *(data as *mut Walk);
        if !walk.desktop.is_null() {
            walk.under |= hwnd == walk.me;
        } else if holds_icons(hwnd) {
            walk.desktop = hwnd;
        } else if IsWindowVisible(hwnd) != 0 && front(hwnd).is_none() {
            walk.before = hwnd;
        }
        1
    }
    let topmost = |hwnd: HWND| unsafe { GetWindowLongPtrW(hwnd, GWL_EXSTYLE) as u32 & WS_EX_TOPMOST != 0 };
    let mut walk = Walk { me, before: null_mut(), desktop: null_mut(), under: false };
    unsafe { EnumWindows(Some(visit), &mut walk as *mut Walk as LPARAM) };
    match walk {
        Walk { desktop, .. } if desktop.is_null() => HWND_BOTTOM,
        // Windows keeps its own desktop under the bottom. The window right above it can come to the front in the meantime,
        // and would take the surface along, so it only serves when the icons are in another window.
        Walk { before, desktop, .. } if !before.is_null() && !topmost(before) => {
            if desktop == unsafe { GetShellWindow() } {
                HWND_BOTTOM
            } else {
                before
            }
        }
        // Nothing but the taskbar is over the desktop. An app in the background may not raise its window over the one in
        // front, except by making it topmost. It stops being so as soon as another window opens.
        Walk { under: true, .. } => HWND_TOPMOST,
        _ if topmost(me) => HWND_TOPMOST,
        _ => HWND_NOTOPMOST,
    }
}

const NOWHERE: RECT = RECT { left: 0, top: 0, right: 0, bottom: 0 };

unsafe fn cloaked(hwnd: HWND) -> bool {
    let mut value = 0u32;
    DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED as u32, &mut value as *mut u32 as _, size_of::<u32>() as u32);
    value != 0
}

/// An overlay can cover the whole screen and hide nothing. A window drawn by the GPU alone does not say whether it is
/// transparent, so only the ones that behave like an app count.
unsafe fn see_through(hwnd: HWND, style: u32) -> bool {
    if style & WS_EX_LAYERED != 0 {
        let (mut alpha, mut flags) = (0u8, 0u32);
        if GetLayeredWindowAttributes(hwnd, null_mut(), &mut alpha, &mut flags) == 0 || flags != LWA_ALPHA || alpha != 255 {
            return true;
        }
    }
    style & WS_EX_TRANSPARENT != 0 || (style & WS_EX_NOREDIRECTIONBITMAP != 0 && style & (WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE) != 0)
}

struct Seen {
    /// What of each surface behind the windows none of them hides, in screen pixels.
    left: Vec<(isize, HRGN)>,
    /// The surfaces above the other windows, which none of them hides.
    fronts: Vec<(isize, HRGN)>,
    surface: bool,
    desktop: bool,
    /// A surface is under the desktop, or over another window.
    astray: bool,
}

unsafe extern "system" fn look(hwnd: HWND, data: LPARAM) -> i32 {
    let seen = &mut *(data as *mut Seen);
    if IsWindowVisible(hwnd) == 0 {
        return 1;
    }
    if holds_icons(hwnd) {
        seen.desktop = true;
        return 1;
    }
    if let Some(front) = front(hwnd) {
        seen.surface |= !front;
        seen.astray |= !front && seen.desktop;
        return 1;
    }
    let style = GetWindowLongPtrW(hwnd, GWL_EXSTYLE) as u32;
    if seen.desktop || IsIconic(hwnd) != 0 || see_through(hwnd, style) || cloaked(hwnd) {
        return 1;
    }
    seen.astray |= seen.surface;
    let mut hides = CreateRectRgn(0, 0, 0, 0);
    let mut at = NOWHERE;
    // A maximized Chromium window has a shape too, so the shape counts as what the window hides.
    if GetWindowRgn(hwnd, hides) != RGN_ERROR && GetWindowRect(hwnd, &mut at) != 0 {
        OffsetRgn(hides, at.left, at.top);
    } else {
        DeleteObject(hides);
        DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS as u32, &mut at as *mut RECT as _, size_of::<RECT>() as u32);
        hides = CreateRectRgn(at.left, at.top, at.right, at.bottom);
    }
    for (_, left) in &seen.left {
        CombineRgn(*left, *left, hides, RGN_DIFF);
    }
    DeleteObject(hides);
    1
}

/// Puts the surfaces back above the desktop when something moved, and rests the ones nobody can see.
fn tend() {
    let Some((app, _)) = APP.get() else { return };
    let mut seen = unsafe {
        let part = |front: bool| {
            let surfaces = SURFACES.lock().unwrap();
            surfaces.iter().filter(|s| s.front == front).map(|s| (s.hwnd, region(&[&s.shape[..], &s.boxes[..]].concat(), (s.area.0, s.area.1)))).collect::<Vec<_>>()
        };
        Seen { left: part(false), fronts: part(true), surface: false, desktop: false, astray: false }
    };
    if seen.left.is_empty() && seen.fronts.is_empty() {
        return;
    }
    unsafe { EnumWindows(Some(look), &mut seen as *mut Seen as LPARAM) };
    if seen.astray {
        for (hwnd, _) in &seen.left {
            unsafe { SetWindowPos(*hwnd as HWND, above_desktop(*hwnd as HWND), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE) };
        }
    }
    let locked = LOCKED.load(Ordering::Relaxed) || (GAME.load(Ordering::Relaxed) && unsafe { full_screen() });
    let mut turned = Vec::new();
    {
        let mut surfaces = SURFACES.lock().unwrap();
        for (hwnd, left) in seen.left.into_iter().chain(seen.fronts) {
            let hidden = unsafe {
                let empty = CreateRectRgn(0, 0, 0, 0);
                let hidden = CombineRgn(empty, left, empty, RGN_OR) == NULLREGION;
                DeleteObject(empty);
                DeleteObject(left);
                hidden || locked
            };
            let Some(s) = surfaces.iter_mut().find(|s| s.hwnd == hwnd) else { continue };
            s.covered = if hidden && !s.shape.is_empty() { s.covered.or_else(|| Some(Instant::now())) } else { None };
            let rest = match s.covered.map(|since| since.elapsed()) {
                Some(long) if long >= SLEEP_AFTER => Rest::Asleep,
                Some(long) if long >= HIDE_AFTER => Rest::Hidden,
                _ => Rest::Awake,
            };
            if rest != s.rest {
                s.rest = rest;
                turned.push((s.label.clone(), rest));
            }
        }
    }
    for (label, rest) in turned {
        let Some(window) = app.get_webview_window(&label) else { continue };
        let _ = match rest {
            Rest::Awake => window.as_ref().show(),
            Rest::Hidden => window.as_ref().hide(),
            Rest::Asleep => window.with_webview(|view| unsafe { doze(&view.controller()) }),
        };
    }
}

/// A hidden page still runs its timers. A suspended one does nothing and gives its memory back, until it is shown again.
unsafe fn doze(controller: &ICoreWebView2Controller) {
    if let Ok(view) = controller.CoreWebView2().and_then(|view| view.cast::<ICoreWebView2_3>()) {
        let _ = view.TrySuspend(&TrySuspendCompletedHandler::create(Box::new(|_, _| Ok(()))));
    }
}

unsafe extern "system" fn on_event(_: HWINEVENTHOOK, _: u32, _: HWND, _: i32, _: i32, _: u32, _: u32) {
    tend();
}

unsafe extern "system" fn watch_proc(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM, _: usize, _: usize) -> LRESULT {
    const WTS_SESSION_LOCK: usize = 7;
    const WTS_SESSION_UNLOCK: usize = 8;
    let changed = || {
        if let Some((app, changed)) = APP.get() {
            changed(app);
        }
    };
    match msg {
        WM_TIMER => tend(),
        WM_DISPLAYCHANGE | WM_SETTINGCHANGE => changed(),
        WM_POWERBROADCAST if wp as u32 == PBT_APMRESUMEAUTOMATIC => changed(),
        WM_WTSSESSION_CHANGE if wp == WTS_SESSION_LOCK || wp == WTS_SESSION_UNLOCK => {
            LOCKED.store(wp == WTS_SESSION_LOCK, Ordering::Relaxed);
            tend();
        }
        _ if msg == TASKBAR_CREATED.load(Ordering::Relaxed) && msg != 0 => {
            changed();
            tend();
        }
        _ => {}
    }
    DefSubclassProc(hwnd, msg, wp, lp)
}

/// Runs on the main thread. `game` hides the widgets while a full screen app is open. `changed` is told when the monitors,
/// the taskbar or the wallpaper may have moved.
pub fn watch(app: &AppHandle, game: bool, changed: fn(&AppHandle)) {
    GAME.store(game, Ordering::Relaxed);
    if APP.set((app.clone(), changed)).is_err() {
        return;
    }
    unsafe {
        TASKBAR_CREATED.store(RegisterWindowMessageW(windows_sys::core::w!("TaskbarCreated")), Ordering::Relaxed);
        // Not a message-only window: those get no broadcast.
        let hwnd = CreateWindowExW(WS_EX_TOOLWINDOW, windows_sys::core::w!("STATIC"), null(), WS_POPUP, 0, 0, 0, 0, null_mut(), null_mut(), null_mut(), null());
        SetWindowSubclass(hwnd, Some(watch_proc), SUBCLASS, 0);
        WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_THIS_SESSION);
        SetTimer(hwnd, 1, TICK, None);
        SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, null_mut(), Some(on_event), 0, 0, WINEVENT_OUTOFCONTEXT);
        SetWinEventHook(EVENT_SYSTEM_MINIMIZESTART, EVENT_SYSTEM_MINIMIZEEND, null_mut(), Some(on_event), 0, 0, WINEVENT_OUTOFCONTEXT);
        SetWinEventHook(EVENT_SYSTEM_MOVESIZEEND, EVENT_SYSTEM_MOVESIZEEND, null_mut(), Some(on_event), 0, 0, WINEVENT_OUTOFCONTEXT);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use windows_sys::core::w;

    #[test]
    fn a_folder_that_opens_is_not_the_desktop() {
        unsafe {
            let view = WNDCLASSW { lpfnWndProc: Some(DefWindowProcW), lpszClassName: w!("SHELLDLL_DefView"), ..std::mem::zeroed() };
            RegisterClassW(&view);
            let folder = CreateWindowExW(WS_EX_NOACTIVATE, w!("STATIC"), null(), WS_POPUP | WS_VISIBLE, 0, 0, 0, 0, null_mut(), null_mut(), null_mut(), null());
            let child = CreateWindowExW(0, w!("SHELLDLL_DefView"), null(), WS_CHILD, 0, 0, 0, 0, folder, null_mut(), null_mut(), null());
            let found = FindWindowExW(folder, null_mut(), w!("SHELLDLL_DefView"), null());
            let desktop = holds_icons(folder);
            DestroyWindow(folder);
            assert!(!child.is_null() && found == child);
            assert!(!desktop);
        }
    }

    #[test]
    fn a_window_takes_the_mouse_over_its_clickable_widgets_only() {
        unsafe {
            let hwnd = CreateWindowExW(WS_EX_TOOLWINDOW, w!("STATIC"), null(), WS_POPUP, 0, 0, 0, 0, null_mut(), null_mut(), null_mut(), null());
            let (here, away) = ((0, 0, 200_000, 200_000), (-10, -10, 1, 1));
            let through = |shape: &[Rect], takes: &[Rect]| {
                SURFACES.lock().unwrap().retain(|s| s.hwnd != hwnd as isize);
                let (shape, takes) = (shape.to_vec(), takes.to_vec());
                SURFACES.lock().unwrap().push(Surface { label: "test".into(), hwnd: hwnd as isize, front: true, area: (-100_000, -100_000, 0, 0), shape, takes, boxes: Vec::new(), covered: None, rest: Rest::Awake });
                follow(hwnd);
                GetWindowLongPtrW(hwnd, GWL_EXSTYLE) as u32 & WS_EX_TRANSPARENT != 0
            };
            assert!(!through(&[here], &[here]));
            assert!(through(&[here], &[]));
            assert!(!through(&[here, away], &[here]));
            assert!(through(&[here, away], &[away]));
            assert!(!through(&[], &[]));
            SURFACES.lock().unwrap().retain(|s| s.hwnd != hwnd as isize);
            DestroyWindow(hwnd);
        }
    }
}
