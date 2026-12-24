use super::draw::{Canvas, Cursor, Look};
use super::encoder::{available, Codec, Encoder, Wanted};
use super::{com, failed, now, Handle, Teller};
use crate::ring::SECOND;
use crate::{fault, say, Config, Outcome, Shared};
use serde_json::{json, Value};
use std::time::{Duration, Instant};
use windows::core::{Interface, Result, PCWSTR};
use windows::Win32::Devices::Display::*;
use windows::Win32::Foundation::{E_ACCESSDENIED, HMODULE};
use windows::Win32::Graphics::Direct3D::D3D_DRIVER_TYPE_UNKNOWN;
use windows::Win32::Graphics::Direct3D11::*;
use windows::Win32::Graphics::Dxgi::Common::*;
use windows::Win32::Graphics::Dxgi::*;
use windows::Win32::Graphics::Gdi::{EnumDisplaySettingsW, DEVMODEW, ENUM_CURRENT_SETTINGS};
use windows::Win32::Media::MediaFoundation::IMFSample;
use windows::Win32::System::Threading::*;

/// How long a still picture lasts before it is encoded again, so the clip keeps covering the time.
const STILL_MS: u32 = 500;
/// How long the screen may be out of reach (lock screen, administrator prompt, a game changing mode) before everything is opened again.
const PATIENCE: Duration = Duration::from_secs(10);
/// How many seconds of pictures an encoder may swallow before it counts as stuck.
const SILENT: u32 = 4;
/// The memory of a real graphics card. Below, it is the one in the processor or a very small card.
const DEDICATED: usize = 2_500_000_000;
const DEFAULT_WHITE: f32 = 200.0;

struct Screen {
	adapter: IDXGIAdapter1,
	output: IDXGIOutput,
	desc: DXGI_OUTPUT_DESC,
}

impl Screen {
	fn size(&self) -> (u32, u32) {
		let r = self.desc.DesktopCoordinates;
		((r.right - r.left) as u32, (r.bottom - r.top) as u32)
	}

	fn primary(&self) -> bool {
		(self.desc.DesktopCoordinates.left, self.desc.DesktopCoordinates.top) == (0, 0)
	}

	fn id(&self) -> String {
		text(&self.desc.DeviceName)
	}
}

fn text(wide: &[u16]) -> String {
	String::from_utf16_lossy(&wide[..wide.iter().position(|c| *c == 0).unwrap_or(wide.len())])
}

unsafe fn screens() -> Result<Vec<Screen>> {
	let factory: IDXGIFactory1 = CreateDXGIFactory1()?;
	let mut out = vec![];
	for adapter in (0..).map_while(|i| factory.EnumAdapters1(i).ok()) {
		for output in (0..).map_while(|i| adapter.EnumOutputs(i).ok()) {
			let desc = output.GetDesc()?;
			if desc.AttachedToDesktop.as_bool() {
				out.push(Screen { adapter: adapter.clone(), output, desc });
			}
		}
	}
	out.sort_by_key(|s| !s.primary());
	Ok(out)
}

/// The name of a screen, and the brightness Windows gives to white on it in HDR.
unsafe fn about(device: &str) -> Option<(String, f32)> {
	let (mut paths, mut modes) = (0, 0);
	GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, &mut paths, &mut modes).ok().ok()?;
	let (mut path, mut mode) = (vec![DISPLAYCONFIG_PATH_INFO::default(); paths as usize], vec![DISPLAYCONFIG_MODE_INFO::default(); modes as usize]);
	QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, &mut paths, path.as_mut_ptr(), &mut modes, mode.as_mut_ptr(), None).ok().ok()?;
	path[..paths as usize].iter().find_map(|p| {
		let head = |kind, size, luid, id| DISPLAYCONFIG_DEVICE_INFO_HEADER { r#type: kind, size: size as u32, adapterId: luid, id };
		let mut source = DISPLAYCONFIG_SOURCE_DEVICE_NAME { header: head(DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME, size_of::<DISPLAYCONFIG_SOURCE_DEVICE_NAME>(), p.sourceInfo.adapterId, p.sourceInfo.id), ..Default::default() };
		if DisplayConfigGetDeviceInfo(&mut source.header) != 0 || text(&source.viewGdiDeviceName) != device {
			return None;
		}
		let mut target = DISPLAYCONFIG_TARGET_DEVICE_NAME { header: head(DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME, size_of::<DISPLAYCONFIG_TARGET_DEVICE_NAME>(), p.targetInfo.adapterId, p.targetInfo.id), ..Default::default() };
		let name = if DisplayConfigGetDeviceInfo(&mut target.header) == 0 { text(&target.monitorFriendlyDeviceName) } else { String::new() };
		let mut level = DISPLAYCONFIG_SDR_WHITE_LEVEL { header: head(DISPLAYCONFIG_DEVICE_INFO_GET_SDR_WHITE_LEVEL, size_of::<DISPLAYCONFIG_SDR_WHITE_LEVEL>(), p.targetInfo.adapterId, p.targetInfo.id), ..Default::default() };
		let known = DisplayConfigGetDeviceInfo(&mut level.header) == 0 && level.SDRWhiteLevel > 0;
		Some((name, if known { level.SDRWhiteLevel as f32 * 80.0 / 1000.0 } else { DEFAULT_WHITE }))
	})
}

