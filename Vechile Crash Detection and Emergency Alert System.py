import cv2
from twilio.rest import Client
import time
import datetime
import os
from collections import deque

# === Twilio Setup ===
account_sid = 'AC38b6ccb4021daa464db089119559c3'
auth_token = '91019183a2cb7b9404f6e96ea2b6c3'
twilio_from = '+127071640'
to_phone = '+91636966'  # Your real number

client = Client(account_sid, auth_token)

# === Video Setup ===
video_path = r"C:\Users\Admin\Downloads\car_crash.mp4"
cap = cv2.VideoCapture(video_path)

# Get video properties
fps = cap.get(cv2.CAP_PROP_FPS)
frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

print(f"Video FPS: {fps}, Frame size: {frame_width}x{frame_height}")

# === Folder to save crash clips ===
output_folder = r"C:\Users\Admin\Downloads\CrashClips"
os.makedirs(output_folder, exist_ok=True)

# Buffer for 3 seconds of pre-crash frames
pre_duration_sec = 3
buffer = deque(maxlen=int(pre_duration_sec * fps))

# Cooldown period (10 seconds) to prevent duplicate detections for the same crash
cooldown_sec = 10
cooldown_frames = int(cooldown_sec * fps)

# State variables
frame_count = 0
prev_frame = None
recording_after = False
after_frames_needed = 0
clip_writer = None
last_detection_frame = -cooldown_frames - 1
clip_name = None  # To store current clip name for release

# Threshold for motion detection (same as original)
motion_area_threshold = 3000
diff_threshold = 20

while cap.isOpened():
    frame_count += 1
    ret, frame = cap.read()
    if not ret:
        break

    motion_detected = False

    if prev_frame is not None:
        # Compute difference between previous and current frame
        diff = cv2.absdiff(prev_frame, frame)
        gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        _, thresh = cv2.threshold(blur, diff_threshold, 255, cv2.THRESH_BINARY)
        dilated = cv2.dilate(thresh, None, iterations=3)
        contours, _ = cv2.findContours(dilated, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

        # Check for significant motion (large contours)
        for contour in contours:
            if cv2.contourArea(contour) > motion_area_threshold:
                motion_detected = True
                break

        # Crash detection logic with cooldown
        if motion_detected and (frame_count - last_detection_frame > cooldown_frames):
            print(f"Crash/Motion Detected at frame {frame_count} (~{frame_count / fps:.1f}s)!")

            # === Prepare 6-second clip (3s before + 3s after) ===
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            current_time_sec = frame_count / fps
            clip_name = os.path.join(output_folder, f"crash_clip_{int(current_time_sec)}_{timestamp}.avi")
            fourcc = cv2.VideoWriter_fourcc(*'XVID')
            clip_writer = cv2.VideoWriter(clip_name, fourcc, fps, (frame_width, frame_height))

            # Write pre-crash frames from buffer (up to 3s before current)
            for pre_frame in buffer:
                clip_writer.write(pre_frame)

            # Set up recording for current + 3s after
            after_duration_sec = 3
            after_frames_needed = int(after_duration_sec * fps)
            recording_after = True

            # Update last detection
            last_detection_frame = frame_count

            # === Date and time for message ===
            date_time = datetime.datetime.now().strftime("%d-%m-%Y %H:%M:%S")

            # === Send SMS ===
            try:
                message = client.messages.create(
                    body=f"🚨 Crash detected at XYZ Highway (~{current_time_sec:.1f}s into video).\n"
                         f"Date & Time: {date_time}\n"
                         f"Video saved at: {clip_name}\nPlease send emergency services!",
                    from_=twilio_from,
                    to=to_phone
                )
                print("SMS sent! SID:", message.sid)
            except Exception as e:
                print(f"Error sending SMS: {e}")

    # Handle ongoing clip recording (current + after frames)
    if recording_after and clip_writer is not None:
        clip_writer.write(frame)
        after_frames_needed -= 1
        if after_frames_needed <= 0:
            clip_writer.release()
            clip_writer = None
            recording_after = False
            print(f"Crash clip saved: {clip_name} (6-second clip: 3s before + 3s after)")

    # Append current frame to buffer (for future pre-crash)
    buffer.append(frame)

    # Update previous frame
    prev_frame = frame

# Cleanup if still recording at end of video
if recording_after and clip_writer is not None:
    clip_writer.release()
    print(f"Crash clip saved (partial): {clip_name}")

cap.release()
cv2.destroyAllWindows()

print("Processing complete. Check the CrashClips folder for saved 6-sec clips.")