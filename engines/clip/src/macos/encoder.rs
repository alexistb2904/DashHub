use super::{ticks, time, Frame};
use crate::ring::{Packet, KEYFRAME, SECOND};
use crate::{fault, Config, Outcome, Shared};
use objc2::rc::Retained;
use objc2_core_foundation::{CFArray, CFBoolean, CFDictionary, CFNumber, CFRetained, CFString, CFType};
use objc2_core_media::{
	kCMSampleAttachmentKey_NotSync, kCMTimeInvalid, kCMVideoCodecType_H264, kCMVideoCodecType_HEVC, CMSampleBuffer, CMVideoCodecType,
};
use objc2_core_video::{
	kCVImageBufferColorPrimaries_ITU_R_709_2, kCVImageBufferTransferFunction_ITU_R_709_2, kCVImageBufferYCbCrMatrix_ITU_R_709_2, CVImageBuffer,
};
use objc2_foundation::{NSArray, NSDictionary, NSNumber, NSString};
use objc2_video_toolbox::*;
use std::ffi::c_void;
use std::ptr::{null_mut, NonNull};
use std::sync::atomic::{AtomicI32, Ordering};

/// The most each codec takes in either direction.
const H264_LARGEST: usize = 4096;
const HEVC_LARGEST: usize = 8192;

/// The size of the recorded picture: the asked height without upscaling, the shape kept, both sides even.
fn fit(native: (usize, usize), height: u32, largest: usize) -> (usize, usize) {
	let (w, h) = (native.0.max(2), native.1.max(2));
	let mut high = if height == 0 { h } else { h.min(height as usize) };
	let mut wide = w * high / h;
	if wide > largest {
		(wide, high) = (largest, high * largest / wide);
	}
	if high > largest {
		(wide, high) = (wide * largest / high, largest);
	}
	((wide & !1).max(2), (high & !1).max(2))
}

/// The value a sample buffer carries under `key`, as a number.
pub fn attachment(sample: &CMSampleBuffer, key: &NSString) -> Option<Retained<NSNumber>> {
	let all = unsafe { sample.sample_attachments_array(false) }?;
	// SAFETY: CFArray and CFDictionary are toll-free bridged, and this array holds one dictionary per sample.
	let all: &NSArray<NSDictionary<NSString>> = unsafe { &*CFRetained::as_ptr(&all).as_ptr().cast_const().cast() };
	all.firstObject()?.objectForKey(key)?.downcast().ok()
}

struct Output {
	ring: Shared,
	error: AtomicI32,
}

unsafe extern "C-unwind" fn encoded(output: *mut c_void, _frame: *mut c_void, status: i32, _flags: VTEncodeInfoFlags, sample: *mut CMSampleBuffer) {
	// SAFETY: `output` is the box the Encoder keeps until its session is invalidated.
	let output = unsafe { &*output.cast::<Output>() };
	if status != 0 {
		output.error.store(status, Ordering::Relaxed);
		return;
	}
	let Some(sample) = NonNull::new(sample) else { return };
	// SAFETY: the buffer is only lent for the call, retaining it is what keeps it.
	let sample = unsafe { CFRetained::retain(sample) };
	let Some(pts) = ticks(unsafe { sample.presentation_time_stamp() }) else { return };
	// SAFETY: CFString and NSString are toll-free bridged.
	let not_sync = unsafe { &*(kCMSampleAttachmentKey_NotSync as *const CFString).cast::<NSString>() };
	let key = !attachment(&sample, not_sync).is_some_and(|v| v.boolValue());
	output.ring.lock().unwrap().push_video(Packet { pts, key, frame: Frame(sample) });
}

fn session(
	codec: CMVideoCodecType,
	size: (usize, usize),
	key: &CFString,
	value: bool,
	output: *mut c_void,
) -> Result<CFRetained<VTCompressionSession>, i32> {
	let specification = CFDictionary::from_slices(&[key], &[CFBoolean::new(value)]);
	let mut session = null_mut();
	let status = unsafe {
		VTCompressionSession::create(
			None,
			size.0 as i32,
			size.1 as i32,
			codec,
			Some(specification.as_opaque()),
			None,
			None,
			Some(encoded),
			output,
			NonNull::from(&mut session),
		)
	};
	match NonNull::new(session) {
		// SAFETY: a Create function hands over one reference.
		Some(session) if status == 0 => Ok(unsafe { CFRetained::from_raw(session) }),
		_ => Err(status),
	}
}

/// Whether this Mac has a hardware encoder for `codec`. The probe encodes nothing, so its callback is never called.
pub fn hardware(codec: CMVideoCodecType) -> bool {
	let require = unsafe { kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder };
	session(codec, (1280, 720), require, true, null_mut()).map(|s| unsafe { s.invalidate() }).is_ok()
}

pub struct Encoder {
	session: CFRetained<VTCompressionSession>,
	output: Box<Output>,
	/// The size of the display it was made for.
	pub native: (usize, usize),
	pub size: (usize, usize),
	pub hevc: bool,
	pub hardware: bool,
	last: i64,
	keyed: i64,
	picture: Option<CFRetained<CVImageBuffer>>,
}

