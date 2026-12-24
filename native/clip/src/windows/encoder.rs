use super::{failed, Frame, Packed};
use crate::ring::{Packet, KEYFRAME, SECOND};
use crate::{fault, Outcome};
use std::mem::ManuallyDrop;
use std::sync::Arc;
use windows::core::{Interface, Result, GUID};
use windows::Win32::Foundation::LUID;
use windows::Win32::Graphics::Direct3D11::*;
use windows::Win32::Graphics::Dxgi::Common::{DXGI_FORMAT_NV12, DXGI_SAMPLE_DESC};
use windows::Win32::Media::MediaFoundation::*;
use windows::Win32::System::Com::CoTaskMemFree;
use windows::Win32::System::Variant::VARIANT;

/// The picture the next frame is drawn on: one slice of an NV12 texture.
pub struct Target {
	pub texture: ID3D11Texture2D,
	pub slice: u32,
	sample: Option<IMFSample>,
}

pub struct Wanted {
	pub tall: u32,
	pub fps: u32,
	pub bitrate: u32,
	pub hevc: bool,
	pub software: bool,
}

pub struct Encoder {
	pub codec: Codec,
	pub name: String,
	pub size: (u32, u32),
	pub fps: u32,
	mft: IMFTransform,
	api: Option<ICodecAPI>,
	path: Path,
	keyed: i64,
	header: Vec<u8>,
}

enum Path {
	Hardware { events: IMFMediaEventGenerator, pictures: IMFVideoSampleAllocatorEx, asked: u32, _manager: IMFDXGIDeviceManager },
	Software { drawn: ID3D11Texture2D, read: ID3D11Texture2D, context: ID3D11DeviceContext, packets: Vec<Packed> },
}

fn pair(high: u32, low: u32) -> u64 {
	(high as u64) << 32 | low as u64
}

pub fn attributes(room: u32) -> Result<IMFAttributes> {
	let mut out = None;
	unsafe { MFCreateAttributes(&mut out, room)? };
	Ok(out.unwrap())
}

#[derive(Clone, Copy, PartialEq)]
pub enum Codec {
	H264,
	Hevc,
}

impl Codec {
	pub fn subtype(self) -> GUID {
		match self {
			Codec::H264 => MFVideoFormat_H264,
			Codec::Hevc => MFVideoFormat_HEVC,
		}
	}

	/// The widest and tallest picture that the encoders of every brand take.
	fn limit(self) -> f64 {
		match self {
			Codec::H264 => 4096.0,
			Codec::Hevc => 8192.0,
		}
	}

	fn part(self, first: u8) -> Part {
		match (self, if self == Codec::H264 { first & 31 } else { first >> 1 & 63 }) {
			(Codec::H264, 7) | (Codec::Hevc, 33) => Part::Sequence,
			(Codec::H264, 8) | (Codec::Hevc, 32 | 34) => Part::Header,
			(Codec::H264, 5) | (Codec::Hevc, 16..=21) => Part::Key,
			(Codec::H264, 1) | (Codec::Hevc, 0..=15) => Part::Picture,
			_ => Part::Other,
		}
	}

	/// The parts of a frame, their start code left out.
	fn parts(self, frame: &[u8]) -> impl Iterator<Item = (Part, &[u8])> {
		let mut from = frame.windows(3).position(|w| w == [0, 0, 1]).map(|at| at + 3);
		std::iter::from_fn(move || {
			let start = from.filter(|at| *at < frame.len())?;
			let part = self.part(frame[start]);
			// The picture is last and by far the longest part: nothing after its first bytes is worth reading.
			let next = if matches!(part, Part::Key | Part::Picture) { None } else { frame[start..].windows(3).position(|w| w == [0, 0, 1]) };
			from = next.map(|at| start + at + 3);
			let mut end = next.map_or(frame.len(), |at| start + at);
			while next.is_some() && end > start && frame[end - 1] == 0 {
				end -= 1;
			}
			Some((part, &frame[start..end]))
		})
	}

	fn holds(self, frame: &[u8], wanted: Part) -> bool {
		self.parts(frame).any(|(part, _)| part == wanted)
	}

