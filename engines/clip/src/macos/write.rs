use super::{time, Frame};
use crate::ring::{Cut, RATE, SECOND};
use crate::{fault, Fault, Outcome};
use block2::RcBlock;
use objc2::rc::{autoreleasepool, Retained};
use objc2::runtime::AnyObject;
use objc2_av_foundation::*;
use objc2_avf_audio::{AVEncoderBitRateKey, AVFormatIDKey, AVNumberOfChannelsKey, AVSampleRateKey};
use objc2_core_audio_types::{
	kAudioFormatFlagIsPacked, kAudioFormatFlagIsSignedInteger, kAudioFormatLinearPCM, kAudioFormatMPEG4AAC, AudioStreamBasicDescription,
};
use objc2_core_foundation::CFRetained;
use objc2_core_media::*;
use objc2_foundation::{NSDictionary, NSNumber, NSString, NSURL};
use std::collections::VecDeque;
use std::ptr::{null, null_mut, NonNull};
use std::sync::mpsc::channel;
use std::thread;
use std::time::{Duration, Instant};

const BLOCK: usize = RATE as usize / 2;
const STALL: Duration = Duration::from_secs(10);

fn check(status: i32) -> Outcome<()> {
	if status == 0 {
		Ok(())
	} else {
		Err(fault("write", status))
	}
}

fn pcm_format() -> Outcome<CFRetained<CMFormatDescription>> {
	let mut layout = AudioStreamBasicDescription {
		mSampleRate: RATE as f64,
		mFormatID: kAudioFormatLinearPCM,
		mFormatFlags: kAudioFormatFlagIsSignedInteger | kAudioFormatFlagIsPacked,
		mBytesPerPacket: 4,
		mFramesPerPacket: 1,
		mBytesPerFrame: 4,
		mChannelsPerFrame: 2,
		mBitsPerChannel: 16,
		mReserved: 0,
	};
	let mut format = null();
	check(unsafe { CMAudioFormatDescriptionCreate(None, NonNull::from(&mut layout), 0, null(), 0, null(), None, NonNull::from(&mut format)) })?;
	let format = NonNull::new(format.cast_mut()).ok_or_else(|| fault("write", "no audio format"))?;
	// SAFETY: a Create function hands over one reference.
	Ok(unsafe { CFRetained::from_raw(format) })
}

/// Interleaved 16 bit stereo as a sample buffer that owns a copy of it.
fn pcm(samples: &[i16], pts: i64, format: &CMFormatDescription) -> Outcome<CFRetained<CMSampleBuffer>> {
	let length = std::mem::size_of_val(samples);
	let mut block = null_mut();
	// SAFETY: the block allocates and owns its memory, and each Create function hands over one reference.
	unsafe {
		check(CMBlockBuffer::create_with_memory_block(
			None,
			null_mut(),
			length,
			None,
			null(),
			0,
			length,
			kCMBlockBufferAssureMemoryNowFlag,
			NonNull::from(&mut block),
		))?;
		let block = CFRetained::from_raw(NonNull::new(block).ok_or_else(|| fault("write", "no audio buffer"))?);
		check(CMBlockBuffer::replace_data_bytes(NonNull::from(samples).cast(), &block, 0, length))?;
		let mut sample = null_mut();
		check(CMAudioSampleBufferCreateReadyWithPacketDescriptions(
			None,
			&block,
			format,
			samples.len() as isize / 2,
			time(pts),
			null(),
			NonNull::from(&mut sample),
		))?;
		Ok(CFRetained::from_raw(NonNull::new(sample).ok_or_else(|| fault("write", "no audio sample"))?))
	}
}

fn failed(writer: &AVAssetWriter) -> Fault {
	let why = unsafe { writer.error() }.map(|e| e.localizedDescription().to_string());
	fault("write", why.unwrap_or_default())
}

/// The same picture, shown at another time.
fn moved(picture: &CMSampleBuffer, pts: i64) -> Outcome<CFRetained<CMSampleBuffer>> {
	let timing = unsafe { CMSampleTimingInfo { duration: picture.duration(), presentationTimeStamp: time(pts), decodeTimeStamp: kCMTimeInvalid } };
	let mut out = null_mut();
	// SAFETY: a Create function hands over one reference.
	unsafe {
		check(CMSampleBuffer::create_copy_with_new_timing(None, picture, 1, &timing, NonNull::from(&mut out)))?;
		Ok(CFRetained::from_raw(NonNull::new(out).ok_or_else(|| fault("write", "no picture"))?))
	}
}

type Picture = (i64, Frame);
type Block = (i64, Vec<i16>);

/// A video file that takes one cut after the other.
pub struct Writer {
	writer: Retained<AVAssetWriter>,
	video: Retained<AVAssetWriterInput>,
	audio: Retained<AVAssetWriterInput>,
	format: CFRetained<CMFormatDescription>,
	/// What the file was not ready to take yet.
	frames: VecDeque<Picture>,
	blocks: VecDeque<Block>,
}

impl Writer {
	pub fn open(path: &str, first: &Cut<Frame>) -> Outcome<Self> {
		autoreleasepool(|_| Self::create(path, first))
	}

	/// `shift` is the time left out of the file before this cut.
	pub fn write(&mut self, cut: &Cut<Frame>, shift: i64) -> Outcome<()> {
		let frames = cut.video.iter().map(|p| (p.pts - shift, p.frame.clone()));
		let blocks = cut.blocks().enumerate().map(|(n, block)| (cut.start - shift + (n * BLOCK) as i64 * SECOND / RATE, block));
		autoreleasepool(|_| self.pump(frames, blocks, shift != 0, false))
	}

