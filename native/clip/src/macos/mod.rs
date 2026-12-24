mod audio;
mod capture;
mod encoder;
mod engine;
mod write;

use crate::ring::SECOND;
use crate::{fault, spawn, Config, Outcome, Shared};
use capture::Shareable;
use objc2::rc::{autoreleasepool, Retained};
use objc2_av_foundation::{AVCaptureDevice, AVMediaTypeAudio};
use objc2_core_foundation::CFRetained;
use objc2_core_graphics::{
	CGDisplayBounds, CGDisplayCopyDisplayMode, CGDisplayMode, CGError, CGGetActiveDisplayList, CGMainDisplayID, CGPreflightScreenCaptureAccess,
};
use objc2_core_media::{kCMVideoCodecType_H264, kCMVideoCodecType_HEVC, CMClock, CMSampleBuffer, CMTime, CMTimeFlags};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::thread;
use std::time::Duration;

#[derive(Clone)]
pub struct Frame(CFRetained<CMSampleBuffer>);

// SAFETY: a compressed sample buffer is never changed once encoded, and Core Media counts its references atomically.
unsafe impl Send for Frame {}

fn ticks(time: CMTime) -> Option<i64> {
	(time.flags.contains(CMTimeFlags::Valid) && time.timescale > 0).then(|| (time.value as i128 * SECOND as i128 / time.timescale as i128) as i64)
}

fn time(ticks: i64) -> CMTime {
	unsafe { CMTime::new(ticks, SECOND as i32) }
}

fn now() -> i64 {
	ticks(unsafe { CMClock::host_time_clock().time() }).unwrap_or(0)
}

fn displays() -> Vec<u32> {
	let mut ids = [0u32; 16];
	let mut count = 0;
	let status = unsafe { CGGetActiveDisplayList(ids.len() as u32, ids.as_mut_ptr(), &mut count) };
	if status != CGError::Success {
		return Vec::new();
	}
	ids[..count as usize].to_vec()
}

fn mode(display: u32) -> Option<CFRetained<CGDisplayMode>> {
	CGDisplayCopyDisplayMode(display)
}

/// The size in pixels, turned the way the display is.
fn pixels(display: u32) -> (usize, usize) {
	let mode = mode(display);
	let (w, h) = (CGDisplayMode::pixel_width(mode.as_deref()), CGDisplayMode::pixel_height(mode.as_deref()));
	let bounds = CGDisplayBounds(display).size;
	if (w > h) == (bounds.width > bounds.height) {
		(w, h)
	} else {
		(h, w)
	}
}

pub fn prepare() -> Outcome<()> {
	// A command line process has no window server connection until Core Graphics is asked something, and ScreenCaptureKit aborts without one.
	CGMainDisplayID();
	Ok(())
}

#[allow(deprecated)]
fn microphones() -> Vec<Retained<AVCaptureDevice>> {
	let Some(audio) = (unsafe { AVMediaTypeAudio }) else { return Vec::new() };
	unsafe { AVCaptureDevice::devicesWithMediaType(audio) }.to_vec()
}

pub fn list() -> Outcome<Value> {
	autoreleasepool(|_| {
		let main = CGMainDisplayID();
		let monitors: Vec<Value> = displays()
			.into_iter()
			.map(|id| {
				let ((width, height), place) = (pixels(id), CGDisplayBounds(id));
				let area = [place.origin.x, place.origin.y, place.size.width, place.size.height];
				let hz = CGDisplayMode::refresh_rate(mode(id).as_deref()).round();
				let hz = if hz > 0.0 { hz as u32 } else { 60 };
				json!({"id": id.to_string(), "width": width, "height": height, "area": area, "hz": hz, "primary": id == main})
			})
			.collect();
		let mut audio = vec![
			json!({"id": "default", "name": "", "kind": "output"}),
			json!({"id": "default", "name": "", "kind": "input"}),
		];
		for device in microphones() {
			let (id, name) = unsafe { (device.uniqueID(), device.localizedName()) };
			audio.push(json!({"id": id.to_string(), "name": name.to_string(), "kind": "input"}));
		}
		// Asking ScreenCaptureKit without the permission would open the system prompt from a mere listing.
		if CGPreflightScreenCaptureAccess() {
			if let Ok(content) = Shareable::get() {
				let apps: BTreeMap<String, String> = content.applications().into_iter().map(|app| (app.bundle, app.name)).collect();
				for (id, name) in apps.into_iter().filter(|(id, name)| !id.is_empty() && !name.is_empty()) {
					audio.push(json!({"id": id, "name": name, "kind": "app"}));
				}
			}
		}
		let hardware = cfg!(target_arch = "aarch64") || encoder::hardware(kCMVideoCodecType_H264);
		let hevc = encoder::hardware(kCMVideoCodecType_HEVC);
		Ok(json!({"monitors": monitors, "audio": audio, "hardware": hardware, "hevc": hevc, "dedicated": cfg!(target_arch = "aarch64")}))
	})
}

pub fn start(config: &Config, ring: &Shared) {
	let (config, ring) = (config.clone(), ring.clone());
	spawn(move || engine::run(config, ring));
}

pub fn save(path: &str, length: i64, ring: &Shared) -> Outcome<i64> {
	let end = now();
	thread::sleep(Duration::from_millis(300));
	let cut = ring.lock().unwrap().cut(end, length).ok_or_else(|| fault("empty", ""))?;
	autoreleasepool(|_| write::mp4(path, &cut))?;
	Ok(cut.end - cut.start)
}
