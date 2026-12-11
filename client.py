import asyncio
import json
from getpass import getpass

from prompt_toolkit import PromptSession
from prompt_toolkit.patch_stdout import patch_stdout
from websockets.asyncio.client import connect
from websockets.exceptions import (
    ConnectionClosedError,
    ConnectionClosedOK,
    InvalidHandshake,
)

SERVER_URL = "ws://127.0.0.1:8765"


def account_message(command, username):
    if not username:
        username = input("Username: ").strip()
    if not username or len(username.split()) != 1:
        print(f"Use {command} <username> and enter the password at the prompt.")
        return None

    if command == "/register":
        password = getpass("Create password (at least 8 characters): ")
        confirmation = getpass("Confirm password: ")
        if password != confirmation:
            print("Passwords do not match.")
            return None
    else:
        password = getpass("Password: ")

    credentials = {"username": username, "password": password}
    return command + " " + json.dumps(credentials)


async def sign_in(websocket):
    greeting = await websocket.recv()
    print("Server:", greeting)
    print("Use a test password only. This local connection is unencrypted.")
    print("Type /id <username> to look up a registered user's ID.")
    print("Type /quit to disconnect.")

    while True:
        try:
            message = await asyncio.to_thread(input, "You: ")
            command, _, argument = message.strip().partition(" ")
            if command in ("/register", "/login"):
                message = await asyncio.to_thread(
                    account_message, command, argument.strip()
                )
                if message is None:
                    continue
        except EOFError:
            print()
            return False

        if message.strip() == "/quit":
            return False

        await websocket.send(message)
        reply = await websocket.recv()
        print("Server:", reply)
        if command == "/login" and reply.startswith("Logged in as "):
            return True


async def send_messages(websocket):
    prompt = PromptSession()
    while True:
        try:
            message = (await prompt.prompt_async("You: ")).strip()
        except (EOFError, KeyboardInterrupt):
            return

        if message == "/quit":
            return
        if message:
            await websocket.send(message)


async def receive_messages(websocket):
    async for message in websocket:
        print(message)


async def group_chat(websocket):
    print("Group chat is open. Everyone logged in can read your messages.")
    # Show incoming messages above the line you're typing.
    with patch_stdout():
        sender = asyncio.create_task(send_messages(websocket))
        receiver = asyncio.create_task(receive_messages(websocket))

        # /quit ends the sender. A closed connection ends the receiver.
        done, pending = await asyncio.wait(
            [sender, receiver], return_when=asyncio.FIRST_COMPLETED
        )
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            await task


async def main():
    try:
        async with connect(SERVER_URL) as websocket:
            if await sign_in(websocket):
                await group_chat(websocket)
    except ConnectionClosedOK:
        print("The server closed the connection.")
    except ConnectionClosedError:
        raise SystemExit(
            "Lost connection to the server. Start the client again to reconnect."
        )
    except OSError as error:
        raise SystemExit(
            f"Could not reach {SERVER_URL}. Check that the server is running.\n{error}"
        )
    except InvalidHandshake as error:
        raise SystemExit(
            f"Could not open a WebSocket connection to {SERVER_URL}.\n{error}"
        )
    else:
        print("Disconnected.")


if __name__ == "__main__":
    asyncio.run(main())
