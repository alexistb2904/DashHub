use super::encoder::Target;
use std::mem::ManuallyDrop;
use windows::core::{s, Interface, Result, PCSTR};
use windows::Win32::Foundation::RECT;
use windows::Win32::Graphics::Direct3D::Fxc::D3DCompile;
use windows::Win32::Graphics::Direct3D::*;
use windows::Win32::Graphics::Direct3D11::*;
use windows::Win32::Graphics::Dxgi::Common::*;
use windows::Win32::Graphics::Dxgi::*;

const SHADER: &str = r"
cbuffer Place : register(b0) { float4 box; float4 turn; float white; float3 unused; };
Texture2D<float4> picture : register(t0);
SamplerState nearest : register(s0);
struct Corner { float4 at : SV_Position; float2 uv : TEXCOORD0; };
Corner corner(uint id : SV_VertexID) {
	float2 p = float2(id & 1, id >> 1);
	Corner c;
	c.at = float4(box.xy + p * box.zw, 0, 1);
	float2 q = p - 0.5;
	c.uv = float2(dot(q, turn.xy), dot(q, turn.zw)) + 0.5;
	return c;
}
float4 colour(Corner c) : SV_Target {
	float4 p = picture.Sample(nearest, c.uv);
	if (white <= 0) return p;
	float3 light = max(p.rgb, 0) * 80 / white;
	float peak = max(light.r, max(light.g, light.b));
	if (peak > 0.9) { float over = (peak - 0.9) / 0.1; light *= (0.9 + 0.1 * over / (1 + over)) / peak; }
	return float4(light <= 0.0031308 ? light * 12.92 : 1.055 * pow(light, 1 / 2.4) - 0.055, 1);
}";

#[repr(C)]
struct Place {
	area: [f32; 4],
	turn: [f32; 4],
	white: f32,
	unused: [f32; 3],
}

/// How the pixels of a screen have to be read before they are a picture.
#[derive(Clone, Copy, PartialEq)]
pub struct Look {
	/// The size of the desktop, which is the size of the pixels turned the way the screen is.
	pub size: (u32, u32),
	pub rotation: DXGI_MODE_ROTATION,
	/// The brightness of a white window in nits on an HDR screen, 0 on the others.
	pub white: f32,
}

#[derive(Default)]
pub struct Cursor {
	pub shown: bool,
	at: (i32, i32),
	size: (u32, u32),
	shape: Option<ID3D11ShaderResourceView>,
}

struct Shaders {
	vertex: ID3D11VertexShader,
	pixel: ID3D11PixelShader,
	nearest: ID3D11SamplerState,
	over: ID3D11BlendState,
}

struct Converter {
	input: (u32, u32),
	shapes: ID3D11VideoProcessorEnumerator,
	processor: ID3D11VideoProcessor,
}

pub struct Canvas {
	device: ID3D11Device,
	context: ID3D11DeviceContext,
	video: ID3D11VideoDevice,
	painter: ID3D11VideoContext,
	size: (u32, u32),
	fps: u32,
	shaders: Option<Shaders>,
	flat: Option<((u32, u32), ID3D11Texture2D, ID3D11RenderTargetView)>,
	converter: Option<Converter>,
	/// Some drivers cannot convert the screen's own texture: a copy then goes first.
	copies: bool,
}

unsafe fn compile(entry: PCSTR, model: PCSTR) -> Result<Vec<u8>> {
	let mut code = None;
	D3DCompile(SHADER.as_ptr() as _, SHADER.len(), None, None, None, entry, model, 0, 0, &mut code, None)?;
	let code = code.unwrap();
	Ok(std::slice::from_raw_parts(code.GetBufferPointer() as *const u8, code.GetBufferSize()).to_vec())
}

fn described(size: (u32, u32), bind: i32) -> D3D11_TEXTURE2D_DESC {
	D3D11_TEXTURE2D_DESC {
		Width: size.0, Height: size.1, MipLevels: 1, ArraySize: 1, Format: DXGI_FORMAT_B8G8R8A8_UNORM, SampleDesc: DXGI_SAMPLE_DESC { Count: 1, Quality: 0 },
		Usage: D3D11_USAGE_DEFAULT, BindFlags: bind as u32, CPUAccessFlags: 0, MiscFlags: 0,
	}
}

