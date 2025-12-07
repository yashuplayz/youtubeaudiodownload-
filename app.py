from flask import Flask, render_template, request, send_file, after_this_request, jsonify
import yt_dlp
import os
import secrets
import threading
import time

app = Flask(__name__)
app.secret_key = secrets.token_hex(16)

DOWNLOAD_FOLDER = os.path.join(os.getcwd(), 'downloads')
if not os.path.exists(DOWNLOAD_FOLDER):
    os.makedirs(DOWNLOAD_FOLDER)

# Cleanup function to remove old files
def cleanup_files():
    while True:
        now = time.time()
        for filename in os.listdir(DOWNLOAD_FOLDER):
            file_path = os.path.join(DOWNLOAD_FOLDER, filename)
            if os.path.getmtime(file_path) < now - 300: # Remove files older than 5 mins
                try:
                    os.remove(file_path)
                except Exception as e:
                    print(f"Error removing {file_path}: {e}")
        time.sleep(60)

# Start cleanup thread
threading.Thread(target=cleanup_files, daemon=True).start()

@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Internal Server Error'}), 500

@app.errorhandler(404)
def not_found(error):
    if request.path.startswith('/download'):
        return jsonify({'error': 'Not found'}), 404
    return render_template('index.html'), 200 # Catch-all for SPA-like feel if needed, or just standard 404

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/download', methods=['POST'])
def download():
    url = request.form.get('url')
    if not url:
        return jsonify({'error': 'Please provide a valid URL'}), 400

    try:
        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': os.path.join(DOWNLOAD_FOLDER, '%(title)s.%(ext)s'),
            'postprocessors': [], # No post-processing to avoid ffmpeg requirement if possible, but standard is bestaudio
            'noplaylist': True,
            'nocheckcertificate': True,
        }
        
        # Check if ffmpeg is available usually, but we will just try to download whatever bestaudio is
        # If user wants strict MP3, we need ffmpeg. 
        # For now, we rely on bestaudio which is usually m4a or webm opus.
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
            
            # If the file extension is not mp3, we might rename it or just serve it.
            # Serving the actual file is safer.
            
            # Schedule file deletion after sending
            @after_this_request
            def remove_file(response):
                try:
                    # We might not want to delete immediately if the user cancels download?
                    # But usually send_file is synchronous-ish.
                    # Let's rely on the background cleaner more, or delete if successful.
                    # But after_this_request runs after the response is *generated*, not necessarily finished streaming.
                    # So delaying deletion is better.
                    pass 
                except Exception as e:
                    app.logger.error(f"Error removing or processing file: {e}")
                return response

            return send_file(filename, as_attachment=True)

    except Exception as e:
        app.logger.error(f"Download Error: {str(e)}")
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    # Run slightly differently to allow better error visibility
    app.run(debug=True, port=5000)
