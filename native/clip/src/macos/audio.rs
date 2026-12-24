use super::now;
use crate::ring::{Chunk, RATE, SECOND};
use crate::Shared;
use objc2_core_audio_types::{kAudioFormatFlagIsFloat, kAudioFormatFlagIsNonInterleaved, kAudioFormatLinearPCM};
use objc2_core_media::{CMAudioFormatDescriptionGetStreamBasicDescription, CMSampleBuffer};
use std::ptr::NonNull;
use std::sync::Arc;

/// 150 ms, shorter than what a save waits for late packets.
const CHUNK: usize = 7_200 * 2;

/// Gathers the small buffers of one source, since every push to the ring locks it and allocates.
pub struct Collector {
	ring: Shared,
	source: usize,
	pts: i64,
	samples: Vec<i16>,
}

impl Collector {
	pub fn new(ring: &Shared, source: usize) -> Self {
		Collector { ring: ring.clone(), source, pts: 0, samples: Vec::new() }
	}

	pub fn push(&mut self, pts: i64, sample: &CMSampleBuffer) {
		let Some(samples) = stereo_of(sample) else { return };
		let expected = self.pts + self.samples.len() as i64 / 2 * SECOND / RATE;
		if !self.samples.is_empty() && (pts - expected).abs() > SECOND / 20 {
			self.flush();
		}
		if self.samples.is_empty() {
			self.pts = pts;
		}
		self.samples.extend(samples);
		if self.samples.len() >= CHUNK {
			self.flush();
		}
	}

	fn flush(&mut self) {
		let chunk = Chunk { pts: self.pts, samples: Arc::new(std::mem::take(&mut self.samples)) };
		self.ring.lock().unwrap().push_audio(self.source, now(), chunk);
	}
}

fn stereo_of(sample: &CMSampleBuffer) -> Option<Vec<i16>> {
	unsafe {
		let format = sample.format_description()?;
		let layout = CMAudioFormatDescriptionGetStreamBasicDescription(&format).as_ref()?;
		if layout.mFormatID != kAudioFormatLinearPCM || layout.mSampleRate != RATE as f64 {
			return None;
		}
		let block = sample.data_buffer()?;
		let mut bytes = vec![0u8; block.data_length()];
		let to = NonNull::new(bytes.as_mut_ptr().cast())?;
		if bytes.is_empty() || block.copy_data_bytes(0, bytes.len(), to) != 0 {
			return None;
		}
		stereo(
			&bytes,
			usize::try_from(sample.num_samples()).ok()?,
			layout.mChannelsPerFrame as usize,
			layout.mBitsPerChannel,
			layout.mFormatFlags & kAudioFormatFlagIsFloat != 0,
			layout.mFormatFlags & kAudioFormatFlagIsNonInterleaved != 0,
		)
	}
}

/// Interleaved stereo from 32 bit float or 16 bit integer PCM of any channel count.
fn stereo(bytes: &[u8], frames: usize, channels: usize, bits: u32, float: bool, planar: bool) -> Option<Vec<i16>> {
	let size = match (bits, float) {
		(32, true) => 4,
		(16, false) => 2,
		_ => return None,
	};
	if channels == 0 {
		return None;
	}
	let (step, plane) = if planar { (size, bytes.len() / channels) } else { (size * channels, size) };
	let read = |frame: usize, channel: usize| {
		let at = frame * step + channel * plane;
		let value = bytes.get(at..at + size)?;
		Some(if float {
			(f32::from_ne_bytes(value.try_into().ok()?) * 32_767.0) as i16
		} else {
			i16::from_ne_bytes(value.try_into().ok()?)
		})
	};
	let mut out = Vec::with_capacity(frames * 2);
	for frame in 0..frames {
		out.push(read(frame, 0)?);
		out.push(read(frame, 1.min(channels - 1))?);
	}
	Some(out)
}

#[cfg(test)]
mod tests {
	use super::stereo;

	#[test]
	fn planar_float_and_mono_integers_become_interleaved_stereo() {
		let planar: Vec<u8> = [0.5f32, 0.5, -1.0, -1.0].iter().flat_map(|v| v.to_ne_bytes()).collect();
		assert_eq!(stereo(&planar, 2, 2, 32, true, true).unwrap(), [16_383, -32_767, 16_383, -32_767]);
		let mono: Vec<u8> = [7i16, -7].iter().flat_map(|v| v.to_ne_bytes()).collect();
		assert_eq!(stereo(&mono, 2, 1, 16, false, false).unwrap(), [7, 7, -7, -7]);
	}
}