impl Cursor {
	pub unsafe fn update(&mut self, device: &ID3D11Device, duplication: &IDXGIOutputDuplication, info: &DXGI_OUTDUPL_FRAME_INFO) -> Result<()> {
		if info.LastMouseUpdateTime != 0 {
			self.shown = info.PointerPosition.Visible.as_bool();
			self.at = (info.PointerPosition.Position.x, info.PointerPosition.Position.y);
		}
		if info.PointerShapeBufferSize > 0 {
			let mut bytes = vec![0u8; info.PointerShapeBufferSize as usize];
			let (mut used, mut shape) = (0, DXGI_OUTDUPL_POINTER_SHAPE_INFO::default());
			duplication.GetFramePointerShape(bytes.len() as u32, bytes.as_mut_ptr() as _, &mut used, &mut shape)?;
			let (size, pixels) = pointer(&bytes, &shape);
			if size.0 == 0 || size.1 == 0 {
				self.shape = None;
				return Ok(());
			}
			let first = D3D11_SUBRESOURCE_DATA { pSysMem: pixels.as_ptr() as _, SysMemPitch: size.0 * 4, SysMemSlicePitch: 0 };
			let (mut texture, mut view) = (None, None);
			device.CreateTexture2D(&described(size, D3D11_BIND_SHADER_RESOURCE.0), Some(&first), Some(&mut texture))?;
			device.CreateShaderResourceView(&texture.unwrap(), None, Some(&mut view))?;
			(self.size, self.shape) = (size, view);
		}
		Ok(())
	}
}

/// The pointer as BGRA. Pixels that invert what is under them become grey, which shows on black and on white.
fn pointer(bytes: &[u8], shape: &DXGI_OUTDUPL_POINTER_SHAPE_INFO) -> ((u32, u32), Vec<u8>) {
	const INVERTED: [u8; 4] = [128, 128, 128, 255];
	let (wide, pitch) = (shape.Width as usize, shape.Pitch as usize);
	let mono = shape.Type == DXGI_OUTDUPL_POINTER_SHAPE_TYPE_MONOCHROME.0 as u32;
	let tall = shape.Height as usize / if mono { 2 } else { 1 };
	let mut out = Vec::with_capacity(wide * tall * 4);
	for y in 0..tall {
		for x in 0..wide {
			out.extend(if mono {
				let bit = |row: usize| bytes[row * pitch + x / 8] >> (7 - x % 8) & 1;
				match (bit(y), bit(y + tall)) {
					(0, 0) => [0, 0, 0, 255],
					(0, _) => [255; 4],
					(_, 0) => [0; 4],
					_ => INVERTED,
				}
			} else {
				let at = y * pitch + x * 4;
				let pixel = [bytes[at], bytes[at + 1], bytes[at + 2], bytes[at + 3]];
				if shape.Type != DXGI_OUTDUPL_POINTER_SHAPE_TYPE_MASKED_COLOR.0 as u32 {
					pixel
				} else if pixel[3] == 0 {
					[pixel[0], pixel[1], pixel[2], 255]
				} else if pixel[..3] == [0; 3] {
					[0; 4]
				} else {
					INVERTED
				}
			});
		}
	}
	((wide as u32, tall as u32), out)
}

impl Canvas {
	pub fn new(device: &ID3D11Device, size: (u32, u32), fps: u32) -> Result<Self> {
		let context = unsafe { device.GetImmediateContext()? };
		Ok(Canvas {
			video: device.cast()?, painter: context.cast()?, device: device.clone(), context, size, fps,
			shaders: None, flat: None, converter: None, copies: false,
		})
	}

