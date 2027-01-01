#[cfg(target_os = "macos")]
#[path = "macos/mod.rs"]
mod platform;
mod ring;
#[cfg(windows)]
#[path = "windows/mod.rs"]
mod platform;

#[cfg(not(any(windows, target_os = "macos")))]
compile_error!("On Linux, DashHub drives gpu-screen-recorder instead of this engine");

use ring::{Chunk, Reel, Ring, SECOND};
use serde::Deserialize;
use serde_json::{json, Value};
use std::cell::Cell;
use std::collections::HashMap;
use std::io::{BufRead, Write};
use std::sync::mpsc::{channel, Receiver, RecvTimeoutError, Sender};
use std::sync::{Arc, LazyLock, Mutex};
use std::thread::{sleep, JoinHandle};
use std::time::Duration;

/// What was on screen when a key was pressed is still in the encoder, and its sound in the sound card.
const LATE: Duration = Duration::from_millis(400);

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
	/// DashHub listens to it for a laugh or a shout, whether or not it is in the clips.
	#[serde(default)]
	pub ear: bool,
}

#[derive(Clone, Deserialize)]
pub struct Config {
	#[serde(default)]
	pub monitor: String,
	/// With several screens recorded, one that is unplugged waits for its return instead of recording the main one twice.
	#[serde(default)]
	pub strict: bool,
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
	Save {
		id: u64,
		path: String,
		seconds: u32,
		#[serde(default)]
		screen: usize,
	},
	Levels { levels: Vec<f32> },
	/// Asks how much the picture moved in the last seconds.
	Look {
		id: u64,
		#[serde(default)]
		screen: usize,
		seconds: usize,
	},
	/// Writes a video as it is recorded, until `Finish`.
	Record {
		id: u64,
		path: String,
		#[serde(default)]
		screen: usize,
		/// Where the file before this one ended, when it goes on with the same video.
		since: Option<i64>,
	},
	Pause { id: u64, on: bool },
	Finish { id: u64 },
}

/// What a recording is told, with the time it was asked at.
enum Order {
	Pause(i64),
	Resume(i64),
	Finish(i64),
}

/// What a file holds in the end.
struct Made {
	length: i64,
	/// The video ended by itself because the screen changed, and goes on from here in another file.
	next: Option<i64>,
	/// Why it is shorter than asked.
	cut_by: Option<Fault>,
}

type Films = HashMap<u64, (Sender<Order>, JoinHandle<()>)>;

static FILMS: LazyLock<Mutex<Films>> = LazyLock::new(Mutex::default);

fn order(id: u64, order: Order) {
	if let Some((orders, _)) = FILMS.lock().unwrap().get(&id) {
		let _ = orders.send(order);
	}
}

/// The only way out while something is recorded: a video that is not closed cannot be read.
pub fn quit(code: i32) -> ! {
	let mut films = FILMS.lock().unwrap();
	let (orders, works): (Vec<_>, Vec<_>) = films.drain().map(|(_, film)| film).unzip();
	drop(orders);
	for work in works {
		let _ = work.join();
	}
	// Still holding the films: another way out waits here instead of ending the program first.
	std::process::exit(code)
}

thread_local! {
	/// Which of the recorded screens this thread works for.
	static SCREEN: Cell<usize> = const { Cell::new(0) };
}

/// A thread that works for the same screen as the one that starts it.
pub fn spawn(work: impl FnOnce() + Send + 'static) -> JoinHandle<()> {
	let screen = SCREEN.get();
	std::thread::spawn(move || {
		SCREEN.set(screen);
		work()
	})
}

pub fn say(mut value: Value) {
	if value["event"].is_string() {
		value["screen"] = SCREEN.get().into();
	}
	let mut out = std::io::stdout().lock();
	let _ = writeln!(out, "{value}").and_then(|_| out.flush());
}

pub fn complain(fault: &Fault, source: Option<usize>) {
	say(json!({"event": "error", "code": fault.code, "detail": fault.detail, "source": source}));
}

fn save(path: &str, seconds: u32, ring: &Shared) -> Outcome<Made> {
	let end = platform::now();
	sleep(LATE);
	let cut = ring.lock().unwrap().cut(end, ring::ticks(seconds)).ok_or_else(|| fault("empty", ""))?;
	let mut writer = platform::Writer::open(path, &cut)?;
	writer.write(&cut, 0)?;
	writer.finish(cut.end)?;
	Ok(Made { length: cut.end - cut.start, next: None, cut_by: None })
}

fn listen(ear: Receiver<Chunk>) {
	for chunk in ear.iter().filter(|chunk| !chunk.samples.is_empty()) {
		let pcm: String = ring::voice(&chunk.samples).iter().flat_map(|s| s.to_le_bytes()).map(|b| format!("{b:02x}")).collect();
		say(json!({"event": "voice", "pcm": pcm}));
	}
}

