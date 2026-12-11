import asyncio
import json
from datetime import datetime

from websockets.asyncio.server import serve
from websockets.exceptions import (
    ConnectionClosed,
    ConnectionClosedError,
    ConnectionClosedOK,
)

from accounts import login_user, register_user, user_id_reply

# Each logged-in connection is a key. Its username is the value.
connected_users = {}


def account_reply(command, argument):
    # Return (reply, username). Only a successful login includes a username.
    try:
        # json.loads() turns the client's JSON text into a Python dictionary.
        credentials = json.loads(argument)
        username = credentials["username"]
        password = credentials["password"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return "Invalid account request. Use /register or /login.", None

    if not isinstance(username, str) or not isinstance(password, str):
        return "Username and password must be text.", None

    try:
        if command == "/register":
            user_id = register_user(username, password)
            reply = (
                f"Registration successful. User ID: {user_id}. Use /login to sign in."
            )
            return reply, None

        user_id = login_user(username, password)
        if user_id is None:
            return "Incorrect username or password.", None
        username = username.strip().lower()
        return f"Logged in as {username}. User ID: {user_id}", username
    except (OSError, json.JSONDecodeError, UnicodeError, RecursionError):
        return "The server couldn't read or save this account.", None
    except ValueError as error:
        return str(error), None


async def broadcast_message(sender, message):
    username = connected_users[sender]

    # Read the server's local time once so everyone sees the same timestamp.
    sent_at = datetime.now()
    # strftime() formats the date and time as text, like "11 Dec 2026 | 10:30 AM".
    timestamp = sent_at.strftime("%d %b %Y | %I:%M %p")
    chat_message = f"[{timestamp}] {username}: {message}"

    # list() copies the connections because someone might leave during the loop.
    for client in list(connected_users):
        if client is not sender:
            try:
                await client.send(chat_message)
            except ConnectionClosed:
                # This client left. Keep sending to the others.
                pass


async def handle_message(websocket, message):
    # Never print the incoming message. It may contain a password.
    message = message.strip()
    # partition() splits "/id farham" into "/id", a space, and "farham".
    # The underscore means we don't need the space.
    command, _, argument = message.partition(" ")

    if command in ("/register", "/login"):
        if websocket in connected_users:
            await websocket.send("Already logged in. Use /quit to disconnect first.")
        else:
            # to_thread() lets other clients chat while we check the account.
            reply, username = await asyncio.to_thread(account_reply, command, argument)
            if username is not None:
                connected_users[websocket] = username
                print(f"[{websocket.id}] {reply}")
            await websocket.send(reply)

    elif command == "/id":
        # Only the person who asked gets the ID.
        reply = await asyncio.to_thread(user_id_reply, argument)
        await websocket.send(reply)

    elif command.startswith("/"):
        await websocket.send("Unknown command. Use /register, /login, /id or /quit.")

    elif websocket not in connected_users:
        await websocket.send("Please log in with /login before sending messages.")

    elif not message or not message.isprintable():
        await websocket.send("Send one non-empty line of text.")

    elif len(message) > 2000:
        # Only the sender gets this warning. The message stays out of the group.
        await websocket.send("Message cannot exceed 2000 characters.")

    else:
        # A normal chat message goes to everyone else in the room.
        await broadcast_message(websocket, message)


async def handle_client(websocket):
    connection_id = websocket.id
    print(f"Connected: {connection_id}")

    try:
        await websocket.send(
            f"Welcome to CipherChat! Connection ID: {connection_id}\n"
            "Type /register to create an account or /login to sign in."
        )

        # Wait for the next message from this connection, one at a time.
        async for message in websocket:
            if isinstance(message, str):
                await handle_message(websocket, message)
            else:
                await websocket.send("Please send text messages only.")
    except ConnectionClosedError:
        print(f"Connection lost: {connection_id}")
        return
    except ConnectionClosedOK:
        # A client can close cleanly while we are sending a reply.
        pass
    finally:
        # pop() removes this connection even if it disconnected unexpectedly.
        connected_users.pop(websocket, None)

    print(f"Disconnected: {connection_id}")


async def main():
    # serve() starts a new handle_client() for every connection.
    server = await serve(handle_client, "127.0.0.1", 8765)
    print("Server listening on ws://127.0.0.1:8765")
    await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