	pub fn headers(self, frame: &[u8]) -> Vec<u8> {
		self.parts(frame).filter(|(part, _)| matches!(part, Part::Sequence | Part::Header)).flat_map(|(_, bytes)| [&[0, 0, 0, 1], bytes].concat()).collect()
	}
}

#[derive(Clone, Copy, PartialEq)]
enum Part {
	Sequence,
	Header,
	Key,
	Picture,
	Other,
}

/// The hardware encoders of one graphics card, or Windows' own software one without a card.
pub unsafe fn available(card: Option<LUID>, codec: Codec) -> Vec<IMFActivate> {
	let kind = MFT_REGISTER_TYPE_INFO { guidMajorType: MFMediaType_Video, guidSubtype: codec.subtype() };
	let (mut list, mut count) = (std::ptr::null_mut(), 0);
	let found = match card {
		Some(luid) => attributes(1).and_then(|on| {
			on.SetBlob(&MFT_ENUM_ADAPTER_LUID, &std::mem::transmute::<LUID, [u8; 8]>(luid))?;
			MFTEnum2(MFT_CATEGORY_VIDEO_ENCODER, MFT_ENUM_FLAG_HARDWARE | MFT_ENUM_FLAG_SORTANDFILTER, None, Some(&kind), &on, &mut list, &mut count)
		}),
		None => MFTEnumEx(MFT_CATEGORY_VIDEO_ENCODER, MFT_ENUM_FLAG_SYNCMFT | MFT_ENUM_FLAG_SORTANDFILTER, None, Some(&kind), &mut list, &mut count),
	};
	if found.is_err() || list.is_null() {
		return vec![];
	}
	let out = std::slice::from_raw_parts_mut(list, count as usize).iter_mut().filter_map(Option::take).collect();
	CoTaskMemFree(Some(list as _));
	out
}

unsafe fn name(of: &IMFActivate) -> String {
	let (mut text, mut length) = (windows::core::PWSTR::null(), 0);
	if of.GetAllocatedString(&MFT_FRIENDLY_NAME_Attribute, &mut text, &mut length).is_err() {
		return "H.264".into();
	}
	let out = text.to_string().unwrap_or_default();
	CoTaskMemFree(Some(text.0 as _));
	out
}

pub fn media(subtype: &GUID, size: (u32, u32), fps: u32) -> Result<IMFMediaType> {
	unsafe {
		let out = MFCreateMediaType()?;
		out.SetGUID(&MF_MT_MAJOR_TYPE, &MFMediaType_Video)?;
		out.SetGUID(&MF_MT_SUBTYPE, subtype)?;
		out.SetUINT64(&MF_MT_FRAME_SIZE, pair(size.0, size.1))?;
		out.SetUINT64(&MF_MT_FRAME_RATE, pair(fps, 1))?;
		out.SetUINT64(&MF_MT_PIXEL_ASPECT_RATIO, pair(1, 1))?;
		out.SetUINT32(&MF_MT_INTERLACE_MODE, MFVideoInterlace_Progressive.0 as u32)?;
		out.SetUINT32(&MF_MT_VIDEO_PRIMARIES, MFVideoPrimaries_BT709.0 as u32)?;
		out.SetUINT32(&MF_MT_TRANSFER_FUNCTION, MFVideoTransFunc_709.0 as u32)?;
		out.SetUINT32(&MF_MT_YUV_MATRIX, MFVideoTransferMatrix_BT709.0 as u32)?;
		out.SetUINT32(&MF_MT_VIDEO_NOMINAL_RANGE, MFNominalRange_16_235.0 as u32)?;
		Ok(out)
	}
}

/// Each brand knows its own part of these, and takes some only before its formats are set, some only after.
unsafe fn tune(api: &ICodecAPI, fps: u32, bitrate: u32) {
	for (key, value) in [
		(&CODECAPI_AVEncCommonRateControlMode, eAVEncCommonRateControlMode_PeakConstrainedVBR.0 as u32),
		(&CODECAPI_AVEncCommonMeanBitRate, bitrate),
		(&CODECAPI_AVEncCommonMaxBitRate, bitrate / 2 * 3),
		(&CODECAPI_AVEncMPVDefaultBPictureCount, 0),
		(&CODECAPI_AVEncMPVGOPSize, fps * (KEYFRAME / SECOND) as u32),
	] {
		let _ = api.SetValue(key, &VARIANT::from(value));
	}
}