	pub unsafe fn paint(&mut self, screen: &ID3D11Texture2D, look: &Look, cursor: &Cursor, target: &Target) -> Result<()> {
		let upright = matches!(look.rotation, DXGI_MODE_ROTATION_IDENTITY | DXGI_MODE_ROTATION_UNSPECIFIED);
		let plain = upright && look.white == 0.0 && !(cursor.shown && cursor.shape.is_some());
		if plain && !self.copies {
			let mut desc = D3D11_TEXTURE2D_DESC::default();
			screen.GetDesc(&mut desc);
			match self.convert(screen, (desc.Width, desc.Height), target) {
				Ok(()) => return Ok(()),
				Err(_) => self.copies = true,
			}
		}
		let flat = self.flatten(screen, look, cursor)?;
		self.convert(&flat, look.size, target)
	}

	unsafe fn shaders(&mut self) -> Result<&Shaders> {
		if self.shaders.is_none() {
			let (mut vertex, mut pixel, mut nearest, mut over) = (None, None, None, None);
			self.device.CreateVertexShader(&compile(s!("corner"), s!("vs_4_0"))?, None, Some(&mut vertex))?;
			self.device.CreatePixelShader(&compile(s!("colour"), s!("ps_4_0"))?, None, Some(&mut pixel))?;
			self.device.CreateSamplerState(&D3D11_SAMPLER_DESC {
				Filter: D3D11_FILTER_MIN_MAG_MIP_POINT, AddressU: D3D11_TEXTURE_ADDRESS_CLAMP, AddressV: D3D11_TEXTURE_ADDRESS_CLAMP,
				AddressW: D3D11_TEXTURE_ADDRESS_CLAMP, MaxLOD: f32::MAX, ..Default::default()
			}, Some(&mut nearest))?;
			let mut blend = D3D11_BLEND_DESC::default();
			blend.RenderTarget[0] = D3D11_RENDER_TARGET_BLEND_DESC {
				BlendEnable: true.into(), SrcBlend: D3D11_BLEND_SRC_ALPHA, DestBlend: D3D11_BLEND_INV_SRC_ALPHA, BlendOp: D3D11_BLEND_OP_ADD,
				SrcBlendAlpha: D3D11_BLEND_ONE, DestBlendAlpha: D3D11_BLEND_ZERO, BlendOpAlpha: D3D11_BLEND_OP_ADD,
				RenderTargetWriteMask: D3D11_COLOR_WRITE_ENABLE_ALL.0 as u8,
			};
			self.device.CreateBlendState(&blend, Some(&mut over))?;
			self.shaders = Some(Shaders { vertex: vertex.unwrap(), pixel: pixel.unwrap(), nearest: nearest.unwrap(), over: over.unwrap() });
		}
		Ok(self.shaders.as_ref().unwrap())
	}

	unsafe fn flatten(&mut self, screen: &ID3D11Texture2D, look: &Look, cursor: &Cursor) -> Result<ID3D11Texture2D> {
		if self.flat.as_ref().is_none_or(|(size, ..)| *size != look.size) {
			let (mut texture, mut view) = (None, None);
			self.device.CreateTexture2D(&described(look.size, D3D11_BIND_RENDER_TARGET.0 | D3D11_BIND_SHADER_RESOURCE.0), None, Some(&mut texture))?;
			let texture = texture.unwrap();
			self.device.CreateRenderTargetView(&texture, None, Some(&mut view))?;
			self.flat = Some((look.size, texture, view.unwrap()));
		}
		self.shaders()?;
		let (shaders, (_, flat, view)) = (self.shaders.as_ref().unwrap(), self.flat.as_ref().unwrap());
		let (wide, tall) = (look.size.0 as f32, look.size.1 as f32);
		let context = &self.context;
		context.OMSetRenderTargets(Some(&[Some(view.clone())]), None);
		context.RSSetViewports(Some(&[D3D11_VIEWPORT { Width: wide, Height: tall, MaxDepth: 1.0, ..Default::default() }]));
		context.IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLESTRIP);
		context.VSSetShader(&shaders.vertex, None);
		context.PSSetShader(&shaders.pixel, None);
		context.PSSetSamplers(0, Some(&[Some(shaders.nearest.clone())]));

