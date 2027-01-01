use std::collections::VecDeque;
use std::sync::mpsc::Sender;
use std::sync::Arc;

pub const SECOND: i64 = 10_000_000;
pub const RATE: i64 = 48_000;
/// The time between two key frames, which is also how much more than asked a clip can hold.
pub const KEYFRAME: i64 = 2 * SECOND;
/// How many moments of sound are mixed at once while a file is written.
pub const BLOCK: usize = RATE as usize / 2;
const JITTER: i64 = RATE / 50;
/// How much of a recording is written at once: a whole number of seconds keeps its sound exact to the sample.
const PIECE: i64 = SECOND;

pub fn ticks(seconds: u32) -> i64 {
	seconds as i64 * SECOND
}

#[derive(Clone)]
pub struct Packet<F> {
	pub pts: i64,
	pub key: bool,
	pub frame: F,
}

/// Interleaved 48 kHz stereo.
#[derive(Clone)]
pub struct Chunk {
	pub pts: i64,
	pub samples: Arc<Vec<i16>>,
}

/// The samples counted since the clock of the packets started.
fn sample(pts: i64) -> i64 {
	(pts as i128 * RATE as i128).div_euclid(SECOND as i128) as i64
}

struct Track {
	/// Each chunk with the sample it starts at.
	chunks: VecDeque<(i64, Chunk)>,
	next: i64,
}

pub struct Ring<F> {
	pub video: VecDeque<Packet<F>>,
	audio: Vec<Track>,
	levels: Vec<f32>,
	keep: i64,
	pub size: (u32, u32),
	/// How many times the video started again: a file holds the pictures of a single one.
	pub takes: u32,
	/// The source whose sound DashHub also listens to, and who takes it there.
	pub ear: Option<(usize, Sender<Chunk>)>,
}

/// What a clip is made of, taken out of the ring so the recording goes on while the file is written.
pub struct Cut<F> {
	pub video: Vec<Packet<F>>,
	pub start: i64,
	pub end: i64,
	pub size: (u32, u32),
	audio: Vec<Vec<(i64, Chunk)>>,
	levels: Vec<f32>,
}

/// How far a recording has been written.
pub struct Reel {
	/// Where the next piece starts.
	pub from: i64,
	/// The last picture written, or nothing when the next one has to be a key frame.
	last: Option<i64>,
	end: i64,
	/// The time left out so far: the pauses, and the moments without any picture.
	pub shift: i64,
}

impl Reel {
	/// It begins on the key frame before `now`, so nothing is missed.
	pub fn new(now: i64) -> Self {
		Reel { from: now - KEYFRAME, last: None, end: i64::MIN, shift: 0 }
	}

	/// It goes on with the first key frame after `at`: nothing shown during the pause gets in the file.
	pub fn resume(&mut self, at: i64) {
		(self.from, self.last) = (at, None);
	}
}

impl<F: Clone> Ring<F> {
	pub fn new(levels: Vec<f32>, seconds: u32) -> Self {
		Ring { video: VecDeque::new(), audio: levels.iter().map(|_| Track { chunks: VecDeque::new(), next: i64::MIN / 2 }).collect(), levels, keep: ticks(seconds), size: (0, 0), takes: 0, ear: None }
	}

	pub fn set_levels(&mut self, levels: &[f32]) {
		self.levels.iter_mut().zip(levels).for_each(|(mine, new)| *mine = *new);
	}

	/// A picture of another size, or from another encoder, cannot join the ones before it in the same file.
	pub fn restart(&mut self, size: (u32, u32)) {
		self.video.clear();
		self.size = size;
		self.takes += 1;
	}

	pub fn push_video(&mut self, packet: Packet<F>) {
		let (now, limit) = (packet.pts, packet.pts - self.keep);
		self.video.push_back(packet);
		while let Some(next) = self.video.iter().skip(1).position(|p| p.key).map(|at| at + 1) {
			// What was recorded before the PC was locked is as old as the lock is long.
			if self.video[next].pts > limit && !self.stale(now) {
				break;
			}
			self.video.drain(..next);
		}
		if self.stale(now) {
			self.video.clear();
		}
	}

	fn stale(&self, now: i64) -> bool {
		self.video.front().is_some_and(|p| now - p.pts > self.keep + 5 * KEYFRAME)
	}

