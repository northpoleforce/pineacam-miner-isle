#!/usr/bin/env python3
"""Minimal localhost-only HTTP/HTTPS CONNECT proxy for USB-tethered PineaCAM verification."""
import asyncio
import sys

LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 18080

async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass

async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    try:
        header = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10)
    except Exception:
        writer.close()
        return
    first_line = header.split(b"\r\n", 1)[0].decode("latin1", errors="ignore")
    parts = first_line.split()
    if len(parts) < 2:
        writer.close()
        return
    method, target = parts[0], parts[1]
    if method.upper() == "CONNECT":
        host, _, port_s = target.rpartition(":")
        port = int(port_s) if port_s.isdigit() else 443
        try:
            r_reader, r_writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=10)
        except Exception as e:
            writer.write(f"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n".encode())
            await writer.drain()
            writer.close()
            return
        writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await writer.drain()
        await asyncio.gather(pipe(reader, r_writer), pipe(r_reader, writer))
    else:
        writer.write(b"HTTP/1.1 405 Method Not Allowed\r\nContent-Length: 0\r\n\r\n")
        await writer.drain()
        writer.close()

async def main():
    server = await asyncio.start_server(handle_client, LISTEN_HOST, LISTEN_PORT)
    print(f"PROXY_READY {LISTEN_HOST}:{LISTEN_PORT}", flush=True)
    async with server:
        await server.serve_forever()

if __name__ == "__main__":
    asyncio.run(main())