		let mut whole = None;
		self.device.CreateShaderResourceView(screen, None, Some(&mut whole))?;
		// Rows of the matrix that takes a corner of the desktop to the same corner in the texture.
		let turn = match look.rotation {
			DXGI_MODE_ROTATION_ROTATE90 => [0.0, 1.0, -1.0, 0.0],
			DXGI_MODE_ROTATION_ROTATE180 => [-1.0, 0.0, 0.0, -1.0],
			DXGI_MODE_ROTATION_ROTATE270 => [0.0, -1.0, 1.0, 0.0],
			_ => [1.0, 0.0, 0.0, 1.0],
		};
		context.OMSetBlendState(None, None, u32::MAX);
		self.quad(whole, Place { area: [-1.0, 1.0, 2.0, -2.0], turn, white: look.white, unused: [0.0; 3] })?;
		if cursor.shown && cursor.shape.is_some() {
			context.OMSetBlendState(&shaders.over, None, u32::MAX);
			let area = [cursor.at.0 as f32 / wide * 2.0 - 1.0, 1.0 - cursor.at.1 as f32 / tall * 2.0, cursor.size.0 as f32 / wide * 2.0, cursor.size.1 as f32 / tall * -2.0];
			self.quad(cursor.shape.clone(), Place { area, turn: [1.0, 0.0, 0.0, 1.0], white: 0.0, unused: [0.0; 3] })?;
		}
		context.ClearState();
		Ok(flat.clone())
	}

	unsafe fn quad(&self, picture: Option<ID3D11ShaderResourceView>, place: Place) -> Result<()> {
		let mut buffer = None;
		let desc = D3D11_BUFFER_DESC { ByteWidth: size_of::<Place>() as u32, Usage: D3D11_USAGE_IMMUTABLE, BindFlags: D3D11_BIND_CONSTANT_BUFFER.0 as u32, ..Default::default() };
		self.device.CreateBuffer(&desc, Some(&D3D11_SUBRESOURCE_DATA { pSysMem: &place as *const _ as _, ..Default::default() }), Some(&mut buffer))?;
		self.context.VSSetConstantBuffers(0, Some(&[buffer.clone()]));
		self.context.PSSetConstantBuffers(0, Some(&[buffer]));
		self.context.PSSetShaderResources(0, Some(&[picture]));
		self.context.Draw(4, 0);
		Ok(())
	}

	/// Scales the picture and turns its colours into the NV12 that encoders read, on the part of the card made for video.
	unsafe fn convert(&mut self, picture: &ID3D11Texture2D, input: (u32, u32), target: &Target) -> Result<()> {
		if self.converter.as_ref().is_none_or(|c| c.input != input) {
			self.converter = Some(self.converter(input)?);
		}
		let Converter { shapes, processor, .. } = self.converter.as_ref().unwrap();
		let (mut from, mut to) = (None, None);
		self.video.CreateVideoProcessorInputView(picture, shapes, &D3D11_VIDEO_PROCESSOR_INPUT_VIEW_DESC { ViewDimension: D3D11_VPIV_DIMENSION_TEXTURE2D, ..Default::default() }, Some(&mut from))?;
		let mut desc = D3D11_VIDEO_PROCESSOR_OUTPUT_VIEW_DESC { ViewDimension: D3D11_VPOV_DIMENSION_TEXTURE2D, ..Default::default() };
		if target.slice > 0 {
			desc.ViewDimension = D3D11_VPOV_DIMENSION_TEXTURE2DARRAY;
			desc.Anonymous.Texture2DArray = D3D11_TEX2D_ARRAY_VPOV { MipSlice: 0, FirstArraySlice: target.slice, ArraySize: 1 };
		}
		self.video.CreateVideoProcessorOutputView(&target.texture, shapes, &desc, Some(&mut to))?;
		let mut stream = D3D11_VIDEO_PROCESSOR_STREAM { Enable: true.into(), pInputSurface: ManuallyDrop::new(from), ..Default::default() };
		let drawn = self.painter.VideoProcessorBlt(processor, &to.unwrap(), 0, std::slice::from_ref(&stream));
		ManuallyDrop::drop(&mut stream.pInputSurface);
		drawn
	}

	unsafe fn converter(&self, input: (u32, u32)) -> Result<Converter> {
		let rate = DXGI_RATIONAL { Numerator: self.fps, Denominator: 1 };
		let shapes = self.video.CreateVideoProcessorEnumerator(&D3D11_VIDEO_PROCESSOR_CONTENT_DESC {
			InputFrameFormat: D3D11_VIDEO_FRAME_FORMAT_PROGRESSIVE, InputFrameRate: rate, InputWidth: input.0, InputHeight: input.1,
			OutputFrameRate: rate, OutputWidth: self.size.0, OutputHeight: self.size.1, Usage: D3D11_VIDEO_USAGE_OPTIMAL_SPEED,
		})?;
		let processor = self.video.CreateVideoProcessor(&shapes, 0)?;
		let painter = &self.painter;
		// Without this, a driver may add its own noise reduction and contrast.
		painter.VideoProcessorSetStreamAutoProcessingMode(&processor, 0, false);
		// Full range RGB in, limited range BT.709 out. The bits are those of D3D11_VIDEO_PROCESSOR_COLOR_SPACE.
		painter.VideoProcessorSetStreamColorSpace(&processor, 0, &D3D11_VIDEO_PROCESSOR_COLOR_SPACE { _bitfield: 2 << 4 });
		painter.VideoProcessorSetOutputColorSpace(&processor, &D3D11_VIDEO_PROCESSOR_COLOR_SPACE { _bitfield: 1 << 2 | 1 << 4 });
		let black = D3D11_VIDEO_COLOR { Anonymous: D3D11_VIDEO_COLOR_0 { YCbCr: D3D11_VIDEO_COLOR_YCbCrA { Y: 16.0 / 255.0, Cb: 0.5, Cr: 0.5, A: 1.0 } } };
		painter.VideoProcessorSetOutputBackgroundColor(&processor, true, &black);
		painter.VideoProcessorSetStreamDestRect(&processor, 0, true, Some(&inside(input, self.size)));
		Ok(Converter { input, shapes, processor })
	}
}

