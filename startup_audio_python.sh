#!/bin/bash

# Install as a systemd user service:
#   mkdir -p ~/.config/systemd/user
#   cat > ~/.config/systemd/user/soundbox.service <<'EOF'
#   [Unit]
#   Description=Soundbox audio controller
#
#   [Service]
#   Type=simple
#   ExecStart=/home/steve/soundbox/startup_audio_python.sh
#   Restart=on-failure
#
#   [Install]
#   WantedBy=default.target
#   EOF
#   systemctl --user daemon-reload
#   systemctl --user enable --now soundbox.service
#
# Service management:
#   systemctl --user status soundbox.service
#   systemctl --user restart soundbox.service
#   systemctl --user stop soundbox.service
#   systemctl --user disable --now soundbox.service
#   journalctl --user -u soundbox.service -f
#
# To start the user service at boot without logging in:
#   sudo loginctl enable-linger steve
#
# Allow the GPIO 15 + GPIO 18 10-second hold to power off the Pi:
#   sudo visudo -f /etc/sudoers.d/soundbox-poweroff
# Add this line, then save and exit:
#   steve ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff
# Replace "steve" and the paths above if the Pi uses a different username.

set -e

LOGFILE=/home/steve/startup.log
APP_DIR=/home/steve/soundbox
VENV=/home/steve/my-venv
POLL_INTERVAL=2
APP_PID=

exec >>"$LOGFILE" 2>&1

echo "==== Startup script running at $(date) ===="

bluetooth_connected() {
    bluetoothctl info | grep -q "Connected: yes"
}

stop_app() {
    if [[ -n "$APP_PID" ]] && kill -0 "$APP_PID" 2>/dev/null; then
        kill -TERM "$APP_PID" 2>/dev/null || true
        wait "$APP_PID" || true
    fi
    APP_PID=
}

cleanup() {
    stop_app
    exit 0
}

trap cleanup SIGINT SIGTERM

cd "$APP_DIR"
source "$VENV/bin/activate"

while true; do
    echo "Waiting for Bluetooth connection..."
    until bluetooth_connected; do
        sleep "$POLL_INTERVAL"
    done

    echo "Bluetooth connected; starting soundbox"
    sleep 5
    python3 soundbox.py &
    APP_PID=$!

    while kill -0 "$APP_PID" 2>/dev/null; do
        if ! bluetooth_connected; then
            echo "Bluetooth disconnected; stopping soundbox"
            stop_app
            break
        fi
        sleep "$POLL_INTERVAL"
    done

    if [[ -n "$APP_PID" ]]; then
        wait "$APP_PID" || true
        APP_PID=
        echo "Soundbox exited; retrying in ${POLL_INTERVAL}s"
        sleep "$POLL_INTERVAL"
    fi
done
