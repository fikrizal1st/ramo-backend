import socketio
import time

# Aktifkan auto reconnect
sio = socketio.Client(
    reconnection=True,
    reconnection_attempts=5,
    reconnection_delay=2
)

@sio.event
def connect():
    print("Connected to server")
    print("My SID:", sio.sid)

@sio.event
def disconnect():
    print("Disconnected from server")

@sio.on("log")
def on_log(data):
    print("SERVER:", data.get("msg"))

def main():
    # CONNECT DENGAN USER_ID (WAJIB untuk server terbaru)
    sio.connect(
        "http://localhost:8000",
        auth={"user_id": "user_1"}   # ganti sesuai user
    )

    # time.sleep(1)

    # # OPEN VIDEO
    # sio.emit("open_video", {
    #     "video_url": "https://www.tiktok.com/@hobbyunboxing07/video/7426170352402779397"
    # })

    time.sleep(5)

    # SCROLL COMMENT
    sio.emit("scroll_comment", {
        "target_comment_text": "saya ada om"
    })

    # time.sleep(5)

    # # REPLY COMMENT
    # sio.emit("reply_comment", {
    #     "target_comment_text": "saya ada om",
    #     "reply_text": "Balasan otomatis dari bot!"
    # })

    time.sleep(5)

    # CLOSE BROWSER (optional)
    # sio.emit("close_browser")

    time.sleep(2)

    sio.disconnect()

if __name__ == "__main__":
    main()