/// Where the picture goes when a game changed the resolution of the screen in the middle of a recording.
fn inside(picture: (u32, u32), frame: (u32, u32)) -> RECT {
	let scale = (frame.0 as f64 / picture.0 as f64).min(frame.1 as f64 / picture.1 as f64);
	let side = |length: u32, room: u32| {
		let taken = ((length as f64 * scale).round() as i32).min(room as i32);
		// One pixel off is the rounding of the size of the video, not another shape.
		if room as i32 - taken <= 2 { (0, room as i32) } else { let edge = (room as i32 - taken) / 2; (edge, edge + taken) }
	};
	let ((left, right), (top, bottom)) = (side(picture.0, frame.0), side(picture.1, frame.1));
	RECT { left, top, right, bottom }
}

#[cfg(test)]
mod tests {
	use super::*;

	fn sides(r: RECT) -> [i32; 4] {
		[r.left, r.top, r.right, r.bottom]
	}

	#[test]
	fn a_picture_of_another_shape_keeps_its_proportions() {
		assert_eq!(sides(inside((2560, 1440), (1920, 1080))), [0, 0, 1920, 1080]);
		assert_eq!(sides(inside((1366, 768), (1280, 720))), [0, 0, 1280, 720]);
		assert_eq!(sides(inside((1024, 768), (1920, 1080))), [240, 0, 1680, 1080]);
	}

	#[test]
	fn pointers_of_each_kind_become_bgra() {
		let shape = |kind: DXGI_OUTDUPL_POINTER_SHAPE_TYPE, width, height, pitch| DXGI_OUTDUPL_POINTER_SHAPE_INFO { Type: kind.0 as u32, Width: width, Height: height, Pitch: pitch, ..Default::default() };
		let mono = pointer(&[0b0011_0000, 0b0101_0000], &shape(DXGI_OUTDUPL_POINTER_SHAPE_TYPE_MONOCHROME, 4, 2, 1));
		assert_eq!(mono, ((4, 1), [[0, 0, 0, 255], [255; 4], [0; 4], [128, 128, 128, 255]].concat()));
		let masked = pointer(&[1, 2, 3, 0, 0, 0, 0, 255, 9, 9, 9, 255], &shape(DXGI_OUTDUPL_POINTER_SHAPE_TYPE_MASKED_COLOR, 3, 1, 12));
		assert_eq!(masked.1, [[1, 2, 3, 255], [0; 4], [128, 128, 128, 255]].concat());
	}