impl Encoder {
	pub fn hardware(&self) -> bool {
		matches!(self.path, Path::Hardware { .. })
	}

	/// Tries the encoders of the card at the asked size, then at sizes older cards accept, then the processor.
	pub fn open(device: &ID3D11Device, card: LUID, screen: (u32, u32), wanted: Wanted) -> Outcome<Self> {
		let Wanted { tall, fps, bitrate, hevc, software } = wanted;
		let mut last = fault("encoder", "no H.264 encoder");
		for codec in [Codec::Hevc, Codec::H264] {
			if software || codec == Codec::Hevc && !hevc {
				continue;
			}
			let found = unsafe { available(Some(card), codec) };
			for (most, rate) in [(u32::MAX, u32::MAX), (1080, 60), (720, 30)] {
				for one in &found {
					match unsafe { Self::hard(device, one, codec, fit(screen, tall.min(most), codec), fps.min(rate), bitrate) } {
						Ok(ready) => return Ok(ready),
						Err(e) => {
							let _ = unsafe { one.ShutdownObject() };
							last = failed("encoder")(e);
						}
					}
				}
			}
		}
		let small = fit(screen, tall.min(720), Codec::H264);
		for one in unsafe { available(None, Codec::H264) } {
			match unsafe { Self::soft(device, &one, small, fps.min(30), bitrate.min(8_000_000)) } {
				Ok(ready) => return Ok(ready),
				Err(e) => last = failed("encoder")(e),
			}
		}
		Err(last)
	}

	unsafe fn hard(device: &ID3D11Device, from: &IMFActivate, codec: Codec, size: (u32, u32), fps: u32, bitrate: u32) -> Result<Self> {
		let mft: IMFTransform = from.ActivateObject()?;
		let set = mft.GetAttributes()?;
		set.SetUINT32(&MF_TRANSFORM_ASYNC_UNLOCK, 1)?;
		let (mut token, mut manager) = (0, None);
		MFCreateDXGIDeviceManager(&mut token, &mut manager)?;
		let manager = manager.unwrap();
		manager.ResetDevice(device, token)?;
		mft.ProcessMessage(MFT_MESSAGE_SET_D3D_MANAGER, manager.as_raw() as usize)?;
		let (api, input) = Self::formats(&mft, codec, size, fps, bitrate)?;

		let mut pictures: Option<IMFVideoSampleAllocatorEx> = None;
		MFCreateVideoSampleAllocatorEx(&IMFVideoSampleAllocatorEx::IID, &mut pictures as *mut _ as _)?;
		let pictures = pictures.unwrap();
		pictures.SetDirectXManager(&manager)?;
		let wanted = mft.GetInputStreamAttributes(0).and_then(|a| a.GetUINT32(&MF_SA_D3D11_BINDFLAGS)).unwrap_or(0);
		let how = |flags: u32| -> Result<()> {
			let options = attributes(2)?;
			options.SetUINT32(&MF_SA_D3D11_BINDFLAGS, flags)?;
			options.SetUINT32(&MF_SA_D3D11_USAGE, D3D11_USAGE_DEFAULT.0 as u32)?;
			pictures.InitializeSampleAllocatorEx(3, 12, &options, &input)
		};
		let draw = D3D11_BIND_RENDER_TARGET.0 as u32;
		how(draw | wanted).or_else(|_| how(draw))?;
		let events = mft.cast()?;
		mft.ProcessMessage(MFT_MESSAGE_NOTIFY_BEGIN_STREAMING, 0)?;
		mft.ProcessMessage(MFT_MESSAGE_NOTIFY_START_OF_STREAM, 0)?;
		let path = Path::Hardware { events, pictures, asked: 0, _manager: manager };
		Ok(Encoder { codec, name: name(from), size, fps, mft, api, path, keyed: i64::MIN / 2, header: vec![] })
	}