unsafe fn refresh_rate(desc: &DXGI_OUTPUT_DESC) -> u32 {
	let mut mode = DEVMODEW { dmSize: size_of::<DEVMODEW>() as u16, ..Default::default() };
	let known = EnumDisplaySettingsW(PCWSTR(desc.DeviceName.as_ptr()), ENUM_CURRENT_SETTINGS, &mut mode).as_bool();
	// 0 and 1 mean "the default of the hardware".
	if known && mode.dmDisplayFrequency > 1 { mode.dmDisplayFrequency } else { 60 }
}

/// The screens, whether the main one's graphics card encodes H.264 and H.265, and whether that card has its own memory.
pub unsafe fn list() -> Result<(Vec<Value>, bool, bool, bool)> {
	let found = screens()?;
	let card = found.first().and_then(|s| s.adapter.GetDesc1().ok());
	let encodes = |codec| card.is_some_and(|c| !available(Some(c.AdapterLuid), codec).is_empty());
	let monitors = found.iter().map(|s| {
		let ((width, height), id, place) = (s.size(), s.id(), s.desc.DesktopCoordinates);
		json!({"name": about(&id).map_or(String::new(), |a| a.0), "id": id, "width": width, "height": height, "area": [place.left, place.top, width, height], "hz": refresh_rate(&s.desc), "primary": s.primary()})
	});
	Ok((monitors.collect(), encodes(Codec::H264), encodes(Codec::Hevc), card.is_some_and(|c| c.DedicatedVideoMemory > DEDICATED)))
}

pub fn run(config: Config, ring: Shared) {
	com();
	unsafe {
		// A game that takes the whole processor would otherwise make the clip stutter. This thread sleeps nearly all the time.
		let _ = SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_ABOVE_NORMAL);
	}
	let mut teller = Teller::new(None);
	loop {
		let mut pause = 1;
		if let Err(e) = unsafe { session(&config, &ring, &mut teller) } {
			teller.tell(&e);
			// Only the owner can change this one, so an encoder is not built every second meanwhile.
			pause = if e.code == "hybrid" { 30 } else { 1 };
		}
		std::thread::sleep(Duration::from_secs(pause));
	}
}

unsafe fn session(config: &Config, ring: &Shared, teller: &mut Teller) -> Outcome<()> {
	let error = failed("screen");
	let mut all = screens().map_err(&error)?;
	if all.is_empty() {
		return Err(fault("no_screen", ""));
	}
	let chosen = match all.iter().position(|s| s.id() == config.monitor) {
		Some(found) => found,
		None if config.strict => return Err(fault("no_device", &config.monitor)),
		None => 0,
	};
	let screen = all.swap_remove(chosen);
	let (mut device, mut context) = (None, None);
	D3D11CreateDevice(&screen.adapter, D3D_DRIVER_TYPE_UNKNOWN, HMODULE::default(), D3D11_CREATE_DEVICE_BGRA_SUPPORT | D3D11_CREATE_DEVICE_VIDEO_SUPPORT, None, D3D11_SDK_VERSION, Some(&mut device), None, Some(&mut context)).map_err(&error)?;
	let device: ID3D11Device = device.unwrap();
	let _ = context.unwrap().cast::<ID3D11Multithread>().map_err(&error)?.SetMultithreadProtected(true);
	let card = screen.adapter.GetDesc1().map_err(&error)?.AdapterLuid;
	let fps = config.fps.clamp(1, 1000);
	let full = screen.size();
	let tall = if config.height == 0 { full.1 } else { config.height };
	let mut encoder = Encoder::open(&device, card, full, Wanted { tall, fps, bitrate: config.bitrate, hevc: config.hevc, software: config.software })?;
	let mut canvas = Canvas::new(&device, encoder.size, encoder.fps).map_err(&error)?;
	ring.lock().unwrap().restart(encoder.size);

	let (mut cursor, mut told, mut lost) = (Cursor::default(), false, Instant::now());
	loop {
		match duplicate(&device, &screen.output) {
			Ok((duplication, look)) => {
				if !std::mem::replace(&mut told, true) {
					teller.over();
					say(json!({"event": "ready", "encoder": encoder.name, "hardware": encoder.hardware(), "hevc": encoder.codec == Codec::Hevc, "width": encoder.size.0, "height": encoder.size.1, "fps": encoder.fps}));
				}
				record(&device, &duplication, &look, &mut encoder, &mut canvas, &mut cursor, ring)?;
				lost = Instant::now();
			}
			// Windows runs this program on the graphics card that does not own the screen, on a laptop with two.
			Err(e) if e.code() == DXGI_ERROR_UNSUPPORTED => return Err(failed("hybrid")(e)),
			Err(e) if lost.elapsed() > PATIENCE && e.code() != E_ACCESSDENIED => return Err(error(e)),
			Err(_) => std::thread::sleep(Duration::from_millis(500)),
		}
	}
}

