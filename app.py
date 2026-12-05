import os
import tempfile
from urllib.parse import urlparse

from flask import Flask, request, jsonify, send_file
import yt_dlp

app = Flask(__name__)

API_KEY = os.environ.get("API_KEY", "")


def check_access():
    if API_KEY and request.headers.get("X-API-Key") != API_KEY:
        return False
    return True


def valid_url(url):
    try:
        host = urlparse(url).netloc.lower().split(":")[0]
        return (
            host == "youtube.com"
            or host.endswith(".youtube.com")
            or host == "youtu.be"
            or host == "instagram.com"
            or host.endswith(".instagram.com")
        )
    except Exception:
        return False


@app.route("/")
def home():
    return "Media Bot API is running"


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/info")
def info():
    if not check_access():
        return jsonify({"error": "Unauthorized"}), 401

    url = request.args.get("url", "").strip()

    if not valid_url(url):
        return jsonify({"error": "Invalid YouTube or Instagram URL"}), 400

    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
    }

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            data = ydl.extract_info(url, download=False)

        formats = []
        seen = set()

        for item in data.get("formats", []):
            if not item.get("format_id"):
                continue

            if item.get("vcodec") == "none":
                continue

            height = item.get("height")
            if not height:
                continue

            format_id = item["format_id"]

            if item.get("acodec") == "none":
                selector = format_id + "+bestaudio/best"
            else:
                selector = format_id

            key = (height, selector)
            if key in seen:
                continue
            seen.add(key)

            formats.append({
                "format_id": selector,
                "height": height,
                "label": str(height) + "p",
                "ext": item.get("ext", "mp4"),
                "filesize": item.get("filesize") or item.get("filesize_approx"),
            })

        formats.sort(key=lambda x: x["height"], reverse=True)

        return jsonify({
            "title": data.get("title", "Video"),
            "formats": formats
        })

    except Exception as error:
        return jsonify({"error": str(error)}), 400


@app.route("/download")
def download():
    if not check_access():
        return jsonify({"error": "Unauthorized"}), 401

    url = request.args.get("url", "").strip()
    format_id = request.args.get("format_id", "").strip()

    if not valid_url(url) or not format_id:
        return jsonify({"error": "Missing or invalid parameters"}), 400

    temp_dir = tempfile.mkdtemp()
    output_template = os.path.join(temp_dir, "video.%(ext)s")

    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "format": format_id,
        "outtmpl": output_template,
        "merge_output_format": "mp4",
    }

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])

        files = os.listdir(temp_dir)
        if not files:
            raise Exception("Video file was not created")

        file_path = os.path.join(temp_dir, files[0])

        response = send_file(
            file_path,
            as_attachment=True,
            download_name="video.mp4"
        )

        response.call_on_close(
            lambda: __import__("shutil").rmtree(temp_dir, ignore_errors=True)
        )

        return response

    except Exception as error:
        __import__("shutil").rmtree(temp_dir, ignore_errors=True)
        return jsonify({"error": str(error)}), 400


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
