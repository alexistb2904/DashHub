use super::encoder::{attributes, media, memory};
use super::{com, failed, Frame};
use crate::ring::{Cut, BLOCK, RATE, SECOND};
use crate::{fault, Outcome};
use std::thread::sleep;
use std::time::{Duration, Instant};
use windows::core::{Result, GUID, HSTRING};
use windows::Win32::Media::MediaFoundation::*;

/// How much of a video waits for the disk in memory. Past that, the ring holds what comes next, and drops it if the disk never catches up.
const MOST_QUEUED: u32 = 64 << 20;
const STALL: Duration = Duration::from_secs(30);
const BLOCK_TIME: i64 = BLOCK as i64 * SECOND / RATE;

unsafe fn sound(subtype: &GUID, bytes: u32) -> Result<IMFMediaType> {
	let out = MFCreateMediaType()?;
	out.SetGUID(&MF_MT_MAJOR_TYPE, &MFMediaType_Audio)?;
	out.SetGUID(&MF_MT_SUBTYPE, subtype)?;
	out.SetUINT32(&MF_MT_AUDIO_BITS_PER_SAMPLE, 16)?;
	out.SetUINT32(&MF_MT_AUDIO_SAMPLES_PER_SECOND, RATE as u32)?;
	out.SetUINT32(&MF_MT_AUDIO_NUM_CHANNELS, 2)?;
	out.SetUINT32(&MF_MT_AUDIO_AVG_BYTES_PER_SECOND, bytes)?;
	Ok(out)
}

/// A video file that takes one cut after the other.
pub struct Writer {
	writer: IMFSinkWriter,
	picture: u32,
	track: u32,
	origin: i64,
}

impl Writer {
	pub fn open(path: &str, first: &Cut<Frame>) -> Outcome<Self> {
		com();
		unsafe { Self::create(path, first) }.map_err(failed("write"))
	}

	/// `shift` is the time left out of the file before this cut.
	pub fn write(&mut self, cut: &Cut<Frame>, shift: i64) -> Outcome<()> {
		let since = Instant::now();
		while unsafe { self.queued() }.map_err(failed("write"))? > MOST_QUEUED {
			if since.elapsed() > STALL {
				return Err(fault("write", "the disk does not answer"));
			}
			sleep(Duration::from_millis(20));
		}
		unsafe { self.add(cut, self.origin + shift) }.map_err(failed("write"))
	}

	unsafe fn queued(&self) -> Result<u32> {
		let mut found = MF_SINK_WRITER_STATISTICS { cb: size_of::<MF_SINK_WRITER_STATISTICS>() as u32, ..Default::default() };
		self.writer.GetStatistics(self.picture, &mut found)?;
		Ok(found.dwByteCountQueued)
	}

	pub fn finish(self, _end: i64) -> Outcome<()> {
		unsafe { self.writer.Finalize() }.map_err(failed("write"))
	}

	unsafe fn create(path: &str, first: &Cut<Frame>) -> Result<Self> {
		let options = attributes(2)?;
		options.SetGUID(&MF_TRANSCODE_CONTAINERTYPE, &MFTranscodeContainerType_MPEG4)?;
		options.SetUINT32(&MF_SINK_WRITER_DISABLE_THROTTLING, 1)?;
		let file = MFCreateFile(MF_ACCESSMODE_READWRITE, MF_OPENMODE_DELETE_IF_EXIST, MF_FILEFLAGS_NONE, &HSTRING::from(path))?;
		let writer = MFCreateSinkWriterFromURL(None, &file, &options)?;

		let Frame { bytes, codec } = &first.video[0].frame;
		let h26x = media(&codec.subtype(), first.size, 60)?;
		h26x.SetBlob(&MF_MT_MPEG_SEQUENCE_HEADER, &codec.headers(bytes))?;
		let picture = writer.AddStream(&h26x)?;
		writer.SetInputMediaType(picture, &h26x, None)?;
		let track = writer.AddStream(&sound(&MFAudioFormat_AAC, 24_000)?)?;
		let pcm = sound(&MFAudioFormat_PCM, RATE as u32 * 4)?;
		pcm.SetUINT32(&MF_MT_AUDIO_BLOCK_ALIGNMENT, 4)?;
		writer.SetInputMediaType(track, &pcm, None)?;
		writer.BeginWriting()?;
		Ok(Writer { writer, picture, track, origin: first.start })
	}

	unsafe fn add(&self, cut: &Cut<Frame>, zero: i64) -> Result<()> {
		let mut blocks = cut.blocks().enumerate().map(|(n, block)| (cut.start - zero + n as i64 * BLOCK_TIME, block)).peekable();
		let hear = |(at, block): (i64, Vec<i16>)| -> Result<()> {
			let sample = memory(std::slice::from_raw_parts(block.as_ptr() as *const u8, block.len() * 2))?;
			sample.SetSampleTime(at)?;
			sample.SetSampleDuration(block.len() as i64 / 2 * SECOND / RATE)?;
			self.writer.WriteSample(self.track, &sample)
		};
		for (i, packet) in cut.video.iter().enumerate() {
			let at = packet.pts - zero;
			while let Some(block) = blocks.next_if(|(when, _)| *when <= at) {
				hear(block)?;
			}
			let until = cut.video.get(i + 1).map_or(cut.end, |p| p.pts) - zero;
			let sample = memory(&packet.frame.bytes)?;
			sample.SetSampleTime(at)?;
			sample.SetSampleDuration((until - at).max(1))?;
			sample.SetUINT32(&MFSampleExtension_CleanPoint, packet.key as u32)?;
			self.writer.WriteSample(self.picture, &sample)?;
		}
		blocks.try_for_each(hear)
	}
}
