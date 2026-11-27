import asyncio
import signal
import subprocess

import numpy as np

from channel import load_channels
from conductor import conductor
from hardware import Hardware
from mixer import Mixer


BPM = 125
GENRES = (
    "house",
    "techhouse",
    "slaphouse",
    "hiphop",
    "punk",
    "pop",
    "dnb",
    "ambient",
)


async def main():
    mixer = Mixer()
    channels = load_channels(GENRES[0], BPM, mixer.samplerate)
    mixer.start()

    genre_index = 0

    def play_title():
        title = channels.get("title")
        if title is not None:
            mixer.play(title.sample, key="title")

    def replace_channels(index):
        nonlocal genre_index
        genre_index = index % len(GENRES)
        new_channels = load_channels(
            GENRES[genre_index],
            BPM,
            mixer.samplerate,
        )
        channels.clear()
        channels.update(new_channels)
        play_title()
        print(f"Loaded genre: {GENRES[genre_index]}")

    def set_channel(name, enabled):
        channel = channels.get(name)
        if channel is None:
            return
        channel.enabled = bool(enabled)
        if channel.enabled:
            channel.bars_remaining = 0
        print(f"Channel {name}: {'on' if enabled else 'off'}")

    def kill_all():
        for channel in channels.values():
            channel.enabled = False
            channel.bars_remaining = 0
        mixer.clear()
        print("All channels stopped")

    def test_channel(name):
        try:
            midi_note = 50 + int(name)
        except ValueError:
            return

        duration = 0.2
        frames = int(mixer.samplerate * duration)
        time = np.arange(frames, dtype=np.float32) / mixer.samplerate
        frequency = 440 * 2 ** ((midi_note - 69) / 12)
        envelope = np.exp(-time * 18)
        beep = 0.5 * np.sin(2 * np.pi * frequency * time) * envelope
        mixer.play(beep.astype(np.float32), key="test")
        print(f"Test beep for channel {name}")

    def shutdown_device():
        subprocess.run(
            ["sudo", "-n", "/usr/bin/systemctl", "poweroff"],
            check=True,
        )

    hardware = Hardware(
        on_channel=set_channel,
        on_test=test_channel,
        on_kill=kill_all,
        on_previous=lambda: replace_channels(genre_index - 1),
        on_next=lambda: replace_channels(genre_index + 1),
        on_shutdown=shutdown_device,
    )
    play_title()

    stop_requested = asyncio.Future()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_requested.set_result, None)

    conductor_task = asyncio.create_task(
        conductor(
            mixer,
            channels,
            BPM,
            on_beat=hardware.trigger_beat,
        )
    )

    try:
        await stop_requested
    finally:
        conductor_task.cancel()
        hardware.close()
        mixer.close()


if __name__ == "__main__":
    asyncio.run(main())
