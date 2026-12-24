use super::audio::Collector;
use super::encoder::{attachment, Encoder};
use super::{ticks, time};
use crate::ring::{RATE, SECOND};
use block2::{DynBlock, RcBlock};
use dispatch2::{DispatchQueue, DispatchQueueAttr, DispatchRetained};
use objc2::rc::Retained;
use objc2::runtime::{AnyObject, ProtocolObject};
use objc2::{define_class, msg_send, AllocAnyThread, DefinedClass};
use objc2_av_foundation::*;
use objc2_avf_audio::{AVFormatIDKey, AVLinearPCMBitDepthKey, AVLinearPCMIsFloatKey, AVLinearPCMIsNonInterleaved, AVSampleRateKey};
use objc2_core_audio_types::kAudioFormatLinearPCM;
use objc2_core_graphics::{kCGColorSpaceITUR_709, kCGDisplayStreamYCbCrMatrix_ITU_R_709_2};
use objc2_core_media::{CMClock, CMSampleBuffer, CMSyncConvertTime, CMTime};
use objc2_core_video::kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange;
use objc2_foundation::{NSArray, NSDictionary, NSError, NSNumber, NSObject, NSObjectProtocol, NSString};
use objc2_screen_capture_kit::*;
use std::sync::mpsc::{channel, Receiver};
use std::sync::{Arc, Mutex, OnceLock};
use std::time::Duration;

const ANSWER: Duration = Duration::from_secs(5);

fn answer<T>(received: Receiver<Result<T, String>>) -> Result<T, String> {
	received.recv_timeout(ANSWER).map_err(|_| "no answer from macOS".to_string())?
}

const STOPPED_BY_OWNER: isize = -3817;

fn said(error: *mut NSError) -> Result<(), String> {
	// SAFETY: the error of a completion handler is null or valid for the call.
	unsafe { error.as_ref() }.map_or(Ok(()), |e| Err(e.localizedDescription().to_string()))
}

fn completed(call: impl FnOnce(&DynBlock<dyn Fn(*mut NSError)>)) -> Result<(), String> {
	let (send, received) = channel();
	call(&RcBlock::new(move |error: *mut NSError| {
		let _ = send.send(said(error));
	}));
	answer(received)
}

struct Sent(Retained<SCShareableContent>);

// SAFETY: shareable content is an immutable snapshot, handed from the queue of its completion handler to the thread that asked.
unsafe impl Send for Sent {}

pub struct App {
	pub bundle: String,
	pub name: String,
	pub pid: i32,
	object: Retained<SCRunningApplication>,
}

pub struct Shareable(Retained<SCShareableContent>);

impl Shareable {
	pub fn get() -> Result<Shareable, String> {
		let (send, received) = channel();
		let done = RcBlock::new(move |content: *mut SCShareableContent, error: *mut NSError| {
			// SAFETY: the content is autoreleased, retaining it keeps it past the handler.
			let found = said(error).and_then(|()| unsafe { Retained::retain(content) }.ok_or_else(String::new));
			let _ = send.send(found.map(Sent));
		});
		unsafe { SCShareableContent::getShareableContentWithCompletionHandler(&done) };
		answer(received).map(|sent| Shareable(sent.0))
	}

	pub fn applications(&self) -> Vec<App> {
		unsafe { self.0.applications() }
			.iter()
			.map(|object| unsafe {
				App { bundle: object.bundleIdentifier().to_string(), name: object.applicationName().to_string(), pid: object.processID(), object }
			})
			.collect()
	}

	/// The display asked for, or any one when it has just gone.
	fn display(&self, id: u32) -> Result<Retained<SCDisplay>, String> {
		let all = unsafe { self.0.displays() };
		let found = all.iter().find(|d| unsafe { d.displayID() } == id);
		found.or_else(|| all.firstObject()).ok_or_else(|| "no display".to_string())
	}
}

#[derive(Default)]
pub struct Feed {
	pub screen: Option<Arc<Mutex<Encoder>>>,
	pub sound: Option<Mutex<Collector>>,
	/// The clock a microphone session stamps its buffers with.
	pub clock: OnceLock<Retained<CMClock>>,
	pub stopped: Mutex<Option<String>>,
}

