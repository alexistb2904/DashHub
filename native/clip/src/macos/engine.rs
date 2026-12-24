use super::audio::Collector;
use super::capture::{self, Feed, Microphone, Picture, Shareable, Stream};
use super::encoder::Encoder;
use super::{displays, now, pixels};
use crate::{complain, fault, say, Config, Fault, Kind, Shared, Source};
use block2::RcBlock;
use objc2::rc::autoreleasepool;
use objc2::runtime::Bool;
use objc2_av_foundation::{AVAuthorizationStatus, AVCaptureDevice, AVMediaTypeAudio};
use objc2_core_graphics::{CGMainDisplayID, CGPreflightScreenCaptureAccess, CGRequestScreenCaptureAccess};
use serde_json::json;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

/// What DashHub reads in the exit code: the screen may not be recorded, or the owner pressed "Stop sharing" in the menu bar.
const REFUSED: i32 = 77;
pub const HALTED: i32 = 78;
const TICK: Duration = Duration::from_millis(500);
const SCREEN_RETRY: Duration = Duration::from_secs(1);
const SOURCE_CHECK: Duration = Duration::from_secs(3);

/// Says a failure once, until the thing works again.
fn tell(told: &mut bool, fault: Fault, source: Option<usize>) {
	if !std::mem::replace(told, true) {
		complain(&fault, source);
	}
}

fn recovered(told: &mut bool, source: Option<usize>) {
	if std::mem::take(told) {
		say(json!({"event": "recovered", "source": source}));
	}
}

/// Which display to record, and its size now.
fn target(config: &Config) -> Option<(u32, (usize, usize))> {
	let found = config.monitor.parse().ok().filter(|id| displays().contains(id));
	let id = found.or_else(|| (!config.strict).then(|| CGMainDisplayID()))?;
	Some((id, pixels(id)))
}

struct Screen {
	stream: Stream,
	shown: (u32, (usize, usize)),
}

enum Live {
	Stream(Stream, Vec<i32>),
	Microphone(Microphone),
}

struct Slot {
	index: usize,
	source: Source,
	live: Option<Live>,
	told: bool,
}

struct Engine {
	config: Config,
	ring: Shared,
	encoder: Option<Arc<Mutex<Encoder>>>,
	screen: Option<Screen>,
	/// The first output source, whose sound comes with the picture.
	sound: Option<usize>,
	slots: Vec<Slot>,
	screen_at: Instant,
	sources_at: Instant,
	/// Whether the video has a problem DashHub was told about.
	told: bool,
}

impl Engine {
	fn screen(&mut self, content: &mut Option<Shareable>) {
		if let Some(why) = self.screen.as_ref().and_then(|s| s.stream.stopped()) {
			self.screen = None;
			tell(&mut self.told, fault("screen", why), None);
		}
		let error = self.encoder.as_ref().and_then(|e| e.lock().unwrap().error());
		if let Some(status) = error {
			self.screen = None;
			self.drop_encoder();
			tell(&mut self.told, fault("encoder", status), None);
		}
		let Some(shown) = target(&self.config) else {
			self.screen = None;
			return tell(&mut self.told, fault("no_device", &self.config.monitor), None);
		};
		if self.screen.as_ref().is_some_and(|s| s.shown != shown) {
			self.screen = None;
		}
		if self.screen.is_some() {
			if let Some(encoder) = &self.encoder {
				encoder.lock().unwrap().refresh(now());
			}
			return;
		}
		if Instant::now() < self.screen_at {
			return;
		}
		self.screen_at = Instant::now() + SCREEN_RETRY;
		let kept = self.encoder.as_ref().filter(|e| e.lock().unwrap().native == shown.1).cloned();
		let encoder = match kept {
			Some(encoder) => encoder,
			None => {
				// The old session goes first, so nothing of the old size can arrive after the restart.
				self.drop_encoder();
				match Encoder::new(&self.config, shown.1, &self.ring) {
					Ok(encoder) => {
						self.ring.lock().unwrap().restart((encoder.size.0 as u32, encoder.size.1 as u32));
						self.encoder.insert(Arc::new(Mutex::new(encoder))).clone()
					}
					Err(e) => return tell(&mut self.told, e, None),
				}
			}
		};
		let feed = Feed {
			screen: Some(encoder.clone()),
			sound: self.sound.map(|index| Mutex::new(Collector::new(&self.ring, index))),
			..Feed::default()
		};
		let (size, hevc, hardware) = {
			let encoder = encoder.lock().unwrap();
			(encoder.size, encoder.hevc, encoder.hardware)
		};
		let picture = Picture { size, fps: self.config.fps };
		match shareable(content).and_then(|content| Stream::start(content, shown.0, &[], Some(picture), feed)) {
			Ok(stream) => {
				self.screen = Some(Screen { stream, shown });
				recovered(&mut self.told, None);
				let fps = self.config.fps;
				say(json!({"event": "ready", "encoder": "VideoToolbox", "hardware": hardware, "hevc": hevc, "width": size.0, "height": size.1, "fps": fps}));
			}
			Err(why) => tell(&mut self.told, fault("screen", why), None),
		}
	}

