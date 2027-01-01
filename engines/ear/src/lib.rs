use std::cell::RefCell;
use std::f32::consts::PI;

const WINDOW: usize = 400;
const HOP: usize = 160;
const FFT: usize = 512;
const FRAMES: usize = 96;
const BANDS: usize = 64;
/// 0.975 s of sound at 16 kHz, what the model hears at once.
const SAMPLES: usize = (FRAMES - 1) * HOP + WINDOW;
const RATE: f32 = 16_000.0;
const LOWEST: f32 = 125.0;
const HIGHEST: f32 = 7_500.0;
/// The stride of the depthwise part of each block, and how many channels come out of it.
const BLOCKS: [(usize, usize); 13] =
	[(1, 64), (2, 128), (1, 128), (2, 256), (1, 256), (2, 512), (1, 512), (1, 512), (1, 512), (1, 512), (1, 512), (2, 1024), (1, 1024)];

struct Layer {
	kernel: Vec<f32>,
	bias: Vec<f32>,
}

struct Model {
	first: Layer,
	blocks: Vec<(Layer, Layer)>,
	last: Layer,
	mel: Vec<[f32; BANDS]>,
	hann: Vec<f32>,
	scores: Vec<f32>,
}

struct Reader<'a>(&'a [u8]);

impl Reader<'_> {
	fn floats(&mut self, count: usize) -> Option<Vec<f32>> {
		let (head, rest) = self.0.split_at_checked(count * 4)?;
		self.0 = rest;
		Some(head.chunks_exact(4).map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]])).collect())
	}

	/// A kernel of 8 bit integers, with a scale and a bias for each channel that comes out.
	fn layer(&mut self, rows: usize, out: usize) -> Option<Layer> {
		let (scale, bias) = (self.floats(out)?, self.floats(out)?);
		let (head, rest) = self.0.split_at_checked(rows * out)?;
		self.0 = rest;
		Some(Layer { kernel: head.iter().enumerate().map(|(i, b)| *b as i8 as f32 * scale[i % out]).collect(), bias })
	}
}

fn mel(hertz: f32) -> f32 {
	1127.0 * (1.0 + hertz / 700.0).ln()
}

impl Model {
	fn read(data: &[u8]) -> Option<Model> {
		let mut from = Reader(data);
		let first = from.layer(9, 32)?;
		let (mut wide, mut blocks) = (32, vec![]);
		for (_, out) in BLOCKS {
			blocks.push((from.layer(9, wide)?, from.layer(wide, out)?));
			wide = out;
		}
		let kinds = from.0.len() / (wide + 8);
		let last = from.layer(wide, kinds)?;
		let step = (mel(HIGHEST) - mel(LOWEST)) / (BANDS + 1) as f32;
		let bins = (0..=FFT / 2).map(|bin| {
			let at = (mel(bin as f32 * RATE / FFT as f32) - mel(LOWEST)) / step;
			std::array::from_fn(|band| if bin == 0 { 0.0 } else { (at - band as f32).min(band as f32 + 2.0 - at).max(0.0) })
		});
		let hann = (0..WINDOW).map(|i| 0.5 - 0.5 * (2.0 * PI * i as f32 / WINDOW as f32).cos()).collect();
		Some(Model { first, blocks, last, mel: bins.collect(), hann, scores: vec![0.0; kinds] })
	}

	fn picture(&self, sound: &[i16]) -> Vec<f32> {
		let mut out = Vec::with_capacity(FRAMES * BANDS);
		for frame in 0..FRAMES {
			let mut wave = [(0.0f32, 0.0f32); FFT];
			for (i, hann) in self.hann.iter().enumerate() {
				wave[i].0 = sound[frame * HOP + i] as f32 / 32_768.0 * hann;
			}
			fourier(&mut wave);
			let mut bands = [0.0f32; BANDS];
			for ((re, im), weights) in wave.iter().zip(&self.mel) {
				let size = (re * re + im * im).sqrt();
				bands.iter_mut().zip(weights).for_each(|(band, w)| *band += size * w);
			}
			out.extend(bands.map(|band| (band + 0.001).ln()));
		}
		out
	}

	fn hear(&mut self, sound: &[i16]) {
		let mut shape = (FRAMES, BANDS);
		let mut data = filtered(&self.picture(sound), &mut shape, 1, 2, &self.first);
		for ((depth, point), (stride, _)) in self.blocks.iter().zip(BLOCKS) {
			let wide = depth.bias.len();
			data = filtered(&data, &mut shape, wide, stride, depth);
			data = mixed(&data, wide, point);
			data.iter_mut().for_each(|v| *v = v.max(0.0));
		}
		let wide = data.len() / (shape.0 * shape.1);
		let mut mean = vec![0.0f32; wide];
		data.chunks_exact(wide).for_each(|cell| mean.iter_mut().zip(cell).for_each(|(m, v)| *m += v));
		mean.iter_mut().for_each(|m| *m /= (shape.0 * shape.1) as f32);
		self.scores = mixed(&mean, wide, &self.last).into_iter().map(|v| 1.0 / (1.0 + (-v).exp())).collect();
	}
}