define_class!(
	// SAFETY: NSObject has no subclassing requirements and Sink does not implement Drop.
	#[unsafe(super(NSObject))]
	#[name = "DashHubClipSink"]
	#[ivars = Feed]
	struct Sink;

	unsafe impl NSObjectProtocol for Sink {}

	unsafe impl SCStreamOutput for Sink {
		#[unsafe(method(stream:didOutputSampleBuffer:ofType:))]
		fn streamed(&self, _stream: &SCStream, sample: &CMSampleBuffer, kind: SCStreamOutputType) {
			let feed = self.ivars();
			let Some(pts) = ticks(unsafe { sample.presentation_time_stamp() }) else { return };
			if kind == SCStreamOutputType::Audio {
				if let Some(sound) = &feed.sound {
					sound.lock().unwrap().push(pts, sample);
				}
			} else if let Some(encoder) = &feed.screen {
				let status = attachment(sample, unsafe { SCStreamFrameInfoStatus });
				if status.is_some_and(|s| s.integerValue() == SCFrameStatus::Complete.0) {
					if let Some(picture) = unsafe { sample.image_buffer() } {
						encoder.lock().unwrap().encode(picture, pts);
					}
				}
			}
		}
	}

	unsafe impl SCStreamDelegate for Sink {
		#[unsafe(method(stream:didStopWithError:))]
		fn stopped(&self, _stream: &SCStream, error: &NSError) {
			if error.code() == STOPPED_BY_OWNER {
				std::process::exit(super::engine::HALTED);
			}
			*self.ivars().stopped.lock().unwrap() = Some(error.localizedDescription().to_string());
		}
	}

	unsafe impl AVCaptureAudioDataOutputSampleBufferDelegate for Sink {
		#[unsafe(method(captureOutput:didOutputSampleBuffer:fromConnection:))]
		fn recorded(&self, _output: &AVCaptureOutput, sample: &CMSampleBuffer, _connection: &AVCaptureConnection) {
			let feed = self.ivars();
			let (Some(sound), Some(clock)) = (&feed.sound, feed.clock.get()) else { return };
			let host = unsafe { CMSyncConvertTime(sample.presentation_time_stamp(), clock, &CMClock::host_time_clock()) };
			if let Some(pts) = ticks(host) {
				sound.lock().unwrap().push(pts, sample);
			}
		}
	}
);

impl Sink {
	fn new(feed: Feed) -> Retained<Self> {
		let this = Self::alloc().set_ivars(feed);
		unsafe { msg_send![super(this), init] }
	}
}

fn queue() -> DispatchRetained<DispatchQueue> {
	DispatchQueue::new("app.dashhub.clip", DispatchQueueAttr::SERIAL)
}

pub struct Picture {
	pub size: (usize, usize),
	pub fps: u32,
}

/// One SCStream. It holds its delegate weakly, so the sink and the queues live here.
pub struct Stream {
	stream: Retained<SCStream>,
	sink: Retained<Sink>,
	_queues: [DispatchRetained<DispatchQueue>; 2],
}

impl Stream {
	/// `apps` narrows the sound to those processes, `picture` is none when only the sound is wanted.
	pub fn start(content: &Shareable, display: u32, apps: &[App], picture: Option<Picture>, feed: Feed) -> Result<Stream, String> {
		let display = content.display(display)?;
		let sound = feed.sound.is_some();
		let sink = Sink::new(feed);
		let queues = [queue(), queue()];
		unsafe {
			let filter = if apps.is_empty() {
				SCContentFilter::initWithDisplay_excludingWindows(SCContentFilter::alloc(), &display, &NSArray::new())
			} else {
				let apps: Vec<_> = apps.iter().map(|app| app.object.clone()).collect();
				SCContentFilter::initWithDisplay_includingApplications_exceptingWindows(
					SCContentFilter::alloc(),
					&display,
					&NSArray::from_retained_slice(&apps),
					&NSArray::new(),
				)
			};
			let config = SCStreamConfiguration::new();
			match &picture {
				Some(picture) => {
					config.setWidth(picture.size.0);
					config.setHeight(picture.size.1);
					config.setMinimumFrameInterval(CMTime::new(1, picture.fps.max(1) as i32));
					config.setPixelFormat(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange);
					config.setShowsCursor(true);
					config.setQueueDepth(6);
					config.setColorMatrix(kCGDisplayStreamYCbCrMatrix_ITU_R_709_2);
					config.setColorSpaceName(kCGColorSpaceITUR_709);
				}
				None => {
					config.setWidth(2);
					config.setHeight(2);
					config.setMinimumFrameInterval(time(SECOND));
				}
			}
			if sound {
				config.setCapturesAudio(true);
				config.setExcludesCurrentProcessAudio(true);
				config.setSampleRate(RATE as isize);
				config.setChannelCount(2);
			}
			let delegate = ProtocolObject::from_ref(&*sink);
			let stream = SCStream::initWithFilter_configuration_delegate(SCStream::alloc(), &filter, &config, Some(delegate));
			let output = ProtocolObject::from_ref(&*sink);
			let add = |kind, queue: &DispatchQueue| {
				stream.addStreamOutput_type_sampleHandlerQueue_error(output, kind, Some(queue)).map_err(|e| e.localizedDescription().to_string())
			};
			if picture.is_some() {
				add(SCStreamOutputType::Screen, &queues[0])?;
			}
			if sound {
				add(SCStreamOutputType::Audio, &queues[1])?;
			}
			// Built before the start, so that a start that fails or times out is still stopped.
			let started = Stream { stream, sink, _queues: queues };
			completed(|done| started.stream.startCaptureWithCompletionHandler(Some(done)))?;
			Ok(started)
		}
	}