	pub fn push_audio(&mut self, source: usize, now: i64, chunk: Chunk) {
		if let Some((_, ear)) = self.ear.as_ref().filter(|(index, _)| *index == source) {
			let _ = ear.send(chunk.clone());
		}
		let track = &mut self.audio[source];
		let mut at = sample(chunk.pts);
		// The clock of a sound card drifts a little: a chunk that nearly follows the one before does follow it.
		if (at - track.next).abs() < JITTER {
			at = track.next;
		}
		track.next = at + chunk.samples.len() as i64 / 2;
		if chunk.samples.iter().any(|s| *s != 0) {
			track.chunks.push_back((at, chunk));
		}
		while track.chunks.front().is_some_and(|(_, c)| c.pts < now - self.keep - 2 * KEYFRAME) {
			track.chunks.pop_front();
		}
	}

	fn take(&self, video: Vec<Packet<F>>, start: i64, end: i64) -> Cut<F> {
		let (first, last) = (sample(start), sample(end));
		let heard = |(at, c): &&(i64, Chunk)| *at < last && at + c.samples.len() as i64 / 2 > first;
		let audio = self.audio.iter().map(|t| t.chunks.iter().filter(heard).cloned().collect()).collect();
		Cut { video, start, end, size: self.size, audio, levels: self.levels.clone() }
	}

	pub fn cut(&self, end: i64, length: i64) -> Option<Cut<F>> {
		let whole = |p: &Packet<F>| p.key && p.pts <= end - length && p.pts > end - length - 2 * KEYFRAME;
		let from = self.video.iter().rposition(whole).or_else(|| self.video.iter().position(|p| p.key && p.pts > end - length))?;
		let video: Vec<_> = self.video.iter().skip(from).take_while(|p| p.pts <= end).cloned().collect();
		let start = video.first()?.pts;
		Some(self.take(video, start, end))
	}

	/// How much each of the last seconds weighs, the latest one last. A still picture weighs next to nothing, whatever it shows.
	pub fn stir(&self, now: i64, seconds: usize, weight: impl Fn(&F) -> usize) -> Vec<usize> {
		let mut out = vec![0; seconds];
		for packet in self.video.iter().rev().filter(|p| !p.key) {
			let ago = ((now - packet.pts).max(0) / SECOND) as usize;
			if ago >= seconds {
				break;
			}
			out[seconds - 1 - ago] += weight(&packet.frame);
		}
		out
	}

	/// The next piece of a recording up to `limit`, as long as a whole one is there, or whatever is left at an edge.
	pub fn piece(&self, reel: &mut Reel, limit: i64, edge: bool) -> Option<Cut<F>> {
		loop {
			if reel.last.is_none() {
				reel.from = self.video.iter().find(|p| p.key && p.pts >= reel.from)?.pts;
			}
			let until = if edge { limit.min(reel.from + PIECE) } else { reel.from + PIECE };
			if until > limit || until <= reel.from {
				return None;
			}
			// A picture that left the encoder late still follows the one before it.
			let after = reel.last.unwrap_or(reel.from - 1);
			let video: Vec<_> = self.video.iter().filter(|p| p.pts > after && p.pts < until).cloned().collect();
			let start = std::mem::replace(&mut reel.from, until);
			// Without any picture, the PC is locked or the disk was too slow: that time is left out.
			reel.last = video.last().map(|p| p.pts);
			if reel.last.is_some() {
				if reel.end > i64::MIN && start != reel.end {
					reel.shift += start - reel.end;
				}
				reel.end = until;
				return Some(self.take(video, start, until));
			}
		}
	}
}

/// 16 kHz mono, which is what speech is heard in.
pub fn voice(samples: &[i16]) -> Vec<i16> {
	samples.chunks(6).map(|six| (six.iter().map(|s| *s as i32).sum::<i32>() / six.len() as i32) as i16).collect()
}

impl<F> Cut<F> {
	/// The sound of the clip, mixed one block at a time: a long clip would not fit in memory at once.
	pub fn blocks(&self) -> impl Iterator<Item = Vec<i16>> + '_ {
		let origin = sample(self.start);
		let placed: Vec<_> = self
			.audio
			.iter()
			.zip(&self.levels)
			.flat_map(|(track, level)| track.iter().map(move |(at, c)| (at - origin, at - origin + c.samples.len() as i64 / 2, &c.samples, *level)))
			.collect();
		let total = (sample(self.end) - origin) as usize;
		(0..total).step_by(BLOCK).map(move |from| {
			let mut mix = vec![0f32; BLOCK.min(total - from) * 2];
			let (first, last) = (from as i64, from as i64 + mix.len() as i64 / 2);
			for (at, _, samples, level) in placed.iter().filter(|(at, end, ..)| *at < last && *end > first) {
				let skip = (first - at).max(0) as usize * 2;
				let into = (at - first).max(0) as usize * 2;
				mix[into..].iter_mut().zip(&samples[skip..]).for_each(|(slot, s)| *slot += *s as f32 * level);
			}
			mix.into_iter().map(|v| v as i16).collect()
		})
	}
}

