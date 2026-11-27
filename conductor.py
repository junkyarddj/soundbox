import asyncio
import time

BEATS_PER_BAR = 4

async def conductor(mixer, channels, bpm, on_beat=None):

    beat_duration = 60 / bpm
    next_beat = time.monotonic()
    beat = 0

    while True:
        if on_beat is not None:
            on_beat()

        for channelName in (c for c in channels if channels[c].beat):
            channel = channels[channelName]
            if not channel.enabled:
                continue
            mixer.play(channel.sample)
            if channel.double:
                asyncio.get_running_loop().call_later(
                    beat_duration / 2,
                    _play_if_enabled,
                    mixer,
                    channels,
                    channelName,
                )


        if beat % BEATS_PER_BAR == 0:
            for channelName in (c for c in channels if not channels[c].beat):
                channel = channels[channelName]
                if not channel.enabled:
                    continue

                if channel.bars_remaining == 0:
                    mixer.play(channel.sample, key=channelName)
                    channel.bars_remaining = channel.num_bars

                channel.bars_remaining -= 1

        next_beat += beat_duration
        delay = next_beat - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)
        else:
            next_beat = time.monotonic() + beat_duration
            await asyncio.sleep(beat_duration)

        beat += 1


def _play_if_enabled(mixer, channels, channel_name):
    channel = channels.get(channel_name)
    if channel is not None and channel.enabled:
        mixer.play(channel.sample)