	/// Why macOS stopped the stream, once it has.
	pub fn stopped(&self) -> Option<String> {
		self.sink.ivars().stopped.lock().unwrap().clone()
	}
}

impl Drop for Stream {
	fn drop(&mut self) {
		// A stream macOS already stopped answers with an error, which changes nothing.
		let _ = completed(|done| unsafe { self.stream.stopCaptureWithCompletionHandler(Some(done)) });
	}
}

pub struct Microphone {
	session: Retained<AVCaptureSession>,
	output: Retained<AVCaptureAudioDataOutput>,
	device: Retained<AVCaptureDevice>,
	_sink: Retained<Sink>,
	_queue: DispatchRetained<DispatchQueue>,
}

/// The device a source names, "default" being whichever macOS uses now.
pub fn device(id: &str) -> Option<Retained<AVCaptureDevice>> {
	unsafe {
		if id == "default" {
			AVCaptureDevice::defaultDeviceWithMediaType(AVMediaTypeAudio?)
		} else {
			AVCaptureDevice::deviceWithUniqueID(&NSString::from_str(id))
		}
	}
}

impl Microphone {
	pub fn start(device: Retained<AVCaptureDevice>, sound: Collector) -> Result<Microphone, String> {
		let sink = Sink::new(Feed { sound: Some(Mutex::new(sound)), ..Feed::default() });
		let queue = queue();
		let refused = || "the device cannot be recorded".to_string();
		unsafe {
			let session = AVCaptureSession::new();
			let input = AVCaptureDeviceInput::deviceInputWithDevice_error(&device).map_err(|e| e.localizedDescription().to_string())?;
			let output = AVCaptureAudioDataOutput::new();
			let keys = [
				AVFormatIDKey.ok_or_else(refused)?,
				AVSampleRateKey.ok_or_else(refused)?,
				AVLinearPCMBitDepthKey.ok_or_else(refused)?,
				AVLinearPCMIsFloatKey.ok_or_else(refused)?,
				AVLinearPCMIsNonInterleaved.ok_or_else(refused)?,
			];
			let values = [
				NSNumber::new_u32(kAudioFormatLinearPCM),
				NSNumber::new_i64(RATE),
				NSNumber::new_i32(16),
				NSNumber::new_bool(false),
				NSNumber::new_bool(false),
			];
			let values: Vec<&AnyObject> = values.iter().map(|v: &Retained<NSNumber>| v.as_ref()).collect();
			output.setAudioSettings(Some(&NSDictionary::from_slices(&keys, &values)));
			output.setSampleBufferDelegate_queue(Some(ProtocolObject::from_ref(&*sink)), Some(&queue));
			if !session.canAddInput(&input) {
				return Err(refused());
			}
			session.addInput(&input);
			if !session.canAddOutput(&output) {
				return Err(refused());
			}
			session.addOutput(&output);
			session.startRunning();
			if let Some(clock) = session.synchronizationClock() {
				let _ = sink.ivars().clock.set(clock);
			}
			let microphone = Microphone { session, output, device, _sink: sink, _queue: queue };
			if !microphone.session.isRunning() {
				return Err("the device did not start".into());
			}
			Ok(microphone)
		}
	}

	/// False once unplugged, failed, or no longer the default device a "default" source follows.
	pub fn follows(&self, id: &str) -> bool {
		unsafe {
			self.session.isRunning()
				&& self.device.isConnected()
				&& device(id).is_some_and(|now| now.uniqueID().to_string() == self.device.uniqueID().to_string())
		}
	}
}

impl Drop for Microphone {
	fn drop(&mut self) {
		unsafe {
			self.session.stopRunning();
			self.output.setSampleBufferDelegate_queue(None, None);
		}
	}
}
