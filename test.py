import asyncio

from channel import load_channels
from conductor import conductor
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


def print_help():
    print("Commands:")
    print("  <channel> on|off       Enable or disable a channel (for example: 1 on)")
    print("  all on|off             Enable or disable all numbered channels")
    print("  genre <name>           Load a genre (for example: genre house)")
    print("  genre next|prev        Move to the next or previous genre")
    print("  genres                 List available genres")
    print("  status                 Show the current genre and enabled channels")
    print("  help                   Show this help")
    print("  quit                   Exit")


async def testing_loop(channels, get_genre, change_genre):
    while True:
        command = await asyncio.to_thread(input, "> ")
        parts = command.split()

        if not parts:
            continue

        command_name = parts[0].lower()

        if command_name in ("quit", "exit"):
            return

        if command_name == "help" and len(parts) == 1:
            print_help()
            continue

        if command_name == "genres" and len(parts) == 1:
            print("Genres:", ", ".join(GENRES))
            continue

        if command_name == "status" and len(parts) == 1:
            enabled = [
                name
                for name, channel in channels.items()
                if name != "title" and channel.enabled
            ]
            print(f"Genre: {get_genre()}")
            print("Enabled channels:", ", ".join(enabled) if enabled else "none")
            continue

        if command_name == "genre" and len(parts) == 2:
            selection = parts[1].lower()
            if selection == "next":
                index = (GENRES.index(get_genre()) + 1) % len(GENRES)
                change_genre(GENRES[index])
            elif selection in ("prev", "previous"):
                index = (GENRES.index(get_genre()) - 1) % len(GENRES)
                change_genre(GENRES[index])
            elif selection in GENRES:
                change_genre(selection)
            else:
                print(f"Unknown genre: {parts[1]}")
                print("Available genres:", ", ".join(GENRES))
            continue

        if (
            len(parts) == 2
            and command_name == "all"
            and parts[1].lower() in ("on", "off")
        ):
            enabled = parts[1].lower() == "on"
            for name, channel in channels.items():
                if name == "title":
                    continue
                channel.enabled = enabled
                if enabled:
                    channel.bars_remaining = 0
            continue

        if (
            len(parts) == 2
            and parts[1].lower() in ("on", "off")
            and command_name != "title"
        ):
            name, state = parts[0], parts[1].lower()
            channel = channels.get(name)
            if channel is None:
                print(f"Unknown channel: {name}")
                continue
            channel.enabled = state == "on"
            if channel.enabled:
                channel.bars_remaining = 0
            print(f"Channel {name}: {state}")
            continue

        print("Invalid command. Enter 'help' to see available commands.")


async def main():
    mixer = Mixer()
    current_genre = GENRES[0]
    channels = load_channels(current_genre, BPM, mixer.samplerate)
    mixer.start()

    def get_genre():
        return current_genre

    def change_genre(genre):
        nonlocal current_genre
        new_channels = load_channels(genre, BPM, mixer.samplerate)
        channels.clear()
        channels.update(new_channels)
        current_genre = genre
        title = channels.get("title")
        if title is not None:
            mixer.play(title.sample, key="title")
        print(f"Loaded genre: {genre}")

    title = channels.get("title")
    if title is not None:
        mixer.play(title.sample, key="title")

    conductor_task = asyncio.create_task(conductor(mixer, channels, BPM))
    try:
        print_help()
        print(f"Genre: {current_genre}")
        await testing_loop(channels, get_genre, change_genre)
    finally:
        conductor_task.cancel()
        mixer.close()


if __name__ == "__main__":
    asyncio.run(main())
