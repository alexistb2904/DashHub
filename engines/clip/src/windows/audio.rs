use super::{com, failed, is_app, now, Handle, Teller};
use crate::ring::{Chunk, RATE, SECOND};
use crate::{fault, Kind, Outcome, Shared, Source};
use serde_json::{json, Value};
use std::mem::ManuallyDrop;
use std::sync::mpsc::{channel, Sender};
use std::sync::Arc;
use std::time::{Duration, Instant};
use windows::core::{implement, IUnknown, Interface, Ref, Result, HRESULT, HSTRING, PWSTR};
use windows::Win32::Devices::FunctionDiscovery::PKEY_Device_FriendlyName;
use windows::Win32::Foundation::WAIT_OBJECT_0;
use windows::Win32::Media::Audio::*;
use windows::Win32::System::Com::StructuredStorage::{PROPVARIANT, PROPVARIANT_0, PROPVARIANT_0_0, PROPVARIANT_0_0_0};
use windows::Win32::System::Com::{CoCreateInstance, CoTaskMemFree, BLOB, CLSCTX_ALL, STGM_READ};
use windows::Win32::System::Diagnostics::ToolHelp::*;
use windows::Win32::System::Threading::*;
use windows::Win32::System::Variant::VT_BLOB;

const EVERY: Duration = Duration::from_millis(200);
const CHECK: Duration = Duration::from_secs(2);
const RETRY: Duration = Duration::from_secs(3);

unsafe fn taken(text: PWSTR) -> String {
	let out = text.to_string().unwrap_or_default();
	CoTaskMemFree(Some(text.0 as _));
	out
}

unsafe fn devices() -> Result<IMMDeviceEnumerator> {
	CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL)
}

unsafe fn active(flow: EDataFlow) -> Result<Vec<IMMDevice>> {
	let all = devices()?.EnumAudioEndpoints(flow, DEVICE_STATE_ACTIVE)?;
	(0..all.GetCount()?).map(|i| all.Item(i)).collect()
}

unsafe fn device_name(device: &IMMDevice) -> Result<String> {
	Ok(device.OpenPropertyStore(STGM_READ)?.GetValue(&PKEY_Device_FriendlyName)?.to_string())
}

unsafe fn program(pid: u32) -> Option<String> {
	let process = Handle(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid).ok()?);
	let (mut path, mut length) = ([0u16; 1024], 1024);
	QueryFullProcessImageNameW(process.0, PROCESS_NAME_WIN32, PWSTR(path.as_mut_ptr()), &mut length).ok()?;
	String::from_utf16_lossy(&path[..length as usize]).rsplit('\\').next().map(str::to_owned)
}

unsafe fn programs(device: &IMMDevice) -> Result<Vec<String>> {
	let sessions = device.Activate::<IAudioSessionManager2>(CLSCTX_ALL, None)?.GetSessionEnumerator()?;
	let pids = (0..sessions.GetCount()?).filter_map(|i| sessions.GetSession(i).ok()?.cast::<IAudioSessionControl2>().ok()?.GetProcessId().ok());
	Ok(pids.filter(|pid| *pid != 0).filter_map(|pid| program(pid)).filter(|exe| !["audiodg.exe", "dashhub-clip.exe"].contains(&exe.to_lowercase().as_str())).collect())
}

pub unsafe fn list() -> Vec<Value> {
	let mut out = vec![json!({"id": "default", "name": "", "kind": "output"}), json!({"id": "default", "name": "", "kind": "input"})];
	let mut apps = std::collections::BTreeMap::new();
	for (flow, kind) in [(eRender, "output"), (eCapture, "input")] {
		for device in active(flow).unwrap_or_default() {
			if let (Ok(id), Ok(name)) = (device.GetId(), device_name(&device)) {
				out.push(json!({"id": taken(id), "name": name, "kind": kind}));
			}
			if flow == eRender {
				apps.extend(programs(&device).unwrap_or_default().into_iter().map(|exe| (exe.to_lowercase(), exe)));
			}
		}
	}
	out.extend(apps.into_values().map(|exe| json!({"id": exe, "name": exe.trim_end_matches(".exe"), "kind": "app"})));
	out
}

