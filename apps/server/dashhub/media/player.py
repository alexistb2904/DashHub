"""Plays a sound file on this PC. `play` returns (stop, done), where done resolves to False when the file can't be played."""
import asyncio
import contextlib
import sys

if sys.platform == "win32":
    RENDER = "\\\\?\\SWD#MMDEVAPI#{}#{{e6327cad-dcec-4949-ae8a-991e976a79d2}}"

    async def play(path, device, volume, loop=False):
        from winsdk.windows.devices.enumeration import DeviceInformation
        from winsdk.windows.media.core import MediaSource
        from winsdk.windows.media.playback import MediaPlayer
        from winsdk.windows.storage import StorageFile

        running, player = asyncio.get_running_loop(), MediaPlayer()
        done = running.create_future()

        def finish(ok):
            return lambda *_: running.call_soon_threadsafe(lambda: done.done() or done.set_result(ok))

        if device:
            player.audio_device = await DeviceInformation.create_from_id_async(RENDER.format(device))
        player.volume = volume
        player.is_looping_enabled = loop
        player.add_media_ended(finish(True))
        player.add_media_failed(finish(False))
        player.source = MediaSource.create_from_storage_file(await StorageFile.get_file_from_path_async(str(path)))
        player.play()
        return lambda: (player.close(), finish(True)()), done

elif sys.platform.startswith("linux"):
    import wave
    from subprocess import DEVNULL, PIPE

    from dashhub.platform.xdg import clean_env

    async def play(path, device, volume, loop=False):
        args = [f"--device={device}"] if device else []
        # shortcut: only a 16-bit WAV loops here, since paplay has no loop of its own; decode first if another format must.
        if loop:
            with wave.open(str(path)) as w:
                args += ["--raw", "--format=s16le", f"--rate={w.getframerate()}", f"--channels={w.getnchannels()}"]
                frames = w.readframes(w.getnframes())
        else:
            args.append(str(path))
        proc = await asyncio.create_subprocess_exec("paplay", f"--volume={round(volume * 65536)}", *args,
                                                    env=clean_env(), stdin=PIPE if loop else DEVNULL, stdout=DEVNULL, stderr=DEVNULL)

        async def wait():
            with contextlib.suppress(ConnectionError):
                while loop and proc.returncode is None:
                    proc.stdin.write(frames)
                    await proc.stdin.drain()
            return await proc.wait() == 0

        return lambda: proc.returncode is None and proc.kill(), asyncio.ensure_future(wait())

elif sys.platform == "darwin":
    from dashhub.platform.macos.player import play_file as play

else:
    raise ImportError("Playing a sound needs Windows, macOS or Linux")