/// A 3 by 3 filter: one for each channel, or several from a single channel.
fn filtered(data: &[f32], shape: &mut (usize, usize), wide: usize, stride: usize, layer: &Layer) -> Vec<f32> {
	let (out, (tall, long)) = (layer.bias.len(), *shape);
	let before = if stride == 2 { 0 } else { 1 };
	*shape = (tall / stride, long / stride);
	let mut made = Vec::with_capacity(shape.0 * shape.1 * out);
	for y in 0..shape.0 {
		for x in 0..shape.1 {
			let start = made.len();
			made.extend_from_slice(&layer.bias);
			let cell = &mut made[start..];
			for tap in 0..9 {
				let (row, column) = ((y * stride + tap / 3).wrapping_sub(before), (x * stride + tap % 3).wrapping_sub(before));
				if row >= tall || column >= long {
					continue;
				}
				let from = &data[(row * long + column) * wide..][..wide];
				let kernel = &layer.kernel[tap * out..][..out];
				if wide == 1 {
					cell.iter_mut().zip(kernel).for_each(|(c, k)| *c += from[0] * k);
				} else {
					cell.iter_mut().zip(kernel).zip(from).for_each(|((c, k), v)| *c += v * k);
				}
			}
			cell.iter_mut().for_each(|v| *v = v.max(0.0));
		}
	}
	made
}

fn mixed(data: &[f32], wide: usize, layer: &Layer) -> Vec<f32> {
	let out = layer.bias.len();
	let mut made = Vec::with_capacity(data.len() / wide * out);
	for from in data.chunks_exact(wide) {
		let start = made.len();
		made.extend_from_slice(&layer.bias);
		let cell = &mut made[start..];
		for (four, rows) in from.chunks_exact(4).zip(layer.kernel.chunks_exact(out * 4)) {
			if four.iter().all(|v| *v == 0.0) {
				continue;
			}
			let (a, rest) = rows.split_at(out);
			let (b, rest) = rest.split_at(out);
			let (c, d) = rest.split_at(out);
			for ((((cell, a), b), c), d) in cell.iter_mut().zip(a).zip(b).zip(c).zip(d) {
				*cell += four[0] * a + four[1] * b + four[2] * c + four[3] * d;
			}
		}
	}
	made
}

fn fourier(wave: &mut [(f32, f32); FFT]) {
	for i in 0..FFT {
		let j = i.reverse_bits() >> (usize::BITS - FFT.trailing_zeros());
		if i < j {
			wave.swap(i, j);
		}
	}
	let mut size = 2;
	while size <= FFT {
		for k in 0..size / 2 {
			let (sin, cos) = (-2.0 * PI * k as f32 / size as f32).sin_cos();
			for start in (k..FFT).step_by(size) {
				let ((a, b), (c, d)) = (wave[start], wave[start + size / 2]);
				let (re, im) = (c * cos - d * sin, c * sin + d * cos);
				wave[start] = (a + re, b + im);
				wave[start + size / 2] = (a - re, b - im);
			}
		}
		size *= 2;
	}
}

thread_local! {
	static MODEL: RefCell<Option<Model>> = const { RefCell::new(None) };
	static ROOM: RefCell<Vec<u8>> = const { RefCell::new(Vec::new()) };
}

/// Where to write the next model or sound.
#[no_mangle]
pub extern "C" fn room(size: usize) -> *mut u8 {
	ROOM.with_borrow_mut(|room| {
		*room = vec![0; size];
		room.as_mut_ptr()
	})
}

/// Reads the model written in the room, and says how many kinds of sound it knows: 0 when it is not one.
#[no_mangle]
pub extern "C" fn load() -> usize {
	let model = ROOM.with_borrow_mut(|room| Model::read(&std::mem::take(room)));
	let kinds = model.as_ref().map_or(0, |m| m.scores.len());
	MODEL.set(model);
	kinds
}

/// Hears the 16 bit samples written in the room, and gives a score from 0 to 1 for each kind.
#[no_mangle]
pub extern "C" fn hear() -> *const f32 {
	let sound: Vec<i16> = ROOM.with_borrow(|room| room.chunks_exact(2).map(|b| i16::from_le_bytes([b[0], b[1]])).collect());
	MODEL.with_borrow_mut(|model| match model {
		Some(model) if sound.len() == SAMPLES => {
			model.hear(&sound);
			model.scores.as_ptr()
		}
		_ => std::ptr::null(),
	})
}