#[cfg(test)]
mod tests {
	use super::*;

	fn filled(frames: i64, keep: u32) -> Ring<i64> {
		let mut ring = Ring::new(vec![1.0, 0.5], keep);
		for i in 0..frames {
			ring.push_video(Packet { pts: i * SECOND / 10, key: i % 20 == 0, frame: i });
		}
		ring
	}

	fn chunk(pts: i64, value: i16, frames: usize) -> Chunk {
		Chunk { pts, samples: Arc::new(vec![value; frames * 2]) }
	}

	#[test]
	fn keeps_whole_groups_that_cover_the_asked_time() {
		let ring = filled(600, 10);
		assert!(ring.video[0].key);
		let covered = ring.video.back().unwrap().pts - ring.video[0].pts;
		assert!(covered >= 10 * SECOND && covered <= 10 * SECOND + KEYFRAME, "{covered}");
	}

	#[test]
	fn a_clip_starts_on_a_key_frame_and_ends_when_asked() {
		let cut = filled(300, 60).cut(20 * SECOND, 5 * SECOND).unwrap();
		assert!(cut.video[0].key && cut.start == 14 * SECOND && cut.video.last().unwrap().pts == 20 * SECOND);
	}

	#[test]
	fn a_clip_longer_than_the_recording_takes_all_of_it() {
		assert_eq!(filled(30, 60).cut(3 * SECOND, 60 * SECOND).unwrap().start, 0);
		assert!(filled(0, 60).cut(SECOND, SECOND).is_none());
	}

	#[test]
	fn a_locked_pc_leaves_no_long_clip_and_no_old_pictures() {
		let mut ring = filled(300, 30);
		let after = 1800 * SECOND;
		assert!(ring.cut(after, 30 * SECOND).is_none());
		assert_eq!(ring.cut(40 * SECOND, 30 * SECOND).unwrap().start, 10 * SECOND);
		ring.push_video(Packet { pts: after, key: true, frame: 0 });
		assert_eq!((ring.video.len(), ring.cut(after + SECOND, 30 * SECOND).unwrap().start), (1, after));
	}

	#[test]
	fn an_encoder_without_key_frames_does_not_fill_the_memory() {
		let mut ring = filled(1, 10);
		(1..10_000).for_each(|i| ring.push_video(Packet { pts: i * SECOND / 10, key: false, frame: i }));
		assert!(ring.video.len() <= 201, "{}", ring.video.len());
	}

	#[test]
	fn sources_are_mixed_at_their_level_and_never_wrap() {
		let mut ring = filled(30, 60);
		ring.push_audio(0, 0, chunk(0, 1000, 4800));
		ring.push_audio(1, 0, chunk(0, 1000, 4800));
		ring.push_audio(0, 0, chunk(SECOND, 30000, 4800));
		ring.push_audio(1, 0, chunk(SECOND, 30000, 4800));
		let sound = ring.cut(2 * SECOND, 2 * SECOND).unwrap().blocks().flatten().collect::<Vec<_>>();
		assert_eq!((sound[0], sound[2 * 24_000], sound[2 * 48_000]), (1500, 0, i16::MAX));
		ring.set_levels(&[0.0, 0.1]);
		assert_eq!(ring.cut(2 * SECOND, 2 * SECOND).unwrap().blocks().next().unwrap()[0], 100);
	}

	#[test]
	fn one_source_is_heard_as_it_comes_and_the_weight_of_each_second_is_known() {
		let (mut ring, (send, heard)) = (filled(100, 60), std::sync::mpsc::channel());
		ring.ear = Some((1, send));
		ring.push_audio(0, 0, chunk(0, 7, 480));
		ring.push_audio(1, 0, chunk(0, 1000, 480));
		assert_eq!(heard.try_iter().map(|c| voice(&c.samples)).collect::<Vec<_>>(), [vec![1000; 160]]);
		assert_eq!(ring.stir(10 * SECOND, 3, |frame| if *frame >= 90 { 5 } else { 1 }), [9, 14, 45]);
	}