unsafe fn duplicate(device: &ID3D11Device, output: &IDXGIOutput) -> Result<(IDXGIOutputDuplication, Look)> {
	let mut desc = output.GetDesc()?;
	// An output keeps the size and colours it was found with, so a game that changed them is seen on a new one.
	let fresh = screens().ok().and_then(|all| all.into_iter().find(|s| s.desc.DeviceName == desc.DeviceName)).map(|s| s.output);
	let seen = fresh.as_ref().unwrap_or(output);
	desc = seen.GetDesc()?;
	let area = desc.DesktopCoordinates;
	let mut look = Look { size: ((area.right - area.left) as u32, (area.bottom - area.top) as u32), rotation: desc.Rotation, white: 0.0 };
	let hdr = seen.cast::<IDXGIOutput6>().and_then(|o| o.GetDesc1()).is_ok_and(|d| d.ColorSpace == DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020);
	if hdr {
		if let Ok(duplication) = output.cast::<IDXGIOutput5>()?.DuplicateOutput1(device, 0, &[DXGI_FORMAT_R16G16B16A16_FLOAT, DXGI_FORMAT_B8G8R8A8_UNORM]) {
			if duplication.GetDesc().ModeDesc.Format == DXGI_FORMAT_R16G16B16A16_FLOAT {
				look.white = about(&text(&desc.DeviceName)).map_or(DEFAULT_WHITE, |a| a.1);
			}
			return Ok((duplication, look));
		}
	}
	Ok((output.cast::<IDXGIOutput1>()?.DuplicateOutput(device)?, look))
}

/// Follows the screen until Windows takes it back, which happens each time a game goes full screen: `Ok` means open it again.
unsafe fn record(device: &ID3D11Device, duplication: &IDXGIOutputDuplication, look: &Look, encoder: &mut Encoder, canvas: &mut Canvas, cursor: &mut Cursor, ring: &Shared) -> Outcome<()> {
	let (screen, encoding) = (failed("screen"), failed("encoder"));
	let timer = CreateWaitableTimerExW(None, None, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS.0)
		.or_else(|_| CreateWaitableTimerExW(None, None, 0, TIMER_ALL_ACCESS.0)).map(Handle).map_err(&screen)?;
	let step = SECOND / encoder.fps as i64;
	let (mut next, mut held, mut silent) = (now(), false, 0);
	let (mut shown, mut waiting): (Option<IMFSample>, Option<IMFSample>) = (None, None);
	loop {
		let left = next - now();
		if left > 0 {
			SetWaitableTimer(timer.0, &-left, 0, None, None, false).map_err(&screen)?;
			WaitForSingleObject(timer.0, INFINITE);
		}
		next = (next + step).max(now() - step);
		if std::mem::take(&mut held) {
			let _ = duplication.ReleaseFrame();
		}
		let (mut info, mut resource) = (DXGI_OUTDUPL_FRAME_INFO::default(), None);
		// A picture the encoder had no room for must not wait for the next change of the screen.
		let patience = if waiting.is_some() { 1 } else { STILL_MS };
		match duplication.AcquireNextFrame(patience, &mut info, &mut resource) {
			Ok(()) => held = true,
			Err(e) if e.code() == DXGI_ERROR_WAIT_TIMEOUT => {}
			Err(e) if e.code() == DXGI_ERROR_ACCESS_LOST => return Ok(()),
			Err(e) => return Err(screen(e)),
		}
		let time = now();
		if collect(encoder, ring).map_err(&encoding)? {
			silent = 0;
		}
		let was = cursor.shown;
		if held {
			cursor.update(device, duplication, &info).map_err(&screen)?;
		}
		if held && (info.LastPresentTime != 0 || shown.is_none() || (info.LastMouseUpdateTime != 0 && (was || cursor.shown))) {
			if let Some(target) = encoder.target() {
				let texture = resource.unwrap().cast::<ID3D11Texture2D>().map_err(&screen)?;
				canvas.paint(&texture, look, cursor, &target).map_err(&screen)?;
				let sample = encoder.seal(target, time).map_err(&encoding)?;
				waiting = Some(sample.clone());
				shown = Some(sample);
			}
		} else if let (false, None, Some(still)) = (held, &waiting, &shown) {
			waiting = Some(encoder.again(still, time).map_err(&encoding)?);
		}
		let Some(sample) = waiting.take() else { continue };
		silent += 1;
		if silent > encoder.fps * SILENT {
			return Err(fault("encoder", "nothing comes out"));
		}
		// Some encoders ask for a picture only once the one before has been read, a moment too late for this turn.
		let limit = now() + step / 2;
		while !encoder.feed(&sample).map_err(&encoding)? {
			if now() > limit {
				waiting = Some(sample);
				break;
			}
			std::thread::sleep(Duration::from_millis(1));
			if collect(encoder, ring).map_err(&encoding)? {
				silent = 0;
			}
		}
	}
}

unsafe fn collect(encoder: &mut Encoder, ring: &Shared) -> Result<bool> {
	let packets = encoder.finished()?;
	let any = !packets.is_empty();
	packets.into_iter().for_each(|packet| ring.lock().unwrap().push_video(packet));
	Ok(any)
}
