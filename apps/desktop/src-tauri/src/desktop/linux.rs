use std::cell::RefCell;
use std::collections::HashMap;
use std::ffi::{c_char, c_int, c_void, CStr};
use std::time::Duration;

use gtk::cairo::{RectangleInt, Region};
use gtk::gdk::{self, prelude::*};
use gtk::glib::{self, translate::ToGlibPtr};
use gtk::prelude::*;
use tauri::{AppHandle, WebviewWindow};

use super::Rect;

const LIBRARY: &CStr = c"libgtk-layer-shell.so.0";
const BOTTOM: c_int = 1;
const TOP: c_int = 2;
const EDGES: c_int = 4;
const NO_KEYBOARD: c_int = 0;
const KEYBOARD_ON_DEMAND: c_int = 2;
/// What a page takes to draw again once it is shown.
const DRAWN: Duration = Duration::from_millis(400);

/// Read when it is needed, so DashHub starts where the library is missing. The server tells the user about it.
struct LayerShell {
    init: unsafe extern "C" fn(*mut c_void),
    layer: unsafe extern "C" fn(*mut c_void, c_int),
    monitor: unsafe extern "C" fn(*mut c_void, *mut c_void),
    anchor: unsafe extern "C" fn(*mut c_void, c_int, c_int),
    keyboard: unsafe extern "C" fn(*mut c_void, c_int),
}

// Every function of this file runs on the main thread, as GTK asks.
thread_local! {
    static SHELL: Option<LayerShell> = load();
    static WATCHED: RefCell<bool> = const { RefCell::new(false) };
    /// The windows that keep their last picture, and whether they are still covered.
    static KEPT: RefCell<HashMap<String, bool>> = RefCell::new(HashMap::new());
}

fn load() -> Option<LayerShell> {
    unsafe {
        let library = libc::dlopen(LIBRARY.as_ptr(), libc::RTLD_NOW);
        if library.is_null() {
            return None;
        }
        let find = |name: &CStr| -> Option<*mut c_void> {
            let found = libc::dlsym(library, name.as_ptr() as *const c_char);
            (!found.is_null()).then_some(found)
        };
        let supported: unsafe extern "C" fn() -> c_int = std::mem::transmute(find(c"gtk_layer_is_supported")?);
        if supported() == 0 {
            return None;
        }
        Some(LayerShell {
            init: std::mem::transmute(find(c"gtk_layer_init_for_window")?),
            layer: std::mem::transmute(find(c"gtk_layer_set_layer")?),
            monitor: std::mem::transmute(find(c"gtk_layer_set_monitor")?),
            anchor: std::mem::transmute(find(c"gtk_layer_set_anchor")?),
            keyboard: std::mem::transmute(find(c"gtk_layer_set_keyboard_mode")?),
        })
    }
}

fn wayland() -> bool {
    gdk::Display::default().is_some_and(|display| display.type_().name() == "GdkWaylandDisplay")
}

fn pointer(window: &gtk::ApplicationWindow) -> *mut c_void {
    let window: *mut gtk::ffi::GtkApplicationWindow = window.to_glib_none().0;
    window.cast()
}

pub fn adopt(window: &WebviewWindow, area: Rect, front: bool) {
    let Ok(gtk) = window.gtk_window() else { return };
    gtk.set_app_paintable(true);
    if wayland() {
        let ready = SHELL.with(|shell| {
            let Some(shell) = shell else { return false };
            let at = pointer(&gtk);
            unsafe {
                (shell.init)(at);
                (shell.layer)(at, if front { TOP } else { BOTTOM });
                (shell.keyboard)(at, NO_KEYBOARD);
                // Held by the four sides, it fills what the panels leave free.
                (0..EDGES).for_each(|edge| (shell.anchor)(at, edge, 1));
            }
            true
        });
        if !ready {
            return;
        }
    } else {
        gtk.set_type_hint(gdk::WindowTypeHint::Normal);
        gtk.set_keep_below(!front);
        gtk.set_keep_above(front);
        gtk.stick();
        gtk.set_skip_taskbar_hint(true);
        gtk.set_skip_pager_hint(true);
        gtk.set_accept_focus(false);
        gtk.set_focus_on_map(false);
    }
    place(window, area);
    // Nothing takes the pointer until the page says where its widgets are.
    cut(&gtk, &Region::create(), &Region::create());
    gtk.show_all();
    if !wayland() {
        place(window, area);
    }
}

