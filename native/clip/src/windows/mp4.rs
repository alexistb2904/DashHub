use super::encoder::{attributes, media, memory};
use super::{com, failed, now, Frame};
use crate::ring::{Cut, BLOCK, RATE, SECOND};
use crate::{fault, Outcome, Shared};
use std::time::Duration;
use windows::core::{Result, GUID, HSTRING};
use windows::Win32::Media::MediaFoundation::*;

const BLOCK_TIME: i64 = BLOCK as i64 * SECOND / RATE;

pub fn save(path: &str, length: i64, ring: &Shared) -> Outcome<i64> {
	com();
	let end = now();
	// What was on screen when the key was pressed is still in the encoder, and its sound in the sound card.
	std::thread::sleep(Duration::from_millis(400));
	let cut = ring.lock().unwrap().cut(end, length).ok_or_else(|| fault("empty", ""))?;
	unsafe { write(path, &cut) }.map_err(failed("write"))?;
	Ok(cut.end - cut.start)
}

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

unsafe fn write(path: &str, cut: &Cut<Frame>) -> Result<()> {
	let options = attributes(2)?;
	options.SetGUID(&MF_TRANSCODE_CONTAINERTYPE, &MFTranscodeContainerType_MPEG4)?;
	options.SetUINT32(&MF_SINK_WRITER_DISABLE_THROTTLING, 1)?;
	let file = MFCreateFile(MF_ACCESSMODE_READWRITE, MF_OPENMODE_DELETE_IF_EXIST, MF_FILEFLAGS_NONE, &HSTRING::from(path))?;
	let writer = MFCreateSinkWriterFromURL(None, &file, &options)?;

	let Frame { bytes, codec } = &cut.video[0].frame;
	let h26x = media(&codec.subtype(), cut.size, 60)?;
	h26x.SetBlob(&MF_MT_MPEG_SEQUENCE_HEADER, &codec.headers(bytes))?;
	let picture = writer.AddStream(&h26x)?;
	writer.SetInputMediaType(picture, &h26x, None)?;
	let track = writer.AddStream(&sound(&MFAudioFormat_AAC, 24_000)?)?;
	let pcm = sound(&MFAudioFormat_PCM, RATE as u32 * 4)?;
	pcm.SetUINT32(&MF_MT_AUDIO_BLOCK_ALIGNMENT, 4)?;
	writer.SetInputMediaType(track, &pcm, None)?;
	writer.BeginWriting()?;

	let mut blocks = cut.blocks().enumerate().peekable();
	let hear = |(n, block): (usize, Vec<i16>)| -> Result<()> {
		let sample = memory(std::slice::from_raw_parts(block.as_ptr() as *const u8, block.len() * 2))?;
		sample.SetSampleTime(n as i64 * BLOCK_TIME)?;
		sample.SetSampleDuration(block.len() as i64 / 2 * SECOND / RATE)?;
		writer.WriteSample(track, &sample)
	};
	for (i, packet) in cut.video.iter().enumerate() {
		let at = packet.pts - cut.start;
		while let Some(block) = blocks.next_if(|(n, _)| *n as i64 * BLOCK_TIME <= at) {
			hear(block)?;
		}
		let until = cut.video.get(i + 1).map_or(cut.end, |p| p.pts) - cut.start;
		let sample = memory(&packet.frame.bytes)?;
		sample.SetSampleTime(at)?;
		sample.SetSampleDuration((until - at).max(1))?;
		sample.SetUINT32(&MFSampleExtension_CleanPoint, packet.key as u32)?;
		writer.WriteSample(picture, &sample)?;
	}
	blocks.try_for_each(hear)?;
	writer.Finalize()
}
