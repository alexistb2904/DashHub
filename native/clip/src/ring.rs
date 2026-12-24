use std::collections::VecDeque;
use std::sync::Arc;

pub const SECOND: i64 = 10_000_000;
pub const RATE: i64 = 48_000;
/// The time between two key frames, which is also how much more than asked a clip can hold.
pub const KEYFRAME: i64 = 2 * SECOND;
/// How many moments of sound are mixed at once while a file is written.
pub const BLOCK: usize = RATE as usize / 2;
const JITTER: i64 = RATE / 50;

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

pub struct Ring<F> {
	pub video: VecDeque<Packet<F>>,
	audio: Vec<VecDeque<Chunk>>,
	levels: Vec<f32>,
	keep: i64,
	pub size: (u32, u32),
}

/// What a clip is made of, taken out of the ring so the recording goes on while the file is written.
pub struct Cut<F> {
	pub video: Vec<Packet<F>>,
	pub start: i64,
	pub end: i64,
	pub size: (u32, u32),
	audio: Vec<Vec<Chunk>>,
	levels: Vec<f32>,
}

impl<F: Clone> Ring<F> {
	pub fn new(levels: Vec<f32>, seconds: u32) -> Self {
		Ring { video: VecDeque::new(), audio: vec![VecDeque::new(); levels.len()], levels, keep: ticks(seconds), size: (0, 0) }
	}

	pub fn set_levels(&mut self, levels: &[f32]) {
		self.levels.iter_mut().zip(levels).for_each(|(mine, new)| *mine = *new);
	}

	/// A picture of another size, or from another encoder, cannot join the ones before it in the same file.
	pub fn restart(&mut self, size: (u32, u32)) {
		self.video.clear();
		self.size = size;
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
		let track = &mut self.audio[source];
		if chunk.samples.iter().any(|s| *s != 0) {
			track.push_back(chunk);
		}
		while track.front().is_some_and(|c| c.pts < now - self.keep - 2 * KEYFRAME) {
			track.pop_front();
		}
	}

	pub fn cut(&self, end: i64, length: i64) -> Option<Cut<F>> {
		let whole = |p: &Packet<F>| p.key && p.pts <= end - length && p.pts > end - length - 2 * KEYFRAME;
		let from = self.video.iter().rposition(whole).or_else(|| self.video.iter().position(|p| p.key && p.pts > end - length))?;
		let video: Vec<_> = self.video.iter().skip(from).take_while(|p| p.pts <= end).cloned().collect();
		let start = video.first()?.pts;
		let audio = self.audio.iter().map(|t| t.iter().filter(|c| c.pts <= end).cloned().collect()).collect();
		Some(Cut { video, start, end, size: self.size, audio, levels: self.levels.clone() })
	}
}

impl<F> Cut<F> {
	/// The sound of the clip, mixed one block at a time: a long clip would not fit in memory at once.
	pub fn blocks(&self) -> impl Iterator<Item = Vec<i16>> + '_ {
		let mut placed = vec![];
		for (track, level) in self.audio.iter().zip(&self.levels) {
			let mut next = i64::MIN / 2;
			for chunk in track {
				let mut at = (chunk.pts - self.start) * RATE / SECOND;
				// The clock of a sound card drifts a little: a chunk that nearly follows the one before does follow it.
				if (at - next).abs() < JITTER {
					at = next;
				}
				next = at + chunk.samples.len() as i64 / 2;
				placed.push((at, next, &chunk.samples, *level));
			}
		}
		let total = ((self.end - self.start) * RATE / SECOND) as usize;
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
	fn a_drifting_clock_leaves_no_gap_and_early_sound_is_cut() {
		let mut ring = filled(30, 60);
		ring.push_audio(0, 0, chunk(-SECOND / 10, 5, 9600));
		ring.push_audio(0, 0, chunk(SECOND / 10 + SECOND / 100, 5, 4800));
		let sound = ring.cut(2 * SECOND, 2 * SECOND).unwrap().blocks().flatten().collect::<Vec<_>>();
		assert!(sound[..2 * 9600].iter().all(|s| *s == 5) && sound[2 * 9600..].iter().all(|s| *s == 0));
	}
}
