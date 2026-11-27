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
                 on_shutdown, num_pixels=60, shutdown_hold_seconds=10):
        self.on_channel = on_channel
        self.on_test = on_test
        self.on_kill = on_kill
        self.on_previous = on_previous
        self.on_next = on_next
        self.on_shutdown = on_shutdown

        self.chip = lgpio.gpiochip_open(0)
        self.last_time = {}
        self.last_state = {}
        self.callbacks = []
        self.running = True
        self._beat = threading.Event()
        self._state_lock = threading.Lock()
        self._test_mode = False
        self._test_release_pins = set()
        self._shutdown_hold_seconds = shutdown_hold_seconds
        self._shutdown_hold_started = None
        self._shutdown_requested = threading.Event()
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

        threading.Thread(
            target=self._monitor_shutdown_hold,
            name="shutdown-monitor",
            daemon=True,
        ).start()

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

        state = 1 if level == 0 else 0
        with self._state_lock:
            if now - self.last_time[pin] < DEBOUNCE_TIME:
                return
            if state == self.last_state[pin]:
                return

            self.last_time[pin] = now
            self.last_state[pin] = state

            if self.last_state[15] and self.last_state[18]:
                if self._shutdown_hold_started is None:
                    self._shutdown_hold_started = now
            else:
                self._shutdown_hold_started = None

        if pin == 15:
            if state == 1:
                self._test_mode = True
                print("Test mode: press a channel")
        elif pin == 18 and state == 1:
            self.on_kill()
        elif pin == 23 and state == 1:
            self.on_previous()
        elif pin == 24 and state == 1:
            self.on_next()
        elif pin in MAGNETIC_BUTTONS:
            channel_name = MAGNETIC_BUTTONS[pin]
            if state == 1 and self._test_mode:
                self._test_mode = False
                self._test_release_pins.add(pin)
                self.on_test(channel_name)
            elif pin in self._test_release_pins:
                self._test_release_pins.remove(pin)
            else:
                self.on_channel(channel_name, state)

    def _monitor_shutdown_hold(self):
        while self.running and not self._shutdown_requested.is_set():
            with self._state_lock:
                hold_started = self._shutdown_hold_started

            if (
                hold_started is not None
                and time.monotonic() - hold_started >= self._shutdown_hold_seconds
            ):
                self._shutdown_requested.set()
                print("Shutdown sequence triggered; powering off")
                self.on_shutdown()
                return

            self._shutdown_requested.wait(0.05)

    def _led_loop(self):
        last_flash_time = time.monotonic()
        flash_interval = 2.0
        red_on = True
        color = (191, 0, 0)

        while self.running:
            now = time.monotonic()

            if self._shutdown_requested.is_set():
                red_on = not red_on
                self.pixels.fill((255, 0, 0) if red_on else OFF)
                self.pixels.show()
                time.sleep(0.25)
                continue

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