impl Encoder {
	pub fn new(config: &Config, native: (usize, usize), ring: &Shared) -> Outcome<Encoder> {
		let output = Box::new(Output { ring: ring.clone(), error: AtomicI32::new(0) });
		let enable = unsafe { kVTVideoEncoderSpecification_EnableHardwareAcceleratedVideoEncoder };
		let refcon = (&*output as *const Output).cast_mut().cast();
		let require = unsafe { kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder };
		let mut size = fit(native, config.height, HEVC_LARGEST);
		let wanted = (config.hevc && !config.software).then(|| session(kCMVideoCodecType_HEVC, size, require, true, refcon).ok()).flatten();
		let hevc = wanted.is_some();
		let session = match wanted {
			Some(session) => session,
			None => {
				size = fit(native, config.height, H264_LARGEST);
				session(kCMVideoCodecType_H264, size, enable, !config.software, refcon).map_err(|status| fault("encoder", status))?
			}
		};
		let set = |key: &CFString, value: &CFType| {
			// A property this encoder does not have is left at its default.
			let _ = unsafe { VTSessionSetProperty(&session, key, Some(value)) };
		};
		let limits = CFArray::from_retained_objects(&[CFNumber::new_i64(config.bitrate as i64 * 3 / 16), CFNumber::new_f64(1.0)]);
		unsafe {
			set(kVTCompressionPropertyKey_ProfileLevel, if hevc { kVTProfileLevel_HEVC_Main_AutoLevel } else { kVTProfileLevel_H264_High_AutoLevel });
			set(kVTCompressionPropertyKey_RealTime, CFBoolean::new(true));
			set(kVTCompressionPropertyKey_AllowFrameReordering, CFBoolean::new(false));
			set(kVTCompressionPropertyKey_AverageBitRate, &CFNumber::new_i64(config.bitrate as i64));
			set(kVTCompressionPropertyKey_DataRateLimits, limits.as_opaque());
			set(kVTCompressionPropertyKey_MaxKeyFrameIntervalDuration, &CFNumber::new_i32(2));
			set(kVTCompressionPropertyKey_ExpectedFrameRate, &CFNumber::new_i32(config.fps as i32));
			set(kVTCompressionPropertyKey_ColorPrimaries, kCVImageBufferColorPrimaries_ITU_R_709_2);
			set(kVTCompressionPropertyKey_TransferFunction, kCVImageBufferTransferFunction_ITU_R_709_2);
			set(kVTCompressionPropertyKey_YCbCrMatrix, kCVImageBufferYCbCrMatrix_ITU_R_709_2);
		}
		let mut used: *const CFBoolean = std::ptr::null();
		let asked = unsafe {
			VTSessionCopyProperty(&session, kVTCompressionPropertyKey_UsingHardwareAcceleratedVideoEncoder, None, (&mut used as *mut *const CFBoolean).cast())
		};
		// SAFETY: a Copy function hands over one reference.
		let used = NonNull::new(used.cast_mut()).filter(|_| asked == 0).map(|v| unsafe { CFRetained::from_raw(v) });
		let hardware = used.map_or(cfg!(target_arch = "aarch64") && !config.software, |v| v.as_bool());
		Ok(Encoder { session, output, native, size, hevc, hardware, last: 0, keyed: 0, picture: None })
	}

	pub fn encode(&mut self, picture: CFRetained<CVImageBuffer>, pts: i64) {
		// A frame captured before the still picture was sent again would go back in time.
		if pts > self.last {
			self.last = pts;
			// The software encoder of an Intel Mac lets far more than the asked interval go by when few pictures come.
			let key = pts - self.keyed >= KEYFRAME;
			if key {
				self.keyed = pts;
			}
			let status = unsafe {
				let options = CFDictionary::from_slices(&[kVTEncodeFrameOptionKey_ForceKeyFrame], &[CFBoolean::new(key)]);
				self.session.encode_frame(&picture, time(pts), kCMTimeInvalid, Some(options.as_opaque()), null_mut(), null_mut())
			};
			if status != 0 {
				self.output.error.store(status, Ordering::Relaxed);
			}
		}
		self.picture = Some(picture);
	}

	/// Nothing is captured while the screen stands still, yet the clip has to cover that time.
	pub fn refresh(&mut self, now: i64) {
		if now - self.last >= SECOND * 9 / 20 {
			if let Some(picture) = self.picture.clone() {
				self.encode(picture, now);
			}
		}
	}

	/// Gets every pending frame out and takes no more, though a stream being torn down may still hold the encoder.
	pub fn finish(&mut self) {
		self.last = i64::MAX;
		unsafe { self.session.complete_frames(kCMTimeInvalid) };
	}

	pub fn error(&self) -> Option<i32> {
		Some(self.output.error.load(Ordering::Relaxed)).filter(|status| *status != 0)
	}
}

impl Drop for Encoder {
	fn drop(&mut self) {
		self.finish();
		unsafe { self.session.invalidate() };
	}
}

#[cfg(test)]
mod tests {
	use super::fit;

	#[test]
	fn the_picture_keeps_its_shape_within_what_the_codec_takes() {
		assert_eq!(fit((3456, 2234), 1080, 4096), (1670, 1080));
		assert_eq!(fit((1920, 1080), 2160, 4096), (1920, 1080));
		assert_eq!(fit((5120, 2880), 0, 4096), (4096, 2304));
		assert_eq!(fit((2880, 5120), 0, 4096), (2304, 4096));
		assert_eq!(fit((5120, 2880), 0, 8192), (5120, 2880));
	}
}