	#[test]
	fn a_drifting_clock_leaves_no_gap_and_early_sound_is_cut() {
		let mut ring = filled(30, 60);
		ring.push_audio(0, 0, chunk(-SECOND / 10, 5, 9600));
		ring.push_audio(0, 0, chunk(SECOND / 10 + SECOND / 100, 5, 4800));
		let sound = ring.cut(2 * SECOND, 2 * SECOND).unwrap().blocks().flatten().collect::<Vec<_>>();
		assert!(sound[..2 * 9600].iter().all(|s| *s == 5) && sound[2 * 9600..].iter().all(|s| *s == 0));
	}

	/// Every piece of a recording that is there, as (time in the file, length, pictures).
	fn pieces(ring: &Ring<i64>, reel: &mut Reel, limit: i64, edge: bool) -> Vec<(i64, i64, usize)> {
		std::iter::from_fn(|| ring.piece(reel, limit, edge).map(|c| (c.start - reel.shift, c.end - c.start, c.video.len()))).collect()
	}

	#[test]
	fn a_recording_is_written_in_pieces_that_follow_each_other() {
		let (ring, mut reel) = (filled(100, 60), Reel::new(3 * SECOND));
		let first = pieces(&ring, &mut reel, 5 * SECOND + SECOND / 2, false);
		assert_eq!(first, [(2 * SECOND, SECOND, 10), (3 * SECOND, SECOND, 10), (4 * SECOND, SECOND, 10)], "it starts on the key frame before");
		assert_eq!(pieces(&ring, &mut reel, 5 * SECOND + SECOND / 2, true), [(5 * SECOND, SECOND / 2, 5)]);
		assert!(pieces(&ring, &mut reel, 5 * SECOND + SECOND / 2, true).is_empty());
	}

	#[test]
	fn a_pause_leaves_no_picture_and_no_gap_in_the_file() {
		let (ring, mut reel) = (filled(150, 60), Reel::new(2 * SECOND));
		pieces(&ring, &mut reel, 4 * SECOND, true);
		reel.resume(9 * SECOND);
		let cut = ring.piece(&mut reel, 12 * SECOND, false).unwrap();
		assert_eq!((cut.start, cut.start - reel.shift, cut.video[0].key), (10 * SECOND, 4 * SECOND, true));
	}

	#[test]
	fn a_recording_goes_on_after_a_locked_pc_or_a_slow_disk() {
		let (mut ring, mut reel) = (filled(50, 10), Reel::new(2 * SECOND));
		assert_eq!(pieces(&ring, &mut reel, 8 * SECOND, false).len(), 5);
		(3000..3050).for_each(|i| ring.push_video(Packet { pts: i * SECOND / 10, key: i % 20 == 0, frame: i }));
		assert_eq!(pieces(&ring, &mut reel, 303 * SECOND, false)[0], (5 * SECOND, SECOND, 10), "the time without pictures is left out");
		(3050..3300).for_each(|i| ring.push_video(Packet { pts: i * SECOND / 10, key: i % 20 == 0, frame: i }));
		let cut = ring.piece(&mut reel, 330 * SECOND, false).unwrap();
		assert!(cut.video[0].key && cut.start - reel.shift == 8 * SECOND, "what left the memory before it was written is left out");
	}

	#[test]
	fn the_sound_of_a_recording_has_no_seam_between_two_pieces() {
		let mut ring = filled(50, 60);
		for i in 0..500i64 {
			let wobble = if i % 3 == 0 { 7000 } else { -5000 };
			let samples = (0..480).flat_map(|n| [(i * 480 + n) as i16 & 0x3fff | 1; 2]).collect();
			ring.push_audio(0, 0, Chunk { pts: i * SECOND / 100 + if i == 0 { 0 } else { wobble }, samples: Arc::new(samples) });
		}
		let mut reel = Reel::new(2 * SECOND);
		let sound: Vec<i16> = std::iter::from_fn(|| ring.piece(&mut reel, 4 * SECOND, false)).flat_map(|c| c.blocks().flatten().collect::<Vec<_>>()).collect();
		assert_eq!(sound.len(), 4 * RATE as usize * 2);
		assert!(sound.iter().step_by(2).enumerate().all(|(n, s)| *s == n as i16 & 0x3fff | 1));
	}
}