/// The first process of a program: its windows and helpers are its children.
unsafe fn root(exe: &str) -> Option<u32> {
	let all = Handle(CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0).ok()?);
	let mut entry = PROCESSENTRY32W { dwSize: size_of::<PROCESSENTRY32W>() as u32, ..Default::default() };
	let mut found = vec![];
	let mut more = Process32FirstW(all.0, &mut entry);
	while more.is_ok() {
		let end = entry.szExeFile.iter().position(|c| *c == 0).unwrap_or(entry.szExeFile.len());
		let name = String::from_utf16_lossy(&entry.szExeFile[..end]).to_lowercase();
		// The list shows apps without their ".exe", so that is how a name is typed too.
		if name == exe.to_lowercase() || name.strip_suffix(".exe") == Some(&exe.to_lowercase()) {
			found.push((entry.th32ProcessID, entry.th32ParentProcessID));
		}
		more = Process32NextW(all.0, &mut entry);
	}
	found.iter().find(|(_, parent)| !found.iter().any(|(pid, _)| pid == parent)).or(found.first()).map(|(pid, _)| *pid)
}

#[implement(IActivateAudioInterfaceCompletionHandler)]
struct Activated(Sender<()>);

impl IActivateAudioInterfaceCompletionHandler_Impl for Activated_Impl {
	fn ActivateCompleted(&self, _: Ref<IActivateAudioInterfaceAsyncOperation>) -> Result<()> {
		let _ = self.0.send(());
		Ok(())
	}
}

unsafe fn app_client(pid: u32) -> Result<IAudioClient> {
	let params = AUDIOCLIENT_ACTIVATION_PARAMS {
		ActivationType: AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK,
		Anonymous: AUDIOCLIENT_ACTIVATION_PARAMS_0 {
			ProcessLoopbackParams: AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS { TargetProcessId: pid, ProcessLoopbackMode: PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE },
		},
	};
	// Windows would free the blob of a PROPVARIANT it drops, and this one is on the stack.
	let wrapped = ManuallyDrop::new(PROPVARIANT {
		Anonymous: PROPVARIANT_0 {
			Anonymous: ManuallyDrop::new(PROPVARIANT_0_0 {
				vt: VT_BLOB,
				Anonymous: PROPVARIANT_0_0_0 { blob: BLOB { cbSize: size_of_val(&params) as u32, pBlobData: &params as *const _ as *mut u8 } },
				..Default::default()
			}),
		},
	});
	let (sender, done) = channel();
	let handler: IActivateAudioInterfaceCompletionHandler = Activated(sender).into();
	let asked = ActivateAudioInterfaceAsync(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, &IAudioClient::IID, Some(&*wrapped), &handler)?;
	let _ = done.recv_timeout(Duration::from_secs(5));
	let (mut result, mut client) = (HRESULT(0), None::<IUnknown>);
	asked.GetActivateResult(&mut result, &mut client)?;
	result.ok()?;
	client.unwrap().cast()
}

enum Followed {
	Default(IMMDeviceEnumerator, EDataFlow, String),
	Program(Handle),
	Fixed,
}

impl Followed {
	/// Whether the default device moved, or the app was closed.
	unsafe fn gone(&self) -> bool {
		match self {
			Followed::Default(all, flow, id) => all.GetDefaultAudioEndpoint(*flow, eConsole).and_then(|d| d.GetId()).map_or(true, |now| taken(now) != *id),
			Followed::Program(process) => WaitForSingleObject(process.0, 0) == WAIT_OBJECT_0,
			Followed::Fixed => false,
		}
	}
}

unsafe fn open(source: &Source) -> Outcome<Option<(IAudioClient, Followed)>> {
	let error = failed("audio");
	if is_app(source.kind) {
		let Some(pid) = root(&source.id) else { return Ok(None) };
		let process = Handle(OpenProcess(PROCESS_SYNCHRONIZE, false, pid).map_err(&error)?);
		return Ok(Some((app_client(pid).map_err(failed("app_audio"))?, Followed::Program(process))));
	}
	let flow = if source.kind == Kind::Input { eCapture } else { eRender };
	let all = devices().map_err(&error)?;
	let (device, followed) = if source.id == "default" {
		let device = all.GetDefaultAudioEndpoint(flow, eConsole).map_err(failed("no_device"))?;
		let id = taken(device.GetId().map_err(&error)?);
		(device, Followed::Default(all, flow, id))
	} else {
		(all.GetDevice(&HSTRING::from(&source.id)).map_err(failed("no_device"))?, Followed::Fixed)
	};
	if device.GetState().map_err(&error)? != DEVICE_STATE_ACTIVE {
		return Err(fault("no_device", ""));
	}
	let client = device.Activate(CLSCTX_ALL, None).map_err(&error)?;
	Ok(Some((client, followed)))
}