	fn drop_encoder(&mut self) {
		if let Some(encoder) = self.encoder.take() {
			encoder.lock().unwrap().finish();
		}
	}

	fn sources(&mut self, content: &mut Option<Shareable>, screen_allowed: bool) {
		for slot in &mut self.slots {
			if slot.source.kind == Kind::Input {
				microphone(slot, &self.ring);
			} else if screen_allowed {
				streamed(slot, &self.ring, content);
			}
		}
	}
}

fn shareable(content: &mut Option<Shareable>) -> Result<&Shareable, String> {
	if content.is_none() {
		*content = Some(Shareable::get()?);
	}
	content.as_ref().ok_or_else(String::new)
}

/// A source recorded by its own stream: one application, or a second output.
fn streamed(slot: &mut Slot, ring: &Shared, content: &mut Option<Shareable>) {
	let content = match shareable(content) {
		Ok(content) => content,
		Err(why) => return tell(&mut slot.told, fault("audio", why), Some(slot.index)),
	};
	let only = slot.source.kind == Kind::App;
	let mut apps = if only { content.applications() } else { Vec::new() };
	apps.retain(|app| app.bundle == slot.source.id);
	apps.sort_by_key(|app| app.pid);
	let pids: Vec<i32> = apps.iter().map(|app| app.pid).collect();
	if let Some(Live::Stream(stream, recorded)) = &slot.live {
		if stream.stopped().is_none() && *recorded == pids {
			return recovered(&mut slot.told, Some(slot.index));
		}
		slot.live = None;
	}
	if only && apps.is_empty() {
		return;
	}
	let feed = Feed { sound: Some(Mutex::new(Collector::new(ring, slot.index))), ..Feed::default() };
	match Stream::start(content, CGMainDisplayID(), &apps, None, feed) {
		Ok(stream) => {
			slot.live = Some(Live::Stream(stream, pids));
			recovered(&mut slot.told, Some(slot.index));
		}
		Err(why) => tell(&mut slot.told, fault("audio", why), Some(slot.index)),
	}
}

fn microphone(slot: &mut Slot, ring: &Shared) {
	let Some(audio) = (unsafe { AVMediaTypeAudio }) else { return };
	let status = unsafe { AVCaptureDevice::authorizationStatusForMediaType(audio) };
	if status == AVAuthorizationStatus::NotDetermined {
		// The answer is read at the next check.
		let ignore = RcBlock::new(|_: Bool| {});
		return unsafe { AVCaptureDevice::requestAccessForMediaType_completionHandler(audio, &ignore) };
	}
	if status != AVAuthorizationStatus::Authorized {
		slot.live = None;
		return tell(&mut slot.told, fault("microphone", ""), Some(slot.index));
	}
	if let Some(Live::Microphone(live)) = &slot.live {
		if live.follows(&slot.source.id) {
			return recovered(&mut slot.told, Some(slot.index));
		}
		slot.live = None;
	}
	let started = capture::device(&slot.source.id)
		.ok_or_else(|| "device not found".to_string())
		.and_then(|device| Microphone::start(device, Collector::new(ring, slot.index)));
	match started {
		Ok(live) => {
			slot.live = Some(Live::Microphone(live));
			recovered(&mut slot.told, Some(slot.index));
		}
		Err(why) => tell(&mut slot.told, fault("audio", why), Some(slot.index)),
	}
}

pub fn run(config: Config, ring: Shared) {
	let sound = config.sources.iter().position(|s| s.kind == Kind::Output);
	let slots = config
		.sources
		.iter()
		.enumerate()
		.filter(|(index, _)| Some(*index) != sound)
		.map(|(index, source)| Slot { index, source: source.clone(), live: None, told: false })
		.collect();
	if !CGPreflightScreenCaptureAccess() {
		CGRequestScreenCaptureAccess();
	}
	let mut engine = Engine {
		config,
		ring,
		encoder: None,
		screen: None,
		sound,
		slots,
		screen_at: Instant::now(),
		sources_at: Instant::now(),
		told: false,
	};
	loop {
		autoreleasepool(|_| {
			let mut content = None;
			let allowed = CGPreflightScreenCaptureAccess();
			if allowed {
				engine.screen(&mut content);
			} else if Instant::now() >= engine.screen_at {
				// macOS tells a program about a new permission only when it starts, so DashHub starts this one again.
				complain(&fault("permission", ""), None);
				std::process::exit(REFUSED);
			}
			if Instant::now() >= engine.sources_at {
				engine.sources_at = Instant::now() + SOURCE_CHECK;
				engine.sources(&mut content, allowed);
			}
		});
		thread::sleep(TICK);
	}
}
