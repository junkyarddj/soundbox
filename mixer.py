import threading

import numpy as np
import sounddevice as sd

class _Voice:
    def __init__(self, audio: np.ndarray, key=None):
        self.audio = audio
        self.position = 0
        self.key = key

    def finished(self):
        return self.position >= len(self.audio)


class Mixer:

    def __init__(
        self,
        samplerate=44100,
        blocksize=256,
        gain=0.7,
    ):
        self.samplerate = samplerate
        self.blocksize = blocksize
        self.gain = gain

        self.voices = []
        self.lock = threading.Lock()

        self.stream = sd.OutputStream(
            samplerate=samplerate,
            channels=2,
            callback=self.callback,
            blocksize=blocksize,
        )

    def start(self):
        self.stream.start()

    def stop(self):
        self.stream.stop()

    def close(self):
        self.stop()
        self.stream.close()

    def play(self, audio: np.ndarray, key=None):

        if audio.ndim == 1:
            audio = np.column_stack([audio, audio])

        with self.lock:
            if key is not None:
                self.voices = [v for v in self.voices if v.key != key]
            self.voices.append(_Voice(audio, key))

    def clear(self):
        with self.lock:
            self.voices.clear()

    def callback(
        self,
        outdata,
        frames,
        time,
        status,
    ):
        mix = np.zeros(
            (frames, 2),
            dtype=np.float32,
        )

        with self.lock:

            dead = []

            for voice in self.voices:

                remaining = (
                    len(voice.audio)
                    - voice.position
                )

                count = min(
                    frames,
                    remaining,
                )

                mix[:count] += voice.audio[
                    voice.position:
                    voice.position + count
                ]

                voice.position += count

                if voice.finished():
                    dead.append(voice)

            for voice in dead:
                self.voices.remove(voice)

        mix *= self.gain
        np.clip(
            mix,
            -1.0,
            1.0,
            out=mix,
        )

        outdata[:] = mix
