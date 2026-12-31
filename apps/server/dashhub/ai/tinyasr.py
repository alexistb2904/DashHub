"""TinyASR by Telegram: its WebAssembly build, run on this PC. A model file holds a few languages and hears one at a time."""
import gzip
import json
import time
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "tinyasr"
HUB = "https://huggingface.co/TelegramMessenger/TinyASR/resolve/0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239/models"
# File, its languages ("ours:theirs" when TinyASR has a name of its own), size, SHA-256.
PACKS = (
    ("en-es-it-pt", "en es it pt", 32_201_841, "7f2dcfcf16abd076769291aff538afa48ae08697c1ec69b90c7b9896f28b2e20"),
    ("am", "am", 36_730_123, "51a75b6df8bdc1b1d220015c5a9849499dfe63b8e1c59b7e9d4fa5777f6bb827"),
    ("ar", "ar", 31_288_207, "5fe1ead077de58c3ad899b9ca8f25bf64797872ca8f8a380d41a8ed927e8cbb4"),
    ("be", "be", 36_771_925, "550c75a2e67f7d9a8f9a294a30d174ea3d4e6823035ce7905581f034c406f744"),
    ("bg-sr-hr-bs-sl-mk", "bg sr sr-Latn:sr_latn hr bs sl mk", 36_792_926, "633afa5ce0d5f8395bf340c40d74135e8c688e9039d7a29b2f3793ceb1fe55a9"),
    ("bn", "bn", 35_834_382, "acf676cdf33b97072f83224a5af7af105f1a4d86d7e448b6a4afc5d387cba791"),
    ("el", "el", 35_845_004, "d3f8672c1908d2bcc34c92ee33b32ea89deea0c0e94559b923d5b4a7f3cc2361"),
    ("en-km", "km", 30_127_841, "3c967ecf85208ef859f8610084df306b844f01a82f072aeda1413f960774d590"),
    ("en-ru-uk", "ru uk", 33_400_935, "5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53"),
    ("fa", "fa", 35_815_700, "aaec798b1752cac92070a21f76ade1eb5773d118990345006f92891978a81514"),
    ("fr-de", "fr de", 32_274_593, "bad824503ae2250abab9004e36e863746e540209e01200a2294314e185a6b226"),
    ("gu-bn-pa-si-or-as", "gu pa si or as", 38_290_793, "5199fb8981ed019731d7baa1b078043607814b9c10ee76f0ef741a4583d9c83d"),
    ("he", "he", 37_799_563, "dcda824d137c690816796803af6dfccaab82beb3a1d9387e446803b12aa2d365"),
    ("hi-mr-ur", "hi mr ur", 31_845_599, "5f537351717b1770462a9d5b5c073e02a8f861b7610afcf517f7b7127cff3840"),
    ("hu-fi-et", "hu fi et", 37_774_766, "1a9748a89206e1dd0d34111d36e9c26e6ce81118da9258287601adcaaebca353"),
    ("id-ms", "id ms", 31_307_751, "6182c427226c7ac59e92690fb86cde8414eba8ecb41af1d048bfb19d0e552756"),
    ("ja", "ja", 38_764_152, "a45ae9ceefd835f445129186d305162ee40a2c7603b2c8bd762e4a51cbb303d7"),
    ("ka-hy", "ka hy", 36_813_389, "28977ea8f4dae34968e1bc8f717dc8c34773fdbad97e5991c4fa369e22e5d73b"),
    ("kk-ky", "kk ky", 37_766_871, "8cebf29c2f128fbbeed46a93681f47303dc80d0418a723671ba56fe2c2da1f06"),
    ("ko", "ko", 37_771_646, "90628502ceb88b0d06f7d47a0d01f2a2c5be7ff5df940050c8a58837396a24f0"),
    ("ku", "ku:ku-Kurmanji ckb:ku-Sorani", 36_787_172, "9036cad19914bbdef6e57e75632c397bfea8a38fa2c247ac07098deb73e4b04a"),
    ("lt-lv", "lt lv", 36_807_639, "908d833e27a77289c20ff114b9567e45836d33eb7b79af037df649906b7d6991"),
    ("mn", "mn", 36_715_471, "4ad0c074a4996f2e7de27a96504b5967fb53dc218b1c701c7c7b34d87f50f295"),
    ("my", "my", 35_838_550, "d0deec7b8c745e5f66424c3b98e745d300b0c5f881372a040216dfcbdffda7ce"),
    ("nl-sv-no-da-is-af", "nl sv nb:no-Bokmål nn:no-Nynorsk da is af", 38_278_216, "f3953e13b986071c11fc333ae6d9ca973fc0a67e9364fb5203e4ac7082e8d234"),
    ("pl-cs-sk", "pl cs sk", 31_813_790, "571550b959e5214de3d8426db75cf108eda63bb532795200c32f0838fbb91849"),
    ("ro-sq", "ro sq", 36_809_390, "3ded1e7a2330cf38ebabbf1521d90f91ab6f3c32fbf01be009910fc190546d91"),
    ("ta-te-kn-ml", "ta te kn ml", 38_749_394, "650a602c38c3472f0edc7aed79419fa059dc1b8887dc2e49e2333503add04853"),
    ("tg", "tg", 36_742_404, "33eaf337b15c98673606e8865be06aa5847c329aed16fd623ac80cdf46592785"),
    ("th-lo", "th lo", 36_804_890, "eb8454822468b5d6b84846cd51ad92b1714278d435cefb818f8b43de68916e5c"),
    ("tk", "tk", 36_778_359, "17c8a03f92f6a80f3d20536fea81b685b8fe801f7b2226c767cf0f27fb27c967"),
    ("tr-az", "tr az", 31_313_514, "84120b4649fa4d0d44888ef149d03cac9e4cdfd895d3dd17739f07cc63c85f67"),
    ("tt-ba", "tt ba", 37_754_690, "ef115fb5378a2dfed47504c39383fb64a57561fdc417044e1732a2959b7feb7c"),
    ("uz", "uz:uz-Latn uz-Cyrl", 34_192_850, "525696fb30a35ca5adb5615faec55553f451b9c2aa5401b33fa15bec2ae833b6"),
    ("vi", "vi", 36_794_081, "3181dd5e2382c447fb09e204b90dd43f5cf93d44dab32ee20bb2b162cee139bb"),
    ("yue", "yue", 39_728_127, "8e7cce5aed5c546930259bb7f0eb5073b72194c2a403775b5b30e00c32fec29e"),
    ("zh", "zh:zh-Hans zh-Hant", 37_248_441, "5c381dab6ed388ac485c957835e3fe0d67edaebf00c98163b0666dabab478eea"),
)
CODES = {ours: theirs or ours for _, languages, _, _ in PACKS for ours, _, theirs in (code.partition(":") for code in languages.split())}
MODELS = {f"tinyasr-{code.partition(':')[0]}": {"name": "TinyASR", "language": code.partition(":")[0], "size": size, "sha256": sha256, "url": f"{HUB}/{pack}.tzf.gz"}
          for pack, languages, size, sha256 in PACKS for code in languages.split()}