pub fn place(window: &WebviewWindow, (x, y, w, h): Rect) {
    let Ok(gtk) = window.gtk_window() else { return };
    if !wayland() {
        // X11 counts in the monitor's own pixels, GTK in its scaled ones.
        let scale = gtk.scale_factor().max(1);
        gtk.move_(x / scale, y / scale);
        gtk.resize(w / scale, h / scale);
        return;
    }
    let Some(display) = gdk::Display::default() else { return };
    let middle = (x + w / 2, y + h / 2);
    let monitor = (0..display.n_monitors()).filter_map(|i| display.monitor(i)).find(|monitor| {
        let at = monitor.geometry();
        middle.0 >= at.x() && middle.0 < at.x() + at.width() && middle.1 >= at.y() && middle.1 < at.y() + at.height()
    });
    if let Some(monitor) = monitor {
        let monitor: *mut gdk::ffi::GdkMonitor = monitor.to_glib_none().0;
        SHELL.with(|shell| shell.as_ref().map(|shell| unsafe { (shell.monitor)(pointer(&gtk), monitor.cast()) }));
    }
}

pub fn shape(window: &WebviewWindow, rects: &[Rect], takes: &[Rect]) {
    let Ok(gtk) = window.gtk_window() else { return };
    let region = |rects: &[Rect]| Region::create_rectangles(&rects.iter().map(|&(x, y, w, h)| RectangleInt::new(x, y, w, h)).collect::<Vec<_>>());
    cut(&gtk, &region(rects), &region(takes));
    redraw(window);
}

fn cut(gtk: &gtk::ApplicationWindow, region: &Region, takes: &Region) {
    gtk.input_shape_combine_region(Some(takes));
    // Without a compositor, X11 would draw everything around the widgets in black.
    if !wayland() {
        gtk.shape_combine_region(Some(region));
    }
}

/// A click never gives the keyboard to a surface. A text field that was clicked still needs it, until another window has it.
pub fn keyboard(window: &WebviewWindow) {
    let Ok(gtk) = window.gtk_window() else { return };
    if wayland() {
        SHELL.with(|shell| shell.as_ref().map(|shell| unsafe { (shell.keyboard)(pointer(&gtk), KEYBOARD_ON_DEMAND) }));
    } else {
        gtk.set_accept_focus(true);
        gtk.present();
    }
}

/// The server tells which monitors are covered, since it already follows the windows. The window keeps its last picture, so
/// the widgets are there as soon as the desktop is, before the page runs again.
pub fn rest(window: &WebviewWindow) {
    let Some(surface) = window.gtk_window().ok().and_then(|gtk| gtk.window()) else { return };
    if KEPT.with_borrow_mut(|all| all.insert(window.label().to_string(), true)).is_none() {
        surface.freeze_updates();
    }
    let _ = window.as_ref().hide();
}

pub fn wake(window: &WebviewWindow) {
    let _ = window.as_ref().show();
    redraw(window);
    let kept = KEPT.with_borrow_mut(|all| all.get_mut(window.label()).map(|covered| *covered = false).is_some());
    let Some(surface) = window.gtk_window().ok().and_then(|gtk| gtk.window()).filter(|_| kept) else { return };
    let label = window.label().to_string();
    glib::timeout_add_local_once(DRAWN, move || {
        if KEPT.with_borrow_mut(|all| all.get(&label) == Some(&false) && all.remove(&label).is_some()) {
            surface.thaw_updates();
        }
    });
}

/// WebKit loses parts of what it draws while a page starts or comes back, and then only draws again what changes. Once more a
/// second later, because the first time can come too early on X11.
fn redraw(window: &WebviewWindow) {
    let _ = window.eval(
        "for (const wait of [0, 1000]) setTimeout(() => {
            const root = document.documentElement;
            root.style.background = '#00000001';
            root.offsetHeight;
            root.style.background = '';
        }, wait);",
    );
}

pub fn expect(_: &WebviewWindow, _: Vec<Rect>) {}

pub fn forget(window: &WebviewWindow) {
    KEPT.with_borrow_mut(|all| all.remove(window.label()));
}

/// `changed` is told when the monitors or the panels may have moved.
pub fn watch(app: &AppHandle, _: bool, changed: fn(&AppHandle)) {
    if WATCHED.replace(true) {
        return;
    }
    let Some(screen) = gdk::Screen::default() else { return };
    let (sizes, monitors) = (app.clone(), app.clone());
    screen.connect_size_changed(move |_| changed(&sizes));
    screen.connect_monitors_changed(move |_| changed(&monitors));
}