	unsafe fn soft(device: &ID3D11Device, from: &IMFActivate, size: (u32, u32), fps: u32, bitrate: u32) -> Result<Self> {
		let mft: IMFTransform = from.ActivateObject()?;
		if let Ok(set) = mft.GetAttributes() {
			let _ = set.SetUINT32(&MF_LOW_LATENCY, 1);
		}
		let (api, _) = Self::formats(&mft, Codec::H264, size, fps, bitrate)?;
		let surface = |usage, bind, access| -> Result<ID3D11Texture2D> {
			let mut out = None;
			let desc = D3D11_TEXTURE2D_DESC {
				Width: size.0, Height: size.1, MipLevels: 1, ArraySize: 1, Format: DXGI_FORMAT_NV12, SampleDesc: DXGI_SAMPLE_DESC { Count: 1, Quality: 0 },
				Usage: usage, BindFlags: bind, CPUAccessFlags: access, MiscFlags: 0,
			};
			device.CreateTexture2D(&desc, None, Some(&mut out))?;
			Ok(out.unwrap())
		};
		let drawn = surface(D3D11_USAGE_DEFAULT, D3D11_BIND_RENDER_TARGET.0 as u32, 0)?;
		let read = surface(D3D11_USAGE_STAGING, 0, D3D11_CPU_ACCESS_READ.0 as u32)?;
		mft.ProcessMessage(MFT_MESSAGE_NOTIFY_BEGIN_STREAMING, 0)?;
		mft.ProcessMessage(MFT_MESSAGE_NOTIFY_START_OF_STREAM, 0)?;
		let path = Path::Software { drawn, read, context: device.GetImmediateContext()?, packets: vec![] };
		Ok(Encoder { codec: Codec::H264, name: name(from), size, fps, mft, api, path, keyed: i64::MIN / 2, header: vec![] })
	}

	unsafe fn formats(mft: &IMFTransform, codec: Codec, size: (u32, u32), fps: u32, bitrate: u32) -> Result<(Option<ICodecAPI>, IMFMediaType)> {
		let api = mft.cast::<ICodecAPI>().ok();
		api.iter().for_each(|a| tune(a, fps, bitrate));
		let output = media(&codec.subtype(), size, fps)?;
		output.SetUINT32(&MF_MT_AVG_BITRATE, bitrate)?;
		let (best, plain) = match codec {
			Codec::H264 => (eAVEncH264VProfile_High.0, eAVEncH264VProfile_Main.0),
			Codec::Hevc => (eAVEncH265VProfile_Main_420_8.0, eAVEncH265VProfile_unknown.0),
		};
		output.SetUINT32(&MF_MT_MPEG2_PROFILE, best as u32)?;
		if mft.SetOutputType(0, &output, 0).is_err() {
			output.SetUINT32(&MF_MT_MPEG2_PROFILE, plain as u32)?;
			mft.SetOutputType(0, &output, 0)?;
		}
		let input = media(&MFVideoFormat_NV12, size, fps)?;
		mft.SetInputType(0, &input, 0)?;
		api.iter().for_each(|a| tune(a, fps, bitrate));
		Ok((api, input))
	}

	/// Nothing while the encoder still holds every picture it was given.
	pub unsafe fn target(&self) -> Option<Target> {
		match &self.path {
			Path::Software { drawn, .. } => Some(Target { texture: drawn.clone(), slice: 0, sample: None }),
			Path::Hardware { pictures, .. } => {
				let sample = pictures.AllocateSample().ok()?;
				let buffer: IMFDXGIBuffer = sample.GetBufferByIndex(0).ok()?.cast().ok()?;
				let mut texture: Option<ID3D11Texture2D> = None;
				buffer.GetResource(&ID3D11Texture2D::IID, &mut texture as *mut _ as _).ok()?;
				Some(Target { texture: texture?, slice: buffer.GetSubresourceIndex().ok()?, sample: Some(sample) })
			}
		}
	}

	/// The drawn picture, ready to be encoded.
	pub unsafe fn seal(&self, target: Target, time: i64) -> Result<IMFSample> {
		let sample = match (&self.path, target.sample) {
			(Path::Software { drawn, read, context, .. }, _) => {
				context.CopyResource(read, drawn);
				let mut map = D3D11_MAPPED_SUBRESOURCE::default();
				context.Map(read, 0, D3D11_MAP_READ, 0, Some(&mut map))?;
				let (wide, rows) = (self.size.0 as usize, self.size.1 as usize * 3 / 2);
				let mut packed = Vec::with_capacity(wide * rows);
				for row in 0..rows {
					packed.extend_from_slice(std::slice::from_raw_parts((map.pData as *const u8).add(row * map.RowPitch as usize), wide));
				}
				context.Unmap(read, 0);
				memory(&packed)?
			}
			(_, sample) => sample.unwrap(),
		};
		self.stamp(&sample, time)?;
		Ok(sample)
	}