	/// Draws `pixels` the way a screen would and reads the result back. `None` without a graphics card, as on a build server.
	fn drawn(format: DXGI_FORMAT, pixels: &[u8], size: (u32, u32), look: Look) -> Option<Vec<[u8; 4]>> {
		unsafe {
			let (mut device, mut texture, mut read) = (None, None, None);
			D3D11CreateDevice(None, D3D_DRIVER_TYPE_HARDWARE, Default::default(), D3D11_CREATE_DEVICE_BGRA_SUPPORT | D3D11_CREATE_DEVICE_VIDEO_SUPPORT, None, D3D11_SDK_VERSION, Some(&mut device), None, None).ok()?;
			let device: ID3D11Device = device?;
			let mut canvas = Canvas::new(&device, look.size, 60).ok()?;
			let first = D3D11_SUBRESOURCE_DATA { pSysMem: pixels.as_ptr() as _, SysMemPitch: pixels.len() as u32 / size.1, SysMemSlicePitch: 0 };
			let desc = D3D11_TEXTURE2D_DESC { Format: format, ..described(size, D3D11_BIND_SHADER_RESOURCE.0) };
			device.CreateTexture2D(&desc, Some(&first), Some(&mut texture)).unwrap();
			let flat = canvas.flatten(&texture.unwrap(), &look, &Cursor::default()).unwrap();
			let desc = D3D11_TEXTURE2D_DESC { Usage: D3D11_USAGE_STAGING, CPUAccessFlags: D3D11_CPU_ACCESS_READ.0 as u32, ..described(look.size, 0) };
			device.CreateTexture2D(&desc, None, Some(&mut read)).unwrap();
			let (read, mut map) = (read.unwrap(), D3D11_MAPPED_SUBRESOURCE::default());
			canvas.context.CopyResource(&read, &flat);
			canvas.context.Map(&read, 0, D3D11_MAP_READ, 0, Some(&mut map)).unwrap();
			let at = |x: u32, y: u32| *((map.pData as *const u8).add((y * map.RowPitch + x * 4) as usize) as *const [u8; 4]);
			Some((0..look.size.1).flat_map(|y| (0..look.size.0).map(move |x| (x, y))).map(|(x, y)| at(x, y)).collect())
		}
	}

	#[test]
	fn a_turned_screen_is_drawn_upright() {
		let (blue, red) = ([255, 0, 0, 255], [0, 0, 255, 255]);
		for (rotation, size, expected) in [
			(DXGI_MODE_ROTATION_IDENTITY, (2, 1), [blue, red]),
			(DXGI_MODE_ROTATION_ROTATE90, (1, 2), [blue, red]),
			(DXGI_MODE_ROTATION_ROTATE180, (2, 1), [red, blue]),
			(DXGI_MODE_ROTATION_ROTATE270, (1, 2), [red, blue]),
		] {
			let Some(found) = drawn(DXGI_FORMAT_B8G8R8A8_UNORM, &[blue, red].concat(), (2, 1), Look { size, rotation, white: 0.0 }) else { return };
			assert_eq!(found, expected, "{rotation:?}");
		}
	}

	#[test]
	fn an_hdr_screen_keeps_its_greys_and_does_not_burn() {
		// scRGB halves: white of a window at 200 nits (2.5), half of it, and a highlight at 1000 nits.
		let pixels: Vec<u8> = [0x4100u16, 0x3D00, 0x4A40].iter().flat_map(|v| [*v, *v, *v, 0x3C00]).flat_map(u16::to_le_bytes).collect();
		let Some(found) = drawn(DXGI_FORMAT_R16G16B16A16_FLOAT, &pixels, (3, 1), Look { size: (3, 1), rotation: DXGI_MODE_ROTATION_IDENTITY, white: 200.0 }) else { return };
		let light: Vec<u8> = found.iter().map(|p| p[0]).collect();
		assert!((245..=252).contains(&light[0]) && light[1] == 188 && light[2] > light[0], "{light:?}");
	}
}
