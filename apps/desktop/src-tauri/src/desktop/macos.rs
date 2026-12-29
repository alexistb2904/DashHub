use std::cell::RefCell;
use std::collections::HashMap;
use std::ptr::NonNull;

use block2::RcBlock;
use objc2::rc::Retained;
use objc2::runtime::AnyObject;
use objc2::{define_class, ClassType, MainThreadOnly};
use objc2_app_kit::{
    NSApplicationDidChangeScreenParametersNotification, NSColor, NSEvent, NSEventMask, NSPanel, NSResponder, NSScreen, NSWindow, NSWindowCollectionBehavior,
    NSWindowStyleMask, NSWorkspace, NSWorkspaceActiveSpaceDidChangeNotification, NSWorkspaceDidWakeNotification,
};
use objc2_foundation::{MainThreadMarker, NSNotification, NSNotificationCenter, NSObject, NSPoint, NSRect, NSSize};
use tauri::{AppHandle, WebviewWindow};

use super::Rect;

const FLOATING_WINDOW_LEVEL_KEY: i32 = 5;
const DESKTOP_ICON_WINDOW_LEVEL_KEY: i32 = 18;

#[link(name = "CoreGraphics", kind = "framework")]
extern "C" {
    fn CGWindowLevelForKey(key: i32) -> i32;
}

define_class!(
    // A click on an ordinary window brings its app to the front. Only a panel can take one and leave the app in front alone.
    #[unsafe(super(NSPanel, NSWindow, NSResponder, NSObject))]
    #[thread_kind = MainThreadOnly]
    #[name = "DashHubDesktopPanel"]
    struct Panel;

    impl Panel {
        #[unsafe(method(canBecomeKeyWindow))]
        fn can_become_key(&self) -> bool {
            true
        }

        #[unsafe(method(canBecomeMainWindow))]
        fn can_become_main(&self) -> bool {
            false
        }
    }
);

struct Surface {
    window: Retained<NSWindow>,
    takes: Vec<Rect>,
}

// The system calls below only work on the main thread, which is where every function of this file runs.
thread_local! {
    static SURFACES: RefCell<HashMap<String, Surface>> = RefCell::new(HashMap::new());
    static WATCHED: RefCell<Vec<Retained<AnyObject>>> = const { RefCell::new(Vec::new()) };
}

fn native(window: &WebviewWindow) -> Option<Retained<NSWindow>> {
    unsafe { Retained::retain(window.ns_window().ok()?.cast()) }
}

pub fn adopt(window: &WebviewWindow, area: Rect, front: bool) {
    let Some(ns) = native(window) else { return };
    unsafe {
        AnyObject::set_class(&ns, Panel::class());
        let level = if front { CGWindowLevelForKey(FLOATING_WINDOW_LEVEL_KEY) } else { CGWindowLevelForKey(DESKTOP_ICON_WINDOW_LEVEL_KEY) + 1 };
        ns.setLevel(level as isize);
    }
    ns.setStyleMask(NSWindowStyleMask::Borderless | NSWindowStyleMask::NonactivatingPanel);
    let full_screen = if front { NSWindowCollectionBehavior::FullScreenAuxiliary } else { NSWindowCollectionBehavior::FullScreenNone };
    ns.setCollectionBehavior(NSWindowCollectionBehavior::CanJoinAllSpaces | NSWindowCollectionBehavior::Stationary | NSWindowCollectionBehavior::IgnoresCycle | full_screen);
    ns.setOpaque(false);
    ns.setBackgroundColor(Some(&NSColor::clearColor()));
    ns.setHasShadow(false);
    ns.setHidesOnDeactivate(false);
    ns.setIgnoresMouseEvents(true);
    SURFACES.with_borrow_mut(|all| all.insert(window.label().to_string(), Surface { window: ns.clone(), takes: Vec::new() }));
    place(window, area);
    ns.orderFrontRegardless();
}

/// The server counts from the top of the main screen, AppKit from its bottom.
pub fn place(window: &WebviewWindow, (x, y, w, h): Rect) {
    let (Some(ns), Some(mark)) = (native(window), MainThreadMarker::new()) else { return };
    let Some(main) = NSScreen::screens(mark).firstObject() else { return };
    let bottom = main.frame().size.height - (y + h) as f64;
    ns.setFrame_display(NSRect::new(NSPoint::new(x as f64, bottom), NSSize::new(w as f64, h as f64)), true);
}

pub fn shape(window: &WebviewWindow, _: &[Rect], takes: &[Rect]) {
    SURFACES.with_borrow_mut(|all| {
        if let Some(s) = all.get_mut(window.label()) {
            s.takes = takes.to_vec();
        }
    });
    follow();
}

pub fn keyboard(window: &WebviewWindow) {
    if let Some(ns) = native(window) {
        ns.makeKeyWindow();
    }
}

/// WebKit already rests a page that nobody can see.
pub fn wake(_: &WebviewWindow) {}

/// Only Linux is told by the server.
pub fn rest(_: &WebviewWindow) {}

pub fn expect(_: &WebviewWindow, _: Vec<Rect>) {}

pub fn forget(window: &WebviewWindow) {
    SURFACES.with_borrow_mut(|all| all.remove(window.label()));
}

/// A window takes the mouse everywhere or nowhere, so it only takes it while the pointer is over a widget.
fn follow() {
    // A drag that started on a widget goes on outside of it.
    if NSEvent::pressedMouseButtons() != 0 {
        return;
    }
    let at = NSEvent::mouseLocation();
    SURFACES.with_borrow(|all| {
        for s in all.values() {
            let frame = s.window.frame();
            let (x, y) = (at.x - frame.origin.x, frame.origin.y + frame.size.height - at.y);
            let over = s.takes.iter().any(|&(left, top, w, h)| x >= left as f64 && x < (left + w) as f64 && y >= top as f64 && y < (top + h) as f64);
            if s.window.ignoresMouseEvents() == over {
                s.window.setIgnoresMouseEvents(!over);
            }
        }
    });
}

/// `changed` is told when the monitors, the Dock or the wallpaper may have moved.
pub fn watch(app: &AppHandle, _: bool, changed: fn(&AppHandle)) {
    if WATCHED.with_borrow(|all| !all.is_empty()) {
        return;
    }
    let moves = NSEventMask::MouseMoved | NSEventMask::LeftMouseUp | NSEventMask::RightMouseUp;
    let elsewhere = RcBlock::new(|_: NonNull<NSEvent>| follow());
    let here = RcBlock::new(|event: NonNull<NSEvent>| {
        follow();
        event.as_ptr()
    });
    let app = app.clone();
    let told = RcBlock::new(move |_: NonNull<NSNotification>| changed(&app));
    let mut kept: Vec<Retained<AnyObject>> = Vec::new();
    unsafe {
        kept.extend(NSEvent::addGlobalMonitorForEventsMatchingMask_handler(moves, &elsewhere));
        kept.extend(NSEvent::addLocalMonitorForEventsMatchingMask_handler(moves, &here));
        let center = NSNotificationCenter::defaultCenter();
        kept.push(center.addObserverForName_object_queue_usingBlock(Some(NSApplicationDidChangeScreenParametersNotification), None, None, &told).into());
        let center = NSWorkspace::sharedWorkspace().notificationCenter();
        for name in [NSWorkspaceDidWakeNotification, NSWorkspaceActiveSpaceDidChangeNotification] {
            kept.push(center.addObserverForName_object_queue_usingBlock(Some(name), None, None, &told).into());
        }
    }
    WATCHED.with_borrow_mut(|all| *all = kept);
}