	/// The same picture once more. It holds on to the first sample, or its texture would be drawn over while it is being encoded.
	pub unsafe fn again(&self, shown: &IMFSample, time: i64) -> Result<IMFSample> {
		let sample = MFCreateSample()?;
		sample.AddBuffer(&shown.GetBufferByIndex(0)?)?;
		sample.SetUnknown(&IMFSample::IID, shown)?;
		self.stamp(&sample, time)?;
		Ok(sample)
	}

	unsafe fn stamp(&self, sample: &IMFSample, time: i64) -> Result<()> {
		sample.SetSampleTime(time)?;
		sample.SetSampleDuration(SECOND / self.fps as i64)
	}

	/// Whether the encoder took the picture. It does not when it is behind.
	pub unsafe fn feed(&mut self, sample: &IMFSample) -> Result<bool> {
		if matches!(self.path, Path::Hardware { asked: 0, .. }) {
			return Ok(false);
		}
		let time = sample.GetSampleTime()?;
		if time - self.keyed >= KEYFRAME {
			if let Some(api) = &self.api {
				let _ = api.SetValue(&CODECAPI_AVEncVideoForceKeyFrame, &VARIANT::from(1u32));
			}
			self.keyed = time;
		}
		self.mft.ProcessInput(0, sample, 0)?;
		if let Path::Hardware { asked, .. } = &mut self.path {
			*asked -= 1;
			return Ok(true);
		}
		while let Some(packet) = self.pull()? {
			if let Path::Software { packets, .. } = &mut self.path {
				packets.push(packet);
			}
		}
		Ok(true)
	}

	pub unsafe fn finished(&mut self) -> Result<Vec<Packed>> {
		let mut waiting = 0;
		match &mut self.path {
			Path::Software { packets, .. } => return Ok(std::mem::take(packets)),
			Path::Hardware { events, asked, .. } => {
				while let Ok(event) = events.GetEvent(MF_EVENT_FLAG_NO_WAIT) {
					event.GetStatus()?.ok()?;
					let kind = MF_EVENT_TYPE(event.GetType()? as i32);
					*asked += (kind == METransformNeedInput) as u32;
					waiting += (kind == METransformHaveOutput) as u32;
				}
			}
		}
		let mut out = vec![];
		for _ in 0..waiting {
			out.extend(self.pull()?);
		}
		Ok(out)
	}

	unsafe fn pull(&mut self) -> Result<Option<Packed>> {
		let mut slot = [MFT_OUTPUT_DATA_BUFFER::default()];
		if !self.hardware() {
			let room = self.mft.GetOutputStreamInfo(0)?.cbSize.max(self.size.0 * self.size.1);
			let sample = MFCreateSample()?;
			sample.AddBuffer(&MFCreateMemoryBuffer(room)?)?;
			slot[0].pSample = ManuallyDrop::new(Some(sample));
		}
		let mut status = 0;
		let done = self.mft.ProcessOutput(0, &mut slot, &mut status);
		let sample = ManuallyDrop::take(&mut slot[0].pSample);
		ManuallyDrop::drop(&mut slot[0].pEvents);
		match done {
			Err(e) if e.code() == MF_E_TRANSFORM_NEED_MORE_INPUT => return Ok(None),
			Err(e) if e.code() == MF_E_TRANSFORM_STREAM_CHANGE => {
				self.mft.SetOutputType(0, &self.mft.GetOutputAvailableType(0, 0)?, 0)?;
				return Ok(None);
			}
			other => other?,
		}
		let Some(sample) = sample else { return Ok(None) };
		let buffer = sample.ConvertToContiguousBuffer()?;
		let (mut data, mut length) = (std::ptr::null_mut(), 0);
		buffer.Lock(&mut data, None, Some(&mut length))?;
		let mut bytes = std::slice::from_raw_parts(data, length as usize).to_vec();
		buffer.Unlock()?;
		// Not every brand marks its key frames, and some give the headers of the stream only once.
		let key = self.codec.holds(&bytes, Part::Key);
		if key {
			if self.codec.holds(&bytes, Part::Sequence) {
				self.header = self.codec.headers(&bytes);
			} else {
				if self.header.is_empty() {
					self.header = self.stored_header();
				}
				bytes.splice(0..0, self.header.iter().copied());
			}
		}
		Ok(Some(Packet { pts: sample.GetSampleTime()?, key, frame: Frame { bytes: Arc::new(bytes), codec: self.codec } }))
	}

