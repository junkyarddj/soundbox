import random
import threading
import time

import lgpio

try:
    import board
    import neopixel
except ImportError:
    board = None
    neopixel = None


MAGNETIC_BUTTONS = {
    7: "1", 6: "2", 19: "3", 13: "4",
    20: "5", 12: "6", 16: "7", 8: "8",
    9: "9", 11: "10", 10: "11", 22: "12",
    26: "13", 21: "14", 27: "15", 25: "16",
}

BUTTONS = [15, 18, 23, 24]
DEBOUNCE_TIME = 0.05
OFF = (0, 0, 0)
WHITE = (255, 255, 255)


class Hardware:
    def __init__(self, on_channel, on_test, on_kill, on_previous, on_next,
                 num_pixels=60):
        self.on_channel = on_channel
        self.on_test = on_test
        self.on_kill = on_kill
        self.on_previous = on_previous
        self.on_next = on_next

        self.chip = lgpio.gpiochip_open(0)
        self.last_time = {}
        self.last_state = {}
        self.callbacks = []
        self.running = True
        self._beat = threading.Event()
        self.pixels = None

        for pin in MAGNETIC_BUTTONS:
            lgpio.gpio_claim_input(
                self.chip, pin, lgpio.SET_PULL_UP
            )
            self.last_time[pin] = 0
            self.last_state[pin] = 0

        for pin in BUTTONS:
            lgpio.gpio_claim_input(
                self.chip, pin, lgpio.SET_PULL_UP
            )
            self.last_time[pin] = 0
            self.last_state[pin] = 0

        for pin in set(MAGNETIC_BUTTONS) | set(BUTTONS):
            lgpio.gpio_claim_alert(
                self.chip, pin, lgpio.BOTH_EDGES, lgpio.SET_PULL_UP
            )
            callback = lgpio.callback(
                self.chip,
                pin,
                lgpio.BOTH_EDGES,
                self._button_event,
            )
            self.callbacks.append(callback)

        if board is not None and neopixel is not None:
            self.pixels = neopixel.NeoPixel(
                board.D2,
                num_pixels,
                brightness=1.0,
                auto_write=False,
                pixel_order=neopixel.GRB,
            )
            threading.Thread(
                target=self._led_loop,
                name="led-loop",
                daemon=True,
            ).start()

    def trigger_beat(self):
        self._beat.set()

    def _button_event(self, chip, pin, level, timestamp):
        del chip, timestamp
        now = time.monotonic()

        if now - self.last_time[pin] < DEBOUNCE_TIME:
            return

        state = 1 if level == 0 else 0
        if state == self.last_state[pin]:
            return

        self.last_time[pin] = now
        self.last_state[pin] = state

        if pin == 18 and state == 1:
            self.on_kill()
        elif pin == 23 and state == 1:
            self.on_previous()
        elif pin == 24 and state == 1:
            self.on_next()
        elif pin in MAGNETIC_BUTTONS:
            channel_name = MAGNETIC_BUTTONS[pin]
            if self.last_state.get(15, 0) == 1 and state == 1:
                self.on_test(channel_name)
            else:
                self.on_channel(channel_name, state)

    def _led_loop(self):
        last_flash_time = time.monotonic()
        flash_interval = 2.0
        red_on = True
        color = (191, 0, 0)

        while self.running:
            now = time.monotonic()

            if now - last_flash_time >= flash_interval:
                red_on = not red_on
                last_flash_time += flash_interval
                if red_on:
                    color = (
                        random.randint(0, 255),
                        random.randint(0, 255),
                        random.randint(0, 255),
                    )

            if self._beat.is_set():
                self._beat.clear()
                self.pixels.fill(WHITE)
                self.pixels.show()
                time.sleep(0.1)

            self.pixels.fill(color if red_on else OFF)
            self.pixels.show()
            time.sleep(0.01)

    def close(self):
        self.running = False
        if self.pixels is not None:
            self.pixels.fill(OFF)
            self.pixels.show()

        for callback in self.callbacks:
            callback.cancel()
        lgpio.gpiochip_close(self.chip)
