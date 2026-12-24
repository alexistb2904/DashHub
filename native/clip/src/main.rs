#[cfg(target_os = "macos")]
#[path = "macos/mod.rs"]
mod platform;
mod ring;
#[cfg(windows)]
#[path = "windows/mod.rs"]
mod platform;

#[cfg(not(any(windows, target_os = "macos")))]
compile_error!("On Linux, DashHub drives gpu-screen-recorder instead of this engine");

use ring::Ring;
use serde::Deserialize;
use serde_json::{json, Value};
use std::io::{BufRead, Write};
use std::sync::{Arc, Mutex};

pub type Shared = Arc<Mutex<Ring<platform::Frame>>>;

/// `code` is what DashHub translates, `detail` what the system answered.
#[derive(Debug)]
pub struct Fault {
	pub code: &'static str,
	pub detail: String,
}

pub type Outcome<T> = Result<T, Fault>;

pub fn fault(code: &'static str, detail: impl std::fmt::Display) -> Fault {
	Fault { code, detail: detail.to_string() }
}

#[derive(Clone, Copy, Deserialize, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
	Output,
	Input,
	App,
}

#[derive(Clone, Deserialize)]
pub struct Source {
	pub id: String,
	pub kind: Kind,
	pub level: f32,
}

#[derive(Clone, Deserialize)]
pub struct Config {
	#[serde(default)]
	pub monitor: String,
	pub height: u32,
	pub fps: u32,
	pub bitrate: u32,
	pub seconds: u32,
	#[serde(default)]
	pub hevc: bool,
	#[serde(default)]
	pub software: bool,
	pub sources: Vec<Source>,
}

#[derive(Deserialize)]
#[serde(tag = "do", rename_all = "lowercase")]
enum Command {
	Save { id: u64, path: String, seconds: u32 },
	Levels { levels: Vec<f32> },
}

pub fn say(value: Value) {
	let mut out = std::io::stdout().lock();
	let _ = writeln!(out, "{value}").and_then(|_| out.flush());
}

pub fn complain(fault: &Fault, source: Option<usize>) {
	say(json!({"event": "error", "code": fault.code, "detail": fault.detail, "source": source}));
}

fn save(ring: &Shared, id: u64, path: &str, seconds: u32) {
	let partial = format!("{path}.part");
	let done = platform::save(&partial, ring::ticks(seconds), ring)
		.and_then(|length| std::fs::rename(&partial, path).map(|_| length).map_err(|e| fault("write", e)));
	match done {
		Ok(length) => say(json!({"event": "saved", "id": id, "path": path, "seconds": length as f64 / ring::SECOND as f64})),
		Err(e) => {
			let _ = std::fs::remove_file(&partial);
			say(json!({"event": "failed", "id": id, "code": e.code, "detail": e.detail}));
		}
	}
}

fn main() {
	if let Err(e) = platform::prepare() {
		complain(&e, None);
		std::process::exit(1);
	}
	if std::env::args().nth(1).as_deref() == Some("list") {
		return match platform::list() {
			Ok(found) => say(found),
			Err(e) => complain(&e, None),
		};
	}
	let mut lines = std::io::stdin().lock().lines().map_while(Result::ok);
	let config: Config = match lines.next().map(|line| serde_json::from_str(&line)) {
		Some(Ok(config)) => config,
		Some(Err(e)) => return complain(&fault("config", e), None),
		None => return,
	};
	let ring: Shared = Arc::new(Mutex::new(Ring::new(config.sources.iter().map(|s| s.level).collect(), config.seconds)));
	platform::start(&config, &ring);
	for line in lines {
		match serde_json::from_str(&line) {
			Ok(Command::Save { id, path, seconds }) => {
				let ring = ring.clone();
				std::thread::spawn(move || save(&ring, id, &path, seconds));
			}
			Ok(Command::Levels { levels }) => ring.lock().unwrap().set_levels(&levels),
			Err(e) => complain(&fault("config", e), None),
		}
	}
	// DashHub closed the pipe, or is gone: nothing is left running behind it.
	std::process::exit(0);
}