class Model:
    def __init__(self, file, language):
        import wasmtime

        engine = wasmtime.Engine()
        self.store = wasmtime.Store(engine)
        linker = wasmtime.Linker(engine)
        linker.define_func("env", "now", wasmtime.FuncType([], [wasmtime.ValType.f64()]), time.monotonic)
        self.exports = linker.instantiate(self.store, wasmtime.Module.from_file(engine, str(ASSETS / "tinyasr-relaxed.wasm"))).exports(self.store)
        self.memory = self.exports["memory"]
        self.error, self.language = self._put(bytes(512)), self._put(CODES[language].encode() + b"\0")
        model, voice = self._put(gzip.decompress(Path(file).read_bytes())), self._put(gzip.decompress((ASSETS / "silero_vad.onnx.gz").read_bytes()))
        self.model = self._checked(self._call("load", *model, *voice, *self.error))
        self._call("dealloc", *model)
        self._call("dealloc", *voice)

    def _call(self, name, *args):
        return self.exports[f"tinyasr_{name}"](self.store, *args)

    def _put(self, data):
        at = self._call("alloc", len(data))
        self.memory.write(self.store, data, at)
        return at, len(data)

    def _text(self, at):
        out = b""
        while b"\0" not in out:
            out += self.memory.read(self.store, at + len(out), at + len(out) + 4096)
        return out.partition(b"\0")[0].decode()

    def _checked(self, pointer):
        if not pointer:
            raise RuntimeError(self._text(self.error[0]))
        return pointer

    def text(self, pcm):
        file = self._checked(self._call("file_new", self.model, self.language[0], 0, *self.error))
        audio, words = self._put(pcm), []
        self._call("file_push", file, audio[0], len(pcm) // 4)
        self._call("dealloc", *audio)
        self._call("file_finish", file)
        while piece := self._call("file_next", file):
            words += [word["text"] if word.get("join") else f" {word['text']}" for word in json.loads(self._text(piece))]
        self._call("file_free", file)
        return "".join(words).strip()

    def close(self):
        self.store.close()