fn film(path: &str, mut reel: Reel, ring: &Shared, orders: Receiver<Order>) -> Outcome<Made> {
	let (mut paused, mut open, mut cut_by) = (false, None, None);
	let (mut start, mut end, mut done, mut changed) = (None, 0, false, false);
	while !done && !changed {
		let order = match orders.recv_timeout(Duration::from_millis(250)) {
			Ok(order) => Some(order),
			Err(RecvTimeoutError::Timeout) => None,
			// DashHub is gone: what was recorded is kept.
			Err(RecvTimeoutError::Disconnected) => Some(Order::Finish(platform::now())),
		};
		let edge = match order {
			Some(Order::Pause(at) | Order::Finish(at)) => Some(at),
			_ => None,
		};
		if edge.is_some() && !paused {
			sleep(LATE);
		}
		let limit = edge.unwrap_or_else(|| platform::now() - LATE.as_nanos() as i64 / (1_000_000_000 / SECOND));
		while !paused {
			let ring = ring.lock().unwrap();
			changed = matches!(open, Some((_, takes)) if takes != ring.takes);
			let takes = ring.takes;
			let piece = if changed { None } else { ring.piece(&mut reel, limit, edge.is_some()) };
			drop(ring);
			let Some(cut) = piece else { break };
			let (writer, _) = match &mut open {
				Some(open) => open,
				None => open.insert((platform::Writer::open(path, &cut)?, takes)),
			};
			if let Err(e) = writer.write(&cut, reel.shift) {
				// What is already in the file can often still be closed properly.
				cut_by = Some(e);
				done = true;
				break;
			}
			end = cut.end - reel.shift;
			start.get_or_insert(cut.start);
		}
		match order {
			Some(Order::Pause(_)) => paused = true,
			Some(Order::Resume(at)) if paused => {
				paused = false;
				reel.resume(at);
			}
			Some(Order::Finish(_)) => done = true,
			_ => {}
		}
	}
	let (writer, _) = open.ok_or_else(|| fault("empty", ""))?;
	writer.finish(end)?;
	Ok(Made { length: end - start.unwrap_or(end), next: changed.then_some(reel.from), cut_by })
}

/// Writes next to `path`, and gives the file its name once it is whole.
fn deliver(id: u64, path: &str, event: &str, write: impl FnOnce(&str) -> Outcome<Made>) {
	let partial = format!("{path}.part");
	let done = write(&partial).and_then(|made| std::fs::rename(&partial, path).map(|_| made).map_err(|e| fault("write", e)));
	match done {
		Ok(Made { length, next, cut_by }) => say(json!({
			"event": event,
			"id": id,
			"path": path,
			"seconds": length as f64 / SECOND as f64,
			"next": next,
			"code": cut_by.as_ref().map(|e| e.code),
			"detail": cut_by.as_ref().map(|e| &e.detail),
		})),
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
	// Windows lets very few programs watch the screens at once, so a single one records them all.
	let configs: Vec<Config> = match lines.next().map(|line| serde_json::from_str(&line)) {
		Some(Ok(configs)) => configs,
		Some(Err(e)) => return complain(&fault("config", e), None),
		None => return,
	};
	let rings: Vec<Shared> = configs
		.iter()
		.enumerate()
		.map(|(screen, config)| {
			let ring: Shared = Arc::new(Mutex::new(Ring::new(config.sources.iter().map(|s| s.level).collect(), config.seconds)));
			SCREEN.set(screen);
			if let (0, Some(index)) = (screen, config.sources.iter().position(|s| s.ear)) {
				let (send, ear) = channel();
				ring.lock().unwrap().ear = Some((index, send));
				spawn(move || listen(ear));
			}
			platform::start(config, &ring);
			ring
		})
		.collect();
	for line in lines {
		let ring = |screen: usize| rings.get(screen).cloned().inspect(|_| SCREEN.set(screen));
		let absent = |id: u64| say(json!({"event": "failed", "id": id, "code": "no_screen", "detail": ""}));
		match serde_json::from_str(&line) {
			Ok(Command::Save { id, path, seconds, screen }) => match ring(screen) {
				Some(ring) => drop(spawn(move || deliver(id, &path, "saved", |partial| save(partial, seconds, &ring)))),
				None => absent(id),
			},
			Ok(Command::Record { id, path, screen, since }) => match ring(screen) {
				Some(ring) => {
					let ((send, orders), mut reel) = (channel(), Reel::new(platform::now()));
					if let Some(at) = since {
						reel.resume(at);
					}
					let mut films = FILMS.lock().unwrap();
					let work = spawn(move || deliver(id, &path, "recorded", |partial| film(partial, reel, &ring, orders)));
					films.insert(id, (send, work));
				}
				None => absent(id),
			},
			Ok(Command::Look { id, screen, seconds }) => match ring(screen) {
				Some(ring) => {
					let motion = ring.lock().unwrap().stir(platform::now(), seconds.min(60), platform::Frame::weight);
					say(json!({"event": "looked", "id": id, "motion": motion}));
				}
				None => absent(id),
			},
			Ok(Command::Pause { id, on }) => {
				let now = platform::now();
				order(id, if on { Order::Pause(now) } else { Order::Resume(now) });
			}
			Ok(Command::Finish { id }) => order(id, Order::Finish(platform::now())),
			Ok(Command::Levels { levels }) => rings.iter().for_each(|ring| ring.lock().unwrap().set_levels(&levels)),
			Err(e) => complain(&fault("config", e), None),
		}
	}
	// DashHub closed the pipe, or is gone: nothing is left running behind it.
	quit(0);
}
