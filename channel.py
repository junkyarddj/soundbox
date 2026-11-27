import numpy as np
import importlib.util
import soundfile as sf

from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

@dataclass
class Channel:
    sample: np.ndarray = None
    samplerate: int = None

    enabled: bool = False
    num_bars: int = 1
    bars_remaining: int = 0

    beat: bool = False
    double: bool = False

def load_channels(channelname, bpm, samplerate=44100):

    kit_dir = BASE_DIR / "samples" / channelname
    config_path = kit_dir / "config.py"
    if not config_path.is_file():
        raise FileNotFoundError(config_path)

    spec = importlib.util.spec_from_file_location(
        f"channel_config_{channelname}",
        config_path,
    )
    if spec is None or spec.loader is None:
        raise FileNotFoundError(config_path)

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    channels = {}

    for cfg in module.CHANNELS:
        channel = Channel()
        channel.num_bars = cfg.get("num_bars", 1)
        channel.double = cfg.get("double", False)
        channel.beat = cfg.get("beat", False)
        channels[cfg["name"]] = channel

        amp = cfg.get("amp", 1)

        if "builtin" in cfg:
            sample = _builtin_sample(cfg["builtin"], samplerate)
            file_sr = samplerate
        else:
            sample_path = Path(cfg["path"])
            candidates = (
                [sample_path]
                if sample_path.is_absolute()
                else [
                    BASE_DIR / "samples" / sample_path,
                    kit_dir / sample_path,
                ]
            )
            sample_path = next(
                (path for path in candidates if path.is_file()),
                None,
            )
            if sample_path is None:
                raise FileNotFoundError(
                    f"Sample {cfg['path']!r} for channel "
                    f"{cfg['name']!r} in genre {channelname!r} was not found"
                )
            sample, file_sr = _load_sample(sample_path)

        channel.samplerate = samplerate
        if channel.beat or channel.num_bars <= 1:
            channel.sample = resample_audio(sample, file_sr, samplerate) * amp
        else:
            channel.sample = stretch_to_bars(
                sample * amp,
                file_sr,
                bpm,
                channel.num_bars,
                samplerate,
            )

    return channels


def _load_sample(path):

    audio, sr = sf.read(
        path,
        dtype="float32",
        always_2d=True,
    )

    return audio, sr


def _builtin_sample(name, samplerate):
    settings = {
        "bd_fat": (110, 42, 0.4, 7),
        "bd_boom": (78, 30, 0.7, 4),
        "bd_chip": (180, 55, 0.2, 15),
    }
    if name not in settings:
        raise ValueError(f"Unsupported built-in sound: {name}")

    start_frequency, end_frequency, duration, decay = settings[name]
    time = np.arange(int(samplerate * duration), dtype=np.float32) / samplerate
    frequency = end_frequency + (
        start_frequency - end_frequency
    ) * np.exp(-time * 18)
    phase = 2 * np.pi * np.cumsum(frequency) / samplerate
    audio = np.sin(phase) * np.exp(-time * decay)
    if name == "bd_chip":
        audio += 0.25 * np.sin(2 * np.pi * 1800 * time) * np.exp(-time * 45)
    return audio.astype(np.float32).reshape(-1, 1)


def stretch_to_bars(audio, samplerate, bpm, bars, target_samplerate):
    target_seconds = (bars * 4 * 60 / bpm)

    return stretch_to_duration(audio, samplerate, target_seconds, target_samplerate)


def stretch_to_duration(audio, samplerate, target_seconds, target_samplerate):

    new_length = int(target_seconds * target_samplerate)
    positions = np.linspace(0, len(audio) - 1, new_length)

    channels = []

    for ch in range(audio.shape[1]):
        stretched = np.interp(positions, np.arange(len(audio)), audio[:, ch])
        channels.append(stretched)

    return np.column_stack(channels).astype(np.float32)


def resample_audio(audio, samplerate, target_samplerate):
    if samplerate == target_samplerate:
        return audio.astype(np.float32, copy=False)

    new_length = round(len(audio) * target_samplerate / samplerate)
    positions = np.linspace(0, len(audio) - 1, new_length)
    source_positions = np.arange(len(audio))
    channels = [
        np.interp(positions, source_positions, audio[:, channel])
        for channel in range(audio.shape[1])
    ]
    return np.column_stack(channels).astype(np.float32)