	pub fn finish(mut self, end: i64) -> Outcome<()> {
		autoreleasepool(|_| {
			self.pump(std::iter::empty(), std::iter::empty(), true, true)?;
			let (send, received) = channel();
			let done = RcBlock::new(move || {
				let _ = send.send(());
			});
			unsafe {
				self.writer.endSessionAtSourceTime(time(end));
				self.writer.finishWritingWithCompletionHandler(&done);
			}
			let _ = received.recv_timeout(Duration::from_secs(60));
			if unsafe { self.writer.status() } == AVAssetWriterStatus::Completed {
				Ok(())
			} else {
				Err(failed(&self.writer))
			}
		})
	}

	fn create(path: &str, first: &Cut<Frame>) -> Outcome<Self> {
		let missing = || fault("write", "AVFoundation is not available");
		let _ = std::fs::remove_file(path);
		let picture = &first.video.first().ok_or_else(|| fault("empty", ""))?.frame.0;
		let hint = unsafe { picture.format_description() }.ok_or_else(|| fault("write", "no video format"))?;
		let url = NSURL::fileURLWithPath(&NSString::from_str(path));
		let (writer, video, audio) = unsafe {
			let kind = AVFileTypeMPEG4.ok_or_else(missing)?;
			let writer = AVAssetWriter::assetWriterWithURL_fileType_error(&url, kind).map_err(|e| fault("write", e.localizedDescription()))?;
			let video = AVAssetWriterInput::assetWriterInputWithMediaType_outputSettings_sourceFormatHint(
				AVMediaTypeVideo.ok_or_else(missing)?,
				None,
				Some(&hint),
			);
			let keys = [
				AVFormatIDKey.ok_or_else(missing)?,
				AVSampleRateKey.ok_or_else(missing)?,
				AVNumberOfChannelsKey.ok_or_else(missing)?,
				AVEncoderBitRateKey.ok_or_else(missing)?,
			];
			let values = [NSNumber::new_u32(kAudioFormatMPEG4AAC), NSNumber::new_i64(RATE), NSNumber::new_i32(2), NSNumber::new_i32(192_000)];
			let values: Vec<&AnyObject> = values.iter().map(|v: &Retained<NSNumber>| v.as_ref()).collect();
			let settings = NSDictionary::from_slices(&keys, &values);
			let audio = AVAssetWriterInput::assetWriterInputWithMediaType_outputSettings_sourceFormatHint(
				AVMediaTypeAudio.ok_or_else(missing)?,
				Some(&settings),
				None,
			);
			for input in [&video, &audio] {
				input.setExpectsMediaDataInRealTime(false);
				if !writer.canAddInput(input) {
					return Err(fault("write", "the file cannot take this recording"));
				}
				writer.addInput(input);
			}
			if !writer.startWriting() {
				return Err(failed(&writer));
			}
			writer.startSessionAtSourceTime(time(first.start));
			(writer, video, audio)
		};
		Ok(Writer { writer, video, audio, format: pcm_format()?, frames: VecDeque::new(), blocks: VecDeque::new() })
	}

	fn pump(&mut self, frames: impl Iterator<Item = Picture>, blocks: impl Iterator<Item = Block>, move_them: bool, last: bool) -> Outcome<()> {
		let mut frames = std::mem::take(&mut self.frames).into_iter().chain(frames).peekable();
		let mut blocks = std::mem::take(&mut self.blocks).into_iter().chain(blocks).peekable();
		let Writer { writer, video, audio, format, .. } = &*self;
		let (mut video_open, mut audio_open) = (true, true);
		let mut moved_at = Instant::now();
		// The writer holds one input back until the other has caught up, so neither is waited for on its own.
		while video_open || audio_open {
			if unsafe { writer.status() } != AVAssetWriterStatus::Writing || moved_at.elapsed() > STALL {
				return Err(failed(writer));
			}
			let video_at = frames.peek().map(|(at, _)| *at);
			let audio_at = blocks.peek().map(|(at, _)| *at);
			let video_ready = video_at.is_some() && unsafe { video.isReadyForMoreMediaData() };
			let audio_ready = audio_at.is_some() && unsafe { audio.isReadyForMoreMediaData() };
			if video_ready && (!audio_ready || video_at <= audio_at) {
				if let Some((at, Frame(picture))) = frames.next() {
					let picture = if move_them { moved(&picture, at)? } else { picture };
					if !unsafe { video.appendSampleBuffer(&picture) } {
						return Err(failed(writer));
					}
				}
				moved_at = Instant::now();
			} else if audio_ready {
				if let Some((at, block)) = blocks.next() {
					if !unsafe { audio.appendSampleBuffer(&*pcm(&block, at, format)?) } {
						return Err(failed(writer));
					}
				}
				moved_at = Instant::now();
			} else if !last && (video_at.is_none() || audio_at.is_none()) {
				// The other input may be held back until the next cut brings what this one lacks.
				break;
			} else {
				thread::sleep(Duration::from_millis(2));
			}
			if last && video_open && frames.peek().is_none() {
				unsafe { video.markAsFinished() };
				video_open = false;
			}
			if last && audio_open && blocks.peek().is_none() {
				unsafe { audio.markAsFinished() };
				audio_open = false;
			}
		}
		(self.frames, self.blocks) = (frames.collect(), blocks.collect());
		Ok(())
	}
}
