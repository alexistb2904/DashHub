mod audio;
mod draw;
mod encoder;
mod mp4;
mod screen;

use encoder::Codec;
pub use mp4::Writer;

use crate::ring::{Packet, SECOND};
use crate::{complain, fault, spawn, Config, Fault, Kind, Outcome, Shared};
use serde_json::{json, Value};
use std::sync::Arc;
use windows::Win32::Foundation::{CloseHandle, HANDLE};
use windows::Win32::Media::MediaFoundation::{MFStartup, MFSTARTUP_LITE, MF_VERSION};
use windows::Win32::System::Com::{CoInitializeEx, COINIT_MULTITHREADED};
use windows::Win32::System::Performance::{QueryPerformanceCounter, QueryPerformanceFrequency};
use windows::Win32::UI::HiDpi::{SetProcessDpiAwarenessContext, DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2};

#[derive(Clone)]
pub struct Frame {
	pub bytes: Arc<Vec<u8>>,
	pub codec: Codec,
}

impl Frame {
	pub fn weight(&self) -> usize {
		self.bytes.len()
	}
}

pub type Packed = Packet<Frame>;

pub fn failed(code: &'static str) -> impl Fn(windows::core::Error) -> Fault {
	move |e| fault(code, format!("{} (0x{:08X})", e.message(), e.code().0))
}

pub fn now() -> i64 {
	let (mut count, mut per_second) = (0, 1);
	unsafe {
		let _ = QueryPerformanceCounter(&mut count);
		let _ = QueryPerformanceFrequency(&mut per_second);
	}
	(count as i128 * SECOND as i128 / per_second as i128) as i64
}

pub struct Handle(pub HANDLE);

impl Drop for Handle {
	fn drop(&mut self) {
		unsafe {
			let _ = CloseHandle(self.0);
		}
	}
}

pub fn com() {
	unsafe {
		let _ = CoInitializeEx(None, COINIT_MULTITHREADED);
	}
}

pub fn prepare() -> Outcome<()> {
	com();
	unsafe {
		// Without it, the sizes of a scaled screen are not its pixels, and HDR capture is refused.
		let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
	}
	unsafe { MFStartup(MF_VERSION, MFSTARTUP_LITE) }.map_err(failed("encoder"))
}

pub fn list() -> Outcome<Value> {
	let (monitors, hardware, hevc, dedicated) = unsafe { screen::list() }.map_err(failed("screen"))?;
	Ok(json!({"monitors": monitors, "audio": unsafe { audio::list() }, "hardware": hardware, "hevc": hevc, "dedicated": dedicated}))
}

pub fn start(config: &Config, ring: &Shared) {
	for (index, source) in config.sources.iter().cloned().enumerate() {
		let ring = ring.clone();
		spawn(move || audio::run(index, source, ring));
	}
	let (config, ring) = (config.clone(), ring.clone());
	spawn(move || screen::run(config, ring));
}

/// Tells a problem once, until it is over or becomes another one.
pub struct Teller {
	source: Option<usize>,
	told: String,
}

impl Teller {
	pub fn new(source: Option<usize>) -> Self {
		Teller { source, told: String::new() }
	}

	pub fn tell(&mut self, fault: &Fault) {
		let text = format!("{} {}", fault.code, fault.detail);
		if self.told != text {
			complain(fault, self.source);
			self.told = text;
		}
	}

	pub fn over(&mut self) {
		if !std::mem::take(&mut self.told).is_empty() {
			crate::say(json!({"event": "recovered", "source": self.source}));
		}
	}
}

pub fn is_app(kind: Kind) -> bool {
	kind == Kind::App
}