	unsafe fn stored_header(&self) -> Vec<u8> {
		let Ok(kind) = self.mft.GetOutputCurrentType(0) else { return vec![] };
		let Ok(size) = kind.GetBlobSize(&MF_MT_MPEG_SEQUENCE_HEADER) else { return vec![] };
		let mut out = vec![0; size as usize];
		match kind.GetBlob(&MF_MT_MPEG_SEQUENCE_HEADER, &mut out, None) {
			Ok(()) => out,
			Err(_) => vec![],
		}
	}
}

impl Drop for Encoder {
	fn drop(&mut self) {
		unsafe {
			let _ = self.mft.ProcessMessage(MFT_MESSAGE_NOTIFY_END_STREAMING, 0);
			let _ = MFShutdownObject(&self.mft);
		}
	}
}

/// Never larger than the screen, never past what the encoders take, and even as they ask.
fn fit(screen: (u32, u32), tall: u32, codec: Codec) -> (u32, u32) {
	let scale = (tall as f64 / screen.1 as f64).min(codec.limit() / screen.0 as f64).min(codec.limit() / screen.1 as f64).min(1.0);
	let even = |v: u32| ((v as f64 * scale).round() as u32 & !1).max(2);
	(even(screen.0), even(screen.1))
}

pub fn memory(bytes: &[u8]) -> Result<IMFSample> {
	unsafe {
		let buffer = MFCreateMemoryBuffer(bytes.len() as u32)?;
		let mut data = std::ptr::null_mut();
		buffer.Lock(&mut data, None, None)?;
		std::ptr::copy_nonoverlapping(bytes.as_ptr(), data, bytes.len());
		buffer.Unlock()?;
		buffer.SetCurrentLength(bytes.len() as u32)?;
		let sample = MFCreateSample()?;
		sample.AddBuffer(&buffer)?;
		Ok(sample)
	}
}

#[cfg(test)]
mod tests {
	use super::*;

	#[test]
	fn sizes_fit_the_encoder_and_stay_even() {
		assert_eq!(fit((2560, 1440), 1080, Codec::H264), (1920, 1080));
		assert_eq!(fit((1920, 1080), 1440, Codec::H264), (1920, 1080));
		assert_eq!(fit((5120, 1440), 1440, Codec::H264), (4096, 1152));
		assert_eq!(fit((1366, 768), 720, Codec::H264), (1280, 720));
		assert_eq!(fit((1080, 1920), 1080, Codec::H264), (608, 1080));
		assert_eq!(fit((5120, 1440), 1440, Codec::Hevc), (5120, 1440));
	}

	#[test]
	fn headers_are_found_whatever_their_start_code() {
		let frame = [0, 0, 0, 1, 9, 16, 0, 0, 0, 1, 103, 1, 2, 0, 0, 1, 104, 3, 0, 0, 0, 1, 101, 7, 0, 0, 1, 7];
		let codec = Codec::H264;
		assert_eq!(codec.headers(&frame), [0, 0, 0, 1, 103, 1, 2, 0, 0, 0, 1, 104, 3]);
		assert!(codec.holds(&frame, Part::Key) && !codec.holds(&frame, Part::Picture) && !codec.holds(&[0, 0, 1, 65, 0, 0, 1, 101], Part::Key) && !codec.holds(&[], Part::Key));
		let frame = [0, 0, 1, 64, 1, 5, 0, 0, 1, 66, 1, 6, 0, 0, 1, 68, 1, 7, 0, 0, 1, 38, 1, 8];
		assert_eq!(Codec::Hevc.headers(&frame), [0, 0, 0, 1, 64, 1, 5, 0, 0, 0, 1, 66, 1, 6, 0, 0, 0, 1, 68, 1, 7]);
		assert!(Codec::Hevc.holds(&frame, Part::Key));
	}
}