pub fn run(index: usize, source: Source, ring: Shared) {
	com();
	let mut teller = Teller::new(Some(index));
	loop {
		match unsafe { open(&source).and_then(|found| found.map_or(Ok(()), |(client, followed)| record(index, &source, client, followed, &ring, &mut teller))) } {
			Ok(()) => teller.over(),
			Err(e) => teller.tell(&e),
		}
		std::thread::sleep(RETRY);
	}
}

unsafe fn record(index: usize, source: &Source, client: IAudioClient, followed: Followed, ring: &Shared, teller: &mut Teller) -> Outcome<()> {
	// Windows refuses the microphone here when the privacy settings block desktop apps.
	let error = failed(if source.kind == Kind::Input { "microphone" } else { "audio" });
	let format = WAVEFORMATEX { wFormatTag: WAVE_FORMAT_PCM as u16, nChannels: 2, nSamplesPerSec: RATE as u32, nAvgBytesPerSec: RATE as u32 * 4, nBlockAlign: 4, wBitsPerSample: 16, cbSize: 0 };
	let loopback = if source.kind == Kind::Input { 0 } else { AUDCLNT_STREAMFLAGS_LOOPBACK };
	// The sound of one app comes through a buffer of 20 ms whatever is asked, so that one has to be read as it arrives.
	let arrives = if is_app(source.kind) { Some(Handle(CreateEventW(None, false, false, None).map_err(&error)?)) } else { None };
	let signal = if arrives.is_some() { AUDCLNT_STREAMFLAGS_EVENTCALLBACK } else { 0 };
	client.Initialize(AUDCLNT_SHAREMODE_SHARED, loopback | signal | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY, SECOND, 0, &format, None).map_err(&error)?;
	let capture: IAudioCaptureClient = client.GetService().map_err(&error)?;
	if let Some(event) = &arrives {
		client.SetEventHandle(event.0).map_err(&error)?;
	}
	client.Start().map_err(&error)?;
	teller.over();
	let push = |chunk: &mut Chunk| ring.lock().unwrap().push_audio(index, now(), std::mem::replace(chunk, Chunk { pts: 0, samples: Arc::default() }));
	let mut chunk = Chunk { pts: 0, samples: Arc::default() };
	let (mut pushed, mut checked) = (Instant::now(), Instant::now());
	loop {
		match &arrives {
			Some(event) => _ = WaitForSingleObject(event.0, EVERY.as_millis() as u32),
			None => std::thread::sleep(EVERY),
		}
		drain(&capture, &mut chunk, &push).map_err(&error)?;
		if pushed.elapsed() >= EVERY {
			push(&mut chunk);
			pushed = Instant::now();
		}
		if checked.elapsed() >= CHECK {
			if followed.gone() {
				return Ok(());
			}
			checked = Instant::now();
		}
	}
}

unsafe fn drain(capture: &IAudioCaptureClient, chunk: &mut Chunk, push: &impl Fn(&mut Chunk)) -> Result<()> {
	while capture.GetNextPacketSize()? > 0 {
		let (mut data, mut frames, mut flags, mut time) = (std::ptr::null_mut(), 0, 0, 0u64);
		capture.GetBuffer(&mut data, &mut frames, &mut flags, None, Some(&mut time))?;
		let length = chunk.samples.len() as i64 / 2 * SECOND / RATE;
		if !chunk.samples.is_empty() && (time as i64 - chunk.pts - length).abs() > SECOND / 50 {
			push(chunk);
		}
		if chunk.samples.is_empty() {
			chunk.pts = time as i64;
		}
		let samples = Arc::make_mut(&mut chunk.samples);
		if flags & AUDCLNT_BUFFERFLAGS_SILENT.0 as u32 != 0 {
			samples.resize(samples.len() + frames as usize * 2, 0);
		} else {
			samples.extend_from_slice(std::slice::from_raw_parts(data as *const i16, frames as usize * 2));
		}
		capture.ReleaseBuffer(frames)?;
	}
	Ok(())
}
